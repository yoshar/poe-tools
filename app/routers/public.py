from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_session
from ..ingest import current_league, refresh_currency
from ..auth import is_admin
from ..models import League
from ..ninja import NinjaClient
from ..patches import current_patch
from ..refreshes import checks_in, statuses
from ..saved import remember, saved_json
from ..templating import templates
from ..tools import garish, gems, kingsmarch, scry, t0

router = APIRouter()

TOOLS = [
    {
        "slug": "garish-power",
        "name": "The Garish Power",
        "summary": "Is turning in The Garish Power worth it?",
    },
    {
        "slug": "t0-uniques",
        "name": "T0 Uniques",
        "summary": "What every tier 0 unique costs right now.",
    },
    {
        "slug": "kingsmarch",
        "name": "Kingsmarch Shipping",
        "summary": "Which port to ship to, and what each port and resource gets you.",
    },
    {
        "slug": "gem-corruption",
        "name": "Gem Corruption",
        "summary": "Which gems are worth corrupting.",
    },
    {
        "slug": "gem-leveling",
        "name": "Gem Leveling",
        "summary": "Which gems to level in your off hand.",
    },
    {
        "slug": "scry",
        "name": "Best Map to Scry",
        "summary": "Which map's divination cards are worth the most.",
    },
]


def _parse_price(raw: str | None, name: str = "card_price") -> float | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        v = float(raw)
    except ValueError:
        raise HTTPException(400, f"{name} must be a number")
    if v < 0:
        raise HTTPException(400, f"{name} must not be negative")
    return v


def _rate_json(league: League | None) -> dict:
    if league is None:
        return {"league": None, "chaos_per_divine": None, "updated_at": None}
    return {
        "league": league.name,
        "chaos_per_divine": league.chaos_per_divine,
        "updated_at": league.rate_updated_at.isoformat() if league.rate_updated_at else None,
    }


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"tools": TOOLS})


@router.get("/refreshes", response_class=HTMLResponse)
def refreshes_page(request: Request, busy: bool = False, session: Session = Depends(get_session)):
    """Whether each outside source was refreshed when it should have been."""
    return templates.TemplateResponse(
        request,
        "refreshes.html",
        {"statuses": statuses(session), "checks_in": checks_in, "patch": current_patch(session),
         "is_admin": is_admin(request), "busy": busy,
         "scheduler_on": settings.run_scheduler or settings.refresh_token is not None},
    )


@router.get("/healthz")
def healthz():
    return {"ok": True}


@router.get("/api/league")
def api_league(session: Session = Depends(get_session)):
    """The current challenge league; the only one the tools use."""
    return _rate_json(current_league(session))


@router.post("/api/divine-rate/refresh")
def api_refresh_rate(session: Session = Depends(get_session)):
    """Pull fresh Currency prices for the current league (at most every 5 minutes) and return the rate."""
    client = NinjaClient()
    try:
        league = refresh_currency(session, client)
    except Exception as exc:
        raise HTTPException(502, f"Couldn't reach poe.ninja: {exc}")
    finally:
        client.close()
    return _rate_json(league)


@router.get("/api/tools/garish-power")
def api_garish(
    card_price: str | None = Query(None, description="Override the poe.ninja card price (chaos)"),
    session: Session = Depends(get_session),
):
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    return garish.evaluate_for_league(session, league.id, _parse_price(card_price)).to_dict()


@router.get("/tools/garish-power", response_class=HTMLResponse)
def garish_page(request: Request, card_price: str | None = None, session: Session = Depends(get_session)):
    league = current_league(session)
    ev = garish.evaluate_for_league(session, league.id, _parse_price(card_price)) if league else None
    return templates.TemplateResponse(
        request,
        "garish.html",
        {
            "league": league,
            "ev": ev.to_dict() if ev else None,
            "thresholds": {"low_listings": settings.low_listing_threshold, "floor": settings.price_floor_chaos},
        },
    )



@router.get("/api/tools/t0-uniques")
def api_t0(session: Session = Depends(get_session)):
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    return t0.list_for_league(session, league.id).to_dict()


@router.get("/tools/t0-uniques", response_class=HTMLResponse)
def t0_page(request: Request, session: Session = Depends(get_session)):
    league = current_league(session)
    data = t0.list_for_league(session, league.id) if league else None
    return templates.TemplateResponse(
        request,
        "t0.html",
        {
            "league": league,
            "data": data.to_dict() if data else None,
            "thresholds": {"low_listings": settings.low_listing_threshold},
        },
    )


def _gem_costs(vaal_cost: str | None = None, lens_cost: str | None = None) -> dict:
    return {
        "vaal_cost": _parse_price(vaal_cost, "vaal_cost"),
        "lens_cost": _parse_price(lens_cost, "lens_cost"),
    }


