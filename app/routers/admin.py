"""Admin pages for hand-maintained game data. Protected by ADMIN_PASSWORD."""
import csv
import io

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import check_password, client_address, record_failure, require_admin, too_many_failures
from ..db import get_session
from ..ingest import run_fetch
from ..models import FetchLog, GarishOutcome, KingsmarchReward, League, Patch, T0Unique
from ..patches import copy_patch, current_patch, garish_diff, kingsmarch_diff, set_current, t0_diff
from ..ninja import NinjaClient
from ..refreshes import REFRESHES
from ..scheduler import refresh_now, running
from ..templating import templates
from ..tools.gems import rules_for
from ..tools.kingsmarch import PORT_NAMES
from ..wiki import WikiClient
from ..wiki_sync import SOURCE as WIKI, run_sync

router = APIRouter(prefix="/admin")


def _back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, error: str | None = None):
    return templates.TemplateResponse(request, "admin/login.html", {"error": error})


@router.post("/login")
async def login(request: Request, password: str = Form(...)):  # async, so guesses are counted one at a time
    address = client_address(request)
    if too_many_failures(address):
        return templates.TemplateResponse(request, "admin/login.html", {"locked": True}, status_code=429)
    if not check_password(password):
        record_failure(address)
        return _back("/admin/login?error=1")
    request.session["admin"] = True
    return _back("/admin")


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return _back("/")


@router.get("", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def dashboard(request: Request, session: Session = Depends(get_session)):
    patches = list(session.scalars(select(Patch).order_by(Patch.created_at.desc())))
    recent = select(FetchLog).order_by(FetchLog.id.desc())
    logs = list(session.scalars(recent.where(FetchLog.source == "poe.ninja").limit(10)))
    wiki_logs = list(session.scalars(recent.where(FetchLog.source == WIKI).limit(5)))
    leagues = list(session.scalars(select(League).order_by(League.active.desc(), League.sort_order)))
    return templates.TemplateResponse(
        request, "admin/dashboard.html", {"patches": patches, "logs": logs, "wiki_logs": wiki_logs, "leagues": leagues}
    )


@router.post("/fetch-now", dependencies=[Depends(require_admin)])
def fetch_now(session: Session = Depends(get_session)):
    client = NinjaClient()
    try:
        run_fetch(session, client)
    finally:
        client.close()
    return _back("/admin")


@router.post("/wiki-now", dependencies=[Depends(require_admin)])
def wiki_now(session: Session = Depends(get_session)):
    client = WikiClient()
    try:
        run_sync(session, client)
    finally:
        client.close()
    return _back("/admin")


@router.post("/refresh", dependencies=[Depends(require_admin)])
def refresh(source: str = Form(...)):
    """The buttons on /refreshes. How it went shows there."""
    known = [r.source for r in REFRESHES]
    if source != "all" and source not in known:
        raise HTTPException(400, "No such source")
    if not running.acquire(blocking=False):
        return _back("/refreshes?busy=1")
    try:
        for name in known if source == "all" else [source]:
            refresh_now(name)
    finally:
        running.release()
    return _back("/refreshes")


@router.post("/patches", dependencies=[Depends(require_admin)])
def new_patch(name: str = Form(...), session: Session = Depends(get_session)):
    name = name.strip()
    if not name:
        raise HTTPException(400, "Name is required")
    source = current_patch(session)
    if source is None:
        patch = Patch(name=name, is_current=True)
        session.add(patch)
    else:
        patch = copy_patch(session, source, name)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(400, f"A patch named {name!r} already exists")
    return _back(f"/admin/patches/{patch.id}")


def _get_patch(session: Session, patch_id: int) -> Patch:
    patch = session.get(Patch, patch_id)
    if patch is None:
        raise HTTPException(404, "No such patch")
    return patch


@router.get("/patches/{patch_id}", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def patch_page(request: Request, patch_id: int, session: Session = Depends(get_session)):
    patch = _get_patch(session, patch_id)
    previous = session.get(Patch, patch.copied_from_id) if patch.copied_from_id else None
    return templates.TemplateResponse(
        request,
        "admin/patch.html",
        {
            "patch": patch,
            "previous": previous,
            "diff": garish_diff(patch, previous),
            "t0_diff": t0_diff(patch, previous),
            "gem_rules": rules_for(patch),
            "km_diff": kingsmarch_diff(patch, previous),
            "km_ports": PORT_NAMES,
        },
    )


@router.post("/patches/{patch_id}/current", dependencies=[Depends(require_admin)])
def make_current(patch_id: int, session: Session = Depends(get_session)):
    set_current(session, _get_patch(session, patch_id))
    session.commit()
    return _back(f"/admin/patches/{patch_id}")


@router.post("/patches/{patch_id}/reviewed", dependencies=[Depends(require_admin)])
def mark_reviewed(patch_id: int, session: Session = Depends(get_session)):
    _get_patch(session, patch_id).needs_review = False
    session.commit()
    return _back(f"/admin/patches/{patch_id}")


@router.post("/patches/{patch_id}/notes", dependencies=[Depends(require_admin)])
def save_notes(patch_id: int, notes: str = Form(""), session: Session = Depends(get_session)):
    _get_patch(session, patch_id).notes = notes
    session.commit()
    return _back(f"/admin/patches/{patch_id}")


@router.post("/patches/{patch_id}/garish", dependencies=[Depends(require_admin)])
def add_outcome(
    patch_id: int, name: str = Form(...), base_type: str = Form(""), session: Session = Depends(get_session)
):
    patch = _get_patch(session, patch_id)
    name = name.strip()
    if name and name not in {o.name for o in patch.garish_outcomes}:
        patch.garish_outcomes.append(GarishOutcome(name=name, base_type=base_type.strip()))
        session.commit()
    return _back(f"/admin/patches/{patch_id}")


@router.post("/patches/{patch_id}/garish/{outcome_id}/delete", dependencies=[Depends(require_admin)])
def remove_outcome(patch_id: int, outcome_id: int, session: Session = Depends(get_session)):
    outcome = session.get(GarishOutcome, outcome_id)
    if outcome and outcome.patch_id == patch_id:
        session.delete(outcome)
        session.commit()
    return _back(f"/admin/patches/{patch_id}")


@router.get("/patches/{patch_id}/garish.csv", dependencies=[Depends(require_admin)])
def export_outcomes(patch_id: int, session: Session = Depends(get_session)):
    patch = _get_patch(session, patch_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "base_type"])
    for o in patch.garish_outcomes:
        w.writerow([o.name, o.base_type])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="garish-{patch.name}.csv"'},
    )


