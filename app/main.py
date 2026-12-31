import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware

from .auth import NeedsLogin
from .config import settings
from .db import SessionLocal
from .routers import admin, admin_scry, internal, public
from .saved import forget, remember
from .scry_sources import seed_scry
from .seed import seed_if_empty
from .templating import templates

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # on Cloudflare every query is a request


@asynccontextmanager
async def lifespan(app: FastAPI):
    with SessionLocal() as session:
        seed_if_empty(session)
        seed_scry(session)
    sched = None
    if settings.run_scheduler:
        from .scheduler import start_scheduler

        sched = start_scheduler()
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="PoE Tools", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)  # the gem list is large
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax", https_only=not settings.local_dev)
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
app.include_router(public.router)
app.include_router(admin.router)
app.include_router(admin_scry.router)
app.include_router(internal.router)


@app.middleware("http")
async def forget_after_changes(request: Request, call_next):
    response = await call_next(request)
    if request.method == "POST":
        forget()
    return response


def nav_league():
    """Current league and divine rate for the nav bar on every page."""
    from .ingest import current_league

    def read():
        with SessionLocal() as session:
            return current_league(session)

    return remember(("nav_league",), read)


templates.env.globals["nav_league"] = nav_league


def nav_warning() -> str | None:
    """Shown in the header of every page when a refresh failed, is late or found something to check."""
    from .refreshes import header_warning

    def read():
        with SessionLocal() as session:
            return header_warning(session)

    return remember(("nav_warning",), read)


templates.env.globals["nav_warning"] = nav_warning

STATIC_DIR = Path(__file__).parent / "static"


def static_url(name: str) -> str:
    """URL for a static file with its modification time appended, so browsers fetch new versions after a change."""
    try:
        v = int((STATIC_DIR / name).stat().st_mtime)
    except OSError:
        v = 0
    return f"/static/{name}?v={v}"


templates.env.globals["static_url"] = static_url


@app.exception_handler(NeedsLogin)
async def needs_login(request: Request, exc: NeedsLogin):
    return RedirectResponse("/admin/login", status_code=303)
