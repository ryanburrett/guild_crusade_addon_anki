"""Unified modular loot table & multi-track background pity engine for Guild Crusade.

Centralizes rarity-tiered loot rolling, thematic affinity weighting, Blessing/Scroll/Tonic
category balancing, and multi-track background pity accumulation across all map nodes
(Shrines, Convoys, Outposts, Skirmishes, Bosses, and upcoming Caverns/Ruins/Cursed Arenas).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional, Sequence

from .content import (
    EXPEDITION_SCROLLS,
    REGION_BLESSINGS,
    WAR_TONICS,
)
from .models import CitadelState


# --- Declarative Multi-Track Background Pity Registry ---


@dataclass(frozen=True)
class PityTrackDef:
    track_id: str
    soft_pity_threshold: float
    hard_pity_threshold: float
    ramp_per_point: float
    reset_on_drop: bool = True


PITY_TRACKS: dict[str, PityTrackDef] = {
    # Shared across Bosses, Shrines, Convoy Contraband, and future Caverns/Ruins/Elites.
    # ~40-48 pts/Continent -> soft ramp during Continent 2, 100% guaranteed by late Continent 3 (~1 per 2-3 Continents).
    "ultra_mythic": PityTrackDef(
        track_id="ultra_mythic",
        soft_pity_threshold=70.0,
        hard_pity_threshold=100.0,
        ramp_per_point=0.033,
        reset_on_drop=True,
    ),
    # Background pity for Permanent Citadel Hero Equipment (Phase 6) across Bosses, Caverns, Ruins & Elites.
    "hero_gear": PityTrackDef(
        track_id="hero_gear",
        soft_pity_threshold=65.0,
        hard_pity_threshold=95.0,
        ramp_per_point=0.035,
        reset_on_drop=True,
    ),
    # Bad-luck protection for rare Supply Convoy Imperial Contraband spawns (~6% effective, never dry past 28 Convoys).
    "contraband_jackpot": PityTrackDef(
        track_id="contraband_jackpot",
        soft_pity_threshold=18.0,
        hard_pity_threshold=28.0,
        ramp_per_point=0.12,
        reset_on_drop=True,
    ),
}

# Source-weighted Ultra-Mythic base chance & pity point contributions (0..100 scale)
ULTRA_MYTHIC_SOURCES: dict[str, tuple[float, float]] = {
    # source: (base_chance, pity_points_added)
    "boss": (0.015, 5.6),               # 4 Region Bosses/Continent = +22.4 pts (18 pure bosses >= 100 hard pity)
    "continent_boss": (0.040, 10.5),    # 1 Continent Boss/Continent = +10.5 pts
    "shrine": (0.0035, 1.0),            # ~6 Shrines/Continent = +6 pts
    "convoy_contraband": (0.020, 2.5),  # Rare contraband jackpot crate = +2.5 pts
    "cavern": (0.006, 1.5),             # Upcoming Forgotten Cavern delve
    "ruins": (0.006, 1.5),              # Upcoming Abandoned Town scavenge
    "elite": (0.010, 2.5),              # Upcoming Cursed Arena champion
}


# --- Unified Rarity & Category Weights ---

# Shrine & Convoy variable slots:
# 58% Fixed / 25% Common / 10.75% Uncommon / 5.0% Rare / 1.25% Region-Long Mythic Exclusive Elixir
SHRINE_SLOT_RARITY_WEIGHTS: dict[str, float] = {
    "fixed": 58.0,
    "common": 25.0,
    "uncommon": 10.75,
    "rare": 5.0,
    "mythic": 1.25,
}

CONVOY_SLOT_RARITY_WEIGHTS: dict[str, float] = {
    "fixed": 58.0,
    "common": 25.0,
    "uncommon": 10.75,
    "rare": 5.0,
    "mythic": 1.25,
}

# Blessing-first tactical category weighting inside Shrine & Convoy Common/Uncommon/Rare slots
# (Replaces the old flat list that gave Tonics 67% of Common slots!)
EFFECT_CATEGORY_WEIGHTS: dict[str, float] = {
    "blessing": 62.0,
    "scroll": 20.0,
    "tonic": 18.0,
}

# Imperial Contraband Jackpot Crate (5% base Convoy spawn, plus contraband_jackpot pity track)
CONVOY_CONTRABAND_SPAWN_CHANCE: float = 0.05
CONVOY_CONTRABAND_RARITY_WEIGHTS: dict[str, float] = {
    "common": 58.0,
    "uncommon": 25.0,
    "rare": 11.0,
    "mythic": 5.8,
    "ultra_mythic": 0.2,
}

SHRINE_CRATE_RARITY_WEIGHTS: dict[str, float] = {
    "rare": 74.0,
    "mythic": 26.0,
}

# Skirmish bonus drops:
# - Common War Tonics now drop rarely (3.5%, Elite Duo & Swarm only) so Tonics feel intentional.
# - Warlord's Blood-Distillate (Region-long Mythic Elixir) drops at 1.25% on Elite Duo/Swarm ONLY, NEVER on Bosses!
SKIRMISH_COMMON_TONIC_CHANCE: float = 0.035
BATTLE_EXCLUSIVE_MYTHIC_TONIC_CHANCE: float = 0.0125


# --- Declarative Loot Table Primitives (Scalable for Caverns, Ruins, Arenas & Hero Gear) ---


@dataclass(frozen=True)
class LootEntry:
    entry_id: str
    kind: str  # "fixed_bundle" | "blessing" | "tonic" | "scroll" | "relic" | "relic_crate" | "gear" | "banish" | "ultra_mythic"
    rarity: str  # "fixed" | "common" | "uncommon" | "rare" | "mythic" | "ultra_mythic"
    weight: float = 1.0
    tags: tuple[str, ...] = ()
    payload_id: str = ""
    pity_track: str = ""
    min_continent: int = 1
    max_per_offer: int = 1


@dataclass(frozen=True)
class LootTableDef:
    table_id: str
    tier_weights: Mapping[str, float]
    entries: tuple[LootEntry, ...]
    pity_contributions: Mapping[str, float] = field(default_factory=dict)


@dataclass
class LootRollContext:
    citadel: CitadelState
    continent_number: int = 1
    affinities: set[str] = field(default_factory=set)
    affinity_mult: float = 2.5
    excluded_ids: set[str] = field(default_factory=set)
    excluded_tags: set[str] = field(default_factory=set)


# --- Multi-Track Pity Helpers ---


def _sync_legacy_heirloom_pity(citadel: CitadelState) -> None:
    """Keep legacy integer `citadel.heirloom_pity` (0..18 scale) mirrored to `ultra_mythic` (0..100)."""
    val = float(citadel.pity_tracks.get("ultra_mythic", 0.0))
    citadel.heirloom_pity = max(0, int(round(val * 18.0 / 100.0)))


def get_pity(citadel: CitadelState, track_id: str) -> float:
    return max(0.0, float(citadel.pity_tracks.get(track_id, 0.0)))


def advance_pity(citadel: CitadelState, track_id: str, amount: float) -> float:
    if amount <= 0.0:
        return get_pity(citadel, track_id)
    cur = get_pity(citadel, track_id) + float(amount)
    citadel.pity_tracks[track_id] = round(cur, 3)
    if track_id == "ultra_mythic":
        _sync_legacy_heirloom_pity(citadel)
    return cur


def reset_pity(citadel: CitadelState, track_id: str) -> None:
    citadel.pity_tracks[track_id] = 0.0
    if track_id == "ultra_mythic":
        citadel.heirloom_pity = 0


def effective_pity_chance(base_chance: float, citadel: CitadelState, track_id: str) -> float:
    tdef = PITY_TRACKS.get(track_id)
    if tdef is None:
        return max(0.0, min(1.0, float(base_chance)))
    pts = get_pity(citadel, track_id)
    if pts >= tdef.hard_pity_threshold:
        return 1.0
    if pts >= tdef.soft_pity_threshold:
        over = pts - tdef.soft_pity_threshold
        return max(0.0, min(1.0, float(base_chance) + over * tdef.ramp_per_point))
    return max(0.0, min(1.0, float(base_chance)))


def roll_pity_drop(
    citadel: CitadelState,
    track_id: str,
    base_chance: float,
    pity_gain: float,
    rng: random.Random,
    *,
    mutate: bool = True,
) -> bool:
    """Advance a background pity track and roll whether the chased drop triggers."""
    if mutate and pity_gain > 0.0:
        advance_pity(citadel, track_id, pity_gain)
    eff = effective_pity_chance(base_chance, citadel, track_id)
    hit = rng.random() < eff
    if hit and mutate:
        tdef = PITY_TRACKS.get(track_id)
        if tdef is None or tdef.reset_on_drop:
            reset_pity(citadel, track_id)
    return hit


def roll_loot_table(
    table: LootTableDef,
    ctx: LootRollContext,
    rng: random.Random,
    *,
    count: int = 1,
    apply_pity_contributions: bool = True,
) -> list[LootEntry]:
    """Roll `count` distinct entries from a declarative LootTableDef with affinity & pity support."""
    if apply_pity_contributions:
        for track_id, pts in table.pity_contributions.items():
            advance_pity(ctx.citadel, track_id, float(pts))

    results: list[LootEntry] = []
    used_ids: set[str] = set(ctx.excluded_ids)
    used_tags: set[str] = set(ctx.excluded_tags)

    tiers = [t for t, w in table.tier_weights.items() if float(w) > 0.0]
    tier_ws = [float(table.tier_weights[t]) for t in tiers]
    if not tiers:
        return results

    for _ in range(max(0, int(count))):
        rolled_tier = rng.choices(tiers, weights=tier_ws, k=1)[0]
        cands = [
            e
            for e in table.entries
            if e.rarity == rolled_tier
            and e.entry_id not in used_ids
            and ctx.continent_number >= e.min_continent
        ]
        if not cands:
            cands = [
                e
                for e in table.entries
                if e.entry_id not in used_ids and ctx.continent_number >= e.min_continent
            ]
        if not cands:
            break
        fresh = [e for e in cands if not (set(e.tags) & used_tags)]
        pool = fresh or cands
        ws: list[float] = []
        for e in pool:
            w = max(0.01, float(e.weight))
            if ctx.affinities and (set(e.tags) & ctx.affinities):
                w *= ctx.affinity_mult
            ws.append(w)
        picked = rng.choices(pool, weights=ws, k=1)[0]
        results.append(picked)
        if picked.max_per_offer <= 1:
            used_ids.add(picked.entry_id)
        for tg in picked.tags:
            used_tags.add(tg)

    return results


# --- Shared Blessing / Scroll / Tonic Tiered Effect Picker (Shrines & Convoys) ---


def pick_tiered_effect_or_scroll(
    tier_name: str,
    rng: random.Random,
    *,
    active_tonics: set[str],
    active_blessings: set[str],
    used_ids: set[str],
    used_families: set[str],
    affinities: Optional[set[str]] = None,
    affinity_mult: float = 2.5,
    category_weights: Optional[Mapping[str, float]] = None,
    forbid_families: Optional[set[str]] = None,
    allow_scrolls: bool = True,
) -> Optional[tuple[str, Any]]:
    """Pick 1 (category, defn) for a rolled tier using Blessing-first category weighting.

    Category weights default to 62% Region Blessing / 20% Expedition Scroll / 18% War Tonic
    so longer-lived tactical Blessings & instant tactical Scrolls dominate over throwaway
    1-battle Tonics, while honoring thematic Shrine affinities and family anti-redundancy.
    """
    aff = affinities or set()
    forb = forbid_families or set()
    cat_w = dict(category_weights or EFFECT_CATEGORY_WEIGHTS)
    if not allow_scrolls:
        cat_w.pop("scroll", None)

    def _aff_w(family: str) -> float:
        return affinity_mult if family in aff else 1.0

    by_cat: dict[str, list[Any]] = {"blessing": [], "scroll": [], "tonic": []}

    for bid, bdef in REGION_BLESSINGS.items():
        if bdef.rarity == tier_name and not bdef.exclusive_source:
            if bid not in active_blessings and f"blessing:{bid}" not in used_ids:
                if bdef.effect_family not in forb:
                    by_cat["blessing"].append(bdef)

    if allow_scrolls:
        for sid, sdef in EXPEDITION_SCROLLS.items():
            if sdef.rarity == tier_name and f"scroll:{sid}" not in used_ids:
                if sdef.effect_family not in forb:
                    by_cat["scroll"].append(sdef)

    for tid, tdef in WAR_TONICS.items():
        if tdef.rarity == tier_name and not tdef.exclusive_source:
            if tid not in active_tonics and f"tonic:{tid}" not in used_ids:
                if tdef.effect_family not in forb:
                    by_cat["tonic"].append(tdef)

    # Strictly prefer fresh (unused) effect_family across ALL categories before ever allowing fallback
    fresh_by_cat: dict[str, list[Any]] = {
        cat: [x for x in raw if x.effect_family not in used_families]
        for cat, raw in by_cat.items()
    }
    any_fresh = any(bool(v) for v in fresh_by_cat.values())
    active_map = fresh_by_cat if any_fresh else by_cat

    avail_cats: list[str] = []
    avail_ws: list[float] = []
    cat_pools: dict[str, list[Any]] = {}
    for cat in ("blessing", "scroll", "tonic"):
        pool = active_map[cat]
        if not pool:
            continue
        cat_pools[cat] = pool
        base_cw = float(cat_w.get(cat, 0.0))
        if base_cw <= 0.0:
            continue
        # Modulate category share gently by average thematic affinity of its eligible items
        avg_aff = sum(_aff_w(x.effect_family) for x in pool) / float(len(pool))
        avail_cats.append(cat)
        avail_ws.append(base_cw * avg_aff)

    if not avail_cats:
        return None

    chosen_cat = rng.choices(avail_cats, weights=avail_ws, k=1)[0]
    chosen_pool = cat_pools[chosen_cat]
    item_ws = [_aff_w(x.effect_family) for x in chosen_pool]
    picked = rng.choices(chosen_pool, weights=item_ws, k=1)[0]
    return chosen_cat, picked
