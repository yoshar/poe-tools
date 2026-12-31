"""Keep slow answers until prices or game data change.

Working out every gem takes over a second of CPU. The answer is stored in the database rather than only in memory, because
the hosted app is stopped when nobody visits and would otherwise work it out again after every start.
"""
import base64
import gzip
import hashlib
import json
import threading
import time
from collections.abc import Callable
from functools import cache

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import League, SavedResult
from .patches import current_patch
from .tools import gems

_lock = threading.Lock()  # so a burst of visitors waits for one calculation instead of starting many


@cache
def _code_version() -> str:
    """Changes when the gem code or gem data does, so a deploy doesn't serve the old version's answers."""
    h = hashlib.sha256()
    for path in (gems.__file__, gems.GEM_DATA_FILE):
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def _stamp(session: Session, league: League) -> str:
    parts = [
        _code_version(), league.id, league.name, str(league.prices_updated_at), str(league.rate_updated_at),
        league.chaos_per_divine, gems.rules_for(current_patch(session)),
    ]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _find(session: Session, name: str, stamp: str) -> bytes | None:
    body = session.scalar(select(SavedResult.body).where(SavedResult.name == name, SavedResult.stamp == stamp))
    return None if body is None else base64.b64decode(body)


def saved_body(session: Session, name: str, stamp: str, work: Callable[[], object]) -> bytes:
    """The gzipped JSON of `work()`, worked out only when the stamp changed."""
    body = _find(session, name, stamp)
    if body is None:
        with _lock:
            body = _find(session, name, stamp)  # someone else may have just done it
            if body is None:
                body = gzip.compress(JSONResponse(jsonable_encoder(work())).body, 6)
                session.merge(SavedResult(name=name, stamp=stamp, body=base64.b64encode(body).decode()))
                session.commit()
    return body


def save_now(session: Session, league: League, name: str, work: Callable[[], object]) -> None:
    saved_body(session, name, _stamp(session, league), work)


def saved_json(request: Request, session: Session, league: League, name: str, work: Callable[[], object]) -> Response:
    """The saved answer, or an empty 304 when the browser already has it: open pages ask again every few minutes."""
    stamp = _stamp(session, league)
    headers = {"ETag": f'W/"{stamp}"', "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
    if stamp in request.headers.get("If-None-Match", ""):
        return Response(status_code=304, headers=headers)
    body = saved_body(session, name, stamp, work)
    if "gzip" in request.headers.get("Accept-Encoding", ""):
        headers["Content-Encoding"] = "gzip"
    else:
        body = gzip.decompress(body)
    return Response(body, media_type="application/json", headers=headers)


# ------------------------------------------------------------ quicker answers, in memory

REMEMBER_SECONDS = 60
MAX_REMEMBERED = 64
_remembered: dict[tuple, tuple[float, object]] = {}


def remember(key: tuple, work: Callable[[], object]):
    """`work()`, reused for a minute, so many visitors asking the same don't each cost a calculation.

    For answers that take a tenth of a second or so. Every POST forgets them all, so an edit in /admin shows at once.
    Don't change what this returns: others get the same object.
    """
    now = time.monotonic()
    found = _remembered.get(key)
    if found is not None and now - found[0] < REMEMBER_SECONDS:
        return found[1]
    answer = work()
    while len(_remembered) >= MAX_REMEMBERED:
        _remembered.pop(next(iter(_remembered)), None)
    _remembered.pop(key, None)  # so it moves to the end, away from the oldest
    _remembered[key] = (now, answer)
    return answer


def forget() -> None:
    _remembered.clear()
