"""Database tables.

Two kinds of data live here:

* Market data from poe.ninja (leagues, current prices, price history). Fetched on a schedule.
* Game data that is maintained by hand (Garish Power outcomes, scry map pools and so on).
  Game data is grouped by Patch, so each league's changes from the patch notes are a new Patch
  copied from the previous one, and older patches stay untouched.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, UtcDateTime


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- market data


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)  # poe.ninja league id
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)  # still listed by poe.ninja
    # The current challenge league (poe.ninja lists it first). Only this league is fetched and shown.
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    chaos_per_divine: Mapped[float | None] = mapped_column(Float, nullable=True)
    rate_updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    prices_updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)


class ItemPrice(Base):
    """Latest known price of one item line in one league."""

    __tablename__ = "item_prices"
    __table_args__ = (Index("ix_item_prices_name", "league_id", "category", "name"),)

    league_id: Mapped[str] = mapped_column(ForeignKey("leagues.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(50), primary_key=True)  # poe.ninja type, e.g. UniqueJewel
    item_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    base_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(255), nullable=True)
    corrupted: Mapped[bool] = mapped_column(Boolean, default=False)
    links: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chaos_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    divine_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    listing_count: Mapped[int | None] = mapped_column(Integer, nullable=True)  # stash items only
    # Stash items only: observations behind the price, and how many of the last 7 days had a price at all.
    sample_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    days_priced: Mapped[int | None] = mapped_column(Integer, nullable=True)
    volume_chaos: Mapped[float | None] = mapped_column(Float, nullable=True)  # exchange items only
    icon: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Tooltip data from poe.ninja: {"implicit": [...], "explicit": [...], "flavour": "..."}
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    item_class: Mapped[int | None] = mapped_column(Integer, nullable=True)  # poe.ninja itemClass; 3 = normal unique
    gem_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gem_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)  # null means no quality
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)


class PriceHistory(Base):
    __tablename__ = "price_history"
    __table_args__ = (Index("ix_price_history_item", "league_id", "category", "item_key", "recorded_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    league_id: Mapped[str] = mapped_column(ForeignKey("leagues.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(50))
    item_key: Mapped[str] = mapped_column(String(255))
    recorded_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)
    chaos_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    listing_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    volume_chaos: Mapped[float | None] = mapped_column(Float, nullable=True)


class FetchLog(Base):
    __tablename__ = "fetch_log"
    __table_args__ = (Index("ix_fetch_log_source", "source", "started_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="poe.ninja", server_default="poe.ninja")  # or "wiki", "poedb", "wraeclast.cards"
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    message: Mapped[str] = mapped_column(Text, default="")


class SavedResult(Base):
    """A tool's answer that is slow to work out, kept until what it was worked out from changes (app/saved.py)."""

    __tablename__ = "saved_results"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    stamp: Mapped[str] = mapped_column(String(64))  # hash of everything the answer depends on
    body: Mapped[str] = mapped_column(Text)  # gzipped JSON, in base64


# ------------------------------------------------------------------ game data


class Patch(Base):
    __tablename__ = "patches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)  # e.g. "Covens" or "3.28"
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    # Set when a patch was created automatically at a league change and hasn't been checked yet.
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    notes: Mapped[str] = mapped_column(Text, default="")
    copied_from_id: Mapped[int | None] = mapped_column(ForeignKey("patches.id"), nullable=True)
    # Gem corruption odds and special gems; null uses the defaults (see app/tools/gems.py DEFAULT_RULES).
    gem_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Drop weights of divination cards nobody has data for, by name; null uses app/tools/scry.py DEFAULT_ASSUMED_WEIGHTS.
    assumed_weights: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # What the PoE Wiki said at the last sync, per list, so the next one can tell its changes from edits made by hand.
    wiki_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)

    garish_outcomes: Mapped[list["GarishOutcome"]] = relationship(
        back_populates="patch", cascade="all, delete-orphan", order_by="GarishOutcome.name"
    )
    t0_uniques: Mapped[list["T0Unique"]] = relationship(
        back_populates="patch", cascade="all, delete-orphan", order_by="T0Unique.name"
    )
    kingsmarch_rewards: Mapped[list["KingsmarchReward"]] = relationship(
        back_populates="patch",
        cascade="all, delete-orphan",
        order_by="[KingsmarchReward.port, KingsmarchReward.weight.desc(), KingsmarchReward.name]",
    )
    scry_maps: Mapped[list["ScryMap"]] = relationship(
        back_populates="patch", cascade="all, delete-orphan", order_by="ScryMap.name"
    )


