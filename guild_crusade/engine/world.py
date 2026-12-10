"""World generation, FSRS calibration, Auto-Battle integration, Guided Escalation & Mythic Heirlooms."""

from __future__ import annotations

import math
import random
import time
from typing import Any, Optional

from .combat import build_encounter_enemies, run_auto_battle
from .stats import compute_hero_stats
from .content import (
    CARAVAN_TRADES,
    CITADEL_DISTRICTS,
    CITADEL_EXCHANGE_RATE,
    CONTINENT_NAMES,
    CORE_STARTER_IDS,
    ENEMY_ARCHETYPES,
    EXPEDITION_SCROLLS,
    FORGEMASTER_POLISHES,
    GREAT_WONDERS,
    GUILD_CLASSES,
    HERO_MAX_RANK,
    MAX_ACTIVE_REGION_BLESSINGS,
    MAX_ACTIVE_TONICS,
    MAX_EXPEDITION_RELICS,
    MAX_OUTPOST_PURCHASES,
    MAX_RELIC_FORGE_TIER,
    MAX_WHEEL_BANISHES,
    MONUMENT_NAMES,
    REGION_BLESSINGS,
    RELIC_DISMANTLE_INSIGHT,
    RELIC_DISMANTLE_SALVAGE,
    RELICS,
    SHRINE_EVENTS,
    WAR_TONICS,
    WHEEL_BANISH_BASE_GOLD,
    WHEEL_BANISH_REFUND_INSIGHT,
    WHEEL_BANISH_REFUND_SALVAGE,
    aggregate_party_and_citadel_mods,
    compute_party_combat_rating,
    district_upgrade_cost,
    effect_convert_payout,
    eternal_spire_cost,
    get_biome_for_region,
    hero_promotion_cost,
    relic_dismantle_payout,
    relic_temper_cost,
    resolve_foundation_tier,
)
from .economy import (
    compute_card_rewards,
    get_flow_tier,
    update_flow_on_answer,
)
from .loot import (
    BATTLE_EXCLUSIVE_MYTHIC_TONIC_CHANCE,
    CONVOY_CONTRABAND_RARITY_WEIGHTS,
    CONVOY_CONTRABAND_SPAWN_CHANCE,
    CONVOY_SLOT_RARITY_WEIGHTS,
    EFFECT_CATEGORY_WEIGHTS,
    PITY_TRACKS,
    SHRINE_CRATE_RARITY_WEIGHTS,
    SHRINE_SLOT_RARITY_WEIGHTS,
    SKIRMISH_COMMON_TONIC_CHANCE,
    ULTRA_MYTHIC_SOURCES,
    advance_pity,
    effective_pity_chance,
    get_pity,
    pick_tiered_effect_or_scroll,
    reset_pity,
    roll_pity_drop,
)
from .map_gen import (
    NODE_TITLES,
    REGION_COLUMNS,
    REGION_ROWS,
    REGIONS_PER_CONTINENT,
    compute_boss_stats as _compute_boss_stats,
    compute_skirmish_stats as _compute_skirmish_stats,
    generate_region_map,
)
from .models import (
    AddonConfig,
    CampaignState,
    CollectionCalibration,
    CometEncounter,
    ContinentMonument,
    ContinentState,
    DeckProfile,
    FlowState,
    LegacyStats,
    MapNode,
    PreAnswerSnapshot,
    RegionMap,
    ResourceBundle,
    TurnLedger,
    default_combat_records,
)

SKIRMISH_ENEMY_NAMES: dict[str, tuple[str, ...]] = {
    "ashen_steppe": ("Cinder Stalkers", "Ash-Blade Raiders", "Charred Marauders"),
    "sunken_archives": ("Tide-Drowned Cultists", "Abyssal Marauders", "Ink-Wraith Pack"),
    "ironreach_peaks": ("Frost-Iron Bandits", "Crag Reavers", "Storm-Forged Automaton"),
    "verdant_bastion": ("Briar-Thorn Stalkers", "Canopy Ambushers", "Root-Bound Watchers"),
    "obsidian_spire": ("Eclipse Zealots", "Basalt Sentries", "Void-Sworn Knights"),
    "amber_dunes": ("Dune-Glass Raiders", "Sunscarred Nomads", "Sand-Wraith Jackals"),
    "frostveil_tundra": ("Rime-Fang Pack", "Glacier Marauders", "Boreal Revenants"),
    "gilded_marsh": ("Bog-Lantern Stalkers", "Mire-Scale Brood", "Tarnished Marauders"),
}


def evaluate_deck_world_archetype(
    profile: DeckProfile,
    base_calibration: Optional[CollectionCalibration] = None,
) -> tuple[DeckProfile, CollectionCalibration]:
    """Derive Continent I world archetype, Boss scaling, and FSRS-personalized calibration."""
    cal = base_calibration or CollectionCalibration()

    if not profile.has_history or profile.total_historical_reviews < 50:
        profile.world_archetype = "uncharted_frontier"
        profile.world_archetype_title = "Uncharted Frontier"
        profile.world_archetype_summary = (
            "No deck history detected — starting on a balanced Uncharted baseline. "
            "Your world will automatically calibrate to your FSRS difficulty after 200 live reviews."
        )
        profile.boss_intensity_mult = 0.92
        profile.difficulty_yield_mult = 1.0
        personalized = CollectionCalibration(
            nemesis_min_difficulty=8.4,
            nemesis_min_lapses=4,
            titan_min_overdue_days=45,
            relic_min_ivl_days=365,
            top_due_subdecks=cal.top_due_subdecks,
        )
        return profile, personalized

    mean_d = max(1.0, min(10.0, profile.mean_fsrs_difficulty))
    p99_d = max(7.2, min(9.6, profile.p99_fsrs_difficulty if profile.has_fsrs_data else 8.6))
    diff_offset = max(-0.10, min(0.25, (mean_d - 5.2) * 0.05))
    yield_bonus = max(0.0, min(0.25, (mean_d - 5.0) * 0.05))

    if profile.overdue_backlog_count >= 400:
        profile.world_archetype = "backlog_siege"
        profile.world_archetype_title = "The Great Reclamation Siege"
        profile.world_archetype_summary = (
            f"{profile.overdue_backlog_count:,} overdue cards detected (Mean D {mean_d:.1f}). "
            f"Backlog cards fuel rich Salvage yields across a fierce reclamation frontier."
        )
        profile.boss_intensity_mult = round(1.0 + diff_offset, 3)
        profile.difficulty_yield_mult = round(1.0 + yield_bonus, 3)
    elif mean_d >= 6.4:
        profile.world_archetype = "iron_crucible"
        profile.world_archetype_title = "The Iron Crucible"
        profile.world_archetype_summary = (
            f"High algorithmic difficulty detected (Mean FSRS D {mean_d:.1f}). "
            f"Enemies hit harder, and every review grants +{int(round((yield_bonus + 0.06) * 100))}% bonus Grit & Insight."
        )
        profile.boss_intensity_mult = round(1.06 + diff_offset, 3)
        profile.difficulty_yield_mult = round(1.06 + yield_bonus, 3)
    else:
        profile.world_archetype = "veteran_archive"
        profile.world_archetype_title = "The Elder Archive"
        profile.world_archetype_summary = (
            f"{profile.total_historical_reviews:,} historical reviews & {int(profile.median_stability_days)}d median stability. "
            f"Calibrated for enduring multi-year mastery and Ancient Relic encounters."
        )
        profile.boss_intensity_mult = round(1.0 + diff_offset * 0.7, 3)
        profile.difficulty_yield_mult = round(1.0 + yield_bonus, 3)

    personalized = CollectionCalibration(
        nemesis_min_difficulty=round(p99_d, 2),
        nemesis_min_lapses=cal.nemesis_min_lapses,
        titan_min_overdue_days=cal.titan_min_overdue_days,
        relic_min_ivl_days=cal.relic_min_ivl_days,
        top_due_subdecks=cal.top_due_subdecks,
    )
    return profile, personalized


def evaluate_next_continent_difficulty(state: CampaignState, prev_continent: ContinentState) -> tuple[float, str]:
    """Guided Escalation Curve between Continents.

    Evaluates permanent Party Combat Rating (excluding temporary Expedition Relics from the
    completed Continent) using a power-matched curve so enemy HP & ATK scale fairly with
    persistent Hero/Citadel growth:
    - Regions 1-2 of Continent N+1 reward your permanent investments,
    - Regions 4-5 ramp ~15-20% ahead, demanding new promotions, Citadel tiers, and Relics.
    """
    perm_rating = compute_party_combat_rating(state, include_expedition_relics=False)
    baseline_r1_rating = 384.0  # Fresh Rank-1 3-hero starter squad permanent rating
    ratio = max(0.75, perm_rating / baseline_r1_rating)

    # Enemy combat threat grows ~scale^1.45-1.60 as HP, ATK, and DEF scale together;
    # 0.78 exponent keeps Continent 2-6 Regions 4-5 challenging without over-walling late Continents
    power_matched_scale = ratio ** 0.78

    resets = prev_continent.resets_in_continent
    prev_scale = max(0.90, prev_continent.difficulty_scale)
    prev_num = int(prev_continent.number)

    # Smooth early ramp + firmer late-continent step so C2-C4 avoid a harsh shock wall while C6+ keep tension
    perf_factor = 1.16 if resets == 0 else (1.06 if resets == 1 else 0.96)
    if prev_num >= 6:
        min_step = 1.14 if resets == 0 else (1.07 if resets == 1 else 1.03)
    else:
        min_step = 1.10 if resets == 0 else (1.06 if resets == 1 else 1.03)

    raw_target = max(prev_scale * min_step, power_matched_scale * perf_factor)
    ceiling_mult = 1.24 if resets == 0 else (1.18 if resets == 1 else 1.12)
    ceiling_scale = max(prev_scale * min_step, power_matched_scale * ceiling_mult)
    target_scale = min(raw_target, ceiling_scale)

    # Cap single-continent shock jump with reset-aware breathing room (2.75/2.45/2.20x C1->C2, 1.42/1.32/1.24x C2+)
    if prev_num == 1:
        max_jump = 2.75 if resets == 0 else (2.45 if resets == 1 else 2.20)
    else:
        max_jump = 1.42 if resets == 0 else (1.32 if resets == 1 else 1.24)
    target_scale = min(target_scale, prev_scale * max_jump)

    next_scale = round(max(0.95, target_scale), 3)

    clean_note = (
        "Clean sweep — escalation heightened"
        if resets == 0
        else (f"{resets} Region reset(s) — escalation tempered" if resets >= 2 else "Balanced escalation")
    )
    note = (
        f"Permanent Party Power {int(perm_rating)} evaluated vs. Continent {prev_continent.number} "
        f"({clean_note}) → Continent {prev_continent.number + 1} Scale {next_scale:.2f}×."
    )
    return next_scale, note


def should_track_snapshot(state: CampaignState, snapshot: PreAnswerSnapshot) -> bool:
    dp = state.citadel.deck_profile
    if not dp.restrict_live_tracking or not dp.selected_deck_ids:
        return True
    allowed = set(dp.selected_deck_ids)
    return snapshot.deck_id in allowed or snapshot.home_deck_id in allowed


def sync_hero_hp_map(state: CampaignState, full_heal: bool = False) -> None:
    """Keep individual Hero HP values in sync with live Max HP and update aggregate party_hp.

    Persists wounded HP across ALL heroes in the roster so benching/swapping heroes mid-Region
    never grants a free heal.
    """
    if state.continent is None:
        return
    cont = state.continent
    existing_map = dict(cont.hero_hp)
    new_map: dict[str, int] = {}

    tracked_ids: list[str] = []
    for cid in list(state.citadel.unlocked_classes) + list(state.citadel.active_party) + list(existing_map.keys()):
        if cid in GUILD_CLASSES and cid not in tracked_ids:
            tracked_ids.append(cid)

    for cid in tracked_ids:
        max_hp = compute_hero_stats(state, cid).final["max_hp"]
        if full_heal or cid not in existing_map:
            cur = max_hp
        else:
            cur = max(1, min(max_hp, int(existing_map[cid])))
        new_map[cid] = cur

    total_hp = 0
    total_max = 0
    for cid in state.citadel.active_party[:3]:
        if cid not in GUILD_CLASSES:
            continue
        max_hp = compute_hero_stats(state, cid).final["max_hp"]
        total_hp += new_map.get(cid, max_hp)
        total_max += max_hp

    cont.hero_hp = new_map
    cont.party_hp = total_hp
    cont.party_max_hp = max(1, total_max)


def heal_all_heroes_pct(state: CampaignState, pct: float) -> int:
    """Heal every active Hero by `pct`% of their individual Max HP; returns total HP restored."""
    if state.continent is None:
        return 0
    sync_hero_hp_map(state)
    restored = 0
    for cid in state.citadel.active_party[:3]:
        if cid not in GUILD_CLASSES:
            continue
        max_hp = compute_hero_stats(state, cid).final["max_hp"]
        before = state.continent.hero_hp.get(cid, max_hp)
        after = min(max_hp, before + max(1, round(max_hp * (pct / 100.0))))
        state.continent.hero_hp[cid] = after
        restored += after - before
    sync_hero_hp_map(state)
    return restored


def damage_all_heroes_pct(state: CampaignState, pct: float) -> int:
    """Reduce each active Hero's HP by `pct`% of Max HP (min 1 HP left per hero)."""
    if state.continent is None:
        return 0
    sync_hero_hp_map(state)
    lost = 0
    for cid in state.citadel.active_party[:3]:
        if cid not in GUILD_CLASSES:
            continue
        max_hp = compute_hero_stats(state, cid).final["max_hp"]
        before = state.continent.hero_hp.get(cid, max_hp)
        delta = max(1, round(max_hp * (pct / 100.0)))
        after = max(1, before - delta)
        state.continent.hero_hp[cid] = after
        lost += before - after
    sync_hero_hp_map(state)
    return lost


def compute_party_max_hp(state: CampaignState) -> int:
    total = 0
    for cid in state.citadel.active_party[:3]:
        if cid in GUILD_CLASSES:
            total += compute_hero_stats(state, cid).final["max_hp"]
    return max(100, total)


def sync_party_max_hp(state: CampaignState) -> None:
    sync_hero_hp_map(state, full_heal=False)


def compute_turn_target(base_cards: int, dynamic_stride: bool, next_node_kind: str = "skirmish") -> int:
    base = max(10, min(300, int(base_cards)))
    if not dynamic_stride:
        return base
    if next_node_kind in ("boss", "elite"):
        return max(15, round(base * 1.4))
    if next_node_kind in ("outpost", "convoy", "cavern", "ruins"):
        return max(10, round(base * 0.75))
    return base


def create_continent(
    continent_number: int,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
    deck_profile: Optional[DeckProfile] = None,
    difficulty_scale: float = 1.0,
    difficulty_eval_note: str = "",
) -> ContinentState:
    seed = 1000 + continent_number * 7919
    if continent_number == 1 and deck_profile is not None and deck_profile.world_archetype_title:
        continent_name = deck_profile.world_archetype_title
    else:
        name_idx = (continent_number - 1) % len(CONTINENT_NAMES)
        cycle = (continent_number - 1) // len(CONTINENT_NAMES)
        base_name = CONTINENT_NAMES[name_idx]
        continent_name = (
            f"{base_name} {['', 'II', 'III', 'IV', 'V', 'VI'][min(cycle, 5)]}".strip()
            if cycle > 0
            else base_name
        )

    boss_mult = deck_profile.boss_intensity_mult if deck_profile is not None else 1.0
    subdeck = _pick_subdeck_name(0, config, calibration)
    region = generate_region_map(
        continent_number=continent_number,
        region_index=0,
        seed=seed,
        ascension=max(0, continent_number - 1),
        boss_intensity_mult=boss_mult,
        difficulty_scale=difficulty_scale,
        subdeck_name=subdeck,
    )
    return ContinentState(
        number=continent_number,
        name=continent_name,
        seed=seed,
        ascension=max(0, continent_number - 1),
        region_index=0,
        total_regions=REGIONS_PER_CONTINENT,
        region=region,
        difficulty_scale=difficulty_scale,
        difficulty_eval_note=difficulty_eval_note,
    )


def _pick_subdeck_name(
    region_index: int,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration],
) -> Optional[str]:
    if not config.use_subdeck_region_names or calibration is None or not calibration.top_due_subdecks:
        return None
    raw = calibration.top_due_subdecks[region_index % len(calibration.top_due_subdecks)]
    leaf = raw.split("::")[-1].strip()
    return leaf[:24] if leaf else None