@router.post("/patches/{patch_id}/garish.csv", dependencies=[Depends(require_admin)])
async def import_outcomes(patch_id: int, file: UploadFile, session: Session = Depends(get_session)):
    """Replace the patch's outcome list with the uploaded CSV (columns: name, base_type)."""
    patch = _get_patch(session, patch_id)
    text = (await file.read()).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "name" not in rows[0]:
        raise HTTPException(400, "CSV needs a header row with a 'name' column (and optionally 'base_type')")
    seen, outcomes = set(), []
    for r in rows:
        n = (r.get("name") or "").strip()
        if n and n not in seen:
            seen.add(n)
            outcomes.append(GarishOutcome(name=n, base_type=(r.get("base_type") or "").strip()))
    patch.garish_outcomes.clear()
    session.flush()
    patch.garish_outcomes.extend(outcomes)
    session.commit()
    return _back(f"/admin/patches/{patch_id}")


@router.post("/patches/{patch_id}/t0", dependencies=[Depends(require_admin)])
def add_t0(
    patch_id: int,
    name: str = Form(...),
    base_type: str = Form(""),
    item_class: str = Form(""),
    note: str = Form(""),
    session: Session = Depends(get_session),
):
    patch = _get_patch(session, patch_id)
    name = name.strip()
    if name and name not in {u.name for u in patch.t0_uniques}:
        patch.t0_uniques.append(
            T0Unique(name=name, base_type=base_type.strip(), item_class=item_class.strip(), note=note.strip())
        )
        session.commit()
    return _back(f"/admin/patches/{patch_id}#t0")


@router.post("/patches/{patch_id}/t0/{unique_id}/delete", dependencies=[Depends(require_admin)])
def remove_t0(patch_id: int, unique_id: int, session: Session = Depends(get_session)):
    u = session.get(T0Unique, unique_id)
    if u and u.patch_id == patch_id:
        session.delete(u)
        session.commit()
    return _back(f"/admin/patches/{patch_id}#t0")


@router.post("/patches/{patch_id}/gem-rules", dependencies=[Depends(require_admin)])
def save_gem_rules(
    patch_id: int,
    nothing: float = Form(..., ge=0),
    level: float = Form(..., ge=0),
    quality: float = Form(..., ge=0),
    vaal: float = Form(..., ge=0),
    lens_destroy: float = Form(..., ge=0),
    lens_level: float = Form(..., ge=0),
    lens_quality: float = Form(..., ge=0),
    lens_vaal: float = Form(..., ge=0),
    xp_quality_gems: str = Form(""),
    session: Session = Depends(get_session),
):
    if nothing + level + quality + vaal <= 0 or lens_destroy + lens_level + lens_quality + lens_vaal <= 0:
        raise HTTPException(400, "The Vaal Orb and the lens each need a result with a chance above 0")
    _get_patch(session, patch_id).gem_rules = {
        "nothing": nothing,
        "level": level,
        "quality": quality,
        "vaal": vaal,
        "lens_destroy": lens_destroy,
        "lens_level": lens_level,
        "lens_quality": lens_quality,
        "lens_vaal": lens_vaal,
        "xp_quality_gems": [n.strip() for n in xp_quality_gems.splitlines() if n.strip()],
    }
    session.commit()
    return _back(f"/admin/patches/{patch_id}#gems")


