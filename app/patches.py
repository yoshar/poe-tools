"""Creating and comparing patches of hand-maintained game data."""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import GarishOutcome, Patch, T0Unique


def current_patch(session: Session) -> Patch | None:
    return session.scalar(select(Patch).where(Patch.is_current))


def copy_patch(session: Session, source: Patch, name: str, make_current: bool = True) -> Patch:
    new = Patch(name=name, copied_from_id=source.id, notes=f"Copied from {source.name}.", gem_rules=source.gem_rules)
    new.garish_outcomes = [GarishOutcome(name=o.name, base_type=o.base_type) for o in source.garish_outcomes]
    new.t0_uniques = [
        T0Unique(name=u.name, base_type=u.base_type, item_class=u.item_class, note=u.note) for u in source.t0_uniques
    ]
    session.add(new)
    session.flush()
    if make_current:
        set_current(session, new)
    return new


def set_current(session: Session, patch: Patch) -> None:
    session.execute(update(Patch).values(is_current=False))
    patch.is_current = True


def _diff(now: set[str], before: set[str]) -> dict[str, list[str]]:
    return {"added": sorted(now - before), "removed": sorted(before - now)}


def garish_diff(patch: Patch, previous: Patch | None) -> dict[str, list[str]]:
    if previous is None:
        return {"added": [], "removed": []}
    return _diff({o.name for o in patch.garish_outcomes}, {o.name for o in previous.garish_outcomes})


def t0_diff(patch: Patch, previous: Patch | None) -> dict[str, list[str]]:
    if previous is None:
        return {"added": [], "removed": []}
    return _diff({u.name for u in patch.t0_uniques}, {u.name for u in previous.t0_uniques})
