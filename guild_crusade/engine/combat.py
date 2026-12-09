"""Pure-Python turn-by-turn Multi-Enemy RPG Auto-Battle Engine for Guild Crusade.

Supports 3-Hero squads vs. 1–5 Enemies (Packs, 5-Enemy Swarms, Solo Bosses,
Boss + Escorts, and Twin Bosses) with:
- Individual Hero & Enemy HP/Shield bars carried across the Region
- Role-aware turn order, deterministic starting cooldowns & smart targeting AI
- Unified simultaneous multi-target AoE skills (Mark & Volley, Blight Flask,
  Arcane Shatter, Molten Shatter) and All-Foe Taunt (Aegis Bulwark)
- Rebalanced Lantern Sentinel healing (cooldown 3, smart hurt-check, trimmed shield,
  and mild Healing Fatigue)
- All 8 Biome Boss Combat Traits (including Briar Thorns regen & Glacial Ward chill)
- Enemy archetype kits (Raider, Brute, Marksman, Hex-Shaman, Stalker, Boss Guard)
- Swarm-synergy Relics (Attack Cleave, Thorns Reflect, On-Kill Shield)
- Escalating Enrage past Round 10 (eliminating silent Round-18 stalemates)
- Per-Hero Combat Stats Summary for the stay-open Action Log battle screen
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Optional

from .content import (
    BIOME_ALT_BOSS_TRAITS,
    BIOME_ENEMY_ROSTERS,
    ENEMY_ARCHETYPES,
    GUILD_CLASSES,
    REGION_BLESSINGS,
    RELICS,
    WAR_TONICS,
    aggregate_party_and_citadel_mods,
    compute_hero_combat_stats,
    format_relic_live_tags,
    get_biome_by_id,
)
from .models import CampaignState, TurnLedger

_HERO_TURN_ORDER: dict[str, int] = {
    "vanguard": 10,
    "cartographer": 20,
    "archivist": 25,
    "alchemist": 30,
    "chronomancer": 35,
    "siegebreaker": 45,
    "astral_warden": 50,
    "sentinel": 60,
}

_HERO_START_COOLDOWN: dict[str, int] = {
    "vanguard": 0,       # Frontline tank raises Bulwark & Taunt on Round 1
    "cartographer": 1,
    "archivist": 1,
    "alchemist": 1,
    "chronomancer": 1,
    "siegebreaker": 1,
    "astral_warden": 1,
    "sentinel": 1,       # Never wastes heal on Turn 1 before damage lands
}

_ENEMY_TURN_ORDER: dict[str, int] = {
    "war_drummer": 8,     # Beats war-drum before allies strike!
    "brute": 10,
    "bone_colossus": 11,
    "boss_guard": 12,
    "sapper_breaker": 16,
    "hex_shaman": 20,
    "blood_cultist": 22,
    "boss": 30,
    "raider": 40,
    "cinder_acolyte": 42,
    "marksman": 45,
    "shadow_wraith": 48,
    "stalker": 50,
}

_BASIC_VFX_MAP: dict[str, str] = {
    "vanguard": "melee_slash",
    "siegebreaker": "molten_smash",
    "cartographer": "arrow",
    "archivist": "arcane_bolt",
    "alchemist": "venom_flask",
    "sentinel": "lantern_bolt",
    "chronomancer": "time_bolt",
    "astral_warden": "starfall_slash",
}


@dataclass
class HeroCombatant:
    class_id: str
    name: str
    role: str
    hp: int
    max_hp: int
    atk: int
    defense: int
    crit: float
    dodge: float
    aggro_weight: float
    skill_id: str
    skill_name: str
    skill_cooldown: int
    skill_power_mult: float
    has_weapon: bool
    awakened: bool
    shield: int = 0
    taunt_rounds: int = 0
    venom_on_self: int = 0
    burn_stacks: int = 0
    anti_heal_rounds: int = 0
    shattered_rounds: int = 0
    weakened_rounds: int = 0
    cooldown_left: int = 1
    heals_cast: int = 0
    # Per-battle stats summary
    damage_dealt: int = 0
    healing_done: int = 0
    kills: int = 0
    damage_mitigated: int = 0

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "class_id": self.class_id,
            "name": self.name,
            "role": self.role,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "atk": self.atk,
            "defense": self.defense,
            "crit": round(self.crit, 3),
            "dodge": round(self.dodge, 3),
            "shield": self.shield,
            "alive": self.alive,
            "has_weapon": self.has_weapon,
            "awakened": self.awakened,
            "skill_name": self.skill_name,
            "cooldown_left": self.cooldown_left,
            "skill_cooldown": self.skill_cooldown,
            "taunting": self.taunt_rounds > 0,
            "taunt_rounds": self.taunt_rounds,
            "venom": self.venom_on_self,
            "venom_dmg": self.venom_on_self * 5,
            "burn": self.burn_stacks,
            "burn_dmg": self.burn_stacks * 6,
            "hexed": self.anti_heal_rounds > 0,
            "hex_rounds": self.anti_heal_rounds,
            "shattered": self.shattered_rounds > 0,
            "shattered_rounds": self.shattered_rounds,
            "weakened": self.weakened_rounds > 0,
            "weakened_rounds": self.weakened_rounds,
        }


@dataclass
class EnemyCombatant:
    enemy_id: str
    name: str
    archetype: str
    row: str
    is_boss: bool
    biome_id: str
    portrait_category: str
    portrait_key: str
    hp: int
    max_hp: int
    atk: int
    defense: int
    crit: float
    dodge: float
    aggro_weight: float
    trait_id: str
    trait_name: str
    vfx: str = "enemy_strike"
    shield: int = 0
    taunt_rounds: int = 0
    marked_rounds: int = 0
    venom_stacks: int = 0
    weakened_rounds: int = 0
    stunned_rounds: int = 0
    frenzy_rounds: int = 0
    skill_cooldown: int = 2
    cooldown_left: int = 1
    enraged_twin: bool = False
    phase2_triggered: bool = False
    boss_dmg_taken_mult: float = 1.0

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "enemy_id": self.enemy_id,
            "name": self.name,
            "archetype": self.archetype,
            "row": self.row,
            "is_boss": self.is_boss,
            "biome_id": self.biome_id,
            "portrait_category": self.portrait_category,
            "portrait_key": self.portrait_key,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "atk": self.atk,
            "shield": self.shield,
            "defense": self.defense,
            "crit": round(self.crit, 3),
            "dodge": round(self.dodge, 3),
            "alive": self.alive,
            "marked": self.marked_rounds > 0,
            "marked_rounds": self.marked_rounds,
            "venom": self.venom_stacks,
            "venom_dmg": self.venom_stacks * 6,
            "stunned": self.stunned_rounds > 0,
            "stunned_rounds": self.stunned_rounds,
            "guarding": self.taunt_rounds > 0,
            "guard_rounds": self.taunt_rounds,
            "weakened": self.weakened_rounds > 0,
            "weakened_rounds": self.weakened_rounds,
            "frenzied": self.frenzy_rounds > 0,
            "frenzy_rounds": self.frenzy_rounds,
            "phase2": self.phase2_triggered,
            "enraged": self.enraged_twin,
            "trait_name": self.trait_name,
        }


def _apply_damage_to_enemy(
    enemy: EnemyCombatant,
    raw_damage: float,
    pierce_ratio: float = 0.0,
) -> tuple[int, bool]:
    """Apply damage to an enemy; returns (total_damage_dealt, killed_now)."""
    was_alive = enemy.alive
    eff_def = enemy.defense * max(0.0, 1.0 - pierce_ratio)
    dmg = max(4, round(raw_damage - eff_def * 0.55))
    if enemy.marked_rounds > 0:
        dmg = round(dmg * 1.25)
    if enemy.is_boss and enemy.boss_dmg_taken_mult > 1.0:
        dmg = round(dmg * enemy.boss_dmg_taken_mult)
    absorbed = min(enemy.shield, dmg)
    enemy.shield -= absorbed
    rem = dmg - absorbed
    enemy.hp = max(0, enemy.hp - rem)
    return dmg, (was_alive and not enemy.alive)


def _apply_damage_to_hero(
    hero: HeroCombatant,
    raw_damage: float,
    pierce_ratio: float = 0.0,
    shield_mult: float = 1.0,
) -> int:
    shatter_mult = 0.70 if hero.shattered_rounds > 0 else 1.0
    eff_def = hero.defense * shatter_mult * max(0.0, 1.0 - pierce_ratio)
    dmg = max(3, round(raw_damage - eff_def * 0.65))
    if shield_mult > 1.0 and hero.shield > 0:
        # Shield-Sunder bonus applies strictly against Shield, never inflating overflow HP damage
        shield_power = round(dmg * shield_mult)
        if hero.shield >= shield_power:
            hero.shield -= shield_power
            hero.damage_mitigated += shield_power
            return shield_power
        absorbed = hero.shield
        hero.shield = 0
        hero.damage_mitigated += absorbed
        rem = max(0, round(dmg - absorbed / shield_mult))
        hero.hp = max(0, hero.hp - rem)
        return absorbed + rem
    absorbed = min(hero.shield, dmg)
    hero.shield -= absorbed
    hero.damage_mitigated += absorbed
    rem = dmg - absorbed
    hero.hp = max(0, hero.hp - rem)
    return dmg


def _collect_tonic_mods(state: CampaignState) -> tuple[dict[str, float], list[str]]:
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


def _build_heroes(
    state: CampaignState,
    ledger: Optional[TurnLedger],
    tonic_mods: Optional[dict[str, float]] = None,
) -> list[HeroCombatant]:
    mods = aggregate_party_and_citadel_mods(state)
    tmods = tonic_mods or {}
    start_shield_relic = int(round(mods.get("start_shield", 0.0) + tmods.get("start_shield", 0.0)))
    tonic_atk = int(round(tmods.get("party_atk", 0.0)))
    tonic_crit = float(tmods.get("crit_bonus", 0.0))
    tonic_dodge = float(tmods.get("dodge_bonus", 0.0))
    tonic_skill = float(tmods.get("skill_mult", 0.0))
    round1_ready = tmods.get("round1_skills_ready", 0.0) > 0.0
    # Honesty-proof Momentum from the cards just reviewed (subtle edge, never trivializes fights)
    cards_n = ledger.cards_reviewed if ledger else 50
    momentum_shield = min(5, max(0, round(cards_n * 0.06)))
    momentum_crit = min(0.05, (ledger.avg_flow / 100.0) * 0.04) if ledger else 0.02

    hero_hp_map = state.continent.hero_hp if state.continent else {}
    party: list[HeroCombatant] = []
    for cid in state.citadel.active_party[:3]:
        if cid not in GUILD_CLASSES:
            continue
        cdef = GUILD_CLASSES[cid]
        stats = compute_hero_combat_stats(state, cid)
        cur_hp = hero_hp_map.get(cid, stats["max_hp"])
        cur_hp = max(1, min(stats["max_hp"], cur_hp))
        base_shield = start_shield_relic + momentum_shield
        if cid == "vanguard" and stats["has_weapon"]:
            base_shield += 25
        party.append(
            HeroCombatant(
                class_id=cid,
                name=cdef.name,
                role=cdef.role,
                hp=cur_hp,
                max_hp=stats["max_hp"],
                atk=max(8, stats["atk"] + tonic_atk),
                defense=stats["defense"],
                crit=min(0.75, stats["crit"] + momentum_crit + tonic_crit),
                dodge=min(0.55, stats["dodge"] + tonic_dodge),
                aggro_weight=stats["aggro_weight"],
                skill_id=cdef.skill_id,
                skill_name=stats["skill_name"],
                skill_cooldown=cdef.skill_cooldown,
                skill_power_mult=round(stats["skill_power_mult"] + tonic_skill, 3),
                has_weapon=stats["has_weapon"],
                awakened=stats["awakened"],
                shield=base_shield,
                cooldown_left=0 if round1_ready else _HERO_START_COOLDOWN.get(cid, 1),
            )
        )
    # Deterministic role-aware turn order: Tank -> Markers/Shredders -> Burst -> Healer
    party.sort(key=lambda h: _HERO_TURN_ORDER.get(h.class_id, 40))
    return party


def build_encounter_enemies(
    encounter_style: str,
    biome_id: str,
    base_name: str,
    base_hp: int,
    base_atk: int,
    base_def: int,
    seed: int = 1,
    boss_hp_ratio: float = 1.0,
) -> list[dict[str, Any]]:
    """Build serializable enemy specs for Solo/Pack/Swarm/Duo/Boss+Escorts/Twin Bosses."""
    rng = random.Random(seed ^ 0x5A17)
    biome = get_biome_by_id(biome_id)
    style = encounter_style or "solo"
    hp_ratio = max(0.25, min(1.0, float(boss_hp_ratio)))

    def _make_archetype_spec(
        eid: str,
        arch_id: str,
        hp_scale: float,
        atk_scale: float,
        def_scale: float,
        custom_name: str = "",
    ) -> dict[str, Any]:
        adef = ENEMY_ARCHETYPES[arch_id]
        hp = max(24, round(base_hp * hp_scale * adef.hp_mult))
        atk = max(8, round(base_atk * atk_scale * adef.atk_mult))
        defense = max(1, round(base_def * def_scale * adef.def_mult))
        return {
            "enemy_id": eid,
            "name": custom_name or adef.label,
            "archetype": arch_id,
            "row": adef.row,
            "is_boss": False,
            "biome_id": biome_id,
            "portrait_category": "enemies",
            "portrait_key": arch_id,
            "hp": hp,
            "max_hp": hp,
            "atk": atk,
            "defense": defense,
            "crit": adef.crit,
            "dodge": adef.dodge,
            "aggro_weight": adef.aggro_weight,
            "trait_id": arch_id,
            "trait_name": adef.label,
            "vfx": adef.vfx,
            "shield": 0,
        }

    def _make_boss_spec(
        eid: str,
        title: str,
        hp_scale: float,
        atk_scale: float,
        def_scale: float,
        use_alt_trait: Optional[bool] = None,
    ) -> dict[str, Any]:
        max_hp = max(60, round(base_hp * hp_scale))
        cur_hp = max(30, round(max_hp * hp_ratio))
        atk = max(12, round(base_atk * atk_scale))
        defense = max(3, round(base_def * def_scale))
        alt_info = BIOME_ALT_BOSS_TRAITS.get(biome_id)
        pick_alt = (
            bool(use_alt_trait)
            if use_alt_trait is not None
            else (alt_info is not None and rng.random() < 0.45)
        )
        if pick_alt and alt_info is not None:
            trait_id, trait_name, _ = alt_info
        else:
            trait_id, trait_name = biome.boss_trait_id, biome.boss_trait_name
        shield = (
            round(max_hp * 0.16)
            if trait_id in ("glacial_ward", "molten_carapace", "avalanche_crash", "sand_vortex")
            else 0
        )
        return {
            "enemy_id": eid,
            "name": title,
            "archetype": "boss",
            "row": "front",
            "is_boss": True,
            "biome_id": biome_id,
            "portrait_category": "bosses",
            "portrait_key": biome_id,
            "hp": cur_hp,
            "max_hp": max_hp,
            "atk": atk,
            "defense": defense,
            "crit": 0.14,
            "dodge": 0.14 if trait_id in ("solar_mirage", "void_rift") else 0.06,
            "aggro_weight": 2.0,
            "trait_id": trait_id,
            "trait_name": trait_name,
            "vfx": "enemy_strike",
            "shield": shield,
        }

    front_pool, back_pool = BIOME_ENEMY_ROSTERS.get(
        biome_id,
        (("brute", "raider", "stalker"), ("marksman", "hex_shaman", "war_drummer")),
    )

    # --- Boss Encounter Formats ---
    if style == "boss_solo":
        return [_make_boss_spec("e_0", base_name, 1.00, 1.00, 1.00)]

    if style == "boss_escorts":
        e1 = rng.choice(("boss_guard",) + front_pool[:2])
        e2 = rng.choice(back_pool)
        return [
            _make_boss_spec("e_0", base_name, 0.75, 0.78, 0.92),
            _make_archetype_spec("e_1", e1, 0.25, 0.40, 0.76, custom_name=f"{ENEMY_ARCHETYPES[e1].label}"),
            _make_archetype_spec("e_2", e2, 0.24, 0.40, 0.70, custom_name=f"{ENEMY_ARCHETYPES[e2].label}"),
        ]

    if style == "boss_twins":
        other_titles = [t for t in biome.boss_titles if t != base_name]
        twin_b = rng.choice(other_titles) if other_titles else f"{base_name} Echo"
        return [
            _make_boss_spec("e_0", base_name, 0.55, 0.62, 0.86, use_alt_trait=False),
            _make_boss_spec("e_1", twin_b, 0.52, 0.60, 0.84, use_alt_trait=True),
        ]

    # --- Biome-Weighted Skirmish Encounter Formats ---
    if style == "duo":
        a1 = rng.choice(front_pool)
        a2 = rng.choice(back_pool if rng.random() < 0.72 else front_pool)
        return [
            _make_archetype_spec("e_0", a1, 0.56, 0.66, 0.92, f"Elite {ENEMY_ARCHETYPES[a1].label}"),
            _make_archetype_spec("e_1", a2, 0.54, 0.66, 0.88, f"Elite {ENEMY_ARCHETYPES[a2].label}"),
        ]

    if style == "swarm":
        # 5-Enemy Biome-Weighted Swarm (3 frontliners + 2 backliners)
        picks = [
            rng.choice(front_pool),
            rng.choice(front_pool),
            rng.choice(front_pool),
            rng.choice(back_pool),
            rng.choice(back_pool),
        ]
        counts: dict[str, int] = {}
        specs: list[dict[str, Any]] = []
        for idx, arch in enumerate(picks):
            counts[arch] = counts.get(arch, 0) + 1
            base_lbl = ENEMY_ARCHETYPES[arch].label
            specs.append(_make_archetype_spec(f"e_{idx}", arch, 0.27, 0.42, 0.62, base_lbl))
        seen: dict[str, int] = {}
        roman = ("I", "II", "III", "IV", "V")
        for s in specs:
            arch = s["archetype"]
            if counts[arch] > 1:
                i = seen.get(arch, 0)
                seen[arch] = i + 1
                s["name"] = f"{s['name']} {roman[i]}"
        return specs

    if style == "pack":
        # 3-Enemy Biome-Weighted Pack (2 frontliners + 1 backliner, or 1 front + 2 back)
        if rng.random() < 0.70:
            picks = [rng.choice(front_pool), rng.choice(front_pool), rng.choice(back_pool)]
        else:
            picks = [rng.choice(front_pool), rng.choice(back_pool), rng.choice(back_pool)]
        counts = {}
        specs = []
        for idx, arch in enumerate(picks):
            counts[arch] = counts.get(arch, 0) + 1
            specs.append(_make_archetype_spec(f"e_{idx}", arch, 0.40, 0.53, 0.80, ENEMY_ARCHETYPES[arch].label))
        seen = {}
        roman = ("I", "II", "III")
        for s in specs:
            arch = s["archetype"]
            if counts[arch] > 1:
                i = seen.get(arch, 0)
                seen[arch] = i + 1
                s["name"] = f"{s['name']} {roman[i]}"
        return specs

    # Fallback: single skirmish foe (legacy direct call)
    return [
        {
            "enemy_id": "e_0",
            "name": base_name,
            "archetype": "raider",
            "row": "front",
            "is_boss": False,
            "biome_id": biome_id,
            "portrait_category": "enemies",
            "portrait_key": "raider",
            "hp": max(30, int(base_hp)),
            "max_hp": max(30, int(base_hp)),
            "atk": max(8, int(base_atk)),
            "defense": max(0, int(base_def)),
            "crit": 0.08,
            "dodge": 0.04,
            "aggro_weight": 1.0,
            "trait_id": "frontier_raider",
            "trait_name": "Frontier Ambush",
            "vfx": "enemy_strike",
            "shield": 0,
        }
    ]


def run_auto_battle(
    state: CampaignState,
    enemy_name: str,
    is_boss: bool,
    biome_id: str,
    enemy_hp: int,
    enemy_atk: int,
    enemy_def: int,
    ledger: Optional[TurnLedger] = None,
    seed: int = 1,
    enemies_spec: Optional[list[dict[str, Any]]] = None,
    encounter_label: str = "",
) -> dict[str, Any]:
    """Run a complete turn-by-turn auto-battle (1–5 enemies) and return serializable replay data."""
    rng = random.Random(seed)
    biome = get_biome_by_id(biome_id)
    tonic_mods, tonics_used = _collect_tonic_mods(state)
    heroes = _build_heroes(state, ledger, tonic_mods=tonic_mods)
    mods = aggregate_party_and_citadel_mods(state)

    cleave_ratio = max(0.0, float(mods.get("cleave_ratio", 0.0)) + float(tonic_mods.get("cleave_ratio", 0.0)))
    party_thorns = max(0.0, float(mods.get("thorns_damage", 0.0)))
    on_kill_shield = int(round(max(0.0, float(mods.get("on_kill_shield", 0.0)))))
    tonic_boss_dmg_mult = 1.0 + max(0.0, float(tonic_mods.get("boss_dmg_mult", 0.0)) + float(mods.get("boss_dmg_mult", 0.0)))
    tonic_heal_mult = 1.0 + max(0.0, float(tonic_mods.get("heal_mult", 0.0)) + float(mods.get("heal_mult", 0.0)))
    tonic_debuff_immune = (float(tonic_mods.get("debuff_immune", 0.0)) + float(mods.get("debuff_immune", 0.0))) > 0.0
    phoenix_saves = {"left": int(round(max(0.0, float(tonic_mods.get("phoenix_save", 0.0)))))}
    phoenix_hp_pct = max(0.25, float(tonic_mods.get("phoenix_save_hp_pct", 0.25)))

    if enemies_spec:
        raw_specs = list(enemies_spec)
    else:
        raw_specs = build_encounter_enemies(
            encounter_style="boss_solo" if is_boss else "solo",
            biome_id=biome_id,
            base_name=enemy_name,
            base_hp=enemy_hp,
            base_atk=enemy_atk,
            base_def=enemy_def,
            seed=seed,
        )

    enemies: list[EnemyCombatant] = []
    boss_seen = 0
    for idx, sp in enumerate(raw_specs):
        e_is_boss = bool(sp.get("is_boss", is_boss))
        e_arch = str(sp.get("archetype", "boss" if e_is_boss else "raider"))
        if e_is_boss:
            s_cd = 3
            # Stagger Twin Boss cooldowns so their traits alternate across rounds
            cd_init = 1 if boss_seen == 0 else 2
            boss_seen += 1
        elif e_arch in ("brute", "boss_guard"):
            s_cd = 2
            cd_init = 0  # Ready to intercept Round 1 burst/Mark immediately
        elif e_arch == "hex_shaman":
            s_cd = 2
            cd_init = 1
        else:
            s_cd = 2
            cd_init = 1
        enemies.append(
            EnemyCombatant(
                enemy_id=str(sp.get("enemy_id", f"e_{idx}")),
                name=str(sp.get("name", enemy_name)),
                archetype=e_arch,
                row=str(sp.get("row", "front")),
                is_boss=e_is_boss,
                biome_id=str(sp.get("biome_id", biome_id)),
                portrait_category=str(sp.get("portrait_category", "bosses" if e_is_boss else "enemies")),
                portrait_key=str(sp.get("portrait_key", biome_id if e_is_boss else "raider")),
                hp=max(1, int(sp.get("hp", enemy_hp))),
                max_hp=max(1, int(sp.get("max_hp", sp.get("hp", enemy_hp)))),
                atk=max(6, int(sp.get("atk", enemy_atk))),
                defense=max(0, int(sp.get("defense", enemy_def))),
                crit=float(sp.get("crit", 0.14 if e_is_boss else 0.08)),
                dodge=float(sp.get("dodge", 0.06 if e_is_boss else 0.04)),
                aggro_weight=float(sp.get("aggro_weight", 1.0)),
                trait_id=str(sp.get("trait_id", biome.boss_trait_id if e_is_boss else "frontier_raider")),
                trait_name=str(sp.get("trait_name", biome.boss_trait_name if e_is_boss else "Frontier Ambush")),
                vfx=str(sp.get("vfx", "enemy_strike")),
                shield=max(0, int(sp.get("shield", 0))),
                skill_cooldown=s_cd,
                cooldown_left=cd_init,
                boss_dmg_taken_mult=tonic_boss_dmg_mult if e_is_boss else 1.0,
            )
        )

    trait_name = biome.boss_trait_name if is_boss else (encounter_label or f"{len(enemies)}-Foe Clash")
    initial_heroes = [h.to_snapshot() for h in heroes]
    initial_enemies = [e.to_snapshot() for e in enemies]
    events: list[dict[str, Any]] = []
    prev_state: dict[str, Any] = {
        "heroes": initial_heroes,
        "enemies": initial_enemies,
    }
    current_round = 1
    enrage_mult = 1.0

    def living_enemies() -> list[EnemyCombatant]:
        return [e for e in enemies if e.alive]

    def living_heroes() -> list[HeroCombatant]:
        return [h for h in heroes if h.alive]

    def push_event(
        kind: str,
        actor: str,
        target: str,
        value: int,
        label: str,
        popup: str,
        color: str,
        is_crit: bool = False,
        vfx: str = "melee_slash",
        targets: Optional[list[str]] = None,
        target_popups: Optional[dict[str, str]] = None,
        skill_name: str = "",
        is_awakened: bool = False,
        skill_tier: str = "",
    ) -> None:
        cur_heroes = [h.to_snapshot() for h in heroes]
        cur_enemies = [e.to_snapshot() for e in enemies]
        t_list = list(targets) if targets else ([target] if target else [])
        t_pops = dict(target_popups) if target_popups else ({target: popup} if (target and popup) else {})
        events.append(
            {
                "round": current_round,
                "kind": kind,
                "actor": actor,
                "target": target,
                "targets": t_list,
                "value": value,
                "label": label,
                "popup": popup,
                "target_popups": t_pops,
                "color": color,
                "is_crit": is_crit,
                "vfx": vfx,
                "skill_name": skill_name,
                "is_awakened": is_awakened,
                "skill_tier": skill_tier,
                "pre_heroes": prev_state["heroes"],
                "pre_enemies": prev_state["enemies"],
                "pre_enemy": prev_state["enemies"][0],
                "heroes": cur_heroes,
                "enemies": cur_enemies,
                "enemy": cur_enemies[0],
            }
        )
        prev_state["heroes"] = cur_heroes
        prev_state["enemies"] = cur_enemies

    def pick_enemy_target(hero: HeroCombatant, prefer_high_hp: bool = False) -> Optional[EnemyCombatant]:
        alive = living_enemies()
        if not alive:
            return None
        # Guarding Brutes / Boss Guards force single-target attacks onto themselves!
        guarding = [e for e in alive if e.taunt_rounds > 0]
        if guarding:
            return guarding[0]
        if prefer_high_hp:
            # Bosses & high-HP threats first so executioner ults aren't wasted on 8-HP adds
            return max(alive, key=lambda e: (1 if e.is_boss else 0, e.hp))
        # Marked foes draw focus fire; otherwise finish wounded targets or respect frontline aggro
        marked = [e for e in alive if e.marked_rounds > 0]
        if marked:
            return min(marked, key=lambda e: e.hp)
        # Finish low-HP enemies (<30% HP) cleanly to cut incoming action economy
        finishable = [e for e in alive if e.hp / max(1, e.max_hp) <= 0.30]
        if finishable:
            return min(finishable, key=lambda e: e.hp)
        front = [e for e in alive if e.row == "front"]
        pool = front if front else alive
        weights = [max(0.3, e.aggro_weight) for e in pool]
        return rng.choices(pool, weights=weights, k=1)[0]

    def pick_multi_enemies(primary: EnemyCombatant, max_targets: int) -> list[EnemyCombatant]:
        others = [e for e in living_enemies() if e.enemy_id != primary.enemy_id]
        # Prefer backline squishy targets or lowest HP for splash cleanups
        others.sort(key=lambda e: (e.hp, 0 if e.row == "back" else 1))
        return [primary] + others[: max(0, max_targets - 1)]

    def maybe_phoenix_save(candidates: list[HeroCombatant]) -> None:
        if phoenix_saves["left"] <= 0:
            return
        for h in candidates:
            if not h.alive and phoenix_saves["left"] > 0:
                phoenix_saves["left"] -= 1
                rev_hp = max(15, round(h.max_hp * phoenix_hp_pct))
                h.hp = min(h.max_hp, rev_hp)
                rev_pct_lbl = int(round(phoenix_hp_pct * 100))
                save_src = "Sanctuary Ambrosia" if phoenix_hp_pct >= 0.35 else "Phoenix Ember Tonic"
                push_event(
                    "heal", h.class_id, h.class_id, h.hp,
                    f"🔥 {save_src} ignites — {h.name} defies defeat at {rev_pct_lbl}% HP (+{h.hp} HP)!",
                    f"REVIVE +{h.hp}", "#C084FC" if phoenix_hp_pct >= 0.35 else "#F6C85F",
                    is_crit=True, vfx="heal_beam",
                    targets=[h.class_id], target_popups={h.class_id: f"REVIVE +{h.hp}"},
                )

    def maybe_briar_thorns(hero: HeroCombatant, hit_enemies: list[EnemyCombatant]) -> None:
        if not hero.alive:
            return
        for e in hit_enemies:
            if e.alive and e.is_boss and e.trait_id == "briar_thorns":
                thorn = max(4, round(e.atk * 0.16 * enrage_mult))
                _apply_damage_to_hero(hero, thorn, pierce_ratio=0.5)
                push_event(
                    "thorns", e.enemy_id, hero.class_id, thorn,
                    f"Briar Thorns on {e.name} prick {hero.name} for {thorn}!",
                    f"-{thorn} THORN", "#6BBF7A",
                    vfx="boss_thorns",
                )
                maybe_phoenix_save([hero])
                if not hero.alive:
                    break

    def award_on_kill_shield(hero: HeroCombatant, kills_count: int) -> None:
        if kills_count > 0 and on_kill_shield > 0 and hero.alive:
            gained = on_kill_shield * kills_count
            hero.shield += gained
            push_event(
                "ko_shield", hero.class_id, hero.class_id, gained,
                f"Reaper's Aegis grants {hero.name} +{gained} Shield on KO!",
                f"+{gained} SHD", "#56D4E0",
                vfx="boss_shield",
            )

    def maybe_trigger_twin_fury(killed_foes: list[EnemyCombatant]) -> None:
        """When one Twin Boss falls, the surviving Twin enters Avenging Fury (+20% ATK & instant trait reset)."""
        fallen_bosses = [e for e in killed_foes if e.is_boss and not e.alive]
        if not fallen_bosses:
            return
        survivors = [e for e in living_enemies() if e.is_boss and not e.enraged_twin]
        if not survivors:
            return
        fallen_name = fallen_bosses[0].name
        for surv in survivors:
            surv.enraged_twin = True
            surv.atk = max(surv.atk + 3, round(surv.atk * 1.20))
            surv.cooldown_left = 0
            push_event(
                "boss_trait", surv.enemy_id, surv.enemy_id, 20,
                f"🔥 {surv.name} enters Avenging Fury (+20% ATK) as {fallen_name} falls!",
                "FURY +20%", "#FF5A67",
                is_crit=True, vfx="boss_cleave",
                targets=[surv.enemy_id], target_popups={surv.enemy_id: "FURY +20%"},
            )

    def perform_basic_strike(hero: HeroCombatant, bonus_label: str = "") -> None:
        target = pick_enemy_target(hero, prefer_high_hp=False)
        if target is None:
            return
        vfx = _BASIC_VFX_MAP.get(hero.class_id, "melee_slash")
        if rng.random() < target.dodge:
            push_event(
                "dodge", hero.class_id, target.enemy_id, 0,
                f"{target.name} dodges {hero.name}'s strike!", "DODGE!", "#94A3B8",
                vfx=vfx,
            )
            return

        is_crit = rng.random() < hero.crit
        crit_mult = (
            2.0 if (is_crit and hero.class_id == "cartographer" and hero.has_weapon)
            else (1.75 if is_crit else 1.0)
        )
        variance = rng.uniform(0.92, 1.09)
        pierce = 0.30 if (hero.class_id == "siegebreaker" and hero.has_weapon) else 0.0
        hero_weak_mult = 0.80 if hero.weakened_rounds > 0 else 1.0
        raw = hero.atk * hero_weak_mult * crit_mult * variance * enrage_mult
        dmg, killed = _apply_damage_to_enemy(target, raw, pierce_ratio=pierce)
        hero.damage_dealt += dmg
        kills_now = 1 if killed else 0
        hero.kills += kills_now

        targets_hit = [target.enemy_id]
        target_pops = {
            target.enemy_id: (f"KO! -{dmg}" if killed else (f"CRIT! -{dmg}" if is_crit else f"-{dmg}"))
        }
        hit_objs = [target]
        cleave_note = ""

        # Swarm-Synergy Relic: Bloodfire Cleaver splashes onto a second living enemy!
        if cleave_ratio > 0.0:
            splash_pool = [e for e in living_enemies() if e.enemy_id != target.enemy_id]
            if splash_pool:
                sec = splash_pool[0]
                s_dmg, s_killed = _apply_damage_to_enemy(sec, dmg * cleave_ratio, pierce_ratio=0.5)
                hero.damage_dealt += s_dmg
                if s_killed:
                    kills_now += 1
                    hero.kills += 1
                targets_hit.append(sec.enemy_id)
                target_pops[sec.enemy_id] = f"KO! -{s_dmg}" if s_killed else f"CLEAVE -{s_dmg}"
                hit_objs.append(sec)
                cleave_note = f" (+{s_dmg} Cleave → {sec.name})"

        prefix = f"{bonus_label} " if bonus_label else ""
        ko_tag = " [KO!]" if killed else ""
        push_event(
            "attack", hero.class_id, target.enemy_id, dmg,
            f"{prefix}{hero.name} {'CRITS' if is_crit else 'strikes'} {target.name} for {dmg}{ko_tag}!{cleave_note}",
            target_pops[target.enemy_id],
            "#F6C85F" if is_crit else "#F8FAFC",
            is_crit=is_crit,
            vfx=vfx,
            targets=targets_hit,
            target_popups=target_pops,
        )
        maybe_briar_thorns(hero, hit_objs)
        award_on_kill_shield(hero, kills_now)
        if kills_now > 0:
            maybe_trigger_twin_fury(hit_objs)

    def perform_hero_skill(hero: HeroCombatant) -> bool:
        """Attempt to cast hero's signature skill. Returns False if skill was held (e.g. Sentinel at full HP)."""
        alive_foes = living_enemies()
        if not alive_foes:
            return False
        sid = hero.skill_id
        s_mult = hero.skill_power_mult
        is_crit = rng.random() < (hero.crit + (0.15 if sid == "mark_volley" else 0.0))
        if sid == "mark_volley" and hero.awakened:
            is_crit = True
        crit_mult = 1.75 if is_crit else 1.0

        if sid == "beacon_mend":
            living_allies = living_heroes()
            if not living_allies:
                return False
            most_hurt = min(living_allies, key=lambda h: h.hp / max(1, h.max_hp))
            # Smart Healer AI: don't waste Beacon Mend when everyone is healthy (>= 88% HP)!
            if most_hurt.hp / max(1, most_hurt.max_hp) >= 0.88:
                return False

            heal_mult = (1.35 if hero.has_weapon else 1.0) * tonic_heal_mult
            fatigue = max(0.55, 1.0 - 0.15 * hero.heals_cast)
            hero.heals_cast += 1
            base_heal = max(
                8,
                round((hero.atk * 1.24 + 8) * s_mult * heal_mult * (1.35 if is_crit else 1.0) * fatigue),
            )
            sh = max(3, round(base_heal * 0.25))

            if hero.awakened:
                t_ids: list[str] = []
                t_pops: dict[str, str] = {}
                total_healed = 0
                any_hexed = False
                for ally in living_allies:
                    hex_mult = 0.80 if ally.anti_heal_rounds > 0 else 1.0
                    if hex_mult < 1.0:
                        any_hexed = True
                    amt = max(4, round(base_heal * 0.72 * hex_mult))
                    before = ally.hp
                    ally.hp = min(ally.max_hp, ally.hp + amt)
                    actual = ally.hp - before
                    total_healed += actual
                    t_ids.append(ally.class_id)
                    t_pops[ally.class_id] = f"+{actual} HP" if ally.class_id != most_hurt.class_id else f"+{actual} / +{sh} SHD"
                most_hurt.shield += sh
                hero.healing_done += total_healed
                fat_tag = f" ({int(round(fatigue * 100))}%)" if fatigue < 0.99 else ""
                hex_tag = " [Bog Hex -20%]" if any_hexed else ""
                msg = f"{hero.name} invokes {hero.skill_name}{fat_tag}{hex_tag}! Squad healed (+{total_healed} HP) & {most_hurt.name} +{sh} Shield!"
                push_event(
                    "heal", hero.class_id, most_hurt.class_id, total_healed, msg,
                    f"HEAL +{base_heal}", "#6BBF7A",
                    is_crit=is_crit, vfx="heal_beam", targets=t_ids, target_popups=t_pops,
                    skill_name=hero.skill_name, is_awakened=True, skill_tier="awakened",
                )
            else:
                hex_mult = 0.80 if most_hurt.anti_heal_rounds > 0 else 1.0
                eff_heal = max(4, round(base_heal * hex_mult))
                before = most_hurt.hp
                most_hurt.hp = min(most_hurt.max_hp, most_hurt.hp + eff_heal)
                actual = most_hurt.hp - before
                most_hurt.shield += sh
                hero.healing_done += actual
                fat_tag = f" ({int(round(fatigue * 100))}%)" if fatigue < 0.99 else ""
                hex_tag = " [Hexed -20%]" if hex_mult < 1.0 else ""
                msg = f"{hero.name} casts {hero.skill_name}{fat_tag}{hex_tag} on {most_hurt.name} (+{actual} HP, +{sh} Shield)!"
                push_event(
                    "heal", hero.class_id, most_hurt.class_id, actual, msg,
                    f"+{actual} HP", "#6BBF7A",
                    is_crit=is_crit, vfx="heal_beam",
                    targets=[most_hurt.class_id], target_popups={most_hurt.class_id: f"+{actual} HP"},
                    skill_name=hero.skill_name, is_awakened=False, skill_tier="hero",
                )

            # Radiant Smite rider: Sentinel's beacon sears the primary foe on heal turns so Healer comps keep pace!
            smite_target = pick_enemy_target(hero, prefer_high_hp=False)
            if smite_target is not None:
                smite_ratio = 0.75 if hero.awakened else 0.55
                smite_dmg, smite_killed = _apply_damage_to_enemy(
                    smite_target,
                    hero.atk * smite_ratio * s_mult * enrage_mult,
                    pierce_ratio=0.20,
                )
                hero.damage_dealt += smite_dmg
                if smite_killed:
                    hero.kills += 1
                smite_ko = " [KO!]" if smite_killed else ""
                push_event(
                    "skill", hero.class_id, smite_target.enemy_id, smite_dmg,
                    f"{hero.name}'s Radiant Smite sears {smite_target.name} for {smite_dmg} (20% Pierce){smite_ko}!",
                    f"KO! -{smite_dmg}" if smite_killed else f"SMITE -{smite_dmg}",
                    "#F6C85F",
                    is_crit=False, vfx="arcane_bolt",
                    targets=[smite_target.enemy_id],
                    target_popups={smite_target.enemy_id: f"KO! -{smite_dmg}" if smite_killed else f"SMITE -{smite_dmg}"},
                )
                if smite_killed:
                    award_on_kill_shield(hero, 1)
                    maybe_trigger_twin_fury([smite_target])
            return True

        if sid == "aegis_bulwark":
            primary = pick_enemy_target(hero, prefer_high_hp=False)
            if primary is None:
                return False
            dmg, killed = _apply_damage_to_enemy(
                primary, hero.atk * (1.65 if hero.awakened else 1.35) * s_mult * crit_mult * enrage_mult
            )
            hero.damage_dealt += dmg
            kills_now = 1 if killed else 0
            hero.kills += kills_now
            sh = round((18 + hero.defense * 1.35) * s_mult * (1.25 if is_crit else 1.0))
            hero.taunt_rounds = 2
            if hero.awakened:
                for ally in living_heroes():
                    ally.shield += sh
                msg = f"{hero.name} casts {hero.skill_name} on {primary.name}! -{dmg} & ALL allies +{sh} Shield (Taunt)!"
            else:
                hero.shield += sh
                msg = f"{hero.name} uses {hero.skill_name} on {primary.name}! -{dmg} & +{sh} Shield (All-Foe Taunt)!"
            push_event(
                "skill", hero.class_id, primary.enemy_id, dmg, msg,
                f"KO! -{dmg}" if killed else f"-{dmg} / +{sh} SHD", "#56D4E0",
                is_crit=is_crit, vfx="shield_slam",
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, [primary])
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury([primary])
            return True

        if sid == "mark_volley":
            primary = pick_enemy_target(hero, prefer_high_hp=True)
            if primary is None:
                return False
            chosen = pick_multi_enemies(primary, 3)
            primary.marked_rounds = 3 if hero.awakened else 2
            t_ids, t_pops = [], {}
            total_dmg = 0
            kills_now = 0
            for idx_e, foe in enumerate(chosen):
                mult = (1.65 if hero.awakened else 1.32) if idx_e == 0 else (0.85 if hero.awakened else 0.70)
                d, k = _apply_damage_to_enemy(foe, hero.atk * mult * s_mult * crit_mult * enrage_mult)
                total_dmg += d
                hero.damage_dealt += d
                if k:
                    kills_now += 1
                    hero.kills += 1
                t_ids.append(foe.enemy_id)
                t_pops[foe.enemy_id] = f"KO! -{d}" if k else (f"MARK! -{d}" if idx_e == 0 else f"-{d}")
            foe_note = f"{len(chosen)} foes" if len(chosen) > 1 else primary.name
            push_event(
                "skill", hero.class_id, primary.enemy_id, total_dmg,
                f"{hero.name} fires {hero.skill_name} across {foe_note} ({total_dmg} total; {primary.name} Marked)!",
                t_pops[primary.enemy_id], "#F6C85F",
                is_crit=is_crit, vfx="arrow_volley", targets=t_ids, target_popups=t_pops,
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, chosen)
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury(chosen)
            return True

        if sid == "arcane_shatter":
            primary = pick_enemy_target(hero, prefer_high_hp=True)
            if primary is None:
                return False
            max_t = len(alive_foes) if hero.awakened else 3
            chosen = pick_multi_enemies(primary, max_t)
            shred = (8 if hero.has_weapon else 4) + (3 if hero.awakened else 0)
            t_ids, t_pops = [], {}
            total_dmg = 0
            kills_now = 0
            for idx_e, foe in enumerate(chosen):
                foe_shred = shred if idx_e == 0 else max(2, shred // 2)
                foe.defense = max(0, foe.defense - foe_shred)
                if hero.awakened and idx_e == 0:
                    foe.marked_rounds = max(foe.marked_rounds, 2)
                mult = (1.85 if hero.awakened else 1.45) if idx_e == 0 else (0.80 if hero.awakened else 0.65)
                d, k = _apply_damage_to_enemy(foe, hero.atk * mult * s_mult * crit_mult * enrage_mult, pierce_ratio=0.6)
                total_dmg += d
                hero.damage_dealt += d
                if k:
                    kills_now += 1
                    hero.kills += 1
                t_ids.append(foe.enemy_id)
                t_pops[foe.enemy_id] = f"KO! -{d}" if k else f"SHRED! -{d}"
            foe_note = f"{len(chosen)} foes" if len(chosen) > 1 else primary.name
            push_event(
                "skill", hero.class_id, primary.enemy_id, total_dmg,
                f"{hero.name} unleashes {hero.skill_name} on {foe_note}! {total_dmg} dmg & -{shred} Armor!",
                t_pops[primary.enemy_id], "#56D4E0",
                is_crit=is_crit, vfx="arcane_shatter", targets=t_ids, target_popups=t_pops,
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, chosen)
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury(chosen)
            return True

        if sid == "blight_flask":
            primary = pick_enemy_target(hero, prefer_high_hp=True)
            if primary is None:
                return False
            chosen = pick_multi_enemies(primary, 3)
            stacks = 3 if hero.awakened else 2
            t_ids, t_pops = [], {}
            total_dmg = 0
            kills_now = 0
            for idx_e, foe in enumerate(chosen):
                add_s = stacks if idx_e == 0 else max(1, stacks - 1)
                foe.venom_stacks += add_s
                mult = 1.15 if idx_e == 0 else 0.72
                d, k = _apply_damage_to_enemy(foe, hero.atk * mult * s_mult * crit_mult * enrage_mult)
                if hero.awakened and foe.alive:
                    pop = round(foe.venom_stacks * 8 * (1.4 if hero.has_weapon else 1.0))
                    d2, k2 = _apply_damage_to_enemy(foe, pop, pierce_ratio=1.0)
                    d += d2
                    k = k or k2
                total_dmg += d
                hero.damage_dealt += d
                if k:
                    kills_now += 1
                    hero.kills += 1
                t_ids.append(foe.enemy_id)
                t_pops[foe.enemy_id] = f"KO! -{d}" if k else f"VENOM -{d}"
            foe_note = f"{len(chosen)} foes" if len(chosen) > 1 else primary.name
            push_event(
                "skill", hero.class_id, primary.enemy_id, total_dmg,
                f"{hero.name} hurls {hero.skill_name} splashing {foe_note}! {total_dmg} dmg & +{stacks} Venom!",
                t_pops[primary.enemy_id], "#C084FC",
                is_crit=is_crit, vfx="venom_flask", targets=t_ids, target_popups=t_pops,
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, chosen)
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury(chosen)
            return True

        if sid == "time_warp":
            primary = pick_enemy_target(hero, prefer_high_hp=False)
            if primary is None:
                return False
            dmg, killed = _apply_damage_to_enemy(
                primary, hero.atk * (1.45 if hero.awakened else 1.25) * s_mult * crit_mult * enrage_mult
            )
            hero.damage_dealt += dmg
            kills_now = 1 if killed else 0
            hero.kills += kills_now
            push_event(
                "skill", hero.class_id, primary.enemy_id, dmg,
                f"{hero.name} bends time on {primary.name} with {hero.skill_name}! -{dmg} & Haste!",
                f"KO! -{dmg}" if killed else f"HASTE! -{dmg}", "#56D4E0",
                is_crit=is_crit, vfx="time_warp",
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, [primary])
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury([primary])
            allies = sorted(
                [h for h in living_heroes() if h.class_id != hero.class_id],
                key=lambda h: h.atk,
                reverse=True,
            )
            for ally in allies[: (2 if hero.awakened else 1)]:
                if living_enemies():
                    perform_basic_strike(ally, bonus_label="[Hasted]")
            return True

        if sid == "molten_shatter":
            primary = pick_enemy_target(hero, prefer_high_hp=True)
            if primary is None:
                return False
            chosen = pick_multi_enemies(primary, len(alive_foes))
            pierce = 0.35 if hero.has_weapon else 0.15
            t_ids, t_pops = [], {}
            total_dmg = 0
            kills_now = 0
            stunned = hero.awakened and rng.random() < 0.65
            for idx_e, foe in enumerate(chosen):
                mult = (2.25 if hero.awakened else 1.85) if idx_e == 0 else (0.75 if hero.awakened else 0.58)
                d, k = _apply_damage_to_enemy(foe, hero.atk * mult * s_mult * crit_mult * enrage_mult, pierce_ratio=pierce)
                foe.weakened_rounds = max(foe.weakened_rounds, 1)
                if idx_e == 0 and stunned and foe.alive:
                    foe.stunned_rounds = 1
                total_dmg += d
                hero.damage_dealt += d
                if k:
                    kills_now += 1
                    hero.kills += 1
                t_ids.append(foe.enemy_id)
                if k:
                    t_pops[foe.enemy_id] = f"KO! -{d}"
                elif idx_e == 0 and stunned:
                    t_pops[foe.enemy_id] = f"STUN! -{d}"
                else:
                    t_pops[foe.enemy_id] = f"SMASH! -{d}" if idx_e == 0 else f"CLEAVE -{d}"
            extra = " (STUNNED!)" if stunned else " (Weakened!)"
            foe_note = f"{primary.name} + {len(chosen) - 1} cleaved" if len(chosen) > 1 else primary.name
            push_event(
                "skill", hero.class_id, primary.enemy_id, total_dmg,
                f"{hero.name} smashes {foe_note} with {hero.skill_name}! {total_dmg} total{extra}",
                t_pops[primary.enemy_id], "#FF8A4C",
                is_crit=is_crit, vfx="molten_smash", targets=t_ids, target_popups=t_pops,
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, chosen)
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury(chosen)
            return True

        if sid == "starfall_smite":
            # Pure single-target Boss / High-HP executioner!
            primary = pick_enemy_target(hero, prefer_high_hp=True)
            if primary is None:
                return False
            boss_mult = (1.35 if hero.awakened else 1.25) if primary.is_boss else 1.0
            extra_crit = 1.15 if (is_crit and hero.has_weapon) else 1.0
            dmg, killed = _apply_damage_to_enemy(
                primary,
                hero.atk * (2.15 if hero.awakened else 1.60) * s_mult * crit_mult * boss_mult * extra_crit * enrage_mult,
                pierce_ratio=1.0,
            )
            hero.damage_dealt += dmg
            kills_now = 1 if killed else 0
            hero.kills += kills_now
            if hero.awakened:
                heal = max(5, round(dmg * 0.20))
                before = hero.hp
                hero.hp = min(hero.max_hp, hero.hp + heal)
                hero.healing_done += hero.hp - before
            push_event(
                "skill", hero.class_id, primary.enemy_id, dmg,
                f"{hero.name} calls {hero.skill_name} on {primary.name}! -{dmg} True Damage{' [KO!]' if killed else ''}!",
                f"KO! -{dmg}" if killed else f"STARFALL -{dmg}", "#C084FC",
                is_crit=is_crit, vfx="starfall",
                skill_name=hero.skill_name, is_awakened=hero.awakened,
                skill_tier="awakened" if hero.awakened else "hero",
            )
            maybe_briar_thorns(hero, [primary])
            award_on_kill_shield(hero, kills_now)
            if kills_now > 0:
                maybe_trigger_twin_fury([primary])
            return True

        perform_basic_strike(hero)
        return True

    def select_hero_target(mode: str = "standard") -> tuple[Optional[HeroCombatant], bool]:
        """Situational & comp-aware Hero selector. Returns (target, forced_by_taunt).

        Taunt ALWAYS overrides enemy targeting so Vanguard remains a reliable counterplay pillar.
        """
        alive = living_heroes()
        if not alive:
            return None, False
        taunters = [h for h in alive if h.taunt_rounds > 0]
        if taunters:
            return taunters[0], True

        if mode == "marksman":
            # 70% priority snipe: Sentinel (Healer) > lowest-DEF/highest-ATK glass cannon; 30% normal roll
            if rng.random() < 0.70:
                sen = next((h for h in alive if h.class_id == "sentinel"), None)
                if sen is not None:
                    return sen, False
                return max(alive, key=lambda h: (h.atk - h.defense * 1.4, -h.hp)), False

        elif mode == "stalker_exec":
            # Opportunistic executioner: 75% pounce on any Hero under 40% HP!
            wounded = [h for h in alive if (h.hp / max(1, h.max_hp)) < 0.40]
            if wounded and rng.random() < 0.75:
                return min(wounded, key=lambda h: h.hp / max(1, h.max_hp)), False

        elif mode == "tank_buster":
            # Maximize high-pierce Eclipse Nova value against the highest-DEF/Shield hero
            return max(alive, key=lambda h: h.defense + h.shield * 0.4), False

        elif mode == "leech_prey":
            # Low-HP Abyssal Undertow hits lowest-DEF hero to maximize 40% life-steal
            return min(alive, key=lambda h: (h.defense, h.shield)), False

        elif mode == "spread_venom":
            # Venomous Maw spreads Bog Venom to unpoisoned heroes first
            return min(alive, key=lambda h: (h.venom_on_self, h.hp)), False

        elif mode == "hex_priority":
            # Hex-Shaman prioritizes Sentinel (anti-heal counter) or highest-shield/DEF frontline
            sen = next((h for h in alive if h.class_id == "sentinel" and h.anti_heal_rounds == 0), None)
            if sen is not None:
                return sen, False
            return max(alive, key=lambda h: (h.shield + h.defense * 2, 1 if h.anti_heal_rounds == 0 else 0)), False

        weights = [max(0.2, h.aggro_weight) for h in alive]
        return rng.choices(alive, weights=weights, k=1)[0], False

    def maybe_party_thorns(attacker: EnemyCombatant, defender: HeroCombatant) -> None:
        if party_thorns <= 0.0 or not attacker.alive:
            return
        t_dmg, killed = _apply_damage_to_enemy(attacker, party_thorns, pierce_ratio=0.6)
        defender.damage_dealt += t_dmg
        if killed:
            defender.kills += 1
        push_event(
            "thorns", defender.class_id, attacker.enemy_id, t_dmg,
            f"Thornmail Sigil reflects {t_dmg} back at {attacker.name}{' [KO!]' if killed else ''}!",
            f"KO! -{t_dmg}" if killed else f"-{t_dmg} THORN", "#6BBF7A",
            vfx="boss_thorns",
        )
        if killed:
            award_on_kill_shield(defender, 1)
            maybe_trigger_twin_fury([attacker])

    # --- Main Round Loop (Up to 24 rounds with Escalating Enrage from Round 11+) ---
    max_rounds = 24
    rounds_elapsed = 0
    for rnd in range(1, max_rounds + 1):
        if not living_enemies() or not living_heroes():
            break
        current_round = rnd
        rounds_elapsed = rnd

        if rnd >= 11:
            enrage_mult = 1.0 + 0.18 * (rnd - 10)
            if rnd == 11 or (rnd - 11) % 3 == 0:
                pct = int(round((enrage_mult - 1.0) * 100))
                push_event(
                    "enrage", "", "", pct,
                    f"⚡ Battle Enrage (Round {rnd}): All combatants deal +{pct}% damage!",
                    f"ENRAGE +{pct}%", "#FF8A4C",
                    is_crit=True, vfx="stun", targets=[], target_popups={},
                )

        # 1. Heroes Act (role-ordered)
        for hero in heroes:
            if not hero.alive or not living_enemies():
                continue
            if hero.cooldown_left <= 0:
                cast_ok = perform_hero_skill(hero)
                if cast_ok:
                    hero.cooldown_left = hero.skill_cooldown
                else:
                    perform_basic_strike(hero)
                    # Keep cooldown at 0 so Sentinel heals immediately next round if anyone gets hurt
            else:
                perform_basic_strike(hero)
                hero.cooldown_left -= 1

            if hero.taunt_rounds > 0:
                hero.taunt_rounds -= 1

        if not living_enemies():
            break

        # 2. Enemy Venom DoT ticks (single unified event if multiple enemies burn!)
        poisoned = [e for e in living_enemies() if e.venom_stacks > 0]
        if poisoned:
            alch = next((h for h in heroes if h.class_id == "alchemist"), None)
            alch_weapon = alch is not None and alch.has_weapon
            t_ids, t_pops = [], {}
            total_v = 0
            kills_v = 0
            for foe in poisoned:
                v_dmg = max(3, round(foe.venom_stacks * 6 * (1.4 if alch_weapon else 1.0) * enrage_mult))
                was_alive = foe.alive
                foe.hp = max(0, foe.hp - v_dmg)
                killed_v = was_alive and not foe.alive
                total_v += v_dmg
                if alch is not None:
                    alch.damage_dealt += v_dmg
                    if killed_v:
                        alch.kills += 1
                if killed_v:
                    kills_v += 1
                t_ids.append(foe.enemy_id)
                t_pops[foe.enemy_id] = f"KO! -{v_dmg}" if killed_v else f"-{v_dmg} VENOM"
            target_desc = f"{len(poisoned)} foes" if len(poisoned) > 1 else poisoned[0].name
            push_event(
                "dot", "alchemist", poisoned[0].enemy_id, total_v,
                f"Blight Venom burns {target_desc} for {total_v} total damage!",
                t_pops[poisoned[0].enemy_id], "#C084FC",
                vfx="venom_tick", targets=t_ids, target_popups=t_pops,
            )
            if alch is not None and kills_v > 0:
                award_on_kill_shield(alch, kills_v)
            if kills_v > 0:
                maybe_trigger_twin_fury(poisoned)
            if not living_enemies():
                break

        # 3. Enemies Act (Tactical Role Order: Protectors -> Shamans -> Bosses -> Strikers/Finishers)
        ordered_enemies = sorted(
            enemies,
            key=lambda e: (_ENEMY_TURN_ORDER.get(e.archetype, 40), e.enemy_id),
        )
        for enemy in ordered_enemies:
            if not enemy.alive or not living_heroes():
                continue

            if enemy.taunt_rounds > 0:
                enemy.taunt_rounds -= 1

            if enemy.stunned_rounds > 0:
                enemy.stunned_rounds -= 1
                push_event(
                    "stun", enemy.enemy_id, enemy.enemy_id, 0,
                    f"{enemy.name} is STUNNED and skips its turn!", "STUNNED!", "#F6C85F",
                    vfx="stun",
                )
                continue

            frenzy_mult = 1.20 if enemy.frenzy_rounds > 0 else 1.0
            atk_scale = (0.65 if enemy.weakened_rounds > 0 else 1.0) * frenzy_mult * enrage_mult
            if enemy.weakened_rounds > 0:
                enemy.weakened_rounds -= 1

            # --- Boss Phase II Shift (< 50% HP once per Boss fight!) ---
            if (
                enemy.is_boss
                and not enemy.phase2_triggered
                and not enemy.enraged_twin
                and (enemy.hp / max(1, enemy.max_hp)) < 0.50
            ):
                enemy.phase2_triggered = True
                enemy.frenzy_rounds = max(enemy.frenzy_rounds, 2)
                p2_sh = max(12, round(enemy.max_hp * 0.08))
                enemy.shield += p2_sh
                enemy.cooldown_left = 0
                atk_scale = (0.65 if enemy.weakened_rounds > 0 else 1.0) * 1.20 * enrage_mult
                push_event(
                    "boss_trait", enemy.enemy_id, enemy.enemy_id, p2_sh,
                    f"♛ PHASE II! {enemy.name} unleashes {enemy.trait_name} (+20% ATK Frenzy, +{p2_sh} Shield)!",
                    f"PHASE II! +{p2_sh} SHD", "#FF5A67", is_crit=True, vfx="boss_shield",
                    skill_name=f"Phase II: {enemy.trait_name}", skill_tier="boss",
                )

            # --- Adaptive Cooldown-Driven Boss AI ---
            if enemy.is_boss:
                if enemy.cooldown_left <= 0:
                    if enemy.trait_id == "scorching_cleave":
                        alive_h = living_heroes()
                        if len(alive_h) >= 2:
                            t_ids, t_pops = [], {}
                            tot = 0
                            for h in alive_h:
                                d = _apply_damage_to_hero(h, enemy.atk * 0.78 * atk_scale)
                                tot += d
                                t_ids.append(h.class_id)
                                t_pops[h.class_id] = f"CLEAVE -{d}"
                            push_event(
                                "boss_trait", enemy.enemy_id, alive_h[0].class_id, tot,
                                f"{enemy.name}'s Scorching Cleave sears ALL {len(alive_h)} heroes ({tot} total)!",
                                f"CLEAVE -{tot}", "#FF8A4C", is_crit=True, vfx="boss_cleave",
                                targets=t_ids, target_popups=t_pops,
                                skill_name="Scorching Cleave", skill_tier="boss",
                            )
                            maybe_phoenix_save(alive_h)
                        else:
                            sole = alive_h[0]
                            d = _apply_damage_to_hero(sole, enemy.atk * 1.25 * atk_scale)
                            push_event(
                                "boss_trait", enemy.enemy_id, sole.class_id, d,
                                f"{enemy.name} focuses Cinder Execution on lone {sole.name} for {d}!",
                                f"EXECUTE -{d}", "#FF8A4C", is_crit=True, vfx="boss_cleave",
                                skill_name="Cinder Execution", skill_tier="boss",
                            )
                            maybe_phoenix_save([sole])
                            maybe_party_thorns(enemy, sole)
                        enemy.cooldown_left = enemy.skill_cooldown
                        continue

                    if enemy.trait_id == "glacial_ward":
                        alive_h = living_heroes()
                        sh = round(enemy.max_hp * 0.08)
                        enemy.shield += sh
                        if len(alive_h) >= 2:
                            t_ids, t_pops = [], {}
                            tot = 0
                            for h in alive_h:
                                d = _apply_damage_to_hero(h, enemy.atk * 0.48 * atk_scale, pierce_ratio=0.35)
                                tot += d
                                t_ids.append(h.class_id)
                                t_pops[h.class_id] = f"CHILL -{d}"
                            push_event(
                                "boss_trait", enemy.enemy_id, alive_h[0].class_id, tot,
                                f"{enemy.name}'s Glacial Ward chills ALL heroes ({tot} total) & gains +{sh} Frost Shield!",
                                f"CHILL -{tot}", "#7EC8E3", is_crit=False, vfx="boss_chill",
                                targets=t_ids, target_popups=t_pops,
                                skill_name="Glacial Ward", skill_tier="boss",
                            )
                            maybe_phoenix_save(alive_h)
                        else:
                            sole = alive_h[0]
                            d = _apply_damage_to_hero(sole, enemy.atk * 1.15 * atk_scale, pierce_ratio=0.35)
                            push_event(
                                "boss_trait", enemy.enemy_id, sole.class_id, d,
                                f"{enemy.name} impales lone {sole.name} with Permafrost Lance for {d} (+{sh} Shield)!",
                                f"LANCE -{d}", "#7EC8E3", is_crit=True, vfx="boss_chill",
                                skill_name="Permafrost Lance", skill_tier="boss",
                            )
                            maybe_phoenix_save([sole])
                            maybe_party_thorns(enemy, sole)
                        enemy.cooldown_left = enemy.skill_cooldown
                        continue

                    if enemy.trait_id == "molten_carapace":
                        # Smart shield check: only fortify once opening shield is broken & Boss is bruised
                        if enemy.shield == 0 and (enemy.hp / max(1, enemy.max_hp)) < 0.88:
                            sh = round(enemy.max_hp * 0.16)
                            enemy.shield += sh
                            push_event(
                                "boss_trait", enemy.enemy_id, enemy.enemy_id, sh,
                                f"{enemy.name}'s armor shattered — fortifies with Molten Carapace (+{sh} Shield)!",
                                f"+{sh} SHIELD", "#94A3B8", vfx="boss_shield",
                                skill_name="Molten Carapace", skill_tier="boss",
                            )
                            enemy.cooldown_left = enemy.skill_cooldown
                            continue

                    if enemy.trait_id == "eclipse_nova":
                        target, _ = select_hero_target("tank_buster")
                        if target is not None:
                            d = _apply_damage_to_hero(target, enemy.atk * 1.50 * atk_scale, pierce_ratio=0.65)
                            push_event(
                                "boss_trait", enemy.enemy_id, target.class_id, d,
                                f"{enemy.name} pierces armored {target.name} with Eclipse Nova for {d}!",
                                f"NOVA -{d}", "#B07CE8", is_crit=True, vfx="boss_nova",
                                skill_name="Eclipse Nova", skill_tier="boss",
                            )
                            maybe_phoenix_save([target])
                            maybe_party_thorns(enemy, target)
                            enemy.cooldown_left = enemy.skill_cooldown
                            continue

                    if enemy.trait_id == "briar_thorns":
                        if (enemy.hp / max(1, enemy.max_hp)) < 0.85:
                            regen = max(8, round(enemy.max_hp * 0.05))
                            enemy.hp = min(enemy.max_hp, enemy.hp + regen)
                            push_event(
                                "boss_trait", enemy.enemy_id, enemy.enemy_id, regen,
                                f"Briarheart Regeneration mends wounded {enemy.name} for +{regen} HP!",
                                f"+{regen} HP", "#6BBF7A", vfx="boss_siphon",
                                skill_name="Briarheart Regen", skill_tier="boss",
                            )
                            enemy.cooldown_left = enemy.skill_cooldown
                            # Still performs normal strike after regenerating!

                    # --- 8 Alternate Biome Boss Kits (Phase 3) ---
                    elif enemy.trait_id == "ash_storm":
                        alive_h = living_heroes()
                        t_ids, t_pops = [], {}
                        tot = 0
                        for h in alive_h:
                            d = _apply_damage_to_hero(h, enemy.atk * 0.68 * atk_scale)
                            if h.alive and not tonic_debuff_immune:
                                h.burn_stacks = min(3, h.burn_stacks + 1)
                            tot += d
                            t_ids.append(h.class_id)
                            t_pops[h.class_id] = f"BURN -{d}"
                        push_event(
                            "boss_trait", enemy.enemy_id, alive_h[0].class_id, tot,
                            f"{enemy.name} engulfs the squad in Ash Storm ({tot} total, +Burn)!",
                            f"ASH STORM -{tot}", "#FF8A4C", is_crit=True, vfx="boss_cleave",
                            targets=t_ids, target_popups=t_pops,
                            skill_name="Ash Storm", skill_tier="boss",
                        )
                        maybe_phoenix_save(alive_h)
                        enemy.cooldown_left = enemy.skill_cooldown
                        continue

                    elif enemy.trait_id in ("crushing_tide", "seismic_slam"):
                        alive_h = living_heroes()
                        is_tide = enemy.trait_id == "crushing_tide"
                        sname = "Crushing Tide" if is_tide else "Seismic Slam"
                        s_col = "#56B6C2" if is_tide else "#E5C07B"
                        t_ids, t_pops = [], {}
                        tot = 0
                        for h in alive_h:
                            d = _apply_damage_to_hero(
                                h,
                                enemy.atk * (0.72 if is_tide else 0.76) * atk_scale,
                                shield_mult=2.0 if is_tide else 1.4,
                            )
                            if h.alive and not tonic_debuff_immune:
                                h.shattered_rounds = max(h.shattered_rounds, 2)
                            tot += d
                            t_ids.append(h.class_id)
                            t_pops[h.class_id] = f"SHATTER -{d}"
                        push_event(
                            "boss_trait", enemy.enemy_id, alive_h[0].class_id, tot,
                            f"{enemy.name} unleashes {sname} ({tot} total, Shattered Armor -30% DEF)!",
                            f"SHATTER -{tot}", s_col, is_crit=True, vfx="boss_cleave",
                            targets=t_ids, target_popups=t_pops,
                            skill_name=sname, skill_tier="boss",
                        )
                        maybe_phoenix_save(alive_h)
                        enemy.cooldown_left = enemy.skill_cooldown
                        continue

                    elif enemy.trait_id == "spore_bloom":
                        alive_h = living_heroes()
                        regen = max(10, round(enemy.max_hp * 0.06))
                        enemy.hp = min(enemy.max_hp, enemy.hp + regen)
                        t_ids, t_pops = [], {}
                        tot = 0
                        for h in alive_h:
                            d = _apply_damage_to_hero(h, enemy.atk * 0.52 * atk_scale, pierce_ratio=0.3)
                            if h.alive and not tonic_debuff_immune:
                                h.venom_on_self = min(4, h.venom_on_self + 1)
                            tot += d
                            t_ids.append(h.class_id)
                            t_pops[h.class_id] = f"SPORE -{d}"
                        push_event(
                            "boss_trait", enemy.enemy_id, alive_h[0].class_id, tot,
                            f"{enemy.name}'s Spore Bloom poisons the squad ({tot} total) & heals +{regen} HP!",
                            f"SPORE -{tot}", "#6BBF7A", vfx="enemy_hex",
                            targets=t_ids, target_popups=t_pops,
                            skill_name="Spore Bloom", skill_tier="boss",
                        )
                        maybe_phoenix_save(alive_h)
                        enemy.cooldown_left = enemy.skill_cooldown
                        continue

                    elif enemy.trait_id == "void_rift":
                        target, _ = select_hero_target("marksman")
                        if target is not None:
                            d = _apply_damage_to_hero(target, enemy.atk * 1.32 * atk_scale, pierce_ratio=0.55)
                            if target.alive and not tonic_debuff_immune:
                                target.weakened_rounds = max(target.weakened_rounds, 2)
                            push_event(
                                "boss_trait", enemy.enemy_id, target.class_id, d,
                                f"{enemy.name} tears a Void Rift through {target.name} for {d} (-20% ATK)!",
                                f"RIFT -{d}", "#B07CE8", is_crit=True, vfx="boss_nova",
                                skill_name="Void Rift", skill_tier="boss",
                            )
                            maybe_phoenix_save([target])
                            maybe_party_thorns(enemy, target)
                            enemy.cooldown_left = enemy.skill_cooldown
                            continue

                    elif enemy.trait_id == "sand_vortex":
                        alive_h = living_heroes()
                        sh = max(12, round(enemy.max_hp * 0.10))
                        enemy.shield += sh
                        t_ids, t_pops = [], {}
                        tot = 0
                        for h in alive_h:
                            d = _apply_damage_to_hero(h, enemy.atk * 0.56 * atk_scale)
                            if h.alive and not tonic_debuff_immune:
                                h.weakened_rounds = max(h.weakened_rounds, 2)
                            tot += d
                            t_ids.append(h.class_id)
                            t_pops[h.class_id] = f"VORTEX -{d}"
                        push_event(
                            "boss_trait", enemy.enemy_id, alive_h[0].class_id, tot,
                            f"{enemy.name}'s Sand Vortex scours the squad ({tot} total, -20% ATK, +{sh} Shield)!",
                            f"VORTEX -{tot}", "#E5C07B", vfx="boss_cleave",
                            targets=t_ids, target_popups=t_pops,
                            skill_name="Sand Vortex", skill_tier="boss",
                        )
                        maybe_phoenix_save(alive_h)
                        enemy.cooldown_left = enemy.skill_cooldown
                        continue

                    elif enemy.trait_id == "avalanche_crash":
                        sh = max(12, round(enemy.max_hp * 0.10))
                        enemy.shield += sh
                        target, _ = select_hero_target("tank_buster")
                        if target is not None:
                            d = _apply_damage_to_hero(target, enemy.atk * 1.38 * atk_scale, pierce_ratio=0.25)
                            if target.alive and not tonic_debuff_immune:
                                target.shattered_rounds = max(target.shattered_rounds, 2)
                            push_event(
                                "boss_trait", enemy.enemy_id, target.class_id, d,
                                f"{enemy.name}'s Avalanche Crash smashes {target.name} for {d} (Shattered DEF, +{sh} Shield)!",
                                f"CRASH -{d}", "#7EC8E3", is_crit=True, vfx="boss_chill",
                                skill_name="Avalanche Crash", skill_tier="boss",
                            )
                            maybe_phoenix_save([target])
                            maybe_party_thorns(enemy, target)
                            enemy.cooldown_left = enemy.skill_cooldown
                            continue

                    elif enemy.trait_id == "hydra_regrowth":
                        regen = max(10, round(enemy.max_hp * 0.07))
                        enemy.hp = min(enemy.max_hp, enemy.hp + regen)
                        enemy.frenzy_rounds = max(enemy.frenzy_rounds, 2)
                        push_event(
                            "boss_trait", enemy.enemy_id, enemy.enemy_id, regen,
                            f"{enemy.name} surges with Hydra Regrowth (+{regen} HP & +20% ATK Frenzy)!",
                            f"+{regen} HP • FRENZY", "#6BBF7A", vfx="boss_siphon",
                            skill_name="Hydra Regrowth", skill_tier="boss",
                        )
                        enemy.cooldown_left = enemy.skill_cooldown
                        # Continues with empowered strike!
                else:
                    enemy.cooldown_left -= 1

            # --- Situational Archetype Utility Brains (Brute / Boss Guard / Hex-Shaman) ---
            if not enemy.is_boss and enemy.archetype in ("brute", "boss_guard"):
                if enemy.cooldown_left <= 0:
                    other_allies = [e for e in living_enemies() if e.enemy_id != enemy.enemy_id]
                    if other_allies:
                        urgent = [
                            e for e in other_allies
                            if (e.hp / max(1, e.max_hp)) < 0.70 or e.marked_rounds > 0
                        ]
                        if urgent:
                            protected = max(urgent, key=lambda e: (1 if e.is_boss else 0, 1 if e.marked_rounds > 0 else 0, 1.0 - e.hp / max(1, e.max_hp)))
                            reason = "marked" if protected.marked_rounds > 0 else "wounded"
                            sh = max(10, round(enemy.max_hp * 0.22))
                            enemy.shield += sh
                            enemy.taunt_rounds = 1
                            enemy.cooldown_left = enemy.skill_cooldown
                            push_event(
                                "enemy_skill", enemy.enemy_id, enemy.enemy_id, sh,
                                f"{enemy.name} intercepts to Guard {reason} {protected.name} (+{sh} Shield)!",
                                f"+{sh} GUARD", "#94A3B8", vfx="boss_shield",
                                skill_name="Shield Guard", skill_tier="enemy",
                            )
                            continue
                    else:
                        # Last enemy standing: skip guarding nobody and unleash Crushing Blow!
                        target, _ = select_hero_target("standard")
                        if target is not None:
                            d = _apply_damage_to_hero(target, enemy.atk * 1.18 * atk_scale * rng.uniform(0.92, 1.08))
                            ko_tag = " [KO!]" if not target.alive else ""
                            enemy.cooldown_left = enemy.skill_cooldown
                            push_event(
                                "enemy_skill", enemy.enemy_id, target.class_id, d,
                                f"Last-standing {enemy.name} slams {target.name} with Crushing Blow for {d}{ko_tag}!",
                                f"CRUSH -{d}", "#FF8A4C", is_crit=True, vfx="enemy_strike",
                                skill_name="Crushing Blow", skill_tier="enemy",
                            )
                            maybe_phoenix_save([target])
                            maybe_party_thorns(enemy, target)
                            continue
                else:
                    enemy.cooldown_left -= 1

            if not enemy.is_boss and enemy.archetype == "hex_shaman":
                if enemy.cooldown_left <= 0:
                    # Priority 1: Emergency Mend (< 65% HP, Boss prioritized)
                    hurt_allies = [e for e in living_enemies() if (e.hp / max(1, e.max_hp)) < 0.65]
                    if hurt_allies:
                        ally_e = min(hurt_allies, key=lambda e: (0 if e.is_boss else 1, e.hp / max(1, e.max_hp)))
                        heal_e = max(8, round(ally_e.max_hp * 0.15))
                        before_e = ally_e.hp
                        ally_e.hp = min(ally_e.max_hp, ally_e.hp + heal_e)
                        actual_e = ally_e.hp - before_e
                        enemy.cooldown_left = enemy.skill_cooldown
                        push_event(
                            "enemy_skill", enemy.enemy_id, ally_e.enemy_id, actual_e,
                            f"{enemy.name} chants Emergency Mire Mend on {ally_e.name} (+{actual_e} HP)!",
                            f"+{actual_e} HP", "#6BBF7A", vfx="enemy_hex",
                            skill_name="Mire Mend", skill_tier="enemy",
                        )
                        continue
                    # Priority 2: Mire Cleanse (Counter Alchemist heavy Venom >= 3 stacks!)
                    heavily_poisoned = [e for e in living_enemies() if e.venom_stacks >= 3]
                    if heavily_poisoned:
                        ally_p = max(heavily_poisoned, key=lambda e: (1 if e.is_boss else 0, e.venom_stacks))
                        purged = max(2, ally_p.venom_stacks // 2)
                        ally_p.venom_stacks = max(0, ally_p.venom_stacks - purged)
                        heal_c = max(5, round(ally_p.max_hp * 0.08))
                        before_p = ally_p.hp
                        ally_p.hp = min(ally_p.max_hp, ally_p.hp + heal_c)
                        actual_c = ally_p.hp - before_p
                        enemy.cooldown_left = enemy.skill_cooldown
                        push_event(
                            "enemy_skill", enemy.enemy_id, ally_p.enemy_id, purged,
                            f"{enemy.name} casts Mire Cleanse on {ally_p.name} (-{purged} Venom, +{actual_c} HP)!",
                            f"CLEANSE -{purged}V", "#56D4E0", vfx="enemy_cleanse",
                            skill_name="Mire Cleanse", skill_tier="enemy",
                        )
                        continue
                    # Priority 3: Bog Hex (Anti-Heal -20% + Venom + Pierce vs Sentinel or Shielded Tank)
                    target, _ = select_hero_target("hex_priority")
                    if target is not None:
                        d = _apply_damage_to_hero(target, enemy.atk * 0.85 * atk_scale, pierce_ratio=0.35)
                        if not tonic_debuff_immune:
                            target.venom_on_self += 1
                            target.anti_heal_rounds = max(target.anti_heal_rounds, 2)
                        enemy.cooldown_left = enemy.skill_cooldown
                        ko_tag = " [KO!]" if not target.alive else ""
                        debuff_tag = " [Purified!]" if tonic_debuff_immune else " (+1 Venom, -20% Heal)"
                        push_event(
                            "enemy_skill", enemy.enemy_id, target.class_id, d,
                            f"{enemy.name} curses {target.name} with Bog Hex for {d}{debuff_tag}{ko_tag}!",
                            f"HEX -{d}", "#C084FC", vfx="enemy_hex",
                            skill_name="Bog Hex", skill_tier="enemy",
                        )
                        maybe_phoenix_save([target])
                        continue
                else:
                    enemy.cooldown_left -= 1

            # --- Phase 3 New Enemy Archetype Tactical Brains ---
            if not enemy.is_boss and enemy.archetype == "war_drummer":
                if enemy.cooldown_left <= 0:
                    allies_e = living_enemies()
                    t_ids = [e.enemy_id for e in allies_e]
                    t_pops = {e.enemy_id: "FRENZY!" for e in allies_e}
                    for e in allies_e:
                        e.frenzy_rounds = max(e.frenzy_rounds, 2)
                    enemy.cooldown_left = enemy.skill_cooldown
                    push_event(
                        "enemy_skill", enemy.enemy_id, enemy.enemy_id, 20,
                        f"{enemy.name} beats a War-Drum rallying ALL {len(allies_e)} foes (+20% ATK Frenzy)!",
                        "WAR-BEAT!", "#FF5A67", vfx="enemy_drum",
                        targets=t_ids, target_popups=t_pops,
                        skill_name="War-Beat Frenzy", skill_tier="enemy",
                    )
                    continue
                else:
                    enemy.cooldown_left -= 1

            if not enemy.is_boss and enemy.archetype == "bone_colossus":
                if enemy.cooldown_left <= 0 and enemy.shield == 0:
                    sh = max(14, round(enemy.max_hp * 0.24))
                    enemy.shield += sh
                    enemy.taunt_rounds = 1
                    enemy.cooldown_left = enemy.skill_cooldown + 1
                    push_event(
                        "enemy_skill", enemy.enemy_id, enemy.enemy_id, sh,
                        f"{enemy.name} fortifies with Bone Bastion (+{sh} Shield & Guard)!",
                        f"+{sh} BASTION", "#56D4E0", vfx="boss_shield",
                        skill_name="Bone Bastion", skill_tier="enemy",
                    )
                    continue
                else:
                    enemy.cooldown_left -= 1

            if not enemy.is_boss and enemy.archetype == "cinder_acolyte":
                if enemy.cooldown_left <= 0:
                    alive_h = living_heroes()
                    picks_h = alive_h[:2] if len(alive_h) >= 2 else alive_h
                    t_ids, t_pops = [], {}
                    tot = 0
                    for h in picks_h:
                        d = _apply_damage_to_hero(h, enemy.atk * 0.72 * atk_scale, pierce_ratio=0.20)
                        if h.alive and not tonic_debuff_immune:
                            h.burn_stacks = min(3, h.burn_stacks + 1)
                        tot += d
                        t_ids.append(h.class_id)
                        t_pops[h.class_id] = f"BURN -{d}"
                    enemy.cooldown_left = enemy.skill_cooldown
                    push_event(
                        "enemy_skill", enemy.enemy_id, picks_h[0].class_id, tot,
                        f"{enemy.name} hurls Ember Volley scorching {len(picks_h)} hero(es) ({tot} total, +Burn)!",
                        f"EMBER -{tot}", "#FF8A4C", vfx="enemy_ember",
                        targets=t_ids, target_popups=t_pops,
                        skill_name="Ember Volley", skill_tier="enemy",
                    )
                    maybe_phoenix_save(picks_h)
                    continue
                else:
                    enemy.cooldown_left -= 1

            if not enemy.is_boss and enemy.archetype == "sapper_breaker":
                if enemy.cooldown_left <= 0:
                    target, _ = select_hero_target("tank_buster")
                    if target is not None:
                        d = _apply_damage_to_hero(
                            target, enemy.atk * 1.12 * atk_scale, shield_mult=2.0
                        )
                        if target.alive and not tonic_debuff_immune:
                            target.shattered_rounds = max(target.shattered_rounds, 2)
                        enemy.cooldown_left = enemy.skill_cooldown
                        ko_tag = " [KO!]" if not target.alive else ""
                        push_event(
                            "enemy_skill", enemy.enemy_id, target.class_id, d,
                            f"{enemy.name} crushes {target.name} with Shatter Slam for {d} (-30% DEF){ko_tag}!",
                            f"SHATTER -{d}", "#E5C07B", is_crit=True, vfx="enemy_strike",
                            skill_name="Shatter Slam", skill_tier="enemy",
                        )
                        maybe_phoenix_save([target])
                        maybe_party_thorns(enemy, target)
                        continue
                else:
                    enemy.cooldown_left -= 1

            if not enemy.is_boss and enemy.archetype == "shadow_wraith":
                if enemy.cooldown_left <= 0:
                    target, _ = select_hero_target("marksman")
                    if target is not None:
                        d = _apply_damage_to_hero(target, enemy.atk * 0.96 * atk_scale, pierce_ratio=0.35)
                        if target.alive and not tonic_debuff_immune:
                            target.weakened_rounds = max(target.weakened_rounds, 2)
                        enemy.cooldown_left = enemy.skill_cooldown
                        ko_tag = " [KO!]" if not target.alive else ""
                        push_event(
                            "enemy_skill", enemy.enemy_id, target.class_id, d,
                            f"{enemy.name}'s Veil Strike chills {target.name} for {d} (-20% ATK){ko_tag}!",
                            f"VEIL -{d}", "#B07CE8", vfx="enemy_hex",
                            skill_name="Veil Strike", skill_tier="enemy",
                        )
                        maybe_phoenix_save([target])
                        continue
                else:
                    enemy.cooldown_left -= 1

            if not enemy.is_boss and enemy.archetype == "blood_cultist":
                if enemy.cooldown_left <= 0:
                    target, _ = select_hero_target("standard")
                    if target is not None:
                        d = _apply_damage_to_hero(target, enemy.atk * 0.90 * atk_scale, pierce_ratio=0.25)
                        ally_e = min(living_enemies(), key=lambda e: (e.hp / max(1, e.max_hp)))
                        leech = max(6, round(d * 0.55))
                        before_e = ally_e.hp
                        ally_e.hp = min(ally_e.max_hp, ally_e.hp + leech)
                        actual_l = ally_e.hp - before_e
                        enemy.cooldown_left = enemy.skill_cooldown
                        ko_tag = " [KO!]" if not target.alive else ""
                        push_event(
                            "enemy_skill", enemy.enemy_id, target.class_id, d,
                            f"{enemy.name} drains {target.name} for {d} with Crimson Siphon (+{actual_l} HP → {ally_e.name}){ko_tag}!",
                            f"SIPHON -{d}", "#E06C75", vfx="enemy_hex",
                            skill_name="Crimson Siphon", skill_tier="enemy",
                        )
                        maybe_phoenix_save([target])
                        continue
                else:
                    enemy.cooldown_left -= 1

            # --- Tactical Targeted Attack (Comp & State Aware, Always Respecting Taunt) ---
            if enemy.is_boss and enemy.trait_id == "abyssal_undertow" and (enemy.hp / max(1, enemy.max_hp)) < 0.50:
                target_mode = "leech_prey"
            elif enemy.is_boss and enemy.trait_id == "solar_mirage":
                target_mode = "marksman"
            elif enemy.is_boss and enemy.trait_id == "venomous_maw":
                target_mode = "spread_venom"
            elif enemy.archetype == "marksman":
                target_mode = "marksman"
            elif enemy.archetype == "stalker":
                target_mode = "stalker_exec"
            else:
                target_mode = "standard"

            target, forced_taunt = select_hero_target(target_mode)
            if target is None:
                continue

            if rng.random() < target.dodge:
                push_event(
                    "dodge", enemy.enemy_id, target.class_id, 0,
                    f"{target.name} nimbly dodges {enemy.name}!", "DODGE!", "#56D4E0",
                    vfx=enemy.vfx,
                )
            else:
                pierce = 0.0
                shield_mult = 1.0
                dmg_mult = 1.0
                bonus_crit = 0.0
                attack_verb = "strikes"
                popup_prefix = ""

                if enemy.archetype == "marksman":
                    if forced_taunt:
                        # Taunt counterplay: Bodkin Shot pierces 40% DEF into Taunting Tank
                        pierce = 0.40
                        dmg_mult = 0.95
                        attack_verb = "fires a Bodkin Shot into taunting"
                        popup_prefix = "BODKIN "
                    elif target.shield == 0:
                        bonus_crit = 0.08
                        attack_verb = "snipes unshielded"
                elif enemy.archetype == "stalker" and not forced_taunt and (target.hp / max(1, target.max_hp)) < 0.40:
                    dmg_mult = 1.20
                    attack_verb = "pounces with Blood-Scent on wounded"
                    popup_prefix = "POUNCE! "
                elif enemy.archetype == "raider" and target.shield > 0:
                    shield_mult = 1.35
                    attack_verb = "sunders the shield of"
                    popup_prefix = "SUNDER "
                elif enemy.archetype == "sapper_breaker" and target.shield > 0:
                    shield_mult = 2.0
                    attack_verb = "shatters the shield of"
                    popup_prefix = "BREACH "
                elif enemy.is_boss and enemy.trait_id == "solar_mirage" and target.shield == 0:
                    bonus_crit = 0.06

                e_crit = rng.random() < min(0.65, enemy.crit + bonus_crit)
                raw = enemy.atk * atk_scale * dmg_mult * (1.55 if e_crit else 1.0) * rng.uniform(0.90, 1.10)
                dmg = _apply_damage_to_hero(target, raw, pierce_ratio=pierce, shield_mult=shield_mult)
                ko_tag = " [KO!]" if not target.alive else ""
                if e_crit:
                    lbl = f"{enemy.name} CRITS {target.name} for {dmg}{ko_tag}!" if attack_verb == "strikes" else f"{enemy.name} {attack_verb} {target.name} for CRIT {dmg}{ko_tag}!"
                    pop_str = f"{popup_prefix}CRIT -{dmg}" if popup_prefix else f"CRIT -{dmg}"
                else:
                    lbl = f"{enemy.name} {attack_verb} {target.name} for {dmg}{ko_tag}!"
                    pop_str = f"{popup_prefix}-{dmg}" if popup_prefix else f"-{dmg}"
                push_event(
                    "enemy_attack", enemy.enemy_id, target.class_id, dmg,
                    lbl, pop_str,
                    "#FF5A67" if (e_crit or popup_prefix) else "#E06C75",
                    is_crit=e_crit,
                    vfx=enemy.vfx,
                )
                maybe_phoenix_save([target])
                if enemy.is_boss and enemy.trait_id == "abyssal_undertow" and dmg > 0 and enemy.alive:
                    leech = max(5, round(dmg * 0.40))
                    enemy.hp = min(enemy.max_hp, enemy.hp + leech)
                    push_event(
                        "boss_trait", enemy.enemy_id, enemy.enemy_id, leech,
                        f"Abyssal Undertow heals {enemy.name} for +{leech}!",
                        f"+{leech} HP", "#56B6C2", vfx="boss_siphon",
                    )
                if enemy.is_boss and enemy.trait_id == "venomous_maw" and target.alive and not tonic_debuff_immune:
                    target.venom_on_self += 1
                maybe_party_thorns(enemy, target)

        if not living_heroes() or not living_enemies():
            break

        # 4. Bog Venom ticks on Heroes (unified event if multiple heroes poisoned!)
        hexed_heroes = [h for h in living_heroes() if h.venom_on_self > 0]
        if hexed_heroes:
            t_ids, t_pops = [], {}
            tot_vd = 0
            for h in hexed_heroes:
                vd = h.venom_on_self * 5
                _apply_damage_to_hero(h, vd, pierce_ratio=1.0)
                tot_vd += vd
                t_ids.append(h.class_id)
                t_pops[h.class_id] = f"-{vd} VENOM"
            h_desc = f"{len(hexed_heroes)} heroes" if len(hexed_heroes) > 1 else hexed_heroes[0].name
            src_e = living_enemies()[0].enemy_id if living_enemies() else enemies[0].enemy_id
            push_event(
                "dot", src_e, hexed_heroes[0].class_id, tot_vd,
                f"Bog Venom drains {h_desc} for {tot_vd} total!",
                t_pops[hexed_heroes[0].class_id], "#C9B063",
                vfx="venom_tick", targets=t_ids, target_popups=t_pops,
            )
            maybe_phoenix_save(hexed_heroes)

        # 4b. Cinder Burn ticks on Heroes (6 Fire dmg/stack)
        burning_heroes = [h for h in living_heroes() if h.burn_stacks > 0]
        if burning_heroes:
            t_ids, t_pops = [], {}
            tot_bd = 0
            for h in burning_heroes:
                bd = h.burn_stacks * 6
                _apply_damage_to_hero(h, bd, pierce_ratio=1.0)
                tot_bd += bd
                t_ids.append(h.class_id)
                t_pops[h.class_id] = f"-{bd} BURN"
            h_desc = f"{len(burning_heroes)} heroes" if len(burning_heroes) > 1 else burning_heroes[0].name
            src_e = living_enemies()[0].enemy_id if living_enemies() else enemies[0].enemy_id
            push_event(
                "dot", src_e, burning_heroes[0].class_id, tot_bd,
                f"Cinder Burn sears {h_desc} for {tot_bd} total!",
                t_pops[burning_heroes[0].class_id], "#FF8A4C",
                vfx="venom_tick", targets=t_ids, target_popups=t_pops,
            )
            maybe_phoenix_save(burning_heroes)

        # Decrement enemy & hero round debuffs
        for foe in enemies:
            if foe.marked_rounds > 0:
                foe.marked_rounds -= 1
            if foe.frenzy_rounds > 0:
                foe.frenzy_rounds -= 1
        for h in heroes:
            if h.anti_heal_rounds > 0:
                h.anti_heal_rounds -= 1
            if h.shattered_rounds > 0:
                h.shattered_rounds -= 1
            if h.weakened_rounds > 0:
                h.weakened_rounds -= 1

    victory = (not living_enemies()) and bool(living_heroes())

    # Post-battle Hero HP persistence: downed allies revive at 25% Max HP if the squad won!
    final_hero_hp: dict[str, int] = {}
    post_heal_flat = int(mods.get("post_skirmish_heal", 0.0)) if (victory and not is_boss) else 0
    post_heal_pct = float(mods.get("post_skirmish_heal_pct", 0.0)) if (victory and not is_boss) else 0.0
    for h in heroes:
        if victory:
            if is_boss:
                final_hero_hp[h.class_id] = h.max_hp  # Full celebration recovery after slaying Boss!
            elif h.hp <= 0:
                final_hero_hp[h.class_id] = max(1, round(h.max_hp * 0.25))
            else:
                pct_heal = round(h.max_hp * post_heal_pct)
                final_hero_hp[h.class_id] = min(h.max_hp, h.hp + post_heal_flat + pct_heal)
        else:
            final_hero_hp[h.class_id] = 0

    combat_summary = [
        {
            "class_id": h.class_id,
            "name": h.name,
            "short_name": h.name.split()[-1],
            "damage_dealt": h.damage_dealt,
            "healing_done": h.healing_done,
            "kills": h.kills,
            "damage_mitigated": h.damage_mitigated,
            "alive": h.alive,
        }
        for h in heroes
    ]

    active_tonics_info: list[dict[str, Any]] = []
    active_blessings_info: list[dict[str, Any]] = []
    equipped_relics_info: list[dict[str, Any]] = []
    if state.continent is not None:
        for tid in getattr(state.continent, "active_tonics", []) or []:
            tdef = WAR_TONICS.get(tid)
            if tdef is not None:
                active_tonics_info.append({
                    "id": tid,
                    "name": tdef.name,
                    "rarity": tdef.rarity,
                    "tags": list(tdef.stat_tags),
                    "description": tdef.description,
                })
        for bid in getattr(state.continent, "active_region_blessings", []) or []:
            bdef = REGION_BLESSINGS.get(bid)
            if bdef is not None:
                active_blessings_info.append({
                    "id": bid,
                    "name": bdef.name,
                    "rarity": bdef.rarity,
                    "tags": list(bdef.stat_tags),
                    "description": bdef.description,
                })
        temp_pol = getattr(state.continent, "temp_relic_polish", {}) or {}
        for rid in state.continent.expedition_relics:
            rdef = RELICS.get(rid)
            if rdef is None:
                continue
            tier = int(state.citadel.forged_relic_levels.get(rid, 0))
            pol = int(temp_pol.get(rid, 0))
            equipped_relics_info.append({
                "relic_id": rid,
                "name": rdef.name,
                "rarity": rdef.rarity,
                "tier": tier,
                "temp_polish": pol,
                "tags": [t for t, _ in format_relic_live_tags(rid, tier, temp_polish=pol)],
                "description": rdef.description,
            })

    return {
        "victory": victory,
        "is_boss": is_boss,
        "enemy_name": enemy_name,
        "encounter_label": encounter_label or trait_name,
        "biome_id": biome_id,
        "trait_name": trait_name,
        "initial_heroes": initial_heroes,
        "initial_enemies": initial_enemies,
        "initial_enemy": initial_enemies[0],  # Backward compatibility
        "events": events,
        "combat_summary": combat_summary,
        "final_hero_hp": final_hero_hp,
        "enemy_hp_remaining": sum(e.hp for e in enemies),
        "rounds": rounds_elapsed,
        "tonics_used": tonics_used,
        "active_tonics_info": active_tonics_info,
        "active_blessings_info": active_blessings_info,
        "equipped_relics_info": equipped_relics_info,
    }
