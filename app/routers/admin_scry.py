"""Admin page for the scry tool's maps and cards. poedb fills them in weekly; anything can be changed here."""
import csv
import io
import math

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..ingest import current_league
from ..models import DivCard, Patch, ScryMap
from ..patches import scry_diff
from ..scry_sources import SOURCES, last_run, sync_sources
from ..templating import templates
from ..tools.scry import cards_without_data
from .admin import _back, _get_patch

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


def _cards(raw: str) -> list[str]:
    """Card names split on semicolons (some names have commas), without repeats."""
    return sorted({c.strip() for c in raw.replace("\n", ";").split(";") if c.strip()})


def _url(patch_id: int, anchor: str = "") -> str:
    return f"/admin/patches/{patch_id}/scry{anchor}"


def _get_map(session: Session, patch_id: int, map_id: int) -> ScryMap:
    m = session.get(ScryMap, map_id)
    if m is None or m.patch_id != patch_id:
        raise HTTPException(404, "No such map")
    return m


def _edited(m: ScryMap) -> bool:
    return m.source is not None and (m.removed or m.scryable != m.source["scryable"] or sorted(m.cards) != m.source["cards"])


@router.get("/patches/{patch_id}/scry", response_class=HTMLResponse)
def scry_page(request: Request, patch_id: int, session: Session = Depends(get_session)):
    patch = _get_patch(session, patch_id)
    previous = session.get(Patch, patch.copied_from_id) if patch.copied_from_id else None
    known = set(session.scalars(select(DivCard.name)))
    return templates.TemplateResponse(
        request,
        "admin/scry.html",
        {
            "patch": patch,
            "previous": previous,
            "diff": scry_diff(patch, previous),
            "rows": [
                {"map": m, "edited": _edited(m), "unknown": [c for c in m.cards if known and c not in known]}
                for m in patch.scry_maps
            ],
            "known": sorted(known),
            "weights": cards_without_data(session, patch, current_league(session)),
            "syncs": [run for name, _, _ in SOURCES if (run := last_run(session, name))],
        },
    )


@router.post("/patches/{patch_id}/scry/sync")
def sync_now(patch_id: int, session: Session = Depends(get_session)):
    sync_sources(session, force=True)
    return _back(_url(patch_id))


@router.post("/patches/{patch_id}/scry/weights")
def save_weights(
    patch_id: int,
    card: list[str] = Form([]),
    weight: list[str] = Form([]),
    session: Session = Depends(get_session),
):
    """Replace the assumed weights. A card left empty (or at 0) has none and isn't counted."""
    if len(card) != len(weight):
        raise HTTPException(400, "Every card needs its weight field")
    wanted = {}
    for name, raw in zip(card, weight):
        try:
            value = float(raw.strip() or 0)
        except ValueError:
            value = -1
        if not math.isfinite(value) or value < 0:
            raise HTTPException(400, f"The weight of {name} must be a number above 0, or empty")
        if value:
            wanted[name] = value
    _get_patch(session, patch_id).assumed_weights = wanted
    session.commit()
    return _back(_url(patch_id, "#weights"))


@router.post("/patches/{patch_id}/scry")
def add_map(
    patch_id: int,
    name: str = Form(...),
    cards: str = Form(""),
    session: Session = Depends(get_session),
):
    patch = _get_patch(session, patch_id)
    name = name.strip()
    row = next((m for m in patch.scry_maps if m.name == name), None)
    if name and row is None:
        patch.scry_maps.append(ScryMap(name=name, kind="map", scryable=True, removed=False, cards=_cards(cards)))
        session.commit()
    elif row is not None:
        raise HTTPException(400, f"{name} is already on the list; change it there")
    return _back(_url(patch_id))


@router.post("/patches/{patch_id}/scry/{map_id}")
def save_map(
    patch_id: int,
    map_id: int,
    cards: str = Form(""),
    scryable: bool = Form(False),
    session: Session = Depends(get_session),
):
    m = _get_map(session, patch_id, map_id)
    m.cards, m.scryable = _cards(cards), scryable
    session.commit()
    return _back(_url(patch_id, f"#map-{m.id}"))


@router.post("/patches/{patch_id}/scry/{map_id}/remove")
def remove_map(patch_id: int, map_id: int, session: Session = Depends(get_session)):
    m = _get_map(session, patch_id, map_id)
    if m.source is None:  # added by hand: nothing to remember
        session.delete(m)
    else:
        m.removed = True
    session.commit()
    return _back(_url(patch_id))


@router.post("/patches/{patch_id}/scry/{map_id}/reset")
def reset_map(patch_id: int, map_id: int, session: Session = Depends(get_session)):
    """Put a map back to what poedb says."""
    m = _get_map(session, patch_id, map_id)
    if m.source is not None:
        m.cards, m.scryable, m.removed = list(m.source["cards"]), m.source["scryable"], False
        session.commit()
    return _back(_url(patch_id, f"#map-{m.id}"))


@router.get("/patches/{patch_id}/scry.csv")
def export_maps(patch_id: int, session: Session = Depends(get_session)):
    patch = _get_patch(session, patch_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["map", "scryable", "cards"])
    for m in patch.scry_maps:
        if not m.removed:
            w.writerow([m.name, "yes" if m.scryable else "no", "; ".join(m.cards)])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="scry-{patch.name}.csv"'},
    )


@router.post("/patches/{patch_id}/scry.csv")
async def import_maps(patch_id: int, file: UploadFile, session: Session = Depends(get_session)):
    """Replace the maps with the uploaded CSV (columns: map, scryable, cards split by semicolons)."""
    patch = _get_patch(session, patch_id)
    rows = list(csv.DictReader(io.StringIO((await file.read()).decode("utf-8-sig"))))
    if not rows or not {"map", "cards"} <= set(rows[0]):
        raise HTTPException(400, "CSV needs a header row with map and cards columns (scryable optional)")
    wanted = {}
    for r in rows:
        if name := (r["map"] or "").strip():
            scryable = (r.get("scryable") or "yes").strip().lower() not in ("no", "false", "0")
            wanted[name] = (_cards(r["cards"] or ""), scryable)
    for m in list(patch.scry_maps):
        if m.name in wanted:
            m.cards, m.scryable = wanted.pop(m.name)
            m.removed = False
        elif m.source is None:
            patch.scry_maps.remove(m)
        else:
            m.removed = True
    for name, (cards, scryable) in wanted.items():
        patch.scry_maps.append(ScryMap(name=name, kind="map", scryable=scryable, removed=False, cards=cards))
    session.commit()
    return _back(_url(patch_id))
