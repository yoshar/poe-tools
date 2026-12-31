"""Creating and comparing patches of hand-maintained game data."""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import GarishOutcome, KingsmarchReward, Patch, ScryMap, T0Unique


def current_patch(session: Session) -> Patch | None:
    return session.scalar(select(Patch).where(Patch.is_current))


def copy_patch(session: Session, source: Patch, name: str, make_current: bool = True) -> Patch:
    new = Patch(name=name, copied_from_id=source.id, notes=f"Copied from {source.name}.", gem_rules=source.gem_rules,
                wiki_data=source.wiki_data, assumed_weights=source.assumed_weights)
    new.garish_outcomes = [GarishOutcome(name=o.name, base_type=o.base_type) for o in source.garish_outcomes]
    new.t0_uniques = [
        T0Unique(name=u.name, base_type=u.base_type, item_class=u.item_class, note=u.note) for u in source.t0_uniques
    ]
    new.kingsmarch_rewards = [
        KingsmarchReward(port=r.port, name=r.name, weight=r.weight, effect=r.effect, note=r.note)
        for r in source.kingsmarch_rewards
    ]
    new.scry_maps = [
        ScryMap(name=m.name, kind=m.kind, scryable=m.scryable, removed=m.removed, cards=list(m.cards), source=m.source)
        for m in source.scry_maps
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


def _reward_key(r: KingsmarchReward) -> str:
    return f"{r.port}: {r.name} ({r.weight:g})"


def kingsmarch_diff(patch: Patch, previous: Patch | None) -> dict[str, list[str]]:
    """Added/removed pool entries; a changed weight shows as one removed and one added."""
    if previous is None:
        return {"added": [], "removed": []}
    return _diff({_reward_key(r) for r in patch.kingsmarch_rewards}, {_reward_key(r) for r in previous.kingsmarch_rewards})


def scry_diff(patch: Patch, previous: Patch | None) -> dict[str, list[str]]:
    """Added/removed maps, and cards that came to or left a map."""
    if previous is None:
        return {"added": [], "removed": []}

    def keys(p: Patch) -> set[str]:
        maps = [m for m in p.scry_maps if not m.removed]
        return {m.name for m in maps} | {f"{m.name}: {c}" for m in maps for c in m.cards}

    return _diff(keys(patch), keys(previous))