# ---------------------------------------------------------------- Kingsmarch port pools

KM_COLUMNS = ["port", "name", "weight", "effect", "note"]


def _weight(raw: str) -> float:
    try:
        w = float(raw)
    except ValueError:
        raise HTTPException(400, "weight must be a number")
    if w < 0:
        raise HTTPException(400, "weight must not be negative")
    return w


def _port(raw: str) -> str:
    port = raw.strip()
    if port not in PORT_NAMES:
        raise HTTPException(400, f"port must be one of {', '.join(PORT_NAMES)}")
    return port


@router.post("/patches/{patch_id}/kingsmarch", dependencies=[Depends(require_admin)])
def add_reward(
    patch_id: int,
    port: str = Form(...),
    name: str = Form(...),
    weight: str = Form(...),
    effect: str = Form(""),
    note: str = Form(""),
    session: Session = Depends(get_session),
):
    patch = _get_patch(session, patch_id)
    port, name = _port(port), name.strip()
    if name and (port, name) not in {(r.port, r.name) for r in patch.kingsmarch_rewards}:
        patch.kingsmarch_rewards.append(
            KingsmarchReward(port=port, name=name, weight=_weight(weight), effect=effect.strip(), note=note.strip())
        )
        session.commit()
    return _back(f"/admin/patches/{patch_id}#kingsmarch")


def _get_reward(session: Session, patch_id: int, reward_id: int) -> KingsmarchReward:
    r = session.get(KingsmarchReward, reward_id)
    if r is None or r.patch_id != patch_id:
        raise HTTPException(404, "No such reward")
    return r


@router.post("/patches/{patch_id}/kingsmarch/{reward_id}", dependencies=[Depends(require_admin)])
def update_reward(
    patch_id: int, reward_id: int, weight: str = Form(...), note: str = Form(""), session: Session = Depends(get_session)
):
    r = _get_reward(session, patch_id, reward_id)
    r.weight = _weight(weight)
    r.note = note.strip()
    session.commit()
    return _back(f"/admin/patches/{patch_id}#km-{r.port.replace(' ', '-')}")


@router.post("/patches/{patch_id}/kingsmarch/{reward_id}/delete", dependencies=[Depends(require_admin)])
def remove_reward(patch_id: int, reward_id: int, session: Session = Depends(get_session)):
    r = _get_reward(session, patch_id, reward_id)
    session.delete(r)
    session.commit()
    return _back(f"/admin/patches/{patch_id}#kingsmarch")


@router.get("/patches/{patch_id}/kingsmarch.csv", dependencies=[Depends(require_admin)])
def export_rewards(patch_id: int, session: Session = Depends(get_session)):
    patch = _get_patch(session, patch_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(KM_COLUMNS)
    for r in patch.kingsmarch_rewards:
        w.writerow([r.port, r.name, f"{r.weight:g}", r.effect, r.note])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="kingsmarch-{patch.name}.csv"'},
    )


@router.post("/patches/{patch_id}/kingsmarch.csv", dependencies=[Depends(require_admin)])
async def import_rewards(patch_id: int, file: UploadFile, session: Session = Depends(get_session)):
    """Replace the patch's port pools with the uploaded CSV (columns: port, name, weight, effect, note)."""
    patch = _get_patch(session, patch_id)
    text = (await file.read()).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or not {"port", "name", "weight"} <= set(rows[0]):
        raise HTTPException(400, "CSV needs a header row with port, name and weight columns (effect and note optional)")
    seen, rewards = set(), []
    for r in rows:
        name = (r.get("name") or "").strip()
        if not name:
            continue
        port = _port(r.get("port") or "")
        if (port, name) in seen:
            continue
        seen.add((port, name))
        rewards.append(
            KingsmarchReward(
                port=port,
                name=name,
                weight=_weight((r.get("weight") or "").strip()),
                effect=(r.get("effect") or "").strip(),
                note=(r.get("note") or "").strip(),
            )
        )
    patch.kingsmarch_rewards.clear()
    session.flush()
    patch.kingsmarch_rewards.extend(rewards)
    session.commit()
    return _back(f"/admin/patches/{patch_id}#kingsmarch")
