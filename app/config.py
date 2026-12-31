"""Settings, read from environment variables."""
import os
from dataclasses import dataclass


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/poetools")
    # Railway and most hosts hand out postgres:// or postgresql:// URLs; SQLAlchemy needs the driver named.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    database_url: str
    local_dev: bool  # a copy on your own computer: weak secrets and plain HTTP are fine
    secret_key: str
    admin_password: str | None
    refresh_token: str | None  # lets the host's scheduler call /internal/*; those URLs are off when unset
    client_ip_header: str | None  # header the proxy in front puts the visitor's address in
    ninja_base_url: str
    ninja_user_agent: str
    source_user_agent: str  # poedb and wraeclast.cards
    fetch_interval_minutes: int
    wiki_base_url: str
    wiki_interval_days: float
    run_scheduler: bool
    # Price-quality thresholds for warnings.
    low_listing_threshold: int
    price_floor_chaos: float
    low_card_volume_chaos: float
    low_exchange_volume_chaos: float
    # History: keep every hourly point this many days, then thin to one point per day.
    history_full_days: int


DEV_SECRET_KEY = "dev-only-change-me"
MIN_SECRET = 32
MIN_PASSWORD = 12


def check_secrets(s: Settings) -> None:
    """Refuse to start with secrets anyone could guess. The code is public, so its default key signs nobody in."""
    if s.local_dev:
        return
    problems = []
    if s.admin_password and (s.secret_key == DEV_SECRET_KEY or len(s.secret_key) < MIN_SECRET):
        problems.append(f"SECRET_KEY must be a random string of at least {MIN_SECRET} characters")
    if s.admin_password and len(s.admin_password) < MIN_PASSWORD:
        problems.append(f"ADMIN_PASSWORD must have at least {MIN_PASSWORD} characters")
    if s.refresh_token and len(s.refresh_token) < MIN_SECRET:
        problems.append(f"REFRESH_TOKEN must be a random string of at least {MIN_SECRET} characters")
    if problems:
        raise SystemExit("; ".join(problems) + ". On your own computer, set LOCAL_DEV=1 instead.")


def load_settings() -> Settings:
    return Settings(
        database_url=_db_url(),
        local_dev=_bool("LOCAL_DEV", False),
        secret_key=os.environ.get("SECRET_KEY") or DEV_SECRET_KEY,
        admin_password=os.environ.get("ADMIN_PASSWORD") or None,
        refresh_token=os.environ.get("REFRESH_TOKEN") or None,
        client_ip_header=os.environ.get("CLIENT_IP_HEADER") or None,
        ninja_base_url=os.environ.get("NINJA_BASE_URL", "https://poe.ninja"),
        ninja_user_agent=os.environ.get(
            "NINJA_USER_AGENT", "poe-tools/0.1 (personal Path of Exile analysis site)"
        ),
        source_user_agent=os.environ.get(
            "SOURCE_USER_AGENT", "poe-tools/0.1 (personal Path of Exile analysis site)"
        ),
        fetch_interval_minutes=int(os.environ.get("FETCH_INTERVAL_MINUTES", "30")),
        wiki_base_url=os.environ.get("WIKI_BASE_URL", "https://www.poewiki.net"),
        wiki_interval_days=float(os.environ.get("WIKI_INTERVAL_DAYS", "7")),
        run_scheduler=_bool("RUN_SCHEDULER", True),
        low_listing_threshold=int(os.environ.get("LOW_LISTING_THRESHOLD", "10")),
        price_floor_chaos=float(os.environ.get("PRICE_FLOOR_CHAOS", "1")),
        low_card_volume_chaos=float(os.environ.get("LOW_CARD_VOLUME_CHAOS", "500")),
        low_exchange_volume_chaos=float(os.environ.get("LOW_EXCHANGE_VOLUME_CHAOS", "1000")),
        history_full_days=int(os.environ.get("HISTORY_FULL_DAYS", "7")),
    )


settings = load_settings()
check_secrets(settings)
