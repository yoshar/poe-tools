"""What the host's scheduler calls: refresh what is due, and hand over a backup. Needs REFRESH_TOKEN.

Used on Cloudflare, where the app is stopped between visits, so it can't keep its own timers (cloudflare/worker.ts).
"""
import hmac
import logging
import os
import subprocess
import tempfile
import threading

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.engine import make_url
from starlette.background import BackgroundTask

from ..config import settings
from ..db import SessionLocal
from ..ingest import current_league
from ..saved import save_now
from ..scheduler import run_due
from ..tools import gems

log = logging.getLogger(__name__)
_running = threading.Lock()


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
    if not _running.acquire(blocking=False):
        raise HTTPException(409, "A refresh is already running")
    try:
        run_due()
        _save_slow_answers()
    finally:
        _running.release()
    return {"ok": True}


@router.get("/backup")
def backup():
    """The whole database as a pg_dump file (custom format; restore with pg_restore)."""
    fd, path = tempfile.mkstemp(suffix=".dump")
    os.close(fd)
    url = make_url(settings.database_url).set(drivername="postgresql")
    run = subprocess.run(
        ["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--exclude-table-data=saved_results",
         f"--file={path}", url.set(password=None).render_as_string(hide_password=False)],
        env={**os.environ, "PGPASSWORD": url.password or ""}, capture_output=True, text=True,
    )
    if run.returncode:
        os.unlink(path)
        log.error("backup failed: %s", run.stderr)
        raise HTTPException(500, "pg_dump failed; see the log")
    # Already compressed. Saying so keeps the gzip middleware away, and with it the Content-Length that R2 needs.
    return FileResponse(
        path, media_type="application/octet-stream", headers={"Content-Encoding": "identity"},
        background=BackgroundTask(os.unlink, path),
    )
