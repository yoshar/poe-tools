"""What the host's scheduler calls to refresh what is due. Needs REFRESH_TOKEN.

Used on Cloudflare, where the app is stopped between visits, so it can't keep its own timers (cloudflare/worker.ts).
"""
import hmac

from fastapi import APIRouter, Depends, HTTPException, Request

from ..config import settings
from ..db import SessionLocal
from ..ingest import current_league
from ..saved import save_now
from ..scheduler import run_due, running
from ..tools import gems

BUTTON_WAIT = 120  # seconds to let a refresh someone started by hand finish first


def require_token(request: Request) -> None:
    given = request.headers.get("Authorization", "").encode()
    if not settings.refresh_token or not hmac.compare_digest(given, f"Bearer {settings.refresh_token}".encode()):
        raise HTTPException(404)  # as if it weren't there


router = APIRouter(prefix="/internal", dependencies=[Depends(require_token)], include_in_schema=False)


def _save_slow_answers() -> None:
    """So the first visitor after a refresh doesn't wait for them."""
    with SessionLocal() as session:
        league = current_league(session)
        if league is not None:
            save_now(session, league, "gem-corruption", lambda: gems.market_for_league(session, league))
            save_now(session, league, "gem-leveling", lambda: gems.leveling_for_league(session, league))


@router.post("/refresh")
def refresh():
    if not running.acquire(timeout=BUTTON_WAIT):
        raise HTTPException(409, "A refresh is already running")
    try:
        run_due()
        _save_slow_answers()
    finally:
        running.release()
    return {"ok": True}