class GarishOutcome(Base):
    """A unique jewel that The Garish Power can turn into. All outcomes are equally likely."""

    __tablename__ = "garish_outcomes"
    __table_args__ = (UniqueConstraint("patch_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patch_id: Mapped[int] = mapped_column(ForeignKey("patches.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    base_type: Mapped[str] = mapped_column(String(100), default="")

    patch: Mapped[Patch] = relationship(back_populates="garish_outcomes")


class T0Unique(Base):
    """A tier 0 (rarest drop tier) unique, from the PoE Wiki's analysis of unique item tiers."""

    __tablename__ = "t0_uniques"
    __table_args__ = (UniqueConstraint("patch_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patch_id: Mapped[int] = mapped_column(ForeignKey("patches.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    base_type: Mapped[str] = mapped_column(String(100), default="")
    item_class: Mapped[str] = mapped_column(String(100), default="")  # e.g. "Belt", "One Hand Axe"
    note: Mapped[str] = mapped_column(String(500), default="")

    patch: Mapped[Patch] = relationship(back_populates="t0_uniques")


class KingsmarchReward(Base):
    """One runegraft or tattoo a Kingsmarch port can give, with its relative drop weight in that port's pool.

    Items that several ports give (Runegraft of the Fortress, Gemcraft, the Angler) have one row per port.
    """

    __tablename__ = "kingsmarch_rewards"
    __table_args__ = (UniqueConstraint("patch_id", "port", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patch_id: Mapped[int] = mapped_column(ForeignKey("patches.id", ondelete="CASCADE"))
    port: Mapped[str] = mapped_column(String(50))  # e.g. "Pondium"
    name: Mapped[str] = mapped_column(String(255))  # exactly as on poe.ninja
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    effect: Mapped[str] = mapped_column(Text, default="")  # what it does, for the tooltip; lines split by \n
    note: Mapped[str] = mapped_column(String(500), default="")  # e.g. "weight is a guess"

    patch: Mapped[Patch] = relationship(back_populates="kingsmarch_rewards")


class ScryMap(Base):
    """A map and the divination cards that drop there, from poedb and editable by hand.

    `source` is what poedb last said about the map. A weekly sync only touches a map when poedb's answer has changed
    since then, so hand edits stay until poedb has something new. Maps added by hand have no source.
    """

    __tablename__ = "scry_maps"
    __table_args__ = (UniqueConstraint("patch_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patch_id: Mapped[int] = mapped_column(ForeignKey("patches.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(50), default="map")  # see KINDS in app/scry_sources.py
    scryable: Mapped[bool] = mapped_column(Boolean, default=True)
    removed: Mapped[bool] = mapped_column(Boolean, default=False)  # taken out by hand; kept so a sync doesn't re-add it
    cards: Mapped[list] = mapped_column(JSON, default=list)  # card names
    source: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {"kind", "scryable", "cards"}

    patch: Mapped[Patch] = relationship(back_populates="scry_maps")


# ------------------------------------------------- divination card reference data


class DivCard(Base):
    """Stack size and reward of a divination card, from poedb, for tooltips."""

    __tablename__ = "div_cards"

    name: Mapped[str] = mapped_column(String(255), primary_key=True)
    stack_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reward: Mapped[str] = mapped_column(Text, default="")
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)


class DropLeague(Base):
    """One league of wraeclast.cards' stacked deck data."""

    __tablename__ = "drop_leagues"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    historical: Mapped[bool] = mapped_column(Boolean, default=True)  # false while the league is running
    observed_total: Mapped[int] = mapped_column(Integer)
    generated_at: Mapped[str] = mapped_column(String(50))  # as published, to see whether it changed
    counts: Mapped[dict] = mapped_column(JSON)  # card name -> times seen