@router.get("/api/tools/gem-corruption")
def api_gems(request: Request, session: Session = Depends(get_session)):
    """Every gem's corruption profit at poe.ninja's costs."""
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    return saved_json(request, session, league, "gem-corruption", lambda: gems.market_for_league(session, league))


@router.get("/api/tools/gem-corruption/gem")
def api_gem(
    name: str,
    gem_cost: str | None = Query(None, description="What the uncorrupted gem costs you (chaos)"),
    start: int | None = Query(None, description="Level to corrupt it at; the more profitable one by default"),
    costs: dict = Depends(_gem_costs),
    session: Session = Depends(get_session),
):
    """One gem with every corruption result, its chance and its price."""
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    data = gems.gem_for_league(session, league, name, gem_cost=_parse_price(gem_cost, "gem_cost"), start=start, **costs)
    if data is None:
        raise HTTPException(404, "No such gem")
    return data


@router.get("/tools/gem-corruption", response_class=HTMLResponse)
def gems_page(request: Request, session: Session = Depends(get_session)):
    return templates.TemplateResponse(
        request,
        "gems.html",
        {
            "league": current_league(session),
            "rules": gems.rules_for(current_patch(session)),
            "thresholds": {"low_listings": settings.low_listing_threshold},
        },
    )


@router.get("/api/tools/gem-leveling")
def api_gem_leveling(request: Request, session: Session = Depends(get_session)):
    """What leveling each gem from 1 to max adds."""
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    return saved_json(request, session, league, "gem-leveling", lambda: gems.leveling_for_league(session, league))


@router.get("/tools/gem-leveling", response_class=HTMLResponse)
def gem_leveling_page(request: Request, session: Session = Depends(get_session)):
    return templates.TemplateResponse(
        request,
        "gem_leveling.html",
        {"league": current_league(session), "min_samples": gems.MIN_SAMPLES, "min_days": gems.MIN_DAYS_PRICED,
         "rare_listings": gems.RARE_LISTINGS},
    )


@router.get("/api/tools/scry")
def api_scry(
    min_price: str | None = Query(None, description="Ignore cards cheaper than this (chaos)"),
    skip_weak: bool = Query(True, description="Leave out cards with little trade behind their price"),
    session: Session = Depends(get_session),
):
    """Every map that can be scried, best first, with the cards that drop there."""
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    cutoff = _parse_price(min_price, "min_price")
    cutoff = scry.DEFAULT_MIN_PRICE if cutoff is None else cutoff
    return remember(
        ("scry", league.id, cutoff, skip_weak), lambda: scry.evaluate_for_league(session, league, cutoff, skip_weak)
    )


@router.get("/tools/scry", response_class=HTMLResponse)
def scry_page(request: Request, session: Session = Depends(get_session)):
    return templates.TemplateResponse(
        request,
        "scry.html",
        {"league": current_league(session), "min_price": scry.DEFAULT_MIN_PRICE, "few_seen": scry.FEW_SEEN, "assumed": scry.assumed_weights(current_patch(session)),
         "low_volume": f"{settings.low_card_volume_chaos:,.0f}"},
    )


def _parse_value(raw: str | None) -> int:
    if raw is None or raw.strip() == "":
        return kingsmarch.DEFAULT_SHIPMENT
    try:
        v = float(raw.replace(",", "").replace("_", ""))
    except ValueError:
        raise HTTPException(400, "value must be a number")
    if not kingsmarch.MIN_SHIPMENT <= v <= kingsmarch.MAX_SHIPMENT:
        raise HTTPException(
            400, f"value must be between {kingsmarch.MIN_SHIPMENT:,} and {kingsmarch.MAX_SHIPMENT:,} (the game's limits)"
        )
    return int(v)


def _kingsmarch(session: Session, league: League, value: str | None) -> dict:
    shipment = _parse_value(value)
    return remember(
        ("kingsmarch", league.id, shipment), lambda: kingsmarch.evaluate_for_league(session, league.id, shipment).to_dict()
    )


@router.get("/api/tools/kingsmarch")
def api_kingsmarch(
    value: str | None = Query(None, description="Raw shipment value (not counting dust or quota bonus)"),
    session: Session = Depends(get_session),
):
    league = current_league(session)
    if league is None:
        raise HTTPException(503, "No league data yet")
    return _kingsmarch(session, league, value)


@router.get("/tools/kingsmarch", response_class=HTMLResponse)
def kingsmarch_page(request: Request, value: str | None = None, session: Session = Depends(get_session)):
    league = current_league(session)
    data = _kingsmarch(session, league, value) if league else None
    return templates.TemplateResponse(
        request,
        "kingsmarch.html",
        {
            "league": league,
            "data": data,
            "ports": kingsmarch.PORT_NAMES,
            "low_volume": settings.low_exchange_volume_chaos,
            "simulations": kingsmarch.SIMULATIONS,
        },
    )
