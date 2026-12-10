"""Single-source Hero stat pipeline with itemized source breakdowns.

``compute_hero_stats`` is the one entry point used by combat, world HP sync and
the Hall of Heroes UI. The final numbers come from
``content.compute_hero_combat_stats`` (unchanged math), and this module layers
an itemized per-source breakdown on top. Each stat's sources always sum exactly
to the final value (a small ``adjust`` entry absorbs rounding and cap clamps).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .content import (
    GUILD_CLASSES,
    REGION_BLESSINGS,
    WAR_TONICS,
    aggregate_party_and_citadel_mods,
    compute_hero_combat_stats,
)

# Display stat -> aggregate-mods key
STAT_MOD_KEYS: dict[str, str] = {
    "max_hp": "max_hp_bonus",
    "atk": "party_atk",
    "defense": "armor_bonus",
    "crit": "crit_bonus",
    "dodge": "dodge_bonus",
    "skill_power_mult": "skill_mult",
}
STAT_ORDER: tuple[str, ...] = tuple(STAT_MOD_KEYS)

SOURCE_ORDER: tuple[str, ...] = (
    "base", "rank", "equipment", "citadel", "relics", "blessings", "adjust", "tonics",
)
SOURCE_LABELS: dict[str, str] = {
    "base": "Class Base",
    "rank": "Rank",
    "equipment": "Equipment",
    "citadel": "Citadel & Party",
    "relics": "Relics",
    "blessings": "Region Blessings",
    "adjust": "Caps / Rounding",
    "tonics": "War Tonics (next battle)",
}

EQUIPMENT_SLOTS: tuple[str, ...] = ("weapon", "armor", "helm")


@dataclass
class HeroStatBreakdown:
    class_id: str
    final: dict[str, Any]
    sources: dict[str, dict[str, float]] = field(default_factory=dict)
    loadout: dict[str, Optional[str]] = field(default_factory=dict)

    def __getitem__(self, key: str) -> Any:
        return self.final[key]

    def effective(self, stat: str) -> float:
        """Final value including next-battle War Tonics (no Momentum)."""
        return self.final[stat] + self.sources.get(stat, {}).get("tonics", 0.0)

    def source_lines(self, stat: str) -> list[tuple[str, float]]:
        src = self.sources.get(stat, {})
        return [(SOURCE_LABELS[k], src[k]) for k in SOURCE_ORDER if abs(src.get(k, 0.0)) > 1e-9]


def collect_tonic_mods(state: Any) -> tuple[dict[str, float], list[str]]:
    """Aggregate one-battle War Tonic effects active on the current Continent."""
    t_mods: dict[str, float] = {}
    t_names: list[str] = []
    if state.continent is None:
        return t_mods, t_names
    for tid in getattr(state.continent, "active_tonics", []) or []:
        tdef = WAR_TONICS.get(tid)
        if tdef is None:
            continue
        t_names.append(tdef.name)
        for k, v in tdef.effects.items():
            t_mods[k] = t_mods.get(k, 0.0) + v
    return t_mods, t_names


def hero_loadout(state: Any, class_id: str) -> dict[str, Optional[str]]:
    """Equipment slot view. Phase 5: weapon = Mythic signature (if unlocked); armor/helm empty."""
    cdef = GUILD_CLASSES[class_id]
    has_weapon = class_id in state.citadel.unlocked_weapons
    return {
        "weapon": cdef.mythic_weapon_name if has_weapon else None,
        "armor": None,
        "helm": None,
    }


def compute_hero_stats(
    state: Any,
    class_id: str,
    rank_override: Optional[int] = None,
    include_expedition_relics: bool = True,
) -> HeroStatBreakdown:
    """Final stats (identical to combat) plus itemized per-source contributions."""
    final = compute_hero_combat_stats(
        state, class_id, rank_override=rank_override,
        include_expedition_relics=include_expedition_relics,
    )
    cdef = GUILD_CLASSES[class_id]
    rank = final["rank"]
    has_weapon = bool(final["has_weapon"])

    mods_full = aggregate_party_and_citadel_mods(state, include_expedition_relics=include_expedition_relics)
    mods_base = aggregate_party_and_citadel_mods(state, include_expedition_relics=False)
    tonic_mods, _ = collect_tonic_mods(state)

    blessing_totals: dict[str, float] = {}
    if include_expedition_relics and state.continent is not None:
        for bid in getattr(state.continent, "active_region_blessings", []) or []:
            bdef = REGION_BLESSINGS.get(bid)
            if bdef is not None:
                for k, v in bdef.effects.items():
                    blessing_totals[k] = blessing_totals.get(k, 0.0) + v

    base_vals = {
        "max_hp": float(cdef.base_hp),
        "atk": float(cdef.base_atk),
        "defense": float(cdef.base_def),
        "crit": float(cdef.base_crit),
        "dodge": float(cdef.base_dodge),
        "skill_power_mult": 1.0,
    }
    rank_vals = {
        "max_hp": round(cdef.base_hp * (1.0 + 0.14 * (rank - 1))) - cdef.base_hp,
        "atk": round(cdef.base_atk * (1.0 + 0.15 * (rank - 1))) - cdef.base_atk,
        "defense": float(cdef.def_per_rank * (rank - 1)),
        "crit": 0.015 * (rank - 1),
        "dodge": 0.0,
        "skill_power_mult": 0.15 * (rank - 1),
    }
    equip_vals = {k: 0.0 for k in STAT_ORDER}
    if has_weapon:
        equip_vals["max_hp"] += cdef.mythic_weapon_hp
        equip_vals["atk"] += cdef.mythic_weapon_atk
        equip_vals["crit"] += cdef.mythic_weapon_crit
        if class_id == "chronomancer":
            equip_vals["dodge"] += 0.08  # signature weapon dodge (granted via aggregate mods)

    sources: dict[str, dict[str, float]] = {}
    for stat, mkey in STAT_MOD_KEYS.items():
        citadel_v = mods_base.get(mkey, 0.0) - (0.08 if stat == "dodge" and has_weapon and class_id == "chronomancer" else 0.0)
        bless_v = blessing_totals.get(mkey, 0.0)
        relic_v = (mods_full.get(mkey, 0.0) - mods_base.get(mkey, 0.0)) - bless_v
        s = {
            "base": base_vals[stat],
            "rank": float(rank_vals[stat]),
            "equipment": equip_vals[stat],
            "citadel": citadel_v,
            "relics": relic_v,
            "blessings": bless_v,
            "tonics": float(tonic_mods.get(mkey, 0.0)),
        }
        s["adjust"] = float(final[stat]) - sum(s[k] for k in ("base", "rank", "equipment", "citadel", "relics", "blessings"))
        sources[stat] = s

    return HeroStatBreakdown(
        class_id=class_id, final=final, sources=sources, loadout=hero_loadout(state, class_id)
    )