def ensure_campaign_initialized(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> None:
    if state.continent is None:
        state.continent = create_continent(1, config, calibration, state.citadel.deck_profile)
        sync_hero_hp_map(state, full_heal=True)
    else:
        sync_hero_hp_map(state, full_heal=False)
    if state.current_turn_target < 10:
        state.current_turn_target = config.cards_per_turn


def apply_legacy_foundation(state: CampaignState, legacy: LegacyStats, force: bool = False) -> bool:
    if state.citadel.legacy_imported and not force:
        return False
    tier, title = resolve_foundation_tier(legacy.total_reviews)
    was_imported = state.citadel.legacy_imported
    state.citadel.legacy_imported = True
    state.citadel.legacy_reviews = max(0, int(legacy.total_reviews))
    state.citadel.legacy_foundation_tier = tier
    state.citadel.legacy_foundation_title = title
    if tier > 0 and not was_imported:
        state.resources.add(
            ResourceBundle(gold=25.0 * tier, grit=15.0 * tier, insight=20.0 * tier, salvage=20.0 * tier)
        )
    return True


def initialize_campaign_from_wizard(
    state: CampaignState,
    guild_name: str,
    starter_party: list[str],
    deck_profile: DeckProfile,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
    reset_progress: bool = False,
) -> CollectionCalibration:
    valid_starters = [cid for cid in starter_party if cid in CORE_STARTER_IDS][:3]
    if len(valid_starters) < 3:
        for fallback in CORE_STARTER_IDS:
            if fallback not in valid_starters:
                valid_starters.append(fallback)
            if len(valid_starters) == 3:
                break

    calibrated_profile, personalized_cal = evaluate_deck_world_archetype(deck_profile, calibration)

    if reset_progress:
        state.resources = ResourceBundle()
        state.flow = FlowState()
        state.banked_turns = 0
        state.cards_toward_next_turn = 0
        state.pending_ledgers = []
        state.active_ledger = TurnLedger()
        state.active_node_offer = None
        state.monuments = []
        state.total_cards_reviewed = 0
        state.total_overdue_cleared = 0
        state.total_turns_resolved = 0
        state.total_bosses_slain = 0
        state.total_region_resets = 0
        state.cards_since_last_comet = 999
        state.total_comets_triggered = 0
        state.free_shop_rerolls = 0
        state.combat_records = default_combat_records()
        state.citadel.legacy_imported = False
        state.citadel.legacy_reviews = 0
        state.citadel.legacy_foundation_tier = 0
        state.citadel.districts = {k: 1 for k in CITADEL_DISTRICTS}
        state.citadel.wonders_progress = {}
        state.citadel.completed_wonders = []
        state.citadel.eternal_spire_tier = 0
        state.citadel.discovered_relics = []
        state.citadel.forged_relic_levels = {}
        state.citadel.unlocked_weapons = []
        state.citadel.awakened_skills = []
        state.citadel.heirloom_pity = 0
        state.citadel.unlocked_classes = list(valid_starters)
        state.citadel.class_ranks = {cid: 1 for cid in valid_starters}
    else:
        for cid in valid_starters:
            if cid not in state.citadel.unlocked_classes:
                state.citadel.unlocked_classes.append(cid)
            state.citadel.class_ranks.setdefault(cid, 1)

    state.citadel.guild_name = guild_name.strip() or "The Wayfarer's Guild"
    state.citadel.active_party = list(valid_starters)
    state.citadel.deck_profile = calibrated_profile
    state.citadel.setup_completed = True
    state.current_turn_target = config.cards_per_turn

    apply_legacy_foundation(
        state, LegacyStats(total_reviews=calibrated_profile.total_historical_reviews), force=True
    )

    if reset_progress or state.continent is None or state.continent.turns_in_continent == 0:
        state.continent = create_continent(1, config, personalized_cal, calibrated_profile)
        sync_hero_hp_map(state, full_heal=True)
    else:
        sync_hero_hp_map(state, full_heal=False)

    return personalized_cal


def adjust_cards_per_turn(state: CampaignState, new_cards_per_turn: int, dynamic_stride: bool = False) -> int:
    target = compute_turn_target(new_cards_per_turn, dynamic_stride)
    state.current_turn_target = target
    newly_banked = 0
    while state.cards_toward_next_turn >= state.current_turn_target:
        state.cards_toward_next_turn -= state.current_turn_target
        _bank_current_ledger(state)
        newly_banked += 1
    return newly_banked


def _bank_current_ledger(state: CampaignState) -> None:
    state.banked_turns += 1
    state.pending_ledgers.append(state.active_ledger)
    if state.flow.value >= 55.0:
        state.free_shop_rerolls = min(5, state.free_shop_rerolls + 1)
    state.active_ledger = TurnLedger()


def process_card_answer(
    state: CampaignState,
    snapshot: PreAnswerSnapshot,
    rating: str,
    elapsed_sec: float,
    now_ts: float,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
    active_comet: Optional[CometEncounter] = None,
) -> dict[str, Any]:
    ensure_campaign_initialized(state, config, calibration)
    if not should_track_snapshot(state, snapshot):
        tier_name, flow_mult, tier_color = get_flow_tier(state.flow.value)
        return {
            "tracked": False,
            "rating": rating,
            "flow_value": state.flow.value,
            "flow_delta": 0.0,
            "flow_tier": tier_name,
            "flow_mult": flow_mult,
            "flow_color": tier_color,
            "turn_banked": False,
            "banked_turns": state.banked_turns,
            "cards_toward_next_turn": state.cards_toward_next_turn,
            "current_turn_target": state.current_turn_target,
        }

    mods = aggregate_party_and_citadel_mods(state)
    updated_flow, flow_delta = update_flow_on_answer(
        state.flow, rating=rating, elapsed_sec=elapsed_sec, now_ts=now_ts,
        flow_gain_bonus=mods.get("flow_gain_bonus", 0.0),
    )
    state.flow = updated_flow

    rewards, difficulty = compute_card_rewards(
        snapshot=snapshot, rating=rating, flow_value=state.flow.value, elapsed_sec=elapsed_sec, mods=mods
    )

    if active_comet is not None and active_comet.card_id == snapshot.card_id:
        rewards.salvage += active_comet.bonus_salvage
        rewards.insight += active_comet.bonus_insight
        state.active_ledger.comet_titles.append(active_comet.title)

    state.resources.add(rewards)
    state.total_cards_reviewed += 1
    state.cards_since_last_comet += 1
    if state.continent is not None:
        state.continent.cards_in_continent += 1

    overdue_days = max(0, snapshot.overdue_days) if snapshot.queue == 2 else 0
    if overdue_days > 0:
        state.total_overdue_cleared += 1
        state.active_ledger.overdue_cards += 1
        state.active_ledger.total_overdue_days += overdue_days
        if state.continent is not None:
            state.continent.overdue_in_continent += 1

    ledger = state.active_ledger
    ledger.cards_reviewed += 1
    if rating == "again":
        ledger.again_count += 1
    elif rating == "hard":
        ledger.hard_count += 1
    elif rating == "easy":
        ledger.easy_count += 1
    else:
        ledger.good_count += 1
    ledger.difficulty_sum += difficulty
    ledger.flow_sum += state.flow.value
    ledger.resources.add(rewards)

    state.cards_toward_next_turn += 1
    turn_banked = False
    if state.cards_toward_next_turn >= state.current_turn_target:
        state.cards_toward_next_turn -= state.current_turn_target
        _bank_current_ledger(state)
        turn_banked = True
        next_kind = _peek_next_node_kind(state)
        state.current_turn_target = compute_turn_target(
            config.cards_per_turn, config.dynamic_stride, next_kind
        )

    tier_name, flow_mult, tier_color = get_flow_tier(state.flow.value)
    return {
        "tracked": True,
        "rating": rating,
        "difficulty": difficulty,
        "overdue_days": overdue_days,
        "rewards": rewards,
        "flow_value": state.flow.value,
        "flow_delta": flow_delta,
        "flow_tier": tier_name,
        "flow_mult": flow_mult,
        "flow_color": tier_color,
        "turn_banked": turn_banked,
        "banked_turns": state.banked_turns,
        "cards_toward_next_turn": state.cards_toward_next_turn,
        "current_turn_target": state.current_turn_target,
    }


def _peek_next_node_kind(state: CampaignState) -> str:
    if state.continent is None:
        return "skirmish"
    reachable = get_reachable_nodes(state.continent.region)
    return reachable[0].kind if len(reachable) == 1 else "skirmish"


def get_reachable_nodes(region: RegionMap) -> list[MapNode]:
    current = region.nodes.get(region.current_node_id)
    if current is None:
        return []
    if current.kind == "boss" and not current.cleared:
        return [current]
    return [region.nodes[nid] for nid in current.next_ids if nid in region.nodes]


# --- Unified Loot Tables & Thematic Affinities (core weights live in engine/loot.py) ---

SHRINE_THEMATIC_AFFINITIES: dict[str, tuple[str, ...]] = {
    "wandering_smith": ("heal", "boss_ward", "atk_crit"),
    "obsidian_obelisk": ("rare_box", "skill_burst", "economy"),
    "merchant_caravan": ("heal", "economy", "rare_box"),
    "echoing_vault": ("heal", "boss_ward", "shield"),
    "sunken_archive": ("economy", "skill_burst"),
    "watchtower_cache": ("boss_ward", "shield"),
}
SHRINE_FIXED_CHOICE_FAMILIES: dict[str, str] = {
    "decode_scrolls": "economy",
    "salvage_brass": "economy",
    "harvest_dust": "economy",
    "light_beacon": "economy",
    "rest_hearth": "heal",
    "escort_free": "heal",
    "amber_pedestal": "heal",
    "pay_temper": "boss_ward",
    "study_charts": "boss_ward",
    "iron_pedestal": "boss_ward",
    "blood_oath": "rare_box",
    "buy_crate": "rare_box",
}

_RES_LABELS: dict[str, str] = {
    "gold": "Gold",
    "grit": "Grit",
    "insight": "Insight",
    "salvage": "Salvage",
}


def _roll_variance(rng: random.Random) -> tuple[float, bool]:
    """Deterministic ±10% organic variance for fixed resource rewards; top quartile (+6%..+10%) is a Rich Haul."""
    mult = round(rng.uniform(0.90, 1.10), 4)
    return mult, (mult >= 1.06)


def _variance_pct(mult: float) -> int:
    """Convert a variance multiplier (e.g. 1.083) to a signed integer percent (e.g. +8)."""
    return int(round((mult - 1.0) * 100.0))


def _scale_reward_dict(
    base_rewards: dict[str, int | float],
    scale: float,
    variance_mult: float,
) -> dict[str, int]:
    out: dict[str, int] = {}
    for res, amt in base_rewards.items():
        val = float(amt)
        if val <= 0:
            continue
        out[res] = max(5, round(val * scale * variance_mult))
    return out


def _format_reward_tags(rewards: dict[str, int]) -> list[str]:
    return [f"+{int(amt)} {_RES_LABELS.get(res, res.title())}" for res, amt in rewards.items() if int(amt) > 0]


def _parse_effect_action(action_id: str) -> tuple[str, Optional[str], bool]:
    """Split '<base>', '<base>:replace:<old_id>', or '<base>:convert'."""
    if ":replace:" in action_id:
        base, old_id = action_id.split(":replace:", 1)
        return base, old_id, False
    if action_id.endswith(":convert"):
        return action_id[: -len(":convert")], None, True
    return action_id, None, False


def _apply_tonic_or_blessing(
    state: CampaignState,
    category: str,
    effect_id: str,
    replace_id: Optional[str] = None,
    convert: bool = False,
) -> tuple[bool, str]:
    """Equip a War Tonic or Region Blessing with explicit Slot 1/2 replacement or Gold+Salvage conversion."""
    if state.continent is None:
        return False, "No active Continent."
    is_tonic = category == "tonic"
    catalog = WAR_TONICS if is_tonic else REGION_BLESSINGS
    defn = catalog.get(effect_id)
    if defn is None:
        return False, "Unknown War Tonic." if is_tonic else "Unknown Region Blessing."

    if convert:
        g_pay, s_pay = effect_convert_payout(defn.rarity)
        state.resources.add(ResourceBundle(gold=float(g_pay), salvage=float(s_pay)))
        return True, f"Converted {defn.name} into +{g_pay} Gold & +{s_pay} Salvage!"

    active = state.continent.active_tonics if is_tonic else state.continent.active_region_blessings
    cap = MAX_ACTIVE_TONICS if is_tonic else MAX_ACTIVE_REGION_BLESSINGS
    scope_txt = "for Next Battle" if is_tonic else "for This Region"
    verb_txt = "Readied" if is_tonic else "Activated"

    if effect_id in active:
        return False, f"{defn.name} is already active {scope_txt.lower()}."

    replaced_note = ""
    if len(active) >= cap:
        if replace_id is not None:
            if replace_id not in active:
                return False, "Selected active slot is no longer equipped."
            idx = active.index(replace_id)
            old_name = catalog[replace_id].name if replace_id in catalog else replace_id
            active[idx] = effect_id
            replaced_note = f" (replaced {old_name})"
        else:
            old_id = active.pop(0)
            old_name = catalog[old_id].name if old_id in catalog else old_id
            active.append(effect_id)
            replaced_note = f" (replaced {old_name})"
    else:
        active.append(effect_id)

    if not is_tonic:
        sync_hero_hp_map(state)
    return True, f"{verb_txt} {defn.name} {scope_txt}{replaced_note}!"


def _peek_ultra_rare_heirloom(state: CampaignState, rng: random.Random) -> Optional[dict[str, str]]:
    """Deterministically preview 1 unlockable Mythic Hero Weapon or Skill Awakening without mutating state."""
    cit = state.citadel

    def _candidates(class_pool: list[str]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for cid in class_pool:
            if cid not in GUILD_CLASSES:
                continue
            if cid not in cit.unlocked_weapons:
                out.append(("weapon", cid))
            if cid not in cit.awakened_skills:
                out.append(("awakening", cid))
        return out

    pool = _candidates(list(cit.active_party))
    if not pool:
        pool = _candidates(list(cit.unlocked_classes))
    if not pool:
        pool = _candidates(list(GUILD_CLASSES.keys()))
    if not pool:
        return None

    kind, cid = rng.choice(pool)
    cdef = GUILD_CLASSES[cid]
    if kind == "weapon":
        return {
            "kind": "weapon",
            "class_id": cid,
            "hero_name": cdef.name,
            "title": f"Mythic Weapon: {cdef.mythic_weapon_name}",
            "detail": cdef.mythic_weapon_desc,
        }
    return {
        "kind": "awakening",
        "class_id": cid,
        "hero_name": cdef.name,
        "title": f"Skill Awakening: {cdef.awakened_skill_name}",
        "detail": cdef.awakened_skill_desc,
    }


def _consume_single_battle_tonics(state: CampaignState) -> None:
    """Clear standard 1-battle War Tonics after a Skirmish while keeping Region-long Mythic Elixirs."""
    if state.continent is None:
        return
    state.continent.active_tonics = [
        tid
        for tid in state.continent.active_tonics
        if (tid in WAR_TONICS and WAR_TONICS[tid].persists_region)
    ]


def _apply_expedition_scroll(state: CampaignState, scroll_id: str) -> tuple[bool, str]:
    """Immediately execute a non-Tonic Expedition Scroll or Tactical Kit."""
    if state.continent is None:
        return False, "No active Continent."
    sdef = EXPEDITION_SCROLLS.get(scroll_id)
    if sdef is None:
        return False, "Unknown Expedition Scroll."

    notes: list[str] = []
    if sdef.heal_lowest_hero_pct > 0:
        sync_hero_hp_map(state)
        best_cid = ""
        best_ratio = 2.0
        best_max = 100
        for cid in state.citadel.active_party[:3]:
            if cid not in GUILD_CLASSES:
                continue
            mhp = max(1, int(compute_hero_stats(state, cid).final["max_hp"]))
            chp = int(state.continent.hero_hp.get(cid, mhp))
            ratio = chp / float(mhp)
            if ratio < best_ratio:
                best_ratio = ratio
                best_cid = cid
                best_max = mhp
        if best_cid:
            cur = int(state.continent.hero_hp.get(best_cid, best_max))
            gain = max(10, round(best_max * (sdef.heal_lowest_hero_pct / 100.0)))
            new_hp = min(best_max, cur + gain)
            actual = max(0, new_hp - cur)
            state.continent.hero_hp[best_cid] = new_hp
            sync_hero_hp_map(state)
            hname = GUILD_CLASSES[best_cid].name
            notes.append(f"restored +{actual} HP to {hname}")

    if sdef.free_rerolls > 0:
        state.free_shop_rerolls += int(sdef.free_rerolls)
        notes.append(f"+{int(sdef.free_rerolls)} Free Outpost Reroll")

    if sdef.bonus_insight > 0:
        scale = 1.0 + 0.12 * state.continent.ascension
        ins_amt = max(15, round(sdef.bonus_insight * scale))
        state.resources.insight += float(ins_amt)
        notes.append(f"+{ins_amt} Insight")

    if sdef.boss_damage_pct > 0.0:
        bnote = _damage_region_boss(state, float(sdef.boss_damage_pct)).strip()
        if bnote:
            notes.append(bnote)

    if sdef.temp_polish_best_relic > 0:
        rar_rank = {"common": 0, "uncommon": 1, "rare": 2, "mythic": 3}
        eq = [r for r in state.continent.expedition_relics if r in RELICS]
        if eq:
            eq.sort(
                key=lambda r: (
                    -rar_rank.get(RELICS[r].rarity, 0),
                    int(state.continent.temp_relic_polish.get(r, 0)),
                )
            )
            best_r = eq[0]
            state.continent.temp_relic_polish[best_r] = (
                int(state.continent.temp_relic_polish.get(best_r, 0)) + int(sdef.temp_polish_best_relic)
            )
            sync_hero_hp_map(state)
            notes.append(f"polished {RELICS[best_r].name} (+{sdef.temp_polish_best_relic} Temp Tier)")
        elif sdef.fallback_salvage > 0:
            sal_amt = max(25, round(sdef.fallback_salvage * (1.0 + 0.12 * state.continent.ascension)))
            state.resources.salvage += float(sal_amt)
            notes.append(f"+{sal_amt} Salvage (no Relics equipped)")

    detail = ", ".join(notes) if notes else "effect applied"
    return True, f"Used {sdef.name}: {detail}!"


def _unlock_heirloom_record(state: CampaignState, heirloom: dict[str, str]) -> None:
    """Apply a previously rolled Ultra-Mythic Hero Heirloom unlock to Citadel state."""
    cit = state.citadel
    cid = str(heirloom.get("class_id", ""))
    kind = str(heirloom.get("kind", ""))
    if cid not in GUILD_CLASSES:
        return
    reset_pity(cit, "ultra_mythic")
    if kind == "weapon":
        if cid not in cit.unlocked_weapons:
            cit.unlocked_weapons.append(cid)
        sync_hero_hp_map(state)
    elif kind == "awakening":
        if cid not in cit.awakened_skills:
            cit.awakened_skills.append(cid)


def grant_ultra_rare_heirloom(state: CampaignState, rng: Optional[random.Random] = None) -> Optional[dict[str, str]]:
    """Unlock 1 permanent Mythic Hero Weapon or Skill Awakening, preferring active/unlocked heroes."""
    r = rng or random.Random(int(time.time() * 1000) ^ state.total_bosses_slain)
    heirloom = _peek_ultra_rare_heirloom(state, r)
    if heirloom is None:
        return None
    _unlock_heirloom_record(state, heirloom)
    return heirloom


def roll_convoy_contraband_crate(
    state: CampaignState,
    rng_seed: int,
    force_spawn: bool = False,
) -> Optional[dict[str, Any]]:
    """Roll for the rare Imperial Contraband Jackpot Crate on Supply Convoys using unified pity tracks.

    Spawns at 5% base chance with `contraband_jackpot` soft/hard pity protection (soft 12 / hard 18 Convoys).
    When spawned, advances the shared `ultra_mythic` pity track (+2.5 pts) and evaluates Ultra-Mythic odds.
    """
    rng = random.Random(rng_seed ^ 0xC0470B)
    if not force_spawn:
        spawned = roll_pity_drop(
            state.citadel,
            "contraband_jackpot",
            CONVOY_CONTRABAND_SPAWN_CHANCE,
            1.0,
            rng,
            mutate=True,
        )
        if not spawned:
            return None

    # Advance unified ultra_mythic pity when cracking a rare Contraband manifest
    um_base, um_pity_gain = ULTRA_MYTHIC_SOURCES["convoy_contraband"]
    if not force_spawn:
        advance_pity(state.citadel, "ultra_mythic", um_pity_gain)
    um_eff_pct = effective_pity_chance(um_base, state.citadel, "ultra_mythic") * 100.0
    eff_weights = dict(CONVOY_CONTRABAND_RARITY_WEIGHTS)
    eff_weights["ultra_mythic"] = max(float(eff_weights.get("ultra_mythic", 0.2)), round(um_eff_pct, 3))

    tiers = list(eff_weights.keys())
    weights = [eff_weights[t] for t in tiers]
    rolled_rarity = rng.choices(tiers, weights=weights, k=1)[0]

    winner_heirloom: Optional[dict[str, str]] = None
    winner_rid = ""
    if rolled_rarity == "ultra_mythic":
        winner_heirloom = _peek_ultra_rare_heirloom(state, rng)
        if winner_heirloom is None:
            rolled_rarity = "mythic"

    if rolled_rarity != "ultra_mythic":
        owned = set(state.continent.expedition_relics) if state.continent else set()
        tier_unowned = [rid for rid, rdef in RELICS.items() if rdef.rarity == rolled_rarity and rid not in owned]
        tier_all = [rid for rid, rdef in RELICS.items() if rdef.rarity == rolled_rarity]
        pool = tier_unowned or tier_all or list(RELICS.keys())
        winner_rid = rng.choice(pool)

    return {
        "crate_id": "imperial_contraband",
        "label": "Imperial Contraband Crate",
        "is_contraband": True,
        "stat_tags": ["Sealed Relic Spin", "Ultra-Mythic Chance"],
        "description": (
            "Rare smuggler's strongbox! Crack the seal to spin an odds-weighted Relic reel "
            "with a chance at a permanent Ultra-Mythic Hero Heirloom."
        ),
        "reward": {},
        "winner_rarity": rolled_rarity,
        "winner_relic_id": winner_rid,
        "winner_heirloom": winner_heirloom,
        "crate_pool": list(RELICS.keys()),
        "rarity_weights": dict(CONVOY_CONTRABAND_RARITY_WEIGHTS),
    }


def build_weighted_crate_reel_strip(
    pool_ids: list[str],
    winner_relic_id: str = "",
    rarity_weights: Optional[dict[str, float]] = None,
    winner_heirloom: Optional[dict[str, str]] = None,
    length: int = 40,
    winner_idx: int = 31,
    rng_seed: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Build an odds-weighted reel strip for RelicCrateSpinDialog.

    Tiles fly past proportionally to `rarity_weights` (e.g., 60% Common / 25% Uncommon /
    10% Rare / 4.99% Mythic / 0.01% Ultra-Mythic for Imperial Contraband, or 74% Rare /
    26% Mythic for Shrine crates), landing deterministically on `winner_idx`.
    """
    valid_pool = [r for r in pool_ids if r in RELICS] or list(RELICS.keys())
    if winner_relic_id and winner_relic_id in RELICS and winner_relic_id not in valid_pool:
        valid_pool.append(winner_relic_id)

    seed_val = (
        rng_seed
        if rng_seed is not None
        else (hash((winner_relic_id, str(winner_heirloom), tuple(sorted(valid_pool[:12])))) & 0xFFFFFFFF)
    )
    rng = random.Random(seed_val)

    by_rarity: dict[str, list[str]] = {"common": [], "uncommon": [], "rare": [], "mythic": []}
    for rid in valid_pool:
        rar = RELICS[rid].rarity
        by_rarity.setdefault(rar, []).append(rid)

    active_tiers: list[str] = []
    active_weights: list[float] = []
    if rarity_weights:
        for tier, w in rarity_weights.items():
            wf = float(w)
            if wf <= 0.0:
                continue
            if tier == "ultra_mythic":
                active_tiers.append("ultra_mythic")
                active_weights.append(wf)
            elif by_rarity.get(tier):
                active_tiers.append(tier)
                active_weights.append(wf)

    # Occasional fast-blur Ultra-Mythic teaser tile (never adjacent to winner) when box contains Ultra-Mythic odds
    teaser_idx = -1
    if (
        rarity_weights
        and float(rarity_weights.get("ultra_mythic", 0.0)) > 0.0
        and winner_heirloom is None
        and rng.random() < 0.18
    ):
        teaser_idx = rng.randint(6, max(7, min(20, winner_idx - 6)))

    def _make_heirloom_tile(h: Optional[dict[str, str]] = None) -> dict[str, Any]:
        if h is not None:
            return {
                "kind": "ultra_mythic",
                "class_id": str(h.get("class_id", "vanguard")),
                "rarity": "ultra_mythic",
                "name": str(h.get("title", "Mythic Heirloom")),
                "heirloom": dict(h),
            }
        cid = rng.choice(list(GUILD_CLASSES.keys()))
        cdef = GUILD_CLASSES[cid]
        return {
            "kind": "ultra_mythic",
            "class_id": cid,
            "rarity": "ultra_mythic",
            "name": cdef.mythic_weapon_name,
            "heirloom": None,
        }

    def _make_relic_tile(rid: str) -> dict[str, Any]:
        rdef = RELICS[rid]
        return {
            "kind": "relic",
            "relic_id": rid,
            "rarity": rdef.rarity,
            "name": rdef.name,
        }

    strip: list[dict[str, Any]] = []
    for idx in range(max(length, winner_idx + 5)):
        if idx == winner_idx:
            if winner_heirloom is not None:
                strip.append(_make_heirloom_tile(winner_heirloom))
            else:
                win_r = winner_relic_id if winner_relic_id in RELICS else valid_pool[0]
                strip.append(_make_relic_tile(win_r))
            continue

        if idx == teaser_idx:
            strip.append(_make_heirloom_tile(None))
            continue

        prev_rid = strip[-1].get("relic_id") if strip else None
        if active_tiers:
            tier = rng.choices(active_tiers, weights=active_weights, k=1)[0]
            if tier == "ultra_mythic":
                strip.append(_make_heirloom_tile(None))
                continue
            tier_pool = by_rarity.get(tier) or valid_pool
            cands = [r for r in tier_pool if r != prev_rid] or tier_pool
            strip.append(_make_relic_tile(rng.choice(cands)))
        else:
            cands = [r for r in valid_pool if r != prev_rid] or valid_pool
            strip.append(_make_relic_tile(rng.choice(cands)))

    return strip


def roll_ultra_rare_heirloom(
    state: CampaignState,
    source: str,
    rng_seed: int,
) -> Optional[dict[str, str]]:
    """Roll for an ultra-rare permanent Hero Weapon or Skill Awakening (~1 per 2-3 Continents)
    using the unified `ultra_mythic` background pity track in `engine/loot.py`.
    """
    cit = state.citadel
    base_chance, pity_gain = ULTRA_MYTHIC_SOURCES.get(source, ULTRA_MYTHIC_SOURCES["shrine"])
    cur_pity_int = int(round(get_pity(cit, "ultra_mythic") * 10.0))
    rng = random.Random(rng_seed ^ (cur_pity_int * 313 + 17))
    if roll_pity_drop(cit, "ultra_mythic", base_chance, pity_gain, rng, mutate=True):
        return grant_ultra_rare_heirloom(state, rng)
    return None


def _trigger_region_checkpoint_reset(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration],
    cause_title: str,
    battle_replay: dict[str, Any],
) -> None:
    """Reset ONLY the current Region on defeat.

    Keep the top 50% highest-rarity Expedition Relics (rounded up, minimum 2, tie-broken by
    highest Forge Temper Tier), dismantle the remaining lower-rarity Relics into Insight & Salvage,
    and keep 100% of Citadel Relic Forge Temper Tiers, Blueprints, Hero Ranks, and earlier Regions.
    """
    assert state.continent is not None
    cont = state.continent
    state.total_region_resets += 1
    cont.resets_in_continent += 1

    rarity_order = {"mythic": 3, "rare": 2, "uncommon": 1, "common": 0}
    forged = state.citadel.forged_relic_levels
    indexed = [
        (idx, rid) for idx, rid in enumerate(cont.expedition_relics) if rid in RELICS
    ]
    indexed.sort(
        key=lambda pair: (
            -rarity_order.get(RELICS[pair[1]].rarity, 0),
            -int(forged.get(pair[1], 0)),
            pair[0],
        )
    )
    total_carried = len(indexed)
    keep_count = min(total_carried, max(2, math.ceil(total_carried / 2))) if total_carried > 0 else 0
    kept_relics = [rid for _, rid in indexed[:keep_count]]
    dismantled_relics = [rid for _, rid in indexed[keep_count:]]

    dismantled_count = len(dismantled_relics)
    dismantled_payouts: dict[str, list[int]] = {}
    sum_ins = 0
    sum_sal = 0
    for rid in dismantled_relics:
        d_ins, d_sal = relic_dismantle_payout(
            rid,
            ascension=cont.ascension,
            temp_polish=int(cont.temp_relic_polish.get(rid, 0)),
        )
        dismantled_payouts[rid] = [d_ins, d_sal]
        sum_ins += d_ins
        sum_sal += d_sal
    lessons_insight = max(45, sum_ins)
    lessons_salvage = max(40, sum_sal)
    cleared_blessings = list(cont.active_region_blessings)
    replay_tonics = [
        str(t.get("id", ""))
        for t in (battle_replay.get("active_tonics_info") or [])
        if isinstance(t, dict) and str(t.get("id", "")) in WAR_TONICS
    ]
    cleared_tonics = list(dict.fromkeys(list(cont.active_tonics) + replay_tonics))
    kept_banishes = int(getattr(cont, "wheel_banishes", 0))
    cont.expedition_relics = kept_relics
    cont.active_region_blessings.clear()
    cont.active_tonics.clear()
    kept_set = set(kept_relics)
    cont.temp_relic_polish = {
        rid: lvl for rid, lvl in cont.temp_relic_polish.items() if rid in kept_set and lvl > 0
    }
    kept_temp_polish = dict(cont.temp_relic_polish)
    state.resources.add(ResourceBundle(insight=float(lessons_insight), salvage=float(lessons_salvage)))

    new_reset_count = cont.region.reset_count + 1
    subdeck = _pick_subdeck_name(cont.region_index, config, calibration)
    cont.region = generate_region_map(
        continent_number=cont.number,
        region_index=cont.region_index,
        seed=cont.seed,
        ascension=cont.ascension,
        boss_intensity_mult=state.citadel.deck_profile.boss_intensity_mult,
        difficulty_scale=cont.difficulty_scale,
        reset_count=new_reset_count,
        subdeck_name=subdeck,
    )
    sync_hero_hp_map(state, full_heal=True)

    if total_carried == 0:
        relic_summary = f"No Expedition Relics carried — received +{lessons_insight} Insight & +{lessons_salvage} Salvage recovery lessons."
    elif dismantled_count == 0:
        relic_summary = (
            f"All {len(kept_relics)} carried Relic(s) were protected and KEPT! "
            f"Received +{lessons_insight} Insight & +{lessons_salvage} Salvage."
        )
    else:
        relic_summary = (
            f"Kept top {len(kept_relics)} highest-rarity Relic(s); dismantled {dismantled_count} into "
            f"+{lessons_insight} Insight & +{lessons_salvage} Salvage."
        )

    state.active_node_offer = {
        "node_id": cont.region.current_node_id,
        "kind": "region_defeat",
        "title": f"Expedition Repelled — {cause_title}",
        "subtitle": (
            f"Only Region {cont.region_index + 1} of Continent {cont.number} refreshed to a new route "
            f"(earlier Regions, Citadel & Forge Temper Tiers are 100% safe). {relic_summary}"
        ),
        "battle_replay": battle_replay,
        "lessons_insight": lessons_insight,
        "lessons_salvage": lessons_salvage,
        "kept_relics": kept_relics,
        "dismantled_relics": dismantled_relics,
        "dismantled_payouts": dismantled_payouts,
        "kept_temp_polish": kept_temp_polish,
        "cleared_blessings": cleared_blessings,
        "cleared_tonics": cleared_tonics,
        "kept_banishes": kept_banishes,
        "kept_count": len(kept_relics),
        "dismantled_count": dismantled_count,
        "region_number": cont.region_index + 1,
        "continent_number": cont.number,
    }


def _pick_shop_relics(
    state: CampaignState,
    count: int = 3,
    rng_seed: Optional[int] = None,
    min_rarity: Optional[str] = None,
) -> list[str]:
    rng = random.Random(rng_seed if rng_seed is not None else int(time.time() * 1000) ^ state.total_turns_resolved)
    owned = set(state.continent.expedition_relics) if state.continent else set()
    mods = aggregate_party_and_citadel_mods(state)

    rarity_order = {"common": 0, "uncommon": 1, "rare": 2, "mythic": 3}
    min_rank = rarity_order.get(min_rarity or "common", 0)

    flow_boost = 0.35 if state.flow.value >= 85.0 else (0.18 if state.flow.value >= 55.0 else (0.08 if state.flow.value >= 25.0 else 0.0))
    obs_boost = mods.get("rare_relic_weight_bonus", 0.0)
    base_weights = {
        "common": 1.0,
        "uncommon": 0.65 + flow_boost * 0.5 + obs_boost * 0.4,
        "rare": 0.28 + flow_boost * 0.7 + obs_boost * 0.6,
        "mythic": 0.08 + flow_boost * 0.4 + obs_boost * 0.35,
    }

    pool = [r for r in RELICS.values() if r.relic_id not in owned and rarity_order[r.rarity] >= min_rank]
    if len(pool) < count:
        pool = [r for r in RELICS.values() if r.relic_id not in owned]
    if len(pool) < count:
        pool = list(RELICS.values())

    chosen: list[str] = []
    remaining = list(pool)
    for _ in range(min(count, len(remaining))):
        weights = [base_weights[r.rarity] for r in remaining]
        pick = rng.choices(remaining, weights=weights, k=1)[0]
        chosen.append(pick.relic_id)
        remaining.remove(pick)
    return chosen


def _record_battle_stats(
    state: CampaignState,
    replay: dict[str, Any],
    enc_style: str,
    is_boss: bool,
    boss_format: str = "solo",
) -> None:
    """Update lifetime Combat Records for Grand Atlas display."""
    rec = state.combat_records
    if not isinstance(rec, dict):
        rec = default_combat_records()
        state.combat_records = rec
    for k, v in default_combat_records().items():
        rec.setdefault(k, v)

    hero_battles = rec.setdefault("hero_battles", {})
    for cid in state.citadel.active_party[:3]:
        hero_battles[cid] = int(hero_battles.get(cid, 0)) + 1

    # Track highest single hero critical hit
    for ev in replay.get("events", []):
        if ev.get("is_crit") and ev.get("kind") in ("attack", "skill"):
            actor = str(ev.get("actor", ""))
            val = int(ev.get("value", 0))
            if actor in GUILD_CLASSES and val > int(rec.get("highest_crit", 0)):
                rec["highest_crit"] = val
                rec["highest_crit_hero"] = GUILD_CLASSES[actor].name

    won = bool(replay.get("victory", False))
    if is_boss:
        if won:
            key = f"boss_wins_{boss_format}" if boss_format in ("solo", "escorts", "twins") else "boss_wins_solo"
            rec[key] = int(rec.get(key, 0)) + 1
        else:
            rec["boss_losses"] = int(rec.get("boss_losses", 0)) + 1
    elif won:
        if enc_style == "swarm":
            rec["swarms_cleared"] = int(rec.get("swarms_cleared", 0)) + 1
        elif enc_style == "duo":
            rec["duos_cleared"] = int(rec.get("duos_cleared", 0)) + 1
        else:
            rec["packs_cleared"] = int(rec.get("packs_cleared", 0)) + 1


def _generate_outpost_slots(
    state: CampaignState,
    rng_seed: int,
    discount: float,
    count: int = 3,
    avoid_keys: Optional[set[str]] = None,
) -> list[dict[str, Any]]:
    """Roll 3 pure weighted-random Mixed Mystery Outpost slots across Relics & 4 Specialty categories."""
    assert state.continent is not None
    cont = state.continent
    rng = random.Random(rng_seed)
    mods = aggregate_party_and_citadel_mods(state)
    rare_bonus = mods.get("rare_relic_weight_bonus", 0.0) * 18.0
    rarity_weights = {
        "common": 48.0,
        "uncommon": 30.0,
        "rare": 16.0 + rare_bonus,
        "mythic": 6.0 + rare_bonus * 0.4,
    }

    asc = cont.ascension
    relic_price_scale = 2.20 + 0.30 * asc
    spec_price_scale = 1.0 + 0.14 * asc
    caravan_scale = 1.0 + 0.40 * asc + 0.04 * (asc ** 2)

    equipped = [r for r in cont.expedition_relics if r in RELICS]
    active_tonics = set(cont.active_tonics)
    active_blessings = set(cont.active_region_blessings)

    relic_pool = _pick_shop_relics(state, count=count + 4, rng_seed=rng_seed ^ 0x3B11)
    relic_cursor = 0

    avoid = set(avoid_keys or set())
    used_keys: set[str] = set()
    used_families: set[str] = set()
    slots: list[dict[str, Any]] = []

    def _pick_weighted_by_rarity(candidates: list[Any]) -> Optional[Any]:
        if not candidates:
            return None
        ws = [max(1.0, rarity_weights.get(c.rarity, 20.0)) for c in candidates]
        return rng.choices(candidates, weights=ws, k=1)[0]

    def _build_slot(cat: str, allow_avoided: bool = False) -> Optional[dict[str, Any]]:
        nonlocal relic_cursor
        if cat == "relic":
            for pass_strict in ((True, False) if not allow_avoided else (False,)):
                for rid in relic_pool:
                    key = f"relic:{rid}"
                    if key in used_keys:
                        continue
                    if pass_strict and key in avoid:
                        continue
                    used_keys.add(key)
                    rdef = RELICS[rid]
                    return {
                        "slot_type": "relic",
                        "relic_id": rid,
                        "rarity": rdef.rarity,
                        "price_gold": max(35, round(rdef.cost_gold * relic_price_scale * (1.0 - discount))),
                        "bought": False,
                    }
            return None

        if cat == "tonic":
            cands = [
                t for tid, t in WAR_TONICS.items()
                if not t.exclusive_source
                and tid not in active_tonics
                and f"tonic:{tid}" not in used_keys
                and (allow_avoided or f"tonic:{tid}" not in avoid)
            ]
            fresh_fam = [t for t in cands if t.effect_family not in used_families]
            chosen = _pick_weighted_by_rarity(fresh_fam or cands)
            if chosen is None:
                return None
            used_keys.add(f"tonic:{chosen.effect_id}")
            used_families.add(chosen.effect_family)
            return {
                "slot_type": "tonic",
                "effect_id": chosen.effect_id,
                "effect_family": chosen.effect_family,
                "name": chosen.name,
                "rarity": chosen.rarity,
                "duration_badge": chosen.duration_badge,
                "stat_tags": list(chosen.stat_tags),
                "description": chosen.description,
                "price_gold": max(25, round(chosen.base_gold * spec_price_scale * (1.0 - discount))),
                "bought": False,
            }

        if cat == "blessing":
            cands = [
                b for bid, b in REGION_BLESSINGS.items()
                if not b.exclusive_source
                and bid not in active_blessings
                and f"blessing:{bid}" not in used_keys
                and (allow_avoided or f"blessing:{bid}" not in avoid)
            ]
            fresh_fam = [b for b in cands if b.effect_family not in used_families]
            chosen = _pick_weighted_by_rarity(fresh_fam or cands)
            if chosen is None:
                return None
            used_keys.add(f"blessing:{chosen.effect_id}")
            used_families.add(chosen.effect_family)
            return {
                "slot_type": "blessing",
                "effect_id": chosen.effect_id,
                "effect_family": chosen.effect_family,
                "name": chosen.name,
                "rarity": chosen.rarity,
                "duration_badge": chosen.duration_badge,
                "stat_tags": list(chosen.stat_tags),
                "description": chosen.description,
                "price_gold": max(35, round(chosen.base_gold * spec_price_scale * (1.0 - discount))),
                "bought": False,
            }

        if cat == "caravan":
            cands = [
                tr for tid, tr in CARAVAN_TRADES.items()
                if f"caravan:{tid}" not in used_keys
                and (allow_avoided or f"caravan:{tid}" not in avoid)
            ]
            chosen = _pick_weighted_by_rarity(cands)
            if chosen is None:
                return None
            used_keys.add(f"caravan:{chosen.trade_id}")
            scaled_rewards = {
                res: max(15, int(round((amt * caravan_scale) / 5.0) * 5))
                for res, amt in chosen.base_rewards.items()
            }
            res_labels = {"grit": "Grit", "insight": "Insight", "salvage": "Salvage", "gold": "Gold"}
            tags = [f"+{amt} {res_labels.get(res, res.title())}" for res, amt in scaled_rewards.items()]
            return {
                "slot_type": "caravan",
                "trade_id": chosen.trade_id,
                "name": chosen.name,
                "rarity": chosen.rarity,
                "duration_badge": "INSTANT RESOURCE",
                "rewards": scaled_rewards,
                "stat_tags": tags,
                "description": chosen.description,
                "price_gold": max(45, round(chosen.base_gold * caravan_scale * (1.0 - discount))),
                "bought": False,
            }

        if cat == "forgemaster":
            if not equipped:
                return None
            cands = [
                fp for pid, fp in FORGEMASTER_POLISHES.items()
                if f"forgemaster:{pid}" not in used_keys
                and (fp.target_count <= len(equipped))
                and (allow_avoided or f"forgemaster:{pid}" not in avoid)
            ]
            chosen = _pick_weighted_by_rarity(cands)
            if chosen is None:
                return None
            used_keys.add(f"forgemaster:{chosen.polish_id}")
            target_all = chosen.target_count == 0
            if target_all:
                targets = list(equipped)
            else:
                # Prefer equipped Relics with lowest existing temp polish (with gentle randomness)
                scored = [(cont.temp_relic_polish.get(rid, 0), rng.random(), rid) for rid in equipped]
                scored.sort()
                targets = [rid for _, _, rid in scored[: chosen.target_count]]
            target_names = [RELICS[rid].name for rid in targets if rid in RELICS]
            if target_all:
                target_summary = f"ALL {len(targets)} Equipped Relics"
            else:
                target_summary = " + ".join(target_names)
            pct = chosen.tier_bonus * 15
            return {
                "slot_type": "forgemaster",
                "polish_id": chosen.polish_id,
                "name": chosen.name,
                "rarity": chosen.rarity,
                "duration_badge": "THIS CONTINENT",
                "tier_bonus": chosen.tier_bonus,
                "target_all": target_all,
                "target_relic_ids": targets,
                "target_names": target_names,
                "stat_tags": [f"+{chosen.tier_bonus} Temp Tier (+{pct}%)", target_summary],
                "description": (
                    f"Temporarily polishes {target_summary} by +{chosen.tier_bonus} Tier (+{pct}% Relic stats) "
                    "for the rest of this Continent (permanent Forge Tiers stay in Citadel)."
                ),
                "price_gold": max(45, round(chosen.base_gold * spec_price_scale * (1.0 - discount))),
                "bought": False,
            }

        if cat == "banish":
            if int(getattr(cont, "wheel_banishes", 0)) >= MAX_WHEEL_BANISHES:
                return None
            key = "banish:wheel_banish_seal"
            if key in used_keys or (not allow_avoided and key in avoid):
                return None
            used_keys.add(key)
            return {
                "slot_type": "banish",
                "banish_id": "wheel_banish_seal",
                "name": "Wheel Banish Seal",
                "rarity": "rare",
                "duration_badge": "END OF CONTINENT",
                "stat_tags": ["Cross Out 1 Wheel Relic", f"Max {MAX_WHEEL_BANISHES}/Continent"],
                "description": (
                    "Banish 1 unwanted Relic from the End-of-Continent Carry Wheel before spinning. "
                    f"Unused seals convert into +{WHEEL_BANISH_REFUND_INSIGHT} Insight & +{WHEEL_BANISH_REFUND_SALVAGE} Salvage."
                ),
                "price_gold": max(65, round(WHEEL_BANISH_BASE_GOLD * spec_price_scale * (1.0 - discount))),
                "bought": False,
            }

        return None

    cat_weights_base: list[tuple[str, float]] = [
        ("relic", 32.0),
        ("blessing", 21.0),
        ("tonic", 10.0),
        ("caravan", 13.0),
    ]
    if equipped:
        cat_weights_base.append(("forgemaster", 12.0))
    if int(getattr(cont, "wheel_banishes", 0)) < MAX_WHEEL_BANISHES:
        cat_weights_base.append(("banish", 3.8))

    for _ in range(count):
        cats = [c for c, _ in cat_weights_base]
        ws = [w for _, w in cat_weights_base]
        built: Optional[dict[str, Any]] = None
        for _attempt in range(8):
            pick_cat = rng.choices(cats, weights=ws, k=1)[0]
            built = _build_slot(pick_cat, allow_avoided=False)
            if built is not None:
                break
        if built is None:
            for fallback_cat in ("relic", "caravan", "tonic", "blessing", "forgemaster"):
                built = _build_slot(fallback_cat, allow_avoided=True)
                if built is not None:
                    break
        if built is not None:
            slots.append(built)

    return slots


def _slot_identity_key(slot: dict[str, Any]) -> str:
    st = slot.get("slot_type", "relic")
    if st == "relic":
        return f"relic:{slot.get('relic_id', '')}"
    if st in ("tonic", "blessing"):
        return f"{st}:{slot.get('effect_id', '')}"
    if st == "caravan":
        return f"caravan:{slot.get('trade_id', '')}"
    if st == "forgemaster":
        return f"forgemaster:{slot.get('polish_id', '')}"
    if st == "banish":
        return "banish:wheel_banish_seal"
    return ""


def _build_outpost_offer(
    state: CampaignState,
    node_id: str,
    title: str,
    rng_seed: int,
    discount: float,
    ledger_dict: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    items = _generate_outpost_slots(state, rng_seed=rng_seed, discount=discount, count=3)
    rest_cost = max(20, round(38 * (1.0 - discount)))
    return {
        "node_id": node_id,
        "kind": "outpost",
        "title": title,
        "subtitle": (
            f"3 Mystery Offerings — buy up to {MAX_OUTPOST_PURCHASES} items total (Reroll refreshes all 3 slots) "
            "or rest by the fire."
        ),
        "items": items,
        "purchases_used": 0,
        "max_purchases": MAX_OUTPOST_PURCHASES,
        "rest_cost": rest_cost,
        "rest_heal_pct": 38,
        "rested": False,
        "reroll_cost": 25,
        "reroll_count": 0,
        "ledger": ledger_dict or {},
    }


def _build_shrine_offer(
    state: CampaignState,
    node_id: str,
    rng_seed: int,
    ledger_dict: Optional[dict[str, Any]] = None,
    include_heirloom: bool = True,
    title_prefix: str = "",
    shrine_event_id: str = "",
) -> dict[str, Any]:
    """Generate a 2-slot Ancient Shrine offer using the unified 60/25/10/4.95/0.05 rarity table.

    - Zero heal protection (healing at Shrines is full RNG).
    - Per-Shrine thematic affinities apply a 2.5x weight within each rolled rarity tier.
    - Enforces effect_family anti-redundancy across both slots and guarantees >=1 Gold-free slot.
    - Locks ±10% variance and Rich Haul flags directly into the offer dict (anti-save-scum).
    """
    assert state.continent is not None
    rng = random.Random(rng_seed)
    event = next((ev for ev in SHRINE_EVENTS if ev.event_id == shrine_event_id), None)
    if event is None:
        event = rng.choice(SHRINE_EVENTS)
    heirloom = roll_ultra_rare_heirloom(state, "shrine", rng_seed) if include_heirloom else None
    affinities = set(SHRINE_THEMATIC_AFFINITIES.get(event.event_id, ()))

    all_shrine_choices = [c for ev in SHRINE_EVENTS for c in ev.choices]
    fixed_pool = [c for c in all_shrine_choices if not c.grant_relic_rarity]
    rare_box_pool = [c for c in all_shrine_choices if c.grant_relic_rarity]

    shrine_gold_scale = 1.0 + 0.12 * state.continent.ascension
    active_tonics = set(state.continent.active_tonics)
    active_blessings = set(state.continent.active_region_blessings)

    tiers = list(SHRINE_SLOT_RARITY_WEIGHTS.keys())
    tier_weights = [SHRINE_SLOT_RARITY_WEIGHTS[t] for t in tiers]

    used_ids: set[str] = set()
    used_families: set[str] = set()
    has_gold_cost = False
    choices_payload: list[dict[str, Any]] = []

    def _aff_w(family: str) -> float:
        return 2.5 if family in affinities else 1.0

    def _make_effect_choice(defn: Any, is_exclusive: bool = False) -> dict[str, Any]:
        cid = f"{defn.category}:{defn.effect_id}"
        return {
            "choice_id": cid,
            "slot_kind": defn.category,
            "rarity": defn.rarity,
            "effect_id": defn.effect_id,
            "effect_family": defn.effect_family,
            "is_exclusive": is_exclusive,
            "label": defn.name,
            "duration_badge": defn.duration_badge,
            "stat_tags": list(defn.stat_tags),
            "description": defn.description,
            "cost": {},
            "reward": {},
            "hp_delta": 0,
            "boss_damage_pct": 0.0,
            "grant_relic_rarity": "",
            "is_rich_haul": False,
        }

    def _make_box_choice(c: Any) -> dict[str, Any]:
        nonlocal has_gold_cost
        scaled_cost = dict(c.cost)
        scaled_tags = list(c.stat_tags)
        if scaled_cost.get("gold", 0) > 0:
            scaled_g = max(25, int(round((scaled_cost["gold"] * shrine_gold_scale) / 5.0) * 5))
            scaled_cost["gold"] = scaled_g
            has_gold_cost = True
            scaled_tags = [
                f"-{scaled_g} Gold" if t.startswith("-") and "Gold" in t else t
                for t in scaled_tags
            ]
        return {
            "choice_id": c.choice_id,
            "slot_kind": "rare_box",
            "rarity": "rare",
            "effect_family": "rare_box",
            "label": c.label,
            "stat_tags": scaled_tags,
            "description": c.description,
            "cost": scaled_cost,
            "reward": dict(c.reward),
            "hp_delta": c.hp_delta,
            "boss_damage_pct": c.boss_damage_pct,
            "grant_relic_rarity": c.grant_relic_rarity,
            "is_rich_haul": False,
        }

    def _make_fixed_choice(c: Any) -> dict[str, Any]:
        nonlocal has_gold_cost
        fam = SHRINE_FIXED_CHOICE_FAMILIES.get(c.choice_id, "economy")
        var_mult, is_rich = _roll_variance(rng)
        rolled_reward = _scale_reward_dict(c.reward, 1.0, var_mult)
        scaled_cost = dict(c.cost)
        tags: list[str] = []
        if scaled_cost.get("gold", 0) > 0:
            scaled_g = max(25, int(round((scaled_cost["gold"] * shrine_gold_scale) / 5.0) * 5))
            scaled_cost["gold"] = scaled_g
            has_gold_cost = True
            tags.append(f"-{scaled_g} Gold")
        if c.hp_delta > 0:
            tags.append(f"+{c.hp_delta}% Squad HP")
        elif c.hp_delta < 0:
            tags.append(f"-{abs(c.hp_delta)}% Squad HP")
        if c.boss_damage_pct > 0:
            tags.append(f"-{round(c.boss_damage_pct * 100)}% Boss HP")
        tags.extend(_format_reward_tags(rolled_reward))
        return {
            "choice_id": c.choice_id,
            "slot_kind": "fixed",
            "rarity": "fixed",
            "effect_family": fam,
            "label": c.label,
            "stat_tags": tags,
            "description": c.description,
            "cost": scaled_cost,
            "reward": rolled_reward,
            "hp_delta": c.hp_delta,
            "boss_damage_pct": c.boss_damage_pct,
            "grant_relic_rarity": "",
            "is_rich_haul": is_rich and bool(rolled_reward),
            "variance_pct": _variance_pct(var_mult) if rolled_reward else 0,
        }

    def _make_scroll_choice(sdef: Any) -> dict[str, Any]:
        return {
            "choice_id": f"scroll:{sdef.scroll_id}",
            "slot_kind": "scroll",
            "rarity": sdef.rarity,
            "scroll_id": sdef.scroll_id,
            "art_key": sdef.art_key,
            "effect_family": sdef.effect_family,
            "label": sdef.name,
            "duration_badge": sdef.duration_badge,
            "stat_tags": list(sdef.stat_tags),
            "description": sdef.description,
            "cost": {},
            "reward": {},
            "hp_delta": 0,
            "boss_damage_pct": 0.0,
            "grant_relic_rarity": "",
            "is_rich_haul": False,
        }

    for _slot_idx in range(2):
        tier = rng.choices(tiers, weights=tier_weights, k=1)[0]
        built: Optional[dict[str, Any]] = None

        if tier == "mythic":
            amb = WAR_TONICS.get("sanctuary_ambrosia")
            if (
                amb is not None
                and "sanctuary_ambrosia" not in active_tonics
                and "tonic:sanctuary_ambrosia" not in used_ids
                and amb.effect_family not in used_families
            ):
                built = _make_effect_choice(amb, is_exclusive=True)
            else:
                tier = "rare"

        if built is None and tier == "rare":
            elig_boxes = [
                c for c in rare_box_pool
                if c.choice_id not in used_ids
                and "rare_box" not in used_families
                and (not has_gold_cost or c.cost.get("gold", 0) <= 0)
            ]
            picked_rare_eff = pick_tiered_effect_or_scroll(
                "rare",
                rng,
                active_tonics=active_tonics,
                active_blessings=active_blessings,
                used_ids=used_ids,
                used_families=used_families,
                affinities=affinities,
            )
            box_w = (50.0 * _aff_w("rare_box")) if elig_boxes else 0.0
            item_w = (50.0 * _aff_w(picked_rare_eff[1].effect_family)) if picked_rare_eff is not None else 0.0
            if box_w + item_w > 0.0:
                if rng.random() < (box_w / (box_w + item_w)):
                    picked_box = rng.choice(elig_boxes)
                    built = _make_box_choice(picked_box)
                elif picked_rare_eff is not None:
                    p_cat, p_def = picked_rare_eff
                    built = _make_scroll_choice(p_def) if p_cat == "scroll" else _make_effect_choice(p_def)
            else:
                tier = "fixed"

        if built is None and tier in ("common", "uncommon"):
            picked_eff = pick_tiered_effect_or_scroll(
                tier,
                rng,
                active_tonics=active_tonics,
                active_blessings=active_blessings,
                used_ids=used_ids,
                used_families=used_families,
                affinities=affinities,
            )
            if picked_eff is not None:
                p_cat, p_def = picked_eff
                built = _make_scroll_choice(p_def) if p_cat == "scroll" else _make_effect_choice(p_def)
            else:
                tier = "fixed"

        if built is None:
            elig_fixed = [
                c for c in fixed_pool
                if c.choice_id not in used_ids
                and (not has_gold_cost or c.cost.get("gold", 0) <= 0)
            ]
            fresh_fixed = [
                c for c in elig_fixed
                if SHRINE_FIXED_CHOICE_FAMILIES.get(c.choice_id, "economy") not in used_families
            ]
            pick_pool = fresh_fixed or elig_fixed or fixed_pool
            ws = [_aff_w(SHRINE_FIXED_CHOICE_FAMILIES.get(c.choice_id, "economy")) for c in pick_pool]
            picked_fixed = rng.choices(pick_pool, weights=ws, k=1)[0]
            built = _make_fixed_choice(picked_fixed)

        used_ids.add(str(built["choice_id"]))
        used_families.add(str(built.get("effect_family", "general")))
        choices_payload.append(built)

    # Ensure any Gold-costing or high-stakes Rare Box ritual sits in Slot 0 so Slot 1 is always steady & Gold-free
    if len(choices_payload) == 2:
        c0_gold = float((choices_payload[0].get("cost") or {}).get("gold", 0))
        c1_gold = float((choices_payload[1].get("cost") or {}).get("gold", 0))
        c0_risky = c0_gold > 0 or choices_payload[0].get("slot_kind") == "rare_box" or int(choices_payload[0].get("hp_delta", 0)) < 0
        c1_risky = c1_gold > 0 or choices_payload[1].get("slot_kind") == "rare_box" or int(choices_payload[1].get("hp_delta", 0)) < 0
        if (c1_gold > 0 and c0_gold <= 0) or (c1_risky and not c0_risky):
            choices_payload[0], choices_payload[1] = choices_payload[1], choices_payload[0]

    return {
        "node_id": node_id,
        "kind": "shrine",
        "event_id": event.event_id,
        "title": f"{title_prefix}{event.title}",
        "subtitle": event.prompt,
        "heirloom_found": heirloom,
        "choices": choices_payload,
        "ledger": ledger_dict or {},
    }


def _build_convoy_offer(
    state: CampaignState,
    node_id: str,
    title: str,
    rng_seed: int,
    ledger_dict: Optional[dict[str, Any]] = None,
    force_contraband: bool = False,
    allow_contraband: bool = True,
) -> dict[str, Any]:
    """Generate a Supply Convoy offer: Slot 1 protected Heal (25% HP) + Slots 2-3 unified 60/25/10/4.95/0.05 + 5% Contraband."""
    assert state.continent is not None
    rng = random.Random(rng_seed)
    scale = 1.0 + 0.12 * state.continent.ascension + 0.06 * state.continent.region_index
    active_tonics = set(state.continent.active_tonics)
    active_blessings = set(state.continent.active_region_blessings)

    # Slot 1: Protected Heal crate (Non-Rarity Common neutral chrome, tightened +25% Squad HP)
    v_prov, rich_prov = _roll_variance(rng)
    prov_grit = max(15, round(65 * scale * v_prov))
    crates: list[dict[str, Any]] = [
        {
            "crate_id": "provisions_siege",
            "slot_kind": "fixed",
            "rarity": "fixed",
            "effect_family": "heal",
            "label": "Field Provisions & Siege",
            "stat_tags": ["+25% Squad HP", f"+{prov_grit} Grit", "-15% Boss HP"],
            "description": "Heals all 3 Heroes and softens the Region Boss.",
            "reward": {"grit": prov_grit},
            "hp_delta": 25,
            "boss_damage_pct": 0.15,
            "is_rich_haul": rich_prov,
            "variance_pct": _variance_pct(v_prov),
        }
    ]

    used_ids: set[str] = {"provisions_siege"}
    used_families: set[str] = {"heal"}
    used_fixed_econ: set[str] = set()

    tiers = list(CONVOY_SLOT_RARITY_WEIGHTS.keys())
    tier_weights = [CONVOY_SLOT_RARITY_WEIGHTS[t] for t in tiers]

    def _make_fixed_econ(template_id: str) -> dict[str, Any]:
        vm, is_rich = _roll_variance(rng)
        if template_id == "gold_salvage":
            g_amt = max(20, round(85 * scale * vm))
            s_amt = max(15, round(55 * scale * vm))
            return {
                "crate_id": "gold_salvage",
                "slot_kind": "fixed",
                "rarity": "fixed",
                "effect_family": "economy",
                "label": "Treasury & Salvage Crate",
                "stat_tags": [f"+{g_amt} Gold", f"+{s_amt} Salvage"],
                "description": "High-value expedition currency & reclamation dust.",
                "reward": {"gold": g_amt, "salvage": s_amt},
                "is_rich_haul": is_rich,
                "variance_pct": _variance_pct(vm),
            }
        ins_amt = max(20, round(95 * scale * vm))
        g_amt = max(10, round(35 * scale * vm))
        return {
            "crate_id": "insight_pack",
            "slot_kind": "fixed",
            "rarity": "fixed",
            "effect_family": "economy",
            "label": "Observatory Folio",
            "stat_tags": [f"+{ins_amt} Insight", f"+{g_amt} Gold"],
            "description": "Accelerates Citadel research & Prestige class unlocks.",
            "reward": {"insight": ins_amt, "gold": g_amt},
            "is_rich_haul": is_rich,
            "variance_pct": _variance_pct(vm),
        }

    def _make_effect_crate(defn: Any, is_exclusive: bool = False) -> dict[str, Any]:
        return {
            "crate_id": f"{defn.category}:{defn.effect_id}",
            "slot_kind": defn.category,
            "rarity": defn.rarity,
            "effect_id": defn.effect_id,
            "effect_family": defn.effect_family,
            "is_exclusive": is_exclusive,
            "label": defn.name,
            "duration_badge": defn.duration_badge,
            "stat_tags": list(defn.stat_tags),
            "description": defn.description,
            "reward": {},
            "is_rich_haul": False,
        }

    def _make_scroll_crate(sdef: Any) -> dict[str, Any]:
        return {
            "crate_id": f"scroll:{sdef.scroll_id}",
            "slot_kind": "scroll",
            "rarity": sdef.rarity,
            "scroll_id": sdef.scroll_id,
            "art_key": sdef.art_key,
            "effect_family": sdef.effect_family,
            "label": sdef.name,
            "duration_badge": sdef.duration_badge,
            "stat_tags": list(sdef.stat_tags),
            "description": sdef.description,
            "reward": {},
            "is_rich_haul": False,
        }

    for _slot_i in range(2):
        tier = rng.choices(tiers, weights=tier_weights, k=1)[0]
        built: Optional[dict[str, Any]] = None

        if tier == "mythic":
            flask = WAR_TONICS.get("imperial_reserve_flask")
            if (
                flask is not None
                and "imperial_reserve_flask" not in active_tonics
                and "tonic:imperial_reserve_flask" not in used_ids
            ):
                built = _make_effect_crate(flask, is_exclusive=True)
            else:
                tier = "rare"

        if built is None and tier in ("common", "uncommon", "rare"):
            picked_eff = pick_tiered_effect_or_scroll(
                tier,
                rng,
                active_tonics=active_tonics,
                active_blessings=active_blessings,
                used_ids=used_ids,
                used_families=used_families,
                forbid_families={"heal"},
            )
            if picked_eff is not None:
                p_cat, p_def = picked_eff
                built = _make_scroll_crate(p_def) if p_cat == "scroll" else _make_effect_crate(p_def)
            else:
                tier = "fixed"

        if built is None:
            avail_econ = [t for t in ("gold_salvage", "insight_pack") if t not in used_fixed_econ]
            tpl = rng.choice(avail_econ) if avail_econ else "gold_salvage"
            used_fixed_econ.add(tpl)
            built = _make_fixed_econ(tpl)

        used_ids.add(str(built["crate_id"]))
        if built.get("slot_kind") != "fixed":
            used_families.add(str(built.get("effect_family", "general")))
        crates.append(built)

    contraband = (
        roll_convoy_contraband_crate(state, rng_seed, force_spawn=force_contraband)
        if allow_contraband
        else None
    )
    if contraband is not None:
        crates.append(contraband)

    return {
        "node_id": node_id,
        "kind": "convoy",
        "title": title,
        "subtitle": (
            "Rare Contraband Manifesto detected! Claim 1 Supply Crate or unseal the Imperial Contraband:"
            if contraband is not None
            else "Citadel supply caravan arrived. Claim 1 crate:"
        ),
        "has_contraband": contraband is not None,
        "crates": crates,
        "ledger": ledger_dict or {},
    }


def _build_cavern_offer(
    state: CampaignState,
    node_id: str,
    title: str,
    rng_seed: int,
    ledger_dict: Optional[dict[str, Any]] = None,
    include_heirloom: bool = True,
) -> dict[str, Any]:
    """Generate a Forgotten Cavern exploration offer: Safe Vein Excavation vs. Deep Chasm Ambush."""
    assert state.continent is not None
    rng = random.Random(rng_seed ^ 0xCA7E2)
    scale = 1.0 + 0.14 * state.continent.ascension + 0.08 * state.continent.region_index
    heirloom = roll_ultra_rare_heirloom(state, "cavern", rng_seed) if include_heirloom else None
    advance_pity(state.citadel, "hero_gear", 10.0)

    vm, is_rich = _roll_variance(rng)
    sal_amt = max(30, round(72 * scale * vm))
    gold_amt = max(25, round(62 * scale * vm))

    # Pre-roll a safe excavation bonus (Uncommon Region Blessing or Tactical Scroll)
    active_b = set(state.continent.active_region_blessings)
    bonus_blessing_id = ""
    bonus_scroll_id = ""
    bonus_tag = ""
    if rng.random() < 0.65:
        elig_b = [b for bid, b in REGION_BLESSINGS.items() if b.rarity in ("common", "uncommon") and bid not in active_b]
        if elig_b:
            picked_b = rng.choice(elig_b)
            bonus_blessing_id = picked_b.effect_id
            bonus_tag = f"Blessing: {picked_b.name}"
    if not bonus_blessing_id:
        picked_s = rng.choice(list(EXPEDITION_SCROLLS.values()))
        bonus_scroll_id = picked_s.scroll_id
        bonus_tag = f"Scroll: {picked_s.name}"

    exc_tags = [f"+{sal_amt} Salvage", f"+{gold_amt} Gold", bonus_tag]
    return {
        "node_id": node_id,
        "kind": "cavern",
        "title": title,
        "subtitle": "Sapphire crystal veins gleam in the abyss. Excavate safely or descend into a Deep Chasm Ambush:",
        "heirloom_found": heirloom,
        "rng_seed": rng_seed,
        "excavate_payload": {
            "reward": {"salvage": sal_amt, "gold": gold_amt},
            "bonus_blessing_id": bonus_blessing_id,
            "bonus_scroll_id": bonus_scroll_id,
            "stat_tags": exc_tags,
            "is_rich_haul": is_rich,
            "variance_pct": _variance_pct(vm),
        },
        "deep_delve_tags": ["Subterranean Ambush", "Guaranteed 2× Rare+ Relics", "+Ultra-Mythic & Gear Pity"],
        "ledger": ledger_dict or {},
    }


def _build_ruins_offer(
    state: CampaignState,
    node_id: str,
    title: str,
    rng_seed: int,
    ledger_dict: Optional[dict[str, Any]] = None,
    include_heirloom: bool = True,
) -> dict[str, Any]:
    """Generate an Abandoned Town scavenge offer across 3 distinct districts (Armory, Apothecary, Vault)."""
    assert state.continent is not None
    rng = random.Random(rng_seed ^ 0x201A5)
    scale = 1.0 + 0.14 * state.continent.ascension + 0.08 * state.continent.region_index
    heirloom = roll_ultra_rare_heirloom(state, "ruins", rng_seed) if include_heirloom else None
    advance_pity(state.citadel, "hero_gear", 12.0)

    # District 1: Ruined Armory (45% Rare+ Sealed Relic Crate OR 55% +1 Temp Relic Polish + Salvage)
    grants_rare_crate = rng.random() < 0.45
    arm_vm, arm_rich = _roll_variance(rng)
    arm_sal = max(25, round(60 * scale * arm_vm))
    if grants_rare_crate:
        arm_tags = ["Sealed Rare+ Relic Crate", "74% Rare / 26% Mythic"]
        arm_desc = "Pry open a collapsed blacksmith vault containing a guaranteed Rare or Mythic Relic!"
    else:
        arm_tags = ["+1 Temp Tier Best Relic", f"+{arm_sal} Salvage"]
        arm_desc = "Recover masterwork whetstones (+1 Temp Tier to best Relic) and forged Salvage ore."

    # District 2: Overgrown Apothecary (Uncommon/Rare Region Blessing + 18% Squad HP)
    active_b = set(state.continent.active_region_blessings)
    elig_b = [b for bid, b in REGION_BLESSINGS.items() if b.rarity in ("uncommon", "rare") and bid not in active_b] or [
        b for bid, b in REGION_BLESSINGS.items() if bid not in active_b
    ]
    picked_b = rng.choice(elig_b) if elig_b else None
    apo_tags = ["+18% Squad HP"]
    if picked_b is not None:
        apo_tags.append(f"Blessing: {picked_b.name}")
    apo_desc = (
        f"Mend wounds (+18% Squad HP) and claim {picked_b.name} ({picked_b.rarity.title()} Region Blessing)."
        if picked_b is not None
        else "Tend every Hero's wounds (+18% Squad HP) from intact apothecary stocks."
    )

    # District 3: Mayor's Vault (High Gold + Insight + 18% rare Wheel Banish Seal)
    v_vm, v_rich = _roll_variance(rng)
    v_gold = max(35, round(92 * scale * v_vm))
    v_ins = max(30, round(88 * scale * v_vm))
    grants_banish = (
        int(getattr(state.continent, "wheel_banishes", 0)) < MAX_WHEEL_BANISHES
        and rng.random() < 0.18
    )
    vault_tags = [f"+{v_gold} Gold", f"+{v_ins} Insight"]
    if grants_banish:
        vault_tags.append("★ Wheel Banish Seal!")
    vault_desc = (
        "Crack the town treasury for Gold, Insight, AND a rare Wheel Banish Seal!"
        if grants_banish
        else "Crack the abandoned town treasury for a rich haul of Gold and Citadel Insight."
    )

    districts = [
        {
            "district_id": "ruins_armory",
            "label": "Ruined Armory",
            "rarity": "rare" if grants_rare_crate else "uncommon",
            "grants_rare_crate": grants_rare_crate,
            "reward": {} if grants_rare_crate else {"salvage": arm_sal},
            "stat_tags": arm_tags,
            "description": arm_desc,
            "is_rich_haul": (not grants_rare_crate) and arm_rich,
            "variance_pct": _variance_pct(arm_vm) if not grants_rare_crate else 0,
        },
        {
            "district_id": "ruins_apothecary",
            "label": "Overgrown Apothecary",
            "rarity": picked_b.rarity if picked_b is not None else "common",
            "blessing_id": picked_b.effect_id if picked_b is not None else "",
            "heal_pct": 18,
            "stat_tags": apo_tags,
            "description": apo_desc,
            "is_rich_haul": False,
            "variance_pct": 0,
        },
        {
            "district_id": "ruins_vault",
            "label": "Mayor's Vault",
            "rarity": "rare" if grants_banish else "fixed",
            "grants_banish": grants_banish,
            "reward": {"gold": v_gold, "insight": v_ins},
            "stat_tags": vault_tags,
            "description": vault_desc,
            "is_rich_haul": v_rich,
            "variance_pct": _variance_pct(v_vm),
        },
    ]
    return {
        "node_id": node_id,
        "kind": "ruins",
        "title": title,
        "subtitle": "Lanterns flicker across the ruined frontier square. Choose 1 district to scavenge:",
        "heirloom_found": heirloom,
        "rng_seed": rng_seed,
        "districts": districts,
        "ledger": ledger_dict or {},
    }


def _enter_elite_arena_node(
    state: CampaignState,
    node: MapNode,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration],
    ledger: TurnLedger,
    rng_seed: int,
) -> tuple[bool, str]:
    """Run a high-stakes Cursed Arena Champion Trial awarding Rare+ Relics & elevated pity."""
    assert state.continent is not None
    region = state.continent.region
    s_hp, s_atk, s_def = _compute_skirmish_stats(
        state.continent.number,
        state.continent.region_index,
        state.continent.difficulty_scale,
        state.citadel.deck_profile.boss_intensity_mult,
    )
    champ_hp = round(s_hp * 1.18)
    champ_atk = round(s_atk * 1.12)
    champ_def = round(s_def * 1.10)
    enemies_spec = build_encounter_enemies(
        encounter_style="pack",
        biome_id=region.biome_id,
        base_name="Arena Champions",
        base_hp=champ_hp,
        base_atk=champ_atk,
        base_def=champ_def,
        seed=rng_seed ^ 0xE117E,
    )
    for sp in enemies_spec:
        sp["name"] = f"Champion {sp['name']}"

    replay = run_auto_battle(
        state=state,
        enemy_name=f"{node.title.split(' — ')[0]} Champions",
        is_boss=False,
        biome_id=region.biome_id,
        enemy_hp=champ_hp,
        enemy_atk=champ_atk,
        enemy_def=champ_def,
        ledger=ledger,
        seed=rng_seed ^ 0xE117E,
        enemies_spec=enemies_spec,
        encounter_label="Cursed Arena Trial",
    )
    _consume_single_battle_tonics(state)
    _record_battle_stats(state, replay, "duo", is_boss=False)
    if not replay["victory"]:
        _trigger_region_checkpoint_reset(state, config, calibration, "Arena Champions", replay)
        return True, "Fallen in the Cursed Arena! Region Checkpoint Reset triggered."

    state.continent.hero_hp.update(replay["final_hero_hp"])
    sync_hero_hp_map(state)
    rng = random.Random(rng_seed ^ 0xE117F)
    base_var, base_rich = _roll_variance(rng)
    effort_bonus = (1.0 + 0.04 * max(0.0, ledger.avg_difficulty - 4.0) + 0.02 * ledger.overdue_cards) * 1.55
    gold_loot = max(20, round((42.0 + state.continent.number * 9.0) * effort_bonus * base_var))
    grit_loot = max(16, round((26.0 + ledger.hard_count * 1.2) * effort_bonus * base_var))
    salvage_loot = max(16, round((22.0 + ledger.overdue_cards * 0.9) * effort_bonus * base_var))
    state.resources.add(ResourceBundle(gold=gold_loot, grit=grit_loot, salvage=salvage_loot))

    heirloom = roll_ultra_rare_heirloom(state, "elite", rng_seed)
    advance_pity(state.citadel, "hero_gear", 15.0)
    draft_relics = _pick_shop_relics(state, count=2, rng_seed=rng_seed ^ 0xE117E, min_rarity="rare")
    _, skip_sal = relic_dismantle_payout(draft_relics[0], ascension=state.continent.ascension) if draft_relics else (0, 60)

    rich_note = " (✦ Rich Haul!)" if base_rich else ""
    state.active_node_offer = {
        "node_id": node.node_id,
        "kind": "skirmish",
        "is_elite_arena": True,
        "title": "Cursed Arena Conquered!",
        "subtitle": (
            f"Looted +{gold_loot} Gold, +{grit_loot} Grit, +{salvage_loot} Salvage{rich_note}! "
            "Claim or Dismantle 1 Rare+ Arena Trophy Relic:"
        ),
        "battle_replay": replay,
        "heirloom_found": heirloom,
        "spoils_choices": [],
        "draft_relics": draft_relics,
        "bonus_tonic_id": None,
        "bonus_tonic_claimed": False,
        "base_loot": {"gold": int(gold_loot), "grit": int(grit_loot), "salvage": int(salvage_loot)},
        "base_loot_rich_haul": base_rich,
        "base_loot_variance_pct": _variance_pct(base_var),
        "skip_salvage_bonus": skip_sal,
        "ledger": ledger.to_dict(),
    }
    return True, "Conquered the Cursed Arena Champions!"


def debug_launch_poi_preview(
    state: CampaignState,
    config: AddonConfig,
    poi_kind: str = "cavern",
) -> str:
    """Sandbox helper to preview Forgotten Cavern, Abandoned Town, or Cursed Arena immediately."""
    ensure_campaign_initialized(state, config)
    assert state.continent is not None
    region = state.continent.region
    seed = 7777 + state.total_turns_resolved * 19 + len(poi_kind) * 31
    if poi_kind == "ruins":
        state.active_node_offer = _build_ruins_offer(
            state, region.current_node_id, "[Sandbox] Abandoned Town", seed, include_heirloom=False
        )
        return "Opened Abandoned Town preview!"
    if poi_kind == "elite":
        dummy = MapNode(
            node_id=region.current_node_id, col=5, row=1, kind="elite",
            title="Cursed Arena — Champion Trial (3 Foes)", encounter_style="elite_champion", enemy_count=3,
        )
        _, msg = _enter_elite_arena_node(state, dummy, config, None, TurnLedger(cards_reviewed=50), seed)
        return f"[Sandbox] {msg}"
    state.active_node_offer = _build_cavern_offer(
        state, region.current_node_id, "[Sandbox] Forgotten Cavern", seed, include_heirloom=False
    )
    return "Opened Forgotten Cavern preview!"


def enter_map_node(
    state: CampaignState,
    node_id: str,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> tuple[bool, str]:
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None

    if state.active_node_offer is not None:
        return False, "Finish your current Campfire decision first."

    region = state.continent.region
    reachable_ids = {n.node_id for n in get_reachable_nodes(region)}
    if node_id not in reachable_ids:
        return False, "That frontier node is not reachable yet."

    if state.banked_turns <= 0:
        return False, "No banked turns available. Complete more reviews to bank a turn!"

    state.banked_turns -= 1
    ledger = state.pending_ledgers.pop(0) if state.pending_ledgers else TurnLedger()
    state.total_turns_resolved += 1
    state.continent.turns_in_continent += 1
    region.turns_spent += 1

    node = region.nodes[node_id]
    region.current_node_id = node_id
    mods = aggregate_party_and_citadel_mods(state)
    discount = mods.get("shop_discount", 0.0)
    rng_seed = state.continent.seed + state.total_turns_resolved * 71 + node.col * 17 + node.row

    if node.kind == "outpost":
        state.active_node_offer = _build_outpost_offer(
            state,
            node_id=node_id,
            title=node.title,
            rng_seed=rng_seed,
            discount=discount,
            ledger_dict=ledger.to_dict(),
        )
        return True, f"Arrived at {node.title}."

    if node.kind == "skirmish":
        rng = random.Random(rng_seed)
        raider_name = rng.choice(SKIRMISH_ENEMY_NAMES.get(region.biome_id, ("Frontier Raiders",)))
        s_hp, s_atk, s_def = _compute_skirmish_stats(
            state.continent.number,
            state.continent.region_index,
            state.continent.difficulty_scale,
            state.citadel.deck_profile.boss_intensity_mult,
        )
        enc_style = node.encounter_style if node.encounter_style in ("pack", "swarm", "duo") else "pack"
        # Give 5-Enemy Swarms & Elite Duos sharper teeth in Regions 3-5 (with higher loot payoff!)
        reg_idx = state.continent.region_index
        if enc_style == "swarm" and reg_idx >= 2:
            teeth = 1.0 + 0.06 * (reg_idx - 1)
            s_hp = round(s_hp * teeth)
            s_atk = round(s_atk * teeth)
        elif enc_style == "duo" and reg_idx >= 2:
            teeth = 1.0 + 0.05 * (reg_idx - 1)
            s_hp = round(s_hp * teeth)
            s_atk = round(s_atk * teeth)

        enc_label = {
            "swarm": "5-Enemy Swarm",
            "pack": "3-Enemy Pack",
            "duo": "Elite Duo",
        }.get(enc_style, "Frontier Skirmish")
        enemies_spec = build_encounter_enemies(
            encounter_style=enc_style,
            biome_id=region.biome_id,
            base_name=raider_name,
            base_hp=s_hp,
            base_atk=s_atk,
            base_def=s_def,
            seed=rng_seed,
        )
        replay = run_auto_battle(
            state=state,
            enemy_name=raider_name,
            is_boss=False,
            biome_id=region.biome_id,
            enemy_hp=s_hp,
            enemy_atk=s_atk,
            enemy_def=s_def,
            ledger=ledger,
            seed=rng_seed,
            enemies_spec=enemies_spec,
            encounter_label=enc_label,
        )
        _consume_single_battle_tonics(state)
        _record_battle_stats(state, replay, enc_style, is_boss=False)

        if not replay["victory"]:
            _trigger_region_checkpoint_reset(state, config, calibration, raider_name, replay)
            return True, f"Defeated by {raider_name}! Region Checkpoint Reset triggered."

        # Persist individual Hero HP after skirmish
        state.continent.hero_hp.update(replay["final_hero_hp"])
        sync_hero_hp_map(state)

        risk_mult = 1.35 if enc_style == "swarm" else (1.22 if enc_style == "duo" else 1.0)
        effort_bonus = (1.0 + 0.04 * max(0.0, ledger.avg_difficulty - 4.0) + 0.02 * ledger.overdue_cards) * risk_mult
        base_var, base_rich = _roll_variance(rng)
        gold_loot = max(10, round((42.0 + state.continent.number * 9.0) * effort_bonus * base_var))
        grit_loot = max(10, round((26.0 + ledger.hard_count * 1.2) * effort_bonus * base_var))
        salvage_loot = max(10, round((22.0 + ledger.overdue_cards * 0.9) * effort_bonus * base_var))
        state.resources.add(ResourceBundle(gold=gold_loot, grit=grit_loot, salvage=salvage_loot))

        # Trim Skirmish Relic drops (~50% lower) so 6-slot packs stay curated and Outposts/Bosses feel special!
        base_drop = 0.10 if len(state.continent.expedition_relics) < 2 else 0.05
        relic_drop_chance = base_drop + (0.07 if enc_style == "swarm" else (0.04 if enc_style == "duo" else 0.0))
        bonus_relic_ids = (
            _pick_shop_relics(state, count=1, rng_seed=rng_seed)
            if rng.random() < relic_drop_chance
            else []
        )
        # Roll Skirmish bonus War Tonic ONLY on tough Duo / Swarm clashes (cuts throwaway Tonic spam!):
        # 1.25% Region-long Mythic Elixir OR 3.5% Common War Tonic
        bonus_tonic_id: Optional[str] = None
        if enc_style in ("duo", "swarm"):
            tonic_roll = rng.random()
            if tonic_roll < BATTLE_EXCLUSIVE_MYTHIC_TONIC_CHANCE:
                if "warlords_blood_distillate" not in state.continent.active_tonics:
                    bonus_tonic_id = "warlords_blood_distillate"
            elif tonic_roll < BATTLE_EXCLUSIVE_MYTHIC_TONIC_CHANCE + SKIRMISH_COMMON_TONIC_CHANCE:
                active_t = set(state.continent.active_tonics)
                common_tonics = [
                    tid for tid, tdef in WAR_TONICS.items()
                    if tdef.rarity == "common" and not tdef.exclusive_source and tid not in active_t
                ] or [
                    tid for tid, tdef in WAR_TONICS.items()
                    if tdef.rarity == "common" and not tdef.exclusive_source
                ]
                if common_tonics:
                    bonus_tonic_id = rng.choice(common_tonics)

        spoils_scale = (1.0 + 0.14 * state.continent.ascension + 0.08 * state.continent.region_index) * risk_mult
        wc_var, wc_rich = _roll_variance(rng)
        wc_gold = max(15, round(55 * spoils_scale * wc_var))
        wc_salvage = max(10, round(35 * spoils_scale * wc_var))
        fb_var, fb_rich = _roll_variance(rng)
        fb_grit = max(10, round(32 * spoils_scale * fb_var))
        skip_var, _ = _roll_variance(rng)
        if bonus_relic_ids:
            _, skip_sal_base = relic_dismantle_payout(bonus_relic_ids[0], ascension=state.continent.ascension)
            skip_salvage = max(20, int(skip_sal_base))
        else:
            skip_salvage = max(20, round(35 * spoils_scale * skip_var))

        spoils_choices = [
            {
                "spoils_id": "war_chest",
                "rarity": "fixed",
                "label": "War Chest",
                "stat_tags": [f"+{wc_gold} Gold", f"+{wc_salvage} Salvage"],
                "description": "Claim captured coin and frontier salvage for Outposts & Citadel.",
                "reward": {"gold": wc_gold, "salvage": wc_salvage},
                "heal_pct": 0,
                "is_rich_haul": wc_rich,
                "variance_pct": _variance_pct(wc_var),
            },
            {
                "spoils_id": "field_bandage",
                "rarity": "fixed",
                "label": "Field Bandage & Trophies",
                "stat_tags": ["+15% Squad HP", f"+{fb_grit} Grit"],
                "description": "Tend every Hero's wounds after the clash and claim extra Grit.",
                "reward": {"grit": fb_grit},
                "heal_pct": 15,
                "is_rich_haul": fb_rich,
                "variance_pct": _variance_pct(fb_var),
            },
        ]

        rich_note = " (✦ Rich Haul!)" if base_rich else ""
        state.active_node_offer = {
            "node_id": node_id,
            "kind": "skirmish",
            "title": f"Victory vs. {raider_name}!",
            "subtitle": (
                f"Looted +{gold_loot} Gold, +{grit_loot} Grit, +{salvage_loot} Salvage{rich_note}. "
                + ("Bonus Relic discovered! Claim 1 reward:" if bonus_relic_ids else "Choose 1 Battlefield Spoil:")
            ),
            "battle_replay": replay,
            "spoils_choices": spoils_choices,
            "draft_relics": bonus_relic_ids,
            "bonus_tonic_id": bonus_tonic_id,
            "bonus_tonic_claimed": False,
            "base_loot": {"gold": int(gold_loot), "grit": int(grit_loot), "salvage": int(salvage_loot)},
            "base_loot_rich_haul": base_rich,
            "base_loot_variance_pct": _variance_pct(base_var),
            "skip_salvage_bonus": skip_salvage,
            "ledger": ledger.to_dict(),
        }
        return True, f"Defeated {raider_name}!"

    if node.kind == "shrine":
        state.active_node_offer = _build_shrine_offer(
            state,
            node_id=node_id,
            rng_seed=rng_seed,
            ledger_dict=ledger.to_dict(),
            include_heirloom=True,
            shrine_event_id=node.shrine_event_id,
        )
        return True, f"Discovered {state.active_node_offer['title']}."

    if node.kind == "convoy":
        state.active_node_offer = _build_convoy_offer(
            state,
            node_id=node_id,
            title=node.title,
            rng_seed=rng_seed,
            ledger_dict=ledger.to_dict(),
            force_contraband=False,
            allow_contraband=True,
        )
        return True, f"Rendezvous with {node.title}."

    if node.kind == "cavern":
        state.active_node_offer = _build_cavern_offer(
            state,
            node_id=node_id,
            title=node.title,
            rng_seed=rng_seed,
            ledger_dict=ledger.to_dict(),
        )
        return True, f"Discovered {node.title}."

    if node.kind == "ruins":
        state.active_node_offer = _build_ruins_offer(
            state,
            node_id=node_id,
            title=node.title,
            rng_seed=rng_seed,
            ledger_dict=ledger.to_dict(),
        )
        return True, f"Entered {node.title}."

    if node.kind == "elite":
        return _enter_elite_arena_node(state, node, config, calibration, ledger, rng_seed)

    # --- Region Boss Live Auto-Battle Showdown ---
    b_hp_base, _b_atk, b_def = _compute_boss_stats(
        state.continent.number,
        state.continent.region_index,
        state.continent.difficulty_scale,
        state.citadel.deck_profile.boss_intensity_mult,
    )
    boss_max = max(60, node.boss_max_hp or b_hp_base)
    boss_cur = max(30, node.boss_hp or boss_max)
    hp_ratio = min(1.0, boss_cur / max(1, boss_max))
    b_type = region.boss_encounter_type if region.boss_encounter_type in ("solo", "escorts", "twins") else "solo"
    b_label = {
        "solo": "Solo Titan",
        "escorts": "Boss + 2 Escorts",
        "twins": "Twin Bosses",
    }[b_type]
    boss_specs = build_encounter_enemies(
        encounter_style=f"boss_{b_type}",
        biome_id=region.biome_id,
        base_name=region.boss_name,
        base_hp=boss_max,
        base_atk=max(12, node.boss_attack or _b_atk),
        base_def=b_def,
        seed=rng_seed,
        boss_hp_ratio=hp_ratio,
    )
    replay = run_auto_battle(
        state=state,
        enemy_name=region.boss_name,
        is_boss=True,
        biome_id=region.biome_id,
        enemy_hp=boss_cur,
        enemy_atk=max(12, node.boss_attack or _b_atk),
        enemy_def=b_def,
        ledger=ledger,
        seed=rng_seed,
        enemies_spec=boss_specs,
        encounter_label=b_label,
    )
    state.continent.active_tonics.clear()
    _record_battle_stats(state, replay, f"boss_{b_type}", is_boss=True, boss_format=b_type)

    if replay["victory"]:
        node.boss_hp = 0
        node.cleared = True
        state.total_bosses_slain += 1
        sync_hero_hp_map(state, full_heal=True)

        reward_scale = 1.0 + 0.18 * state.continent.ascension + 0.10 * state.continent.region_index
        boss_rng = random.Random(rng_seed ^ 0xB055)
        boss_var, boss_rich = _roll_variance(boss_rng)
        boss_reward = ResourceBundle(
            gold=max(25, round(155 * reward_scale * boss_var)),
            grit=max(20, round(85 * reward_scale * boss_var)),
            insight=max(20, round(95 * reward_scale * boss_var)),
            salvage=max(25, round(120 * reward_scale * boss_var)),
        )
        state.resources.add(boss_reward)
        # Boss victories NEVER drop a 1-battle War Tonic (squad heals & advances to next Region/Continent!)
        boss_bonus_tonic_id: Optional[str] = None
        is_cont_boss = state.continent.region_index + 1 >= state.continent.total_regions
        heirloom = roll_ultra_rare_heirloom(
            state, "continent_boss" if is_cont_boss else "boss", rng_seed
        )

        if is_cont_boss:
            boss_loot = {
                "gold": int(boss_reward.gold),
                "grit": int(boss_reward.grit),
                "insight": int(boss_reward.insight),
                "salvage": int(boss_reward.salvage),
            }
            _advance_region_or_continent(
                state,
                config,
                calibration,
                battle_replay=replay,
                boss_loot=boss_loot,
                heirloom_found=heirloom,
                boss_name=region.boss_name,
                bonus_tonic_id=boss_bonus_tonic_id,
                base_loot_rich_haul=boss_rich,
                base_loot_variance_pct=_variance_pct(boss_var),
            )
            return True, f"Defeated {region.boss_name} — Continent Reclaimed!"
        else:
            trophy_min_rarity = "rare" if state.continent.region_index >= 2 else "uncommon"
            mythic_or_rare = _pick_shop_relics(state, count=3, rng_seed=rng_seed, min_rarity=trophy_min_rarity)
            rich_note = " • ✦ Rich Haul!" if boss_rich else ""
            state.active_node_offer = {
                "node_id": node_id,
                "kind": "boss_victory",
                "is_continent_boss": False,
                "biome_id": region.biome_id,
                "boss_name": region.boss_name,
                "title": f"{region.boss_name} Vanquished!",
                "subtitle": (
                    f"Squad healed to 100% • Looted +{int(boss_reward.gold)}G "
                    f"+{int(boss_reward.grit)}Gr +{int(boss_reward.insight)}I +{int(boss_reward.salvage)}S{rich_note}. "
                    f"Claim 1 Trophy Relic to advance!"
                ),
                "battle_replay": replay,
                "heirloom_found": heirloom,
                "draft_relics": mythic_or_rare,
                "bonus_tonic_id": boss_bonus_tonic_id,
                "bonus_tonic_claimed": False,
                "base_loot": {
                    "gold": int(boss_reward.gold),
                    "grit": int(boss_reward.grit),
                    "insight": int(boss_reward.insight),
                    "salvage": int(boss_reward.salvage),
                },
                "base_loot_rich_haul": boss_rich,
                "base_loot_variance_pct": _variance_pct(boss_var),
                "carry_relics": [],
                "ledger": ledger.to_dict(),
            }
            return True, f"Defeated {region.boss_name}!"

    _trigger_region_checkpoint_reset(state, config, calibration, region.boss_name, replay)
    return True, f"Defeated by {region.boss_name}! Region Checkpoint Reset triggered."


def _grant_relic(state: CampaignState, relic_id: str) -> str:
    if state.continent is None or relic_id not in RELICS:
        return ""
    if relic_id not in state.continent.expedition_relics:
        state.continent.expedition_relics.append(relic_id)
    if relic_id not in state.citadel.discovered_relics:
        state.citadel.discovered_relics.append(relic_id)
    sync_hero_hp_map(state)
    return RELICS[relic_id].name


def _parse_relic_action(action_id: str, prefix: str) -> tuple[str, Optional[str], bool]:
    """Parse '<prefix>:<rid>', '<prefix>:<rid>:replace:<old_rid>', or '<prefix>:<rid>:dismantle'."""
    rest = action_id[len(prefix) + 1 :]
    if ":replace:" in rest:
        rid, old_rid = rest.split(":replace:", 1)
        return rid, old_rid, False
    if rest.endswith(":dismantle"):
        return rest[: -len(":dismantle")], None, True
    return rest, None, False


def _apply_relic_with_pack_cap(
    state: CampaignState,
    incoming_rid: str,
    replace_rid: Optional[str] = None,
    dismantle_incoming: bool = False,
) -> tuple[bool, str]:
    """Equip incoming Relic (enforcing MAX_EXPEDITION_RELICS=6) or swap/dismantle for Insight + Salvage."""
    if state.continent is None or incoming_rid not in RELICS:
        return False, "Unknown Relic."
    cont = state.continent
    rname = RELICS[incoming_rid].name
    if incoming_rid not in state.citadel.discovered_relics:
        state.citadel.discovered_relics.append(incoming_rid)

    if dismantle_incoming:
        d_ins, d_sal = relic_dismantle_payout(incoming_rid, ascension=cont.ascension, temp_polish=0)
        state.resources.add(ResourceBundle(insight=float(d_ins), salvage=float(d_sal)))
        return (
            True,
            f"Dismantled {rname} into +{d_ins} Insight & +{d_sal} Salvage (Blueprint kept)!",
        )

    if incoming_rid in cont.expedition_relics:
        return True, f"{rname} is already equipped."

    if len(cont.expedition_relics) < MAX_EXPEDITION_RELICS:
        _grant_relic(state, incoming_rid)
        return True, f"Equipped {rname}!"

    if replace_rid and replace_rid in cont.expedition_relics:
        idx = cont.expedition_relics.index(replace_rid)
        old_name = RELICS[replace_rid].name if replace_rid in RELICS else replace_rid
        old_polish = int(cont.temp_relic_polish.get(replace_rid, 0))
        d_ins, d_sal = relic_dismantle_payout(replace_rid, ascension=cont.ascension, temp_polish=old_polish)
        cont.expedition_relics[idx] = incoming_rid
        cont.temp_relic_polish.pop(replace_rid, None)
        state.resources.add(ResourceBundle(insight=float(d_ins), salvage=float(d_sal)))
        sync_hero_hp_map(state)
        return (
            True,
            f"Swapped {old_name} → {rname} (+{d_ins} Insight, +{d_sal} Salvage)!",
        )

    return False, f"Active Relic pack is full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — choose a Relic to replace or dismantle."


def _damage_region_boss(state: CampaignState, pct: float) -> str:
    if state.continent is None or pct <= 0:
        return ""
    for node in state.continent.region.nodes.values():
        if node.kind == "boss" and not node.cleared and node.boss_hp > 0:
            floor_hp = max(60, round(node.boss_max_hp * 0.75))
            if node.boss_hp <= floor_hp:
                return " Region Boss outer wards are already shattered!"
            dmg = max(15, round(node.boss_max_hp * pct))
            node.boss_hp = max(floor_hp, node.boss_hp - dmg)
            return " Region Boss outer wards weakened!"
    return ""


def _advance_region_or_continent(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
    *,
    battle_replay: Optional[dict[str, Any]] = None,
    boss_loot: Optional[dict[str, int]] = None,
    heirloom_found: Optional[dict[str, str]] = None,
    boss_name: str = "",
    bonus_tonic_id: Optional[str] = None,
    base_loot_rich_haul: bool = False,
    base_loot_variance_pct: int = 0,
) -> str:
    assert state.continent is not None
    cont = state.continent
    cont.region.completed = True

    if cont.region_index + 1 < cont.total_regions:
        cont.region_index += 1
        cont.active_region_blessings.clear()
        subdeck = _pick_subdeck_name(cont.region_index, config, calibration)
        cont.region = generate_region_map(
            continent_number=cont.number,
            region_index=cont.region_index,
            seed=cont.seed,
            ascension=cont.ascension,
            boss_intensity_mult=state.citadel.deck_profile.boss_intensity_mult,
            difficulty_scale=cont.difficulty_scale,
            subdeck_name=subdeck,
        )
        sync_hero_hp_map(state, full_heal=True)
        return f" Advanced to Region {cont.region_index + 1}/{cont.total_regions}: {cont.region.name}!"

    rarity_order = {"mythic": 3, "rare": 2, "uncommon": 1, "common": 0}
    forged = state.citadel.forged_relic_levels
    carry_candidates = [rid for rid in cont.expedition_relics if rid in RELICS]
    carry_candidates.sort(
        key=lambda rid: (
            -rarity_order.get(RELICS[rid].rarity, 0),
            -int(forged.get(rid, 0)),
            RELICS[rid].name,
        )
    )
    prev_num = cont.number
    prev_name = cont.name
    prev_scale = cont.difficulty_scale
    prev_cards = cont.cards_in_continent
    prev_overdue = cont.overdue_in_continent
    prev_turns = cont.turns_in_continent
    prev_resets = cont.resets_in_continent
    prev_banishes = min(MAX_WHEEL_BANISHES, max(0, int(getattr(cont, "wheel_banishes", 0))))

    mon_name = MONUMENT_NAMES[(prev_num - 1) % len(MONUMENT_NAMES)]
    mon_passive = "Permanent +4% to all 4 yields, +2 Hero ATK & +8 Hero HP."
    monument = ContinentMonument(
        continent_number=prev_num,
        continent_name=prev_name,
        monument_name=mon_name,
        passive_summary=mon_passive,
        completed_ts=time.time(),
        cards_reviewed=prev_cards,
        overdue_cleared=prev_overdue,
        turns_taken=prev_turns,
    )
    state.monuments.append(monument)

    # Between-Continent Guided Escalation Power Evaluation!
    next_scale, eval_note = evaluate_next_continent_difficulty(state, cont)
    scale_tag = "Clean Sweep" if prev_resets == 0 else ("Balanced" if prev_resets == 1 else "Tempered")
    next_num = prev_num + 1
    state.continent = create_continent(
        next_num,
        config,
        calibration,
        state.citadel.deck_profile,
        difficulty_scale=next_scale,
        difficulty_eval_note=eval_note,
    )
    sync_hero_hp_map(state, full_heal=True)

    # Unified Full-Screen Continent Reclaimed Ceremony (replaces intermediate split-screen Boss Victory)
    state.active_node_offer = {
        "node_id": state.continent.region.current_node_id,
        "kind": "continent_complete",
        "title": f"Continent {prev_num} Reclaimed",
        "prev_continent_number": prev_num,
        "prev_continent_name": prev_name,
        "monument_name": mon_name,
        "monument_passive": mon_passive,
        "boss_name": boss_name,
        "boss_loot": boss_loot,
        "heirloom_found": heirloom_found,
        "bonus_tonic_id": bonus_tonic_id,
        "bonus_tonic_claimed": False,
        "base_loot_rich_haul": base_loot_rich_haul,
        "base_loot_variance_pct": base_loot_variance_pct,
        "battle_replay": battle_replay,
        "cards_reviewed": prev_cards,
        "overdue_cleared": prev_overdue,
        "turns_taken": prev_turns,
        "resets_in_continent": prev_resets,
        "carry_relics": carry_candidates,
        "banish_seals": prev_banishes,
        "banished_relics": [],
        "wheel_result_relic_id": None,
        "banish_refund": None,
        "next_continent_number": next_num,
        "next_continent_name": state.continent.name,
        "prev_scale": round(prev_scale, 2),
        "next_scale": round(next_scale, 2),
        "scale_tag": scale_tag,
        "eval_note": eval_note,
    }
    return (
        f" CONTINENT RECLAIMED! Erected '{mon_name}' and launched Continent {next_num}: "
        f"{state.continent.name}! ({eval_note})"
    )


def resolve_node_choice(
    state: CampaignState,
    action_id: str,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> tuple[bool, str]:
    offer = state.active_node_offer
    if offer is None or state.continent is None:
        return False, "No active Campfire decision."

    kind = offer["kind"]
    node = state.continent.region.nodes.get(offer["node_id"])

    if kind == "outpost":
        if action_id == "leave":
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, "Departed Outpost."

        if action_id == "rest":
            if offer.get("rested"):
                return False, "Already rested at this Outpost."
            cost = ResourceBundle(gold=float(offer.get("rest_cost", 35)))
            if not state.resources.spend(cost):
                return False, "Not enough Gold to rest."
            gained = heal_all_heroes_pct(state, float(offer.get("rest_heal_pct", 38)))
            offer["rested"] = True
            return True, f"Campfire Rest healed all Heroes for +{gained} total Vitality!"

        if action_id == "reroll":
            purchases_used = int(offer.get("purchases_used", 0))
            max_purchases = int(offer.get("max_purchases", MAX_OUTPOST_PURCHASES))
            if purchases_used >= max_purchases:
                return False, f"Outpost purchase limit reached ({purchases_used}/{max_purchases}) — Reroll disabled."

            items = list(offer.get("items", []))
            reroll_count = int(offer.get("reroll_count", 0))
            cur_cost = int(offer.get("reroll_cost", 25))
            if state.free_shop_rerolls > 0:
                state.free_shop_rerolls -= 1
                msg = "Used 1 Deep Flow free reroll — refreshed all 3 Mystery Slots!"
            else:
                cost = ResourceBundle(gold=float(cur_cost))
                if not state.resources.spend(cost):
                    return False, f"Not enough Gold to reroll (need {cur_cost}G)."
                msg = f"Spent {cur_cost} Gold to refresh all 3 Outpost slots!"

            mods = aggregate_party_and_citadel_mods(state)
            discount = mods.get("shop_discount", 0.0)
            avoid = {_slot_identity_key(it) for it in items if _slot_identity_key(it)}
            seed_val = (
                int(time.time() * 1000)
                ^ ((reroll_count + 1) * 197 + purchases_used * 37 + len(state.continent.expedition_relics) * 13)
            )
            offer["items"] = _generate_outpost_slots(
                state,
                rng_seed=seed_val,
                discount=discount,
                count=max(3, len(items)),
                avoid_keys=avoid,
            )
            next_count = reroll_count + 1
            offer["reroll_count"] = next_count
            # Escalate reroll cost after each reroll: 25G -> 40G -> 70G -> 115G -> 185G...
            offer["reroll_cost"] = max(cur_cost + 15, int(round((25.0 * (1.65 ** next_count)) / 5.0) * 5))
            return True, msg

        if action_id.startswith("buy_slot:") or action_id.startswith("buy:"):
            purchases_used = int(offer.get("purchases_used", 0))
            max_purchases = int(offer.get("max_purchases", MAX_OUTPOST_PURCHASES))
            if purchases_used >= max_purchases:
                return False, f"Outpost purchase limit reached ({purchases_used}/{max_purchases})."

            items = offer.get("items", [])
            slot: Optional[dict[str, Any]] = None
            replace_rid: Optional[str] = None
            dismantle_inc = False

            if action_id.startswith("buy_slot:"):
                raw_idx, replace_rid, dismantle_inc = _parse_relic_action(action_id, "buy_slot")
                try:
                    s_idx = int(raw_idx)
                except ValueError:
                    return False, "Invalid Outpost slot."
                if 0 <= s_idx < len(items) and not items[s_idx].get("bought"):
                    slot = items[s_idx]
            else:
                target_rid, replace_rid, dismantle_inc = _parse_relic_action(action_id, "buy")
                for it in items:
                    if it.get("slot_type", "relic") == "relic" and it.get("relic_id") == target_rid and not it.get("bought"):
                        slot = it
                        break

            if slot is None:
                return False, "Item unavailable or already purchased."

            cost = ResourceBundle(gold=float(slot.get("price_gold", 0)))
            if not state.resources.can_afford(cost):
                return False, "Not enough Gold for this offering."

            stype = str(slot.get("slot_type", "relic"))
            if stype == "relic":
                target_rid = str(slot["relic_id"])
                if (
                    not dismantle_inc
                    and len(state.continent.expedition_relics) >= MAX_EXPEDITION_RELICS
                    and (not replace_rid or replace_rid not in state.continent.expedition_relics)
                ):
                    return False, f"Relic pack full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — select a Relic to swap."
                state.resources.spend(cost)
                slot["bought"] = True
                offer["purchases_used"] = purchases_used + 1
                ok_r, msg_r = _apply_relic_with_pack_cap(state, target_rid, replace_rid, dismantle_inc)
                return ok_r, f"{msg_r} ({int(cost.gold)}G)"

            if stype == "tonic":
                eid = str(slot.get("effect_id", ""))
                tdef = WAR_TONICS.get(eid)
                if tdef is None:
                    return False, "Unknown War Tonic."
                if eid in state.continent.active_tonics:
                    return False, f"{tdef.name} is already active for your next battle."
                if replace_rid is not None and replace_rid not in state.continent.active_tonics:
                    return False, "Selected War Tonic slot is no longer active."
                state.resources.spend(cost)
                ok_t, msg_t = _apply_tonic_or_blessing(state, "tonic", eid, replace_id=replace_rid)
                slot["bought"] = True
                offer["purchases_used"] = purchases_used + 1
                return ok_t, f"{msg_t.rstrip('!')} ({int(cost.gold)}G)!"

            if stype == "blessing":
                eid = str(slot.get("effect_id", ""))
                bdef = REGION_BLESSINGS.get(eid)
                if bdef is None:
                    return False, "Unknown Region Blessing."
                if eid in state.continent.active_region_blessings:
                    return False, f"{bdef.name} is already active for this Region."
                if replace_rid is not None and replace_rid not in state.continent.active_region_blessings:
                    return False, "Selected Region Blessing slot is no longer active."
                state.resources.spend(cost)
                ok_b, msg_b = _apply_tonic_or_blessing(state, "blessing", eid, replace_id=replace_rid)
                slot["bought"] = True
                offer["purchases_used"] = purchases_used + 1
                return ok_b, f"{msg_b.rstrip('!')} ({int(cost.gold)}G)!"

            if stype == "caravan":
                rewards = slot.get("rewards") or {}
                state.resources.spend(cost)
                state.resources.add(ResourceBundle.from_dict(rewards))
                slot["bought"] = True
                offer["purchases_used"] = purchases_used + 1
                tags = ", ".join(slot.get("stat_tags", []))
                return True, f"Caravan Exchange complete: {tags} (-{int(cost.gold)}G)!"

            if stype == "forgemaster":
                tier_bonus = max(1, int(slot.get("tier_bonus", 1)))
                target_all = bool(slot.get("target_all", False))
                equipped_now = [r for r in state.continent.expedition_relics if r in RELICS]
                if target_all:
                    targets = equipped_now
                else:
                    targets = [r for r in slot.get("target_relic_ids", []) if r in equipped_now]
                if not targets:
                    return False, "Targeted Relic is no longer in your active pack."
                state.resources.spend(cost)
                for rid in targets:
                    state.continent.temp_relic_polish[rid] = state.continent.temp_relic_polish.get(rid, 0) + tier_bonus
                sync_hero_hp_map(state)
                slot["bought"] = True
                offer["purchases_used"] = purchases_used + 1
                t_txt = f"ALL {len(targets)} equipped Relics" if target_all else " & ".join(RELICS[r].name for r in targets)
                return True, f"Field Polish: +{tier_bonus} Temp Tier on {t_txt} for This Continent ({int(cost.gold)}G)!"

            if stype == "banish":
                cur_b = int(getattr(state.continent, "wheel_banishes", 0))
                if cur_b >= MAX_WHEEL_BANISHES:
                    return False, f"Wheel Banish Seals already at max ({MAX_WHEEL_BANISHES}/{MAX_WHEEL_BANISHES})."
                state.resources.spend(cost)
                state.continent.wheel_banishes = cur_b + 1
                slot["bought"] = True
                offer["purchases_used"] = purchases_used + 1
                return (
                    True,
                    f"Acquired Wheel Banish Seal ({state.continent.wheel_banishes}/{MAX_WHEEL_BANISHES}) ({int(cost.gold)}G)!",
                )

            return False, "Unknown Outpost offering."
        return False, "Unknown Outpost action."

    if kind == "skirmish":
        if action_id == "claim_bonus_tonic" or action_id.startswith("claim_bonus_tonic:"):
            bonus_tid = str(offer.get("bonus_tonic_id") or "")
            if not bonus_tid or offer.get("bonus_tonic_claimed"):
                return False, "Bonus War Tonic has already been claimed."
            _, replace_id, do_convert = _parse_effect_action(action_id)
            ok_t, msg_t = _apply_tonic_or_blessing(
                state, "tonic", bonus_tid, replace_id=replace_id, convert=do_convert
            )
            if ok_t:
                offer["bonus_tonic_claimed"] = True
            return ok_t, msg_t

        if action_id.startswith("spoils:"):
            sid = action_id.split(":", 1)[1]
            choice = next((c for c in offer.get("spoils_choices", []) if c["spoils_id"] == sid), None)
            if choice is None:
                return False, "Invalid Battlefield Spoils choice."
            rew = choice.get("reward", {})
            state.resources.add(
                ResourceBundle(
                    gold=float(rew.get("gold", 0)),
                    grit=float(rew.get("grit", 0)),
                    insight=float(rew.get("insight", 0)),
                    salvage=float(rew.get("salvage", 0)),
                )
            )
            heal_note = ""
            heal_pct = float(choice.get("heal_pct", 0))
            if heal_pct > 0:
                healed = heal_all_heroes_pct(state, heal_pct)
                heal_note = f" (+{healed} Squad HP)"
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Claimed {choice['label']}!{heal_note}"

        if action_id == "skip":
            bonus = float(offer.get("skip_salvage_bonus", 35))
            state.resources.salvage += bonus
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Salvaged battlefield for +{int(bonus)} Salvage."

        if action_id.startswith("draft:"):
            rid, replace_rid, dismantle_inc = _parse_relic_action(action_id, "draft")
            if rid not in offer.get("draft_relics", []):
                return False, "Invalid Relic draft choice."
            ok_r, msg_r = _apply_relic_with_pack_cap(state, rid, replace_rid, dismantle_inc)
            if not ok_r:
                return False, msg_r
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, msg_r
        return False, "Unknown Skirmish action."

    if kind == "shrine":
        base_action, replace_id, do_convert = _parse_effect_action(action_id)
        offer_choice = next(
            (oc for oc in offer.get("choices", []) if oc.get("choice_id") == base_action),
            None,
        )
        all_shrine_choices = {c.choice_id: c for ev in SHRINE_EVENTS for c in ev.choices}
        legacy_def = all_shrine_choices.get(base_action)
        event_title = str(offer.get("title") or "Ancient Shrine")

        if offer_choice is None and legacy_def is None:
            return False, "Unknown shrine choice."

        slot_kind = str((offer_choice or {}).get("slot_kind", "fixed"))
        if slot_kind == "scroll":
            sid = str((offer_choice or {}).get("scroll_id", ""))
            ok_sc, msg_sc = _apply_expedition_scroll(state, sid)
            if not ok_sc:
                return False, msg_sc
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Resolved {event_title}: {msg_sc}"
        if slot_kind in ("tonic", "blessing"):
            eid = str((offer_choice or {}).get("effect_id", ""))
            ok_eff, msg_eff = _apply_tonic_or_blessing(
                state, slot_kind, eid, replace_id=replace_id, convert=do_convert
            )
            if not ok_eff:
                return False, msg_eff
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Resolved {event_title}: {msg_eff}"

        raw_cost = (
            offer_choice.get("cost")
            if isinstance(offer_choice, dict) and offer_choice.get("cost") is not None
            else (legacy_def.cost if legacy_def is not None else {})
        )
        cost = ResourceBundle.from_dict(raw_cost)
        if not state.resources.spend(cost):
            return False, "Not enough resources for that choice."

        raw_reward = (
            offer_choice.get("reward")
            if isinstance(offer_choice, dict) and offer_choice.get("reward") is not None
            else (legacy_def.reward if legacy_def is not None else {})
        )
        hp_delta = int(
            offer_choice.get("hp_delta")
            if isinstance(offer_choice, dict) and offer_choice.get("hp_delta") is not None
            else (legacy_def.hp_delta if legacy_def is not None else 0)
        )
        boss_dmg_pct = float(
            offer_choice.get("boss_damage_pct")
            if isinstance(offer_choice, dict) and offer_choice.get("boss_damage_pct") is not None
            else (legacy_def.boss_damage_pct if legacy_def is not None else 0.0)
        )
        grant_relic_rarity = str(
            offer_choice.get("grant_relic_rarity")
            if isinstance(offer_choice, dict) and offer_choice.get("grant_relic_rarity") is not None
            else (legacy_def.grant_relic_rarity if legacy_def is not None else "")
        )
        choice_label = str(
            (offer_choice or {}).get("label")
            or (legacy_def.label if legacy_def is not None else base_action)
        )

        state.resources.add(ResourceBundle.from_dict(raw_reward))
        extra = ""
        if hp_delta > 0:
            healed = heal_all_heroes_pct(state, float(hp_delta))
            extra += f" Healed squad +{healed} HP."
        elif hp_delta < 0:
            lost = damage_all_heroes_pct(state, float(abs(hp_delta)))
            extra += f" Sacrificed {lost} squad HP."
        pending_swap_rid: Optional[str] = None
        crate_winner_rid: Optional[str] = None
        crate_pool: list[str] = []
        if grant_relic_rarity:
            rarity_order = ("common", "uncommon", "rare", "mythic")
            min_idx = rarity_order.index(grant_relic_rarity) if grant_relic_rarity in rarity_order else 2
            owned_set = set(state.continent.expedition_relics)
            unowned_elig = [
                rid for rid, rdef in RELICS.items()
                if rid not in owned_set and rarity_order.index(rdef.rarity) >= min_idx
            ]
            all_elig = [
                rid for rid, rdef in RELICS.items()
                if rarity_order.index(rdef.rarity) >= min_idx
            ]
            crate_pool = unowned_elig if len(unowned_elig) >= 4 else all_elig
            picked = _pick_shop_relics(state, count=1, min_rarity=grant_relic_rarity)
            if picked:
                winner_rid = picked[0]
                if winner_rid not in crate_pool:
                    crate_pool.append(winner_rid)
                if len(state.continent.expedition_relics) < MAX_EXPEDITION_RELICS:
                    extra += f" Claimed Relic: {_grant_relic(state, winner_rid)}!"
                    crate_winner_rid = winner_rid
                else:
                    pending_swap_rid = winner_rid
                    if pending_swap_rid not in state.citadel.discovered_relics:
                        state.citadel.discovered_relics.append(pending_swap_rid)
                    extra += f" Discovered {RELICS[pending_swap_rid].name} — choose a Relic to swap!"
        if boss_dmg_pct > 0:
            extra += _damage_region_boss(state, boss_dmg_pct)

        if node is not None:
            node.cleared = True
        if pending_swap_rid is not None:
            state.active_node_offer = {
                "node_id": offer["node_id"],
                "kind": "relic_swap",
                "title": f"Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — {RELICS[pending_swap_rid].name}",
                "subtitle": f"From {event_title}: choose an equipped Relic to dismantle & replace, or dismantle the incoming Relic.",
                "incoming_relic_id": pending_swap_rid,
                "source_title": event_title,
                "crate_pool": crate_pool,
                "rarity_weights": dict(SHRINE_CRATE_RARITY_WEIGHTS),
                "crate_spun": False,
            }
        elif crate_winner_rid is not None:
            state.active_node_offer = {
                "node_id": offer["node_id"],
                "kind": "relic_crate",
                "title": f"Sealed Relic Crate — {RELICS[crate_winner_rid].name}",
                "subtitle": f"From {event_title}: your sealed Relic has been unsealed and equipped!",
                "winner_relic_id": crate_winner_rid,
                "crate_pool": crate_pool,
                "rarity_weights": dict(SHRINE_CRATE_RARITY_WEIGHTS),
                "source_title": event_title,
                "crate_spun": False,
            }
        else:
            state.active_node_offer = None
        return True, f"Resolved {event_title}: {choice_label}.{extra}"

    if kind == "relic_crate":
        winner_rid = str(offer.get("winner_relic_id", ""))
        winner_heirloom = offer.get("winner_heirloom")
        if action_id == "claim":
            state.active_node_offer = None
            if isinstance(winner_heirloom, dict) and winner_heirloom.get("title"):
                return True, f"Claimed Ultra-Mythic {winner_heirloom['title']} from Sealed Crate!"
            rname = RELICS[winner_rid].name if winner_rid in RELICS else "Relic"
            return True, f"Equipped {rname} from Sealed Relic Crate!"
        return False, "Unseal and claim your Relic to continue."

    if kind == "relic_swap":
        incoming_rid = str(offer.get("incoming_relic_id", ""))
        if action_id == "dismantle_incoming":
            ok_r, msg_r = _apply_relic_with_pack_cap(state, incoming_rid, dismantle_incoming=True)
            if ok_r:
                state.active_node_offer = None
            return ok_r, msg_r
        if action_id.startswith("replace:"):
            old_rid = action_id.split(":", 1)[1]
            ok_r, msg_r = _apply_relic_with_pack_cap(state, incoming_rid, replace_rid=old_rid)
            if ok_r:
                state.active_node_offer = None
            return ok_r, msg_r
        return False, "Choose a Relic to replace or dismantle the incoming Relic."

    if kind == "convoy":
        base_action, replace_id, do_convert = _parse_effect_action(action_id)
        crate = next((c for c in offer.get("crates", []) if c["crate_id"] == base_action), None)
        if crate is None:
            return False, "Unknown convoy crate."
        if crate.get("slot_kind") == "scroll":
            sid = str(crate.get("scroll_id", ""))
            ok_sc, msg_sc = _apply_expedition_scroll(state, sid)
            if not ok_sc:
                return False, msg_sc
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Claimed from Convoy: {msg_sc}"
        if crate.get("slot_kind") in ("tonic", "blessing"):
            eid = str(crate.get("effect_id", ""))
            ok_eff, msg_eff = _apply_tonic_or_blessing(
                state, str(crate["slot_kind"]), eid, replace_id=replace_id, convert=do_convert
            )
            if not ok_eff:
                return False, msg_eff
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Claimed from Convoy: {msg_eff}"
        if crate.get("is_contraband"):
            if node is not None:
                node.cleared = True
            pool = [str(r) for r in crate.get("crate_pool", []) if str(r) in RELICS] or list(RELICS.keys())
            r_weights = dict(crate.get("rarity_weights") or CONVOY_CONTRABAND_RARITY_WEIGHTS)
            w_heirloom = crate.get("winner_heirloom")
            if crate.get("winner_rarity") == "ultra_mythic" and isinstance(w_heirloom, dict):
                _unlock_heirloom_record(state, w_heirloom)
                state.active_node_offer = {
                    "node_id": offer["node_id"],
                    "kind": "relic_crate",
                    "title": f"Imperial Contraband — {w_heirloom.get('title', 'Ultra-Mythic Heirloom')}",
                    "subtitle": "Unsealed a 0.01% ULTRA-MYTHIC permanent Hero Heirloom!",
                    "winner_relic_id": "",
                    "winner_heirloom": dict(w_heirloom),
                    "is_ultra_mythic": True,
                    "crate_pool": pool,
                    "rarity_weights": r_weights,
                    "source_title": "Imperial Contraband Crate",
                    "crate_spun": False,
                }
                return True, f"Unsealed ULTRA-MYTHIC {w_heirloom.get('title', 'Heirloom')} from Imperial Contraband!"

            winner_rid = str(crate.get("winner_relic_id", ""))
            if winner_rid not in RELICS:
                winner_rid = pool[0]
            if len(state.continent.expedition_relics) < MAX_EXPEDITION_RELICS:
                rname = _grant_relic(state, winner_rid)
                state.active_node_offer = {
                    "node_id": offer["node_id"],
                    "kind": "relic_crate",
                    "title": f"Imperial Contraband — {rname}",
                    "subtitle": "From Supply Convoy: your sealed Contraband Relic has been unsealed!",
                    "winner_relic_id": winner_rid,
                    "crate_pool": pool,
                    "rarity_weights": r_weights,
                    "source_title": "Imperial Contraband Crate",
                    "crate_spun": False,
                }
                return True, f"Unsealed {rname} from Imperial Contraband Crate!"

            if winner_rid not in state.citadel.discovered_relics:
                state.citadel.discovered_relics.append(winner_rid)
            state.active_node_offer = {
                "node_id": offer["node_id"],
                "kind": "relic_swap",
                "title": f"Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — {RELICS[winner_rid].name}",
                "subtitle": "From Imperial Contraband Crate: choose an equipped Relic to swap, or dismantle the incoming Relic.",
                "incoming_relic_id": winner_rid,
                "source_title": "Imperial Contraband Crate",
                "crate_pool": pool,
                "rarity_weights": r_weights,
                "crate_spun": False,
            }
            return True, f"Unsealed {RELICS[winner_rid].name} — choose a Relic to swap!"

        state.resources.add(ResourceBundle.from_dict(crate.get("reward")))
        extra = ""
        hp_delta = int(crate.get("hp_delta", 0))
        if hp_delta > 0:
            healed = heal_all_heroes_pct(state, float(hp_delta))
            extra += f" Healed squad +{healed} HP."
        if crate.get("boss_damage_pct", 0.0) > 0:
            extra += _damage_region_boss(state, float(crate["boss_damage_pct"]))
        if node is not None:
            node.cleared = True
        state.active_node_offer = None
        return True, f"Claimed {crate['label']}!{extra}"

    if kind == "region_defeat":
        state.active_node_offer = None
        return True, "Returned to Citadel at full Vitality. Upgrade and retry the refreshed Region!"

    if kind == "continent_complete":
        if action_id == "claim_bonus_tonic" or action_id.startswith("claim_bonus_tonic:"):
            bonus_tid = str(offer.get("bonus_tonic_id") or "")
            if not bonus_tid or offer.get("bonus_tonic_claimed"):
                return False, "Bonus War Tonic has already been claimed."
            _, replace_id, do_convert = _parse_effect_action(action_id)
            ok_t, msg_t = _apply_tonic_or_blessing(
                state, "tonic", bonus_tid, replace_id=replace_id, convert=do_convert
            )
            if ok_t:
                offer["bonus_tonic_claimed"] = True
            return ok_t, msg_t

        carry_pool = [r for r in offer.get("carry_relics", []) if r in RELICS]
        banish_seals = min(MAX_WHEEL_BANISHES, max(0, int(offer.get("banish_seals", 0))))
        banished = [r for r in offer.get("banished_relics", []) if r in carry_pool]
        wheel_winner = offer.get("wheel_result_relic_id")

        if action_id.startswith("toggle_banish:"):
            if wheel_winner is not None:
                return False, "The Carry Wheel has already been spun!"
            rid = action_id.split(":", 1)[1]
            if rid not in carry_pool:
                return False, "Relic is not on the Carry Wheel."
            if rid in banished:
                banished.remove(rid)
                offer["banished_relics"] = banished
                return True, f"Restored {RELICS[rid].name} onto the Carry Wheel."
            if len(banished) >= banish_seals:
                return False, f"All {banish_seals} Wheel Banish Seal(s) are already placed."
            if len(carry_pool) - len(banished) <= 1:
                return False, "At least 1 Relic must remain on the Carry Wheel!"
            banished.append(rid)
            offer["banished_relics"] = banished
            return True, f"Banished {RELICS[rid].name} from the Carry Wheel ({len(banished)}/{banish_seals} used)."

        if action_id == "spin_wheel":
            if not carry_pool:
                return False, "No Relics to spin — ready to set sail!"
            if wheel_winner is not None:
                return False, "The Carry Wheel has already been spun!"
            remaining = [r for r in carry_pool if r not in banished]
            if not remaining:
                remaining = list(carry_pool)
            rng_spin = random.Random(time.time_ns() ^ (state.total_turns_resolved * 7919) ^ (len(remaining) * 97))
            winner_rid = remaining[0] if len(remaining) == 1 else rng_spin.choice(remaining)
            offer["wheel_result_relic_id"] = winner_rid

            unused = max(0, banish_seals - len(banished))
            refund_note = ""
            if unused > 0:
                ref_ins = unused * WHEEL_BANISH_REFUND_INSIGHT
                ref_sal = unused * WHEEL_BANISH_REFUND_SALVAGE
                state.resources.add(ResourceBundle(insight=float(ref_ins), salvage=float(ref_sal)))
                offer["banish_refund"] = {"count": unused, "insight": ref_ins, "salvage": ref_sal}
                refund_note = f" Unused Banish Seal(s) converted into +{ref_ins} Insight & +{ref_sal} Salvage!"
            else:
                offer["banish_refund"] = None

            return True, f"Wheel landed on {RELICS[winner_rid].name}!{refund_note}"

        if action_id == "continue" or action_id.startswith("carry:"):
            if carry_pool:
                if wheel_winner is None or wheel_winner not in carry_pool:
                    return False, "Spin the Relic Carry Wheel before departing!"
                rname = _grant_relic(state, wheel_winner)
                sync_hero_hp_map(state, full_heal=True)
                state.active_node_offer = None
                return True, f"Carried {rname} into Continent {state.continent.number}: {state.continent.name}!"
            # No Relics carried: refund any unused Banish Seals cleanly on departure
            if banish_seals > 0 and offer.get("banish_refund") is None:
                ref_ins = banish_seals * WHEEL_BANISH_REFUND_INSIGHT
                ref_sal = banish_seals * WHEEL_BANISH_REFUND_SALVAGE
                state.resources.add(ResourceBundle(insight=float(ref_ins), salvage=float(ref_sal)))
                offer["banish_refund"] = {"count": banish_seals, "insight": ref_ins, "salvage": ref_sal}
            state.active_node_offer = None
            return True, f"Set sail for Continent {state.continent.number}: {state.continent.name}!"
        return False, "Spin the Relic Carry Wheel before departing!"

    if kind == "cavern":
        if action_id == "cavern_excavate":
            exc = offer.get("excavate_payload") or {}
            rew = exc.get("reward") or {}
            state.resources.add(ResourceBundle.from_dict(rew))
            extra = ""
            if exc.get("bonus_scroll_id"):
                ok_s, msg_s = _apply_expedition_scroll(state, str(exc["bonus_scroll_id"]))
                if ok_s:
                    extra = f" {msg_s}"
            elif exc.get("bonus_blessing_id"):
                ok_b, msg_b = _apply_tonic_or_blessing(state, "blessing", str(exc["bonus_blessing_id"]))
                if ok_b:
                    extra = f" {msg_b}"
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Excavated crystal vein!{extra}"

        if action_id == "cavern_deep_delve":
            s_hp, s_atk, s_def = _compute_skirmish_stats(
                state.continent.number,
                state.continent.region_index,
                state.continent.difficulty_scale,
                state.citadel.deck_profile.boss_intensity_mult,
            )
            delve_archs = ("bone_colossus", "sapper_breaker", "shadow_wraith")
            delve_specs = []
            for idx, aid in enumerate(delve_archs):
                adef = ENEMY_ARCHETYPES[aid]
                hp_v = max(36, round(s_hp * 0.44 * adef.hp_mult))
                atk_v = max(10, round(s_atk * 0.56 * adef.atk_mult))
                def_v = max(2, round(s_def * 0.85 * adef.def_mult))
                delve_specs.append(
                    {
                        "enemy_id": f"e_{idx}",
                        "name": f"Deep {adef.label}",
                        "archetype": aid,
                        "row": adef.row,
                        "is_boss": False,
                        "biome_id": state.continent.region.biome_id,
                        "portrait_category": "enemies",
                        "portrait_key": aid,
                        "hp": hp_v,
                        "max_hp": hp_v,
                        "atk": atk_v,
                        "defense": def_v,
                        "crit": adef.crit,
                        "dodge": adef.dodge,
                        "aggro_weight": adef.aggro_weight,
                        "trait_id": aid,
                        "trait_name": adef.label,
                        "vfx": adef.vfx,
                        "shield": round(hp_v * 0.12) if aid == "bone_colossus" else 0,
                    }
                )
            d_seed = int(offer.get("rng_seed", 404)) ^ 0xD31F
            ledger = TurnLedger.from_dict(offer.get("ledger"))
            replay = run_auto_battle(
                state=state,
                enemy_name="Cavern Guardians",
                is_boss=False,
                biome_id=state.continent.region.biome_id,
                enemy_hp=s_hp,
                enemy_atk=s_atk,
                enemy_def=s_def,
                ledger=ledger,
                seed=d_seed,
                enemies_spec=delve_specs,
                encounter_label="Deep Cavern Ambush",
            )
            _consume_single_battle_tonics(state)
            _record_battle_stats(state, replay, "duo", is_boss=False)
            if not replay["victory"]:
                _trigger_region_checkpoint_reset(state, config, calibration, "Cavern Guardians", replay)
                return True, "Overwhelmed in the Deep Cavern! Region Checkpoint Reset triggered."

            state.continent.hero_hp.update(replay["final_hero_hp"])
            sync_hero_hp_map(state)
            scale = 1.0 + 0.14 * state.continent.ascension + 0.08 * state.continent.region_index
            g_win = max(25, round(78 * scale))
            s_win = max(25, round(65 * scale))
            state.resources.add(ResourceBundle(gold=g_win, salvage=s_win))
            advance_pity(state.citadel, "ultra_mythic", 1.0)
            advance_pity(state.citadel, "hero_gear", 5.0)
            rare_picks = _pick_shop_relics(state, count=2, rng_seed=d_seed, min_rarity="rare")
            _, skip_sal = relic_dismantle_payout(rare_picks[0], ascension=state.continent.ascension) if rare_picks else (0, 50)
            state.active_node_offer = {
                "node_id": offer["node_id"],
                "kind": "skirmish",
                "is_elite_arena": True,
                "title": "Deep Cavern Cleared!",
                "subtitle": f"Looted +{g_win} Gold & +{s_win} Salvage! Claim or Dismantle a Rare+ Subterranean Relic:",
                "battle_replay": replay,
                "spoils_choices": [],
                "draft_relics": rare_picks,
                "bonus_tonic_id": None,
                "bonus_tonic_claimed": False,
                "base_loot": {"gold": g_win, "grit": 0, "salvage": s_win},
                "base_loot_rich_haul": False,
                "base_loot_variance_pct": 0,
                "skip_salvage_bonus": skip_sal,
                "ledger": ledger.to_dict(),
            }
            return True, "Conquered the Deep Cavern Ambush — Rare+ Relics uncovered!"
        return False, "Unknown cavern action."

    if kind == "ruins":
        base_action, replace_id, do_convert = _parse_effect_action(action_id)
        dist = next((d for d in offer.get("districts", []) if d["district_id"] == base_action), None)
        if dist is None:
            return False, "Unknown ruined town district."

        if base_action == "ruins_armory":
            if dist.get("grants_rare_crate"):
                picked = _pick_shop_relics(state, count=1, rng_seed=int(offer.get("rng_seed", 1)) ^ 0xA240, min_rarity="rare")
                if picked:
                    winner_rid = picked[0]
                    owned_set = set(state.continent.expedition_relics)
                    crate_pool = [r for r, rd in RELICS.items() if rd.rarity in ("rare", "mythic") and r not in owned_set] or [
                        r for r, rd in RELICS.items() if rd.rarity in ("rare", "mythic")
                    ]
                    if winner_rid not in crate_pool:
                        crate_pool.append(winner_rid)
                    if node is not None:
                        node.cleared = True
                    if len(state.continent.expedition_relics) < MAX_EXPEDITION_RELICS:
                        _grant_relic(state, winner_rid)
                        state.active_node_offer = {
                            "node_id": offer["node_id"],
                            "kind": "relic_crate",
                            "title": f"Ruined Armory Cache — {RELICS[winner_rid].name}",
                            "subtitle": "Unsealed a Rare+ Relic hidden beneath the collapsed forge!",
                            "winner_relic_id": winner_rid,
                            "crate_pool": crate_pool,
                            "rarity_weights": dict(SHRINE_CRATE_RARITY_WEIGHTS),
                            "source_title": "Ruined Armory",
                            "crate_spun": False,
                        }
                        return True, f"Recovered {RELICS[winner_rid].name} from the Ruined Armory!"
                    if winner_rid not in state.citadel.discovered_relics:
                        state.citadel.discovered_relics.append(winner_rid)
                    state.active_node_offer = {
                        "node_id": offer["node_id"],
                        "kind": "relic_swap",
                        "title": f"Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — {RELICS[winner_rid].name}",
                        "subtitle": "From Ruined Armory: swap an equipped Relic or dismantle for Insight & Salvage.",
                        "incoming_relic_id": winner_rid,
                        "source_title": "Ruined Armory",
                        "crate_pool": crate_pool,
                        "rarity_weights": dict(SHRINE_CRATE_RARITY_WEIGHTS),
                        "crate_spun": False,
                    }
                    return True, f"Discovered {RELICS[winner_rid].name} in the Ruined Armory!"
            rew = dist.get("reward") or {}
            state.resources.add(ResourceBundle.from_dict(rew))
            ok_t, msg_t = _apply_expedition_scroll(state, "relic_tempering_kit")
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Scavenged Ruined Armory! {msg_t if ok_t else ''}"

        if base_action == "ruins_apothecary":
            bid = str(dist.get("blessing_id") or "")
            msg_eff = ""
            if bid:
                ok_eff, msg_eff = _apply_tonic_or_blessing(
                    state, "blessing", bid, replace_id=replace_id, convert=do_convert
                )
                if not ok_eff:
                    return False, msg_eff
            healed = heal_all_heroes_pct(state, float(dist.get("heal_pct", 18)))
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Scavenged Overgrown Apothecary (+{healed} Squad HP). {msg_eff}".strip()

        if base_action == "ruins_vault":
            rew = dist.get("reward") or {}
            state.resources.add(ResourceBundle.from_dict(rew))
            banish_note = ""
            if dist.get("grants_banish") and int(getattr(state.continent, "wheel_banishes", 0)) < MAX_WHEEL_BANISHES:
                state.continent.wheel_banishes += 1
                banish_note = f" Found rare Wheel Banish Seal ({state.continent.wheel_banishes}/{MAX_WHEEL_BANISHES})!"
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Looted Mayor's Vault!{banish_note}"
        return False, "Unknown ruined town choice."

    if kind == "boss_victory":
        if action_id == "claim_bonus_tonic" or action_id.startswith("claim_bonus_tonic:"):
            bonus_tid = str(offer.get("bonus_tonic_id") or "")
            if not bonus_tid or offer.get("bonus_tonic_claimed"):
                return False, "Bonus War Tonic has already been claimed."
            _, replace_id, do_convert = _parse_effect_action(action_id)
            ok_t, msg_t = _apply_tonic_or_blessing(
                state, "tonic", bonus_tid, replace_id=replace_id, convert=do_convert
            )
            if ok_t:
                offer["bonus_tonic_claimed"] = True
            return ok_t, msg_t

        if action_id.startswith("draft:"):
            rid, replace_rid, dismantle_inc = _parse_relic_action(action_id, "draft")
            if rid not in offer.get("draft_relics", []):
                return False, "Invalid Trophy Relic choice."
            ok_r, msg_r = _apply_relic_with_pack_cap(state, rid, replace_rid, dismantle_inc)
            if not ok_r:
                return False, msg_r
            state.active_node_offer = None
            adv_msg = _advance_region_or_continent(state, config, calibration)
            return True, msg_r + adv_msg
        if action_id == "continue":
            state.active_node_offer = None
            adv_msg = _advance_region_or_continent(state, config, calibration)
            return True, "Region Boss vanquished!" + adv_msg
        return False, "Choose a Trophy Relic to advance."

    return False, "Unhandled node type."


# --- Citadel Permanent Meta-Progression ---


def upgrade_district(state: CampaignState, district_id: str) -> tuple[bool, str]:
    defn = CITADEL_DISTRICTS.get(district_id)
    if defn is None:
        return False, "Unknown district."
    current_lvl = state.citadel.districts.get(district_id, 1)
    if current_lvl >= defn.max_level:
        return False, f"{defn.name} is already at maximum level ({defn.max_level})."

    cost = ResourceBundle.from_dict(district_upgrade_cost(district_id, current_lvl))
    if not state.resources.spend(cost):
        return False, f"Insufficient resources to upgrade {defn.name}."

    state.citadel.districts[district_id] = current_lvl + 1
    sync_hero_hp_map(state)
    return True, f"{defn.name} upgraded to Level {current_lvl + 1}!"


def unlock_guild_class(state: CampaignState, class_id: str) -> tuple[bool, str]:
    cdef = GUILD_CLASSES.get(class_id)
    if cdef is None:
        return False, "Unknown class."
    if class_id in state.citadel.unlocked_classes:
        return False, f"{cdef.name} is already unlocked."
    cost = ResourceBundle(gold=float(cdef.unlock_gold), insight=float(cdef.unlock_insight))
    if not state.resources.spend(cost):
        return False, f"Need {cdef.unlock_gold} Gold and {cdef.unlock_insight} Insight to recruit {cdef.name}."
    state.citadel.unlocked_classes.append(class_id)
    state.citadel.class_ranks[class_id] = 1
    return True, f"Recruited {cdef.name} to the Guild Roster!"


def promote_guild_class(state: CampaignState, class_id: str) -> tuple[bool, str]:
    cdef = GUILD_CLASSES.get(class_id)
    if cdef is None or class_id not in state.citadel.unlocked_classes:
        return False, "Class not unlocked."
    rank = state.citadel.class_ranks.get(class_id, 1)
    if rank >= HERO_MAX_RANK:
        return False, f"{cdef.name} has reached Grandmaster Rank {HERO_MAX_RANK}."
    raw_cost = hero_promotion_cost(rank)
    cost = ResourceBundle(gold=float(raw_cost["gold"]), grit=float(raw_cost["grit"]), insight=float(raw_cost["insight"]))
    if not state.resources.spend(cost):
        return False, f"Need {raw_cost['gold']} Gold, {raw_cost['grit']} Grit, {raw_cost['insight']} Insight."
    state.citadel.class_ranks[class_id] = rank + 1
    sync_hero_hp_map(state)
    return True, f"Promoted {cdef.name} to Rank {rank + 1}!"


def temper_relic(state: CampaignState, relic_id: str) -> tuple[bool, str]:
    """Permanently temper a discovered Relic using Salvage, Grit, Gold & Insight (+15% effect per tier, max Tier 5)."""
    rdef = RELICS.get(relic_id)
    if rdef is None:
        return False, "Unknown Relic."
    discovered = set(state.citadel.discovered_relics)
    if state.continent is not None:
        discovered.update(state.continent.expedition_relics)
    if relic_id not in discovered:
        return False, "Discover this Relic on an Expedition before tempering it."
    current_tier = int(state.citadel.forged_relic_levels.get(relic_id, 0))
    if current_tier >= MAX_RELIC_FORGE_TIER:
        return False, f"{rdef.name} is already tempered to Maximum Tier {MAX_RELIC_FORGE_TIER}."
    raw_cost = relic_temper_cost(relic_id, current_tier)
    cost = ResourceBundle(
        salvage=float(raw_cost["salvage"]),
        grit=float(raw_cost["grit"]),
        gold=float(raw_cost.get("gold", 0)),
        insight=float(raw_cost.get("insight", 0)),
    )
    if not state.resources.spend(cost):
        return (
            False,
            f"Need {raw_cost['salvage']} Salvage, {raw_cost['grit']} Grit, "
            f"{raw_cost.get('gold', 0)} Gold, and {raw_cost.get('insight', 0)} Insight to temper {rdef.name}.",
        )
    state.citadel.forged_relic_levels[relic_id] = current_tier + 1
    if relic_id not in state.citadel.discovered_relics:
        state.citadel.discovered_relics.append(relic_id)
    sync_hero_hp_map(state)
    pct = (current_tier + 1) * 15
    return True, f"Tempered {rdef.name} to Tier {current_tier + 1}/{MAX_RELIC_FORGE_TIER} (+{pct}% power)!"


def exchange_citadel_resources(
    state: CampaignState,
    from_res: str,
    to_res: str,
    receive_amount: int = 100,
) -> tuple[bool, str]:
    """Convert surplus Gold or Insight into a scarce resource at 2.2:1 (never beats Caravan Trades)."""
    valid_sources = ("gold", "insight")
    valid_targets = ("gold", "grit", "insight", "salvage")
    if from_res not in valid_sources or to_res not in valid_targets or from_res == to_res:
        return False, "Invalid Arcane Exchange pair."
    gain = max(10, int(receive_amount))
    spend_amt = int(round(gain * CITADEL_EXCHANGE_RATE))
    cost = ResourceBundle(**{from_res: float(spend_amt)})
    if not state.resources.spend(cost):
        return False, f"Need {spend_amt:,} {from_res.title()} to exchange for +{gain:,} {to_res.title()}."
    state.resources.add(ResourceBundle(**{to_res: float(gain)}))
    return True, f"Arcane Exchange: -{spend_amt:,} {from_res.title()} → +{gain:,} {to_res.title()}!"


def toggle_party_member(state: CampaignState, class_id: str) -> tuple[bool, str]:
    if class_id not in state.citadel.unlocked_classes:
        return False, "Unlock this class first."
    party = state.citadel.active_party
    if class_id in party:
        if len(party) <= 1:
            return False, "Your expedition party needs at least 1 hero."
        party.remove(class_id)
        sync_hero_hp_map(state)
        return True, f"Moved {GUILD_CLASSES[class_id].name} to reserve."
    if len(party) >= 3:
        return False, "Party is full (max 3 heroes). Bench a hero first."
    party.append(class_id)
    sync_hero_hp_map(state)
    return True, f"Added {GUILD_CLASSES[class_id].name} to your active party!"


def swap_party_member(
    state: CampaignState,
    incoming_class_id: str,
    outgoing_class_id: str,
) -> tuple[bool, str]:
    """Swap an unlocked Reserve hero into the exact slot of an Active party hero (preserving wounded HP)."""
    if incoming_class_id not in state.citadel.unlocked_classes:
        return False, "Unlock this hero before adding them to your squad."
    if outgoing_class_id not in GUILD_CLASSES or incoming_class_id not in GUILD_CLASSES:
        return False, "Unknown hero class."
    party = state.citadel.active_party
    if outgoing_class_id not in party:
        return False, f"{GUILD_CLASSES[outgoing_class_id].name} is not in your active party."
    if incoming_class_id in party:
        return reorder_party_member(state, incoming_class_id, outgoing_class_id)
    idx = party.index(outgoing_class_id)
    party[idx] = incoming_class_id
    sync_hero_hp_map(state)
    return True, f"Swapped {GUILD_CLASSES[incoming_class_id].name} in for {GUILD_CLASSES[outgoing_class_id].name}!"


def reorder_party_member(
    state: CampaignState,
    src_class_id: str,
    dst_class_id: str,
) -> tuple[bool, str]:
    """Swap two Active party members' slot positions cleanly."""
    party = state.citadel.active_party
    if src_class_id == dst_class_id:
        return False, "Same hero slot."
    if src_class_id not in party or dst_class_id not in party:
        return False, "Both heroes must be in your active party to reorder."
    i, j = party.index(src_class_id), party.index(dst_class_id)
    party[i], party[j] = party[j], party[i]
    return True, f"Reordered {GUILD_CLASSES[src_class_id].name} and {GUILD_CLASSES[dst_class_id].name}."


def contribute_to_wonder(state: CampaignState, wonder_id: str, max_salvage: int = 100) -> tuple[bool, str]:
    wdef = next((w for w in GREAT_WONDERS if w.wonder_id == wonder_id), None)
    if wdef is None:
        return False, "Unknown Great Wonder."
    if wonder_id in state.citadel.completed_wonders:
        return False, f"{wdef.name} is already complete!"

    current = state.citadel.wonders_progress.get(wonder_id, 0)
    remaining = max(0, wdef.total_salvage_required - current)
    available = int(state.resources.salvage)
    amount = min(remaining, max_salvage, available)
    if amount <= 0:
        return False, "Not enough Salvage to contribute."

    state.resources.salvage -= amount
    new_total = current + amount
    state.citadel.wonders_progress[wonder_id] = new_total
    if new_total >= wdef.total_salvage_required:
        state.citadel.completed_wonders.append(wonder_id)
        sync_hero_hp_map(state)
        return True, f"GREAT WONDER COMPLETED: {wdef.name}! ({wdef.passive_summary})"
    return True, f"Contributed {amount} Salvage to {wdef.name} ({new_total}/{wdef.total_salvage_required})."


def ascend_eternal_spire(state: CampaignState) -> tuple[bool, str]:
    """Uncapped post-Wonder endgame sink: spend Gold, Salvage, Grit & Insight for +3 ATK, +14 HP, +3% All Yields."""
    if len(state.citadel.completed_wonders) < len(GREAT_WONDERS):
        done = len(state.citadel.completed_wonders)
        return False, f"Complete all {len(GREAT_WONDERS)} Great Wonders first ({done}/{len(GREAT_WONDERS)} built)."

    tier = max(0, int(state.citadel.eternal_spire_tier))
    raw_cost = eternal_spire_cost(tier)
    cost = ResourceBundle(
        gold=float(raw_cost["gold"]),
        salvage=float(raw_cost["salvage"]),
        grit=float(raw_cost["grit"]),
        insight=float(raw_cost["insight"]),
    )
    if not state.resources.spend(cost):
        return (
            False,
            f"Need {raw_cost['gold']:,} Gold, {raw_cost['salvage']:,} Salvage, "
            f"{raw_cost['grit']:,} Grit, and {raw_cost['insight']:,} Insight.",
        )

    state.citadel.eternal_spire_tier = tier + 1
    sync_hero_hp_map(state)
    new_tier = state.citadel.eternal_spire_tier
    return (
        True,
        f"ETERNAL SPIRE ASCENDED TO TIER {new_tier}! "
        f"(Total: +{3 * new_tier} ATK, +{14 * new_tier} HP, +{3 * new_tier}% All Yields)",
    )


# --- Isolated Debug / Sandbox Test Helpers ---


def debug_launch_test_battle(
    state: CampaignState,
    config: AddonConfig,
    is_boss: bool = False,
    force_defeat: bool = False,
    calibration: Optional[CollectionCalibration] = None,
    encounter_style: Optional[str] = None,
) -> str:
    """Sandbox helper: immediately launch a Skirmish (Pack/Swarm/Duo) or Boss (Solo/Escorts/Twins) battle."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    state.active_node_offer = None
    region = state.continent.region
    seed = int(time.time() * 1000) & 0xFFFFF

    if is_boss or (encounter_style and encounter_style.startswith("boss_")):
        b_hp, b_atk, b_def = _compute_boss_stats(
            state.continent.number,
            state.continent.region_index,
            state.continent.difficulty_scale,
            state.citadel.deck_profile.boss_intensity_mult,
        )
        if force_defeat:
            b_hp, b_atk = b_hp * 5, b_atk * 4
        style = encounter_style if (encounter_style and encounter_style.startswith("boss_")) else f"boss_{region.boss_encounter_type}"
        b_label = {
            "boss_solo": "Solo Titan",
            "boss_escorts": "Boss + 2 Escorts",
            "boss_twins": "Twin Bosses",
        }.get(style, "Region Boss")
        boss_specs = build_encounter_enemies(
            encounter_style=style,
            biome_id=region.biome_id,
            base_name=region.boss_name,
            base_hp=b_hp,
            base_atk=b_atk,
            base_def=b_def,
            seed=seed,
        )
        replay = run_auto_battle(
            state, region.boss_name, True, region.biome_id, b_hp, b_atk, b_def,
            TurnLedger(cards_reviewed=50), seed,
            enemies_spec=boss_specs, encounter_label=b_label,
        )
        state.continent.active_tonics.clear()
        if replay["victory"]:
            is_cont_boss = state.continent.region_index + 1 >= state.continent.total_regions
            if is_cont_boss:
                _advance_region_or_continent(
                    state,
                    config,
                    calibration,
                    battle_replay=replay,
                    boss_loot={"gold": 250, "grit": 135, "insight": 150, "salvage": 190},
                    heirloom_found=None,
                    boss_name=region.boss_name,
                )
                return f"Launched Sandbox {b_label} Continent Boss (Victory -> Continent Reclaimed)."
            state.active_node_offer = {
                "node_id": region.current_node_id,
                "kind": "boss_victory",
                "is_continent_boss": False,
                "biome_id": region.biome_id,
                "boss_name": region.boss_name,
                "title": f"[Sandbox] {region.boss_name} ({b_label}) Vanquished!",
                "subtitle": "Sandbox Boss Victory — Claim a Trophy Relic to advance.",
                "battle_replay": replay,
                "heirloom_found": None,
                "draft_relics": _pick_shop_relics(state, 3, seed, "rare"),
                "carry_relics": [],
            }
            return f"Launched Sandbox {b_label} Battle (Victory)."
        _trigger_region_checkpoint_reset(state, config, calibration, region.boss_name, replay)
        return f"Launched Sandbox {b_label} Battle (Defeat -> Region Checkpoint Reset)."

    raider = SKIRMISH_ENEMY_NAMES.get(region.biome_id, ("Frontier Raiders",))[0]
    s_hp, s_atk, s_def = _compute_skirmish_stats(
        state.continent.number,
        state.continent.region_index,
        state.continent.difficulty_scale,
        state.citadel.deck_profile.boss_intensity_mult,
    )
    style = encounter_style if encounter_style in ("pack", "swarm", "duo") else "pack"
    s_label = {"swarm": "5-Enemy Swarm", "pack": "3-Enemy Pack", "duo": "Elite Duo"}[style]
    enemies_spec = build_encounter_enemies(
        encounter_style=style,
        biome_id=region.biome_id,
        base_name=raider,
        base_hp=s_hp,
        base_atk=s_atk,
        base_def=s_def,
        seed=seed,
    )
    replay = run_auto_battle(
        state, raider, False, region.biome_id, s_hp, s_atk, s_def,
        TurnLedger(cards_reviewed=50), seed,
        enemies_spec=enemies_spec, encounter_label=s_label,
    )
    state.continent.active_tonics.clear()
    if replay["victory"]:
        state.continent.hero_hp.update(replay["final_hero_hp"])
        sync_hero_hp_map(state)
        state.active_node_offer = {
            "node_id": region.current_node_id,
            "kind": "skirmish",
            "title": f"[Sandbox] Victory vs. {raider} ({s_label})!",
            "subtitle": "Sandbox Skirmish cleared! Claim Spoils or Bonus Relic:",
            "battle_replay": replay,
            "spoils_choices": [
                {
                    "spoils_id": "war_chest",
                    "rarity": "fixed",
                    "label": "War Chest",
                    "stat_tags": ["+64 Gold", "+42 Salvage"],
                    "description": "Claim captured coin and frontier salvage.",
                    "reward": {"gold": 64, "salvage": 42},
                    "heal_pct": 0,
                    "is_rich_haul": True,
                    "variance_pct": 8,
                },
                {
                    "spoils_id": "field_bandage",
                    "rarity": "fixed",
                    "label": "Field Bandage & Trophies",
                    "stat_tags": ["+15% Squad HP", "+34 Grit"],
                    "description": "Tend every Hero's wounds and claim extra Grit.",
                    "reward": {"grit": 34},
                    "heal_pct": 15,
                    "is_rich_haul": False,
                    "variance_pct": 0,
                },
            ],
            "draft_relics": _pick_shop_relics(state, 1, seed),
            "bonus_tonic_id": "quickstep_oil",
            "bonus_tonic_claimed": False,
            "base_loot_rich_haul": False,
            "base_loot_variance_pct": 0,
            "skip_salvage_bonus": 35,
        }
        return f"Launched Sandbox {s_label} Skirmish."
    _trigger_region_checkpoint_reset(state, config, calibration, raider, replay)
    return f"Sandbox {s_label} Skirmish resulted in defeat -> Region Reset."


def debug_advance_stage(
    state: CampaignState,
    config: AddonConfig,
    whole_continent: bool = False,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    state.active_node_offer = None
    if whole_continent:
        state.continent.region_index = state.continent.total_regions - 1
    return _advance_region_or_continent(state, config, calibration).strip()


def debug_grant_sample_relics(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: fill up to 6 mixed-rarity Relics (and unlock them in Relic Forge)."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    samples = (
        "starforged_sextant",
        "aether_furnace",
        "reapers_aegis",
        "bloodfire_cleaver",
        "whetstone_charm",
        "brass_compass",
    )
    added: list[str] = []
    for rid in samples:
        if len(state.continent.expedition_relics) >= MAX_EXPEDITION_RELICS:
            break
        if rid not in state.continent.expedition_relics:
            _grant_relic(state, rid)
            added.append(RELICS[rid].name)
    if not added:
        return f"Relic pack is already full ({len(state.continent.expedition_relics)}/{MAX_EXPEDITION_RELICS})."
    return f"Equipped {len(added)} sample Relics ({len(state.continent.expedition_relics)}/{MAX_EXPEDITION_RELICS}): {', '.join(added)}."


def debug_preview_continent_complete(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: launch the full-screen Continent Reclaimed Ceremony with sample Relics & Boss Spoils."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    state.active_node_offer = None

    # Ensure a rich mix of Relics (including tempered ones) + 2 Banish Seals so the Spinning Wheel shines
    if len(state.continent.expedition_relics) < 6:
        for rid in (
            "starforged_sextant",
            "aether_furnace",
            "reapers_aegis",
            "bloodfire_cleaver",
            "whetstone_charm",
            "brass_compass",
        ):
            if rid not in state.continent.expedition_relics:
                _grant_relic(state, rid)
            if len(state.continent.expedition_relics) >= 6:
                break
        state.citadel.forged_relic_levels.setdefault("aether_furnace", 2)
        state.citadel.forged_relic_levels.setdefault("whetstone_charm", 3)
    if state.continent.wheel_banishes < 1:
        state.continent.wheel_banishes = MAX_WHEEL_BANISHES

    if state.continent.cards_in_continent < 250:
        state.continent.cards_in_continent = 1_450
    if state.continent.turns_in_continent < 10:
        state.continent.turns_in_continent = 38

    state.continent.region_index = state.continent.total_regions - 1
    return _advance_region_or_continent(
        state,
        config,
        calibration,
        boss_loot={"gold": 260, "grit": 145, "insight": 160, "salvage": 210},
        boss_name=state.continent.region.boss_name,
    ).strip()


def debug_preview_outpost(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: open a fresh 3-Slot Mystery Outpost immediately to test shop offerings & rerolls."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    mods = aggregate_party_and_citadel_mods(state)
    discount = mods.get("shop_discount", 0.0)
    seed = int(time.time() * 1000) & 0x7FFFFFFF
    state.active_node_offer = _build_outpost_offer(
        state,
        node_id=state.continent.region.current_node_id,
        title="[Sandbox] Frontier Bazaar",
        rng_seed=seed,
        discount=discount,
    )
    return "Opened Sandbox 3-Slot Mystery Outpost."


def debug_preview_outpost_showcase(
    state: CampaignState,
    config: AddonConfig,
    mode: str = "tonics_blessings",
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: open a curated Outpost showcasing War Tonics + Region Blessings OR Caravan + Field Polish."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    cont = state.continent
    mods = aggregate_party_and_citadel_mods(state)
    discount = mods.get("shop_discount", 0.0)
    asc = cont.ascension
    spec_scale = 1.0 + 0.14 * asc
    caravan_scale = 1.0 + 0.15 * asc
    rest_cost = max(20, round(38 * (1.0 - discount)))

    if mode == "caravan_polish":
        if len(cont.expedition_relics) < 2:
            for rid in ("aether_furnace", "whetstone_charm", "reapers_aegis"):
                if rid not in cont.expedition_relics and len(cont.expedition_relics) < MAX_EXPEDITION_RELICS:
                    _grant_relic(state, rid)
                if len(cont.expedition_relics) >= 2:
                    break
        equipped = [r for r in cont.expedition_relics if r in RELICS]
        first_rid = equipped[0]
        first_name = RELICS[first_rid].name
        fp_rare = FORGEMASTER_POLISHES["masterwork_burnish"]
        fp_mythic = FORGEMASTER_POLISHES["guild_anointing"]
        tr_mythic = CARAVAN_TRADES["imperial_vault"]
        scaled_rew = {
            res: max(15, int(round((amt * caravan_scale) / 5.0) * 5))
            for res, amt in tr_mythic.base_rewards.items()
        }
        items = [
            {
                "slot_type": "forgemaster",
                "polish_id": fp_rare.polish_id,
                "name": fp_rare.name,
                "rarity": fp_rare.rarity,
                "duration_badge": "THIS CONTINENT",
                "tier_bonus": fp_rare.tier_bonus,
                "target_all": False,
                "target_relic_ids": [first_rid],
                "target_names": [first_name],
                "stat_tags": [f"+{fp_rare.tier_bonus} Temp Tier (+{fp_rare.tier_bonus * 15}%)", first_name],
                "description": (
                    f"Temporarily polishes {first_name} by +{fp_rare.tier_bonus} Tiers "
                    f"(+{fp_rare.tier_bonus * 15}% Relic stats) for the rest of this Continent."
                ),
                "price_gold": max(45, round(fp_rare.base_gold * spec_scale * (1.0 - discount))),
                "bought": False,
            },
            {
                "slot_type": "forgemaster",
                "polish_id": fp_mythic.polish_id,
                "name": fp_mythic.name,
                "rarity": fp_mythic.rarity,
                "duration_badge": "THIS CONTINENT",
                "tier_bonus": fp_mythic.tier_bonus,
                "target_all": True,
                "target_relic_ids": list(equipped),
                "target_names": [RELICS[r].name for r in equipped],
                "stat_tags": [f"+{fp_mythic.tier_bonus} Temp Tier (+15%)", f"ALL {len(equipped)} Equipped Relics"],
                "description": (
                    f"Temporarily polishes ALL {len(equipped)} equipped Relics by +1 Tier (+15% each) "
                    "for the rest of this Continent."
                ),
                "price_gold": max(45, round(fp_mythic.base_gold * spec_scale * (1.0 - discount))),
                "bought": False,
            },
            {
                "slot_type": "caravan",
                "trade_id": tr_mythic.trade_id,
                "name": tr_mythic.name,
                "rarity": tr_mythic.rarity,
                "duration_badge": "INSTANT RESOURCE",
                "rewards": scaled_rew,
                "stat_tags": [f"+{scaled_rew['grit']} Grit", f"+{scaled_rew['insight']} Insight", f"+{scaled_rew['salvage']} Salvage"],
                "description": tr_mythic.description,
                "price_gold": max(45, round(tr_mythic.base_gold * caravan_scale * (1.0 - discount))),
                "bought": False,
            },
        ]
        title = "[Sandbox] Forgemaster & Caravan Showcase"
        label = "Caravan + Field Polish Showcase Outpost"
    else:
        t1 = WAR_TONICS["phoenix_ember_tonic"]
        t2 = WAR_TONICS["sparkpowder_flask"]
        b1 = REGION_BLESSINGS["sovereign_warhorn"]
        items = [
            {
                "slot_type": "tonic",
                "effect_id": t1.effect_id,
                "name": t1.name,
                "rarity": t1.rarity,
                "duration_badge": t1.duration_badge,
                "stat_tags": list(t1.stat_tags),
                "description": t1.description,
                "price_gold": max(25, round(t1.base_gold * spec_scale * (1.0 - discount))),
                "bought": False,
            },
            {
                "slot_type": "tonic",
                "effect_id": t2.effect_id,
                "name": t2.name,
                "rarity": t2.rarity,
                "duration_badge": t2.duration_badge,
                "stat_tags": list(t2.stat_tags),
                "description": t2.description,
                "price_gold": max(25, round(t2.base_gold * spec_scale * (1.0 - discount))),
                "bought": False,
            },
            {
                "slot_type": "blessing",
                "effect_id": b1.effect_id,
                "name": b1.name,
                "rarity": b1.rarity,
                "duration_badge": b1.duration_badge,
                "stat_tags": list(b1.stat_tags),
                "description": b1.description,
                "price_gold": max(35, round(b1.base_gold * spec_scale * (1.0 - discount))),
                "bought": False,
            },
        ]
        title = "[Sandbox] War Tonics & Region Blessings"
        label = "Tonics + Region Blessings Showcase Outpost"

    state.active_node_offer = {
        "node_id": cont.region.current_node_id,
        "kind": "outpost",
        "title": title,
        "subtitle": (
            f"Curated Sandbox Outpost — buy up to {MAX_OUTPOST_PURCHASES} items total "
            "(Reroll refreshes all 3 slots) or rest by the fire."
        ),
        "items": items,
        "purchases_used": 0,
        "max_purchases": MAX_OUTPOST_PURCHASES,
        "rest_cost": rest_cost,
        "rest_heal_pct": 38,
        "rested": False,
        "reroll_cost": 25,
        "reroll_count": 0,
        "ledger": {},
    }
    return f"Opened Sandbox {label}."


def debug_trigger_relic_swap(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: fill pack to 6/6 and launch the Relic Swap & Dust-Dissolve popup immediately."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    if len(state.continent.expedition_relics) < MAX_EXPEDITION_RELICS:
        debug_grant_sample_relics(state, config, calibration=calibration)
    owned = set(state.continent.expedition_relics)
    preferred = ("heart_of_the_atlas", "crown_of_endurance", "obsidian_codex", "reclaimers_crown")
    incoming = next((r for r in preferred if r not in owned and r in RELICS), None)
    if incoming is None:
        incoming = next((r for r in RELICS if r not in owned), "heart_of_the_atlas")
    state.active_node_offer = {
        "node_id": state.continent.region.current_node_id,
        "kind": "relic_swap",
        "title": f"Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — {RELICS[incoming].name}",
        "subtitle": "Sandbox Swap Preview: replace an equipped Relic or dismantle the incoming Relic.",
        "incoming_relic_id": incoming,
        "source_title": "Sandbox Swap Preview",
    }
    return f"Triggered 6/6 Relic Swap popup for {RELICS[incoming].name}."


def debug_trigger_relic_crate(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: launch the Sealed Relic Crate spinning reel immediately."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    rarity_order = ("common", "uncommon", "rare", "mythic")
    owned = set(state.continent.expedition_relics)
    unowned = [rid for rid, rdef in RELICS.items() if rid not in owned and rarity_order.index(rdef.rarity) >= 2]
    all_elig = [rid for rid, rdef in RELICS.items() if rarity_order.index(rdef.rarity) >= 2]
    pool = unowned if len(unowned) >= 4 else all_elig
    picked = _pick_shop_relics(state, count=1, min_rarity="rare")
    winner_rid = picked[0] if picked else (pool[0] if pool else "starforged_sextant")
    if winner_rid not in pool:
        pool.append(winner_rid)

    if len(state.continent.expedition_relics) < MAX_EXPEDITION_RELICS:
        _grant_relic(state, winner_rid)
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "relic_crate",
            "title": f"Sealed Relic Crate — {RELICS[winner_rid].name}",
            "subtitle": "Sandbox Relic Crate: spin the reel to reveal your Rare+ Relic!",
            "winner_relic_id": winner_rid,
            "crate_pool": pool,
            "source_title": "Sealed Relic Crate (Sandbox)",
            "crate_spun": False,
        }
    else:
        if winner_rid not in state.citadel.discovered_relics:
            state.citadel.discovered_relics.append(winner_rid)
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "relic_swap",
            "title": f"Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — {RELICS[winner_rid].name}",
            "subtitle": "Sandbox Relic Crate (6/6 Pack): spin to reveal, then choose a slot to swap!",
            "incoming_relic_id": winner_rid,
            "source_title": "Sealed Relic Crate (Sandbox)",
            "crate_pool": pool,
            "crate_spun": False,
        }
    return f"Triggered Sealed Relic Crate spin ({RELICS[winner_rid].name})."


def debug_preview_shrine(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: open a Shrine Dilemma using the unified 60/25/10/4.95/0.05 loot table."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    seed = int(time.time() * 1000) & 0x7FFFFFFF
    state.active_node_offer = _build_shrine_offer(
        state,
        node_id=state.continent.region.current_node_id,
        rng_seed=seed,
        ledger_dict={},
        include_heirloom=False,
        title_prefix="[Sandbox] ",
    )
    return f"Opened Sandbox Shrine: {state.active_node_offer['title']}."


def debug_preview_convoy(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
    include_contraband: bool = True,
) -> str:
    """Sandbox helper: open a Supply Convoy screen using the unified loot table (with optional 5% Contraband preview)."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    seed = int(time.time() * 1000) & 0x7FFFFFFF
    state.active_node_offer = _build_convoy_offer(
        state,
        node_id=state.continent.region.current_node_id,
        title="[Sandbox] Imperial Supply Convoy",
        rng_seed=seed,
        ledger_dict={},
        force_contraband=include_contraband,
        allow_contraband=include_contraband,
    )
    return "Opened Sandbox Supply Convoy (with 5% Contraband Crate preview)." if include_contraband else "Opened Sandbox Supply Convoy."


def debug_preview_rich_haul_shrine(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: open a curated Shrine with a +9% Rich Haul mixed heal card & 0.1% Sanctuary Ambrosia."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    amb = WAR_TONICS["sanctuary_ambrosia"]
    state.active_node_offer = {
        "node_id": state.continent.region.current_node_id,
        "kind": "shrine",
        "event_id": "wandering_smith",
        "title": "[Sandbox] The Wandering Siege-Smith (Rich Haul Showcase)",
        "subtitle": "Hover the Rich Haul badge & card to inspect exact +9% roll context, or claim 0.1% Sanctuary Ambrosia.",
        "heirloom_found": None,
        "choices": [
            {
                "choice_id": "rest_hearth",
                "slot_kind": "fixed",
                "rarity": "fixed",
                "effect_family": "heal",
                "label": "Rest Beside the Forge",
                "stat_tags": ["+22% Squad HP", "+49 Insight"],
                "description": "Mend every hero's wounds and trade field notes by the fire.",
                "cost": {},
                "reward": {"insight": 49},
                "hp_delta": 22,
                "boss_damage_pct": 0.0,
                "grant_relic_rarity": "",
                "is_rich_haul": True,
                "variance_pct": 9,
            },
            {
                "choice_id": f"tonic:{amb.effect_id}",
                "slot_kind": "tonic",
                "rarity": amb.rarity,
                "effect_id": amb.effect_id,
                "effect_family": amb.effect_family,
                "is_exclusive": True,
                "label": amb.name,
                "duration_badge": amb.duration_badge,
                "stat_tags": list(amb.stat_tags),
                "description": amb.description,
                "cost": {},
                "reward": {},
                "hp_delta": 0,
                "boss_damage_pct": 0.0,
                "grant_relic_rarity": "",
                "is_rich_haul": False,
                "variance_pct": 0,
            },
        ],
        "ledger": {},
    }
    return "Opened Sandbox Rich Haul + 0.1% Sanctuary Ambrosia Shrine."


def debug_preview_rich_haul_convoy(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: open a curated Convoy with +8% & +10% Rich Haul crates, 0.1% Imperial Reserve Flask & Contraband."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    scale = 1.0 + 0.12 * state.continent.ascension + 0.06 * state.continent.region_index
    prov_grit = max(15, round(65 * scale * 1.08))
    tr_gold = max(20, round(85 * scale * 1.10))
    tr_sal = max(15, round(55 * scale * 1.10))
    flask = WAR_TONICS["imperial_reserve_flask"]
    crates: list[dict[str, Any]] = [
        {
            "crate_id": "provisions_siege",
            "slot_kind": "fixed",
            "rarity": "fixed",
            "effect_family": "heal",
            "label": "Field Provisions & Siege",
            "stat_tags": ["+25% Squad HP", f"+{prov_grit} Grit", "-15% Boss HP"],
            "description": "Heals all 3 Heroes and softens the Region Boss.",
            "reward": {"grit": prov_grit},
            "hp_delta": 25,
            "boss_damage_pct": 0.15,
            "is_rich_haul": True,
            "variance_pct": 8,
        },
        {
            "crate_id": "gold_salvage",
            "slot_kind": "fixed",
            "rarity": "fixed",
            "effect_family": "economy",
            "label": "Treasury & Salvage Crate",
            "stat_tags": [f"+{tr_gold} Gold", f"+{tr_sal} Salvage"],
            "description": "High-value expedition currency & reclamation dust.",
            "reward": {"gold": tr_gold, "salvage": tr_sal},
            "is_rich_haul": True,
            "variance_pct": 10,
        },
        {
            "crate_id": f"tonic:{flask.effect_id}",
            "slot_kind": "tonic",
            "rarity": flask.rarity,
            "effect_id": flask.effect_id,
            "effect_family": flask.effect_family,
            "is_exclusive": True,
            "label": flask.name,
            "duration_badge": flask.duration_badge,
            "stat_tags": list(flask.stat_tags),
            "description": flask.description,
            "reward": {},
            "is_rich_haul": False,
            "variance_pct": 0,
        },
    ]
    contra = roll_convoy_contraband_crate(state, int(time.time() * 1000) & 0xFFFFFFFF, force_spawn=True)
    if contra is not None:
        crates.append(contra)
    state.active_node_offer = {
        "node_id": state.continent.region.current_node_id,
        "kind": "convoy",
        "title": "[Sandbox] Rich Haul & Exclusive Convoy",
        "subtitle": "Hover both Rich Haul crates (+8% mixed & +10% pure), test 0.1% Imperial Reserve Flask, or spin Contraband:",
        "has_contraband": contra is not None,
        "crates": crates,
        "ledger": {},
    }
    return "Opened Sandbox Rich Haul + 0.1% Imperial Reserve Flask Convoy."


def debug_preview_rich_battle_rewards(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: jump straight to Skirmish Rewards showing Rich Loot ribbon, Rich Haul Spoils & 0.1% Mythic Tonic."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    region = state.continent.region
    seed = int(time.time() * 1000) & 0xFFFFF
    raider = SKIRMISH_ENEMY_NAMES.get(region.biome_id, ("Frontier Raiders",))[0]
    s_hp, s_atk, s_def = _compute_skirmish_stats(
        state.continent.number,
        state.continent.region_index,
        state.continent.difficulty_scale,
        state.citadel.deck_profile.boss_intensity_mult,
    )
    enemies_spec = build_encounter_enemies("pack", region.biome_id, raider, s_hp, s_atk, s_def, seed=seed)
    replay = run_auto_battle(
        state, raider, False, region.biome_id, s_hp, s_atk, s_def,
        TurnLedger(cards_reviewed=50), seed,
        enemies_spec=enemies_spec, encounter_label="3-Enemy Pack",
    )
    replay["victory"] = True
    state.active_node_offer = {
        "node_id": region.current_node_id,
        "kind": "skirmish",
        "title": f"[Sandbox] Rich Haul Victory vs. {raider}!",
        "subtitle": "Looted +56 Gold, +31 Grit, +26 Salvage (✦ Rich Haul!). Choose 1 Battlefield Spoil:",
        "battle_replay": replay,
        "battle_watched": True,
        "spoils_choices": [
            {
                "spoils_id": "war_chest",
                "rarity": "fixed",
                "label": "War Chest",
                "stat_tags": ["+60 Gold", "+38 Salvage"],
                "description": "Claim captured coin and frontier salvage for Outposts & Citadel.",
                "reward": {"gold": 60, "salvage": 38},
                "heal_pct": 0,
                "is_rich_haul": True,
                "variance_pct": 8,
            },
            {
                "spoils_id": "field_bandage",
                "rarity": "fixed",
                "label": "Field Bandage & Trophies",
                "stat_tags": ["+15% Squad HP", "+34 Grit"],
                "description": "Tend every Hero's wounds after the clash and claim extra Grit.",
                "reward": {"grit": 34},
                "heal_pct": 15,
                "is_rich_haul": True,
                "variance_pct": 7,
            },
        ],
        "draft_relics": [],
        "bonus_tonic_id": "warlords_blood_distillate",
        "bonus_tonic_claimed": False,
        "base_loot": {"gold": 56, "grit": 31, "salvage": 26},
        "base_loot_rich_haul": True,
        "base_loot_variance_pct": 9,
        "skip_salvage_bonus": 35,
    }
    return "Opened Sandbox Rich Loot + Rich Haul Spoils + 0.1% Warlord's Blood-Distillate Rewards."


def debug_fill_tonics_and_blessings(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox helper: fill 2/2 War Tonics and 2/2 Region Blessings to test TonicBlessingSwapDialog immediately."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    state.continent.active_tonics = ["ironbark_draught", "quickstep_oil"]
    state.continent.active_region_blessings = ["marching_rations", "sharpened_banner"]
    sync_hero_hp_map(state)
    return "Filled 2/2 War Tonics (Ironbark Draught, Quickstep Oil) & 2/2 Region Blessings (Marching Rations, Sharpened Banner)."


def debug_launch_ultimates_debuffs_showcase(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    """Sandbox Showcase Battle: Round-1 Awakened & Signature Ultimates vs. Boss + Brute + Hex-Shaman (all debuffs)."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None
    region = state.continent.region
    sync_hero_hp_map(state, full_heal=True)

    s_hp, s_atk, s_def = _compute_skirmish_stats(
        state.continent.number,
        state.continent.region_index,
        state.continent.difficulty_scale,
        state.citadel.deck_profile.boss_intensity_mult,
    )
    # Curated 3-foe formation guaranteed to showcase Guard, Bog Hex, Bog Venom, Marked, and Ultimates!
    showcase_enemies = [
        {
            "enemy_id": "e_0",
            "name": "Mire-Crown Hydra",
            "archetype": "boss",
            "row": "front",
            "is_boss": True,
            "biome_id": "gilded_marsh",
            "portrait_category": "bosses",
            "portrait_key": "gilded_marsh",
            "hp": max(180, round(s_hp * 1.15)),
            "max_hp": max(180, round(s_hp * 1.15)),
            "atk": max(12, round(s_atk * 0.72)),
            "defense": max(4, round(s_def * 0.90)),
            "crit": 0.12,
            "dodge": 0.04,
            "aggro_weight": 1.6,
            "trait_id": "venomous_maw",
            "trait_name": "Venomous Maw",
            "vfx": "venom_flask",
            "shield": 0,
        },
        {
            "enemy_id": "e_1",
            "name": "Ironclad Brute",
            "archetype": "brute",
            "row": "front",
            "is_boss": False,
            "biome_id": "gilded_marsh",
            "portrait_category": "enemies",
            "portrait_key": "brute",
            "hp": max(110, round(s_hp * 0.72)),
            "max_hp": max(110, round(s_hp * 0.72)),
            "atk": max(10, round(s_atk * 0.55)),
            "defense": max(4, round(s_def * 1.05)),
            "crit": 0.06,
            "dodge": 0.02,
            "aggro_weight": 2.0,
            "trait_id": "brute_guard",
            "trait_name": "Shield Guard",
            "vfx": "enemy_strike",
            "shield": 0,
        },
        {
            "enemy_id": "e_2",
            "name": "Bog Hex-Shaman",
            "archetype": "hex_shaman",
            "row": "back",
            "is_boss": False,
            "biome_id": "gilded_marsh",
            "portrait_category": "enemies",
            "portrait_key": "hex_shaman",
            "hp": max(95, round(s_hp * 0.58)),
            "max_hp": max(95, round(s_hp * 0.58)),
            "atk": max(10, round(s_atk * 0.52)),
            "defense": max(2, round(s_def * 0.65)),
            "crit": 0.08,
            "dodge": 0.06,
            "aggro_weight": 0.75,
            "trait_id": "bog_hex",
            "trait_name": "Bog Hex & Mire Mend",
            "vfx": "enemy_hex",
            "shield": 0,
        },
    ]

    # Temporarily activate Round-1 Ready Skills + Awakened Lead Hero for the showcase replay, then restore cleanly
    prev_tonics = list(state.continent.active_tonics)
    prev_awakened = list(state.citadel.awakened_skills)
    lead_cid = state.citadel.active_party[0] if state.citadel.active_party else "vanguard"
    try:
        if "sparkpowder_flask" not in state.continent.active_tonics:
            state.continent.active_tonics.append("sparkpowder_flask")
        if lead_cid not in state.citadel.awakened_skills:
            state.citadel.awakened_skills.append(lead_cid)
        seed = 9001 + state.total_turns_resolved * 23
        replay = run_auto_battle(
            state=state,
            enemy_name="Mire-Crown Hydra & Coven",
            is_boss=True,
            biome_id="gilded_marsh",
            enemy_hp=showcase_enemies[0]["hp"],
            enemy_atk=showcase_enemies[0]["atk"],
            enemy_def=showcase_enemies[0]["defense"],
            ledger=TurnLedger(cards_reviewed=60),
            seed=seed,
            enemies_spec=showcase_enemies,
            encounter_label="Ultimates & Debuffs Showcase",
        )
    finally:
        state.continent.active_tonics = prev_tonics
        state.citadel.awakened_skills = prev_awakened

    replay["victory"] = True
    state.continent.hero_hp.update(replay["final_hero_hp"])
    sync_hero_hp_map(state)
    state.active_node_offer = {
        "node_id": region.current_node_id,
        "kind": "skirmish",
        "title": "[Sandbox] Ultimates & Debuffs Showcase",
        "subtitle": "Press SPACE to pause and hover any Hero, Enemy, or Status Icon Badge!",
        "battle_replay": replay,
        "battle_watched": False,
        "spoils_choices": [
            {
                "spoils_id": "war_chest",
                "rarity": "fixed",
                "label": "War Chest",
                "stat_tags": ["+64 Gold", "+42 Salvage"],
                "description": "Claim captured coin and frontier salvage.",
                "reward": {"gold": 64, "salvage": 42},
                "heal_pct": 0,
                "is_rich_haul": True,
                "variance_pct": 8,
            },
            {
                "spoils_id": "field_bandage",
                "rarity": "fixed",
                "label": "Field Bandage & Trophies",
                "stat_tags": ["+15% Squad HP", "+34 Grit"],
                "description": "Tend every Hero's wounds and claim extra Grit.",
                "reward": {"grit": 34},
                "heal_pct": 15,
                "is_rich_haul": False,
                "variance_pct": 0,
            },
        ],
        "draft_relics": [],
        "bonus_tonic_id": None,
        "bonus_tonic_claimed": False,
        "base_loot": {"gold": 58, "grit": 34, "salvage": 28},
        "base_loot_rich_haul": False,
        "base_loot_variance_pct": 0,
        "skip_salvage_bonus": 35,
    }
    return "Launched Ultimates & Debuffs Showcase Battle! Press SPACE anytime to pause & hover badges."
