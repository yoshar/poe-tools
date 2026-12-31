import hmac
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .config import settings


def is_admin(request: Request) -> bool:
    return bool(settings.admin_password) and request.session.get("admin") is True


def check_password(password: str) -> bool:
    if not settings.admin_password:
        return False
    return hmac.compare_digest(password.encode(), settings.admin_password.encode())


MAX_FAILURES = 5
FAILURE_WINDOW = 15 * 60  # seconds
_failures: dict[str, deque[float]] = defaultdict(deque)  # wrong passwords per address; forgotten on a restart


def client_address(request: Request) -> str:
    forwarded = request.headers.get(settings.client_ip_header) if settings.client_ip_header else None
    return forwarded or (request.client.host if request.client else "unknown")


def too_many_failures(address: str) -> bool:
    cutoff = time.monotonic() - FAILURE_WINDOW
    for known in list(_failures):
        while _failures[known] and _failures[known][0] < cutoff:
            _failures[known].popleft()
        if not _failures[known]:
            del _failures[known]
    return len(_failures.get(address, ())) >= MAX_FAILURES


def record_failure(address: str) -> None:
    _failures[address].append(time.monotonic())


class NeedsLogin(Exception):
    pass


def require_admin(request: Request) -> None:
    if not settings.admin_password:
        raise HTTPException(503, "Admin is disabled: set ADMIN_PASSWORD to turn it on.")
    if not is_admin(request):
        raise NeedsLogin()
