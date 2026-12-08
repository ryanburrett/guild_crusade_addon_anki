"""Procedural world generation, turn resolution, Citadel upgrades, and Continent prestige."""

from __future__ import annotations

import random
import time
from typing import Any, Mapping, Optional

from .content import (
    CITADEL_DISTRICTS,
    CONTINENT_NAMES,
    GREAT_WONDERS,
    GUILD_CLASSES,
    MONUMENT_NAMES,
    RELICS,
    SHRINE_EVENTS,
    aggregate_party_and_citadel_mods,
    district_upgrade_cost,
    get_biome_for_region,
    resolve_foundation_tier,
)
from .economy import (
    compute_card_rewards,
    get_flow_tier,
    update_flow_on_answer,
)
from .models import (
    AddonConfig,
    CampaignState,
    CollectionCalibration,
    CometEncounter,
    ContinentMonument,
    ContinentState,
    LegacyStats,
    MapNode,
    PreAnswerSnapshot,
    RegionMap,
    ResourceBundle,
    TurnLedger,
)

REGIONS_PER_CONTINENT = 5
REGION_COLUMNS = 10  # Col 0 (Start) + Cols 1..8 (3 branching lanes) + Col 9 (Boss) = 26 nodes
REGION_ROWS = 3

NODE_TITLES: dict[str, tuple[str, ...]] = {
    "outpost": ("Frontier Outpost", "Wayfarer Bazaar", "Relic Trader", "Lantern Camp"),
    "skirmish": ("Border Skirmish", "Corrupted Watch", "Raider Ridge", "Ash Ambush"),
    "shrine": ("Ancient Shrine", "Forgotten Obelisk", "Echoing Ruin", "Sunken Vault"),
    "convoy": ("Supply Convoy", "Citadel Caravan", "Reclamation Cache", "Iron Wagon"),
}


def compute_turn_target(base_cards: int, dynamic_stride: bool, next_node_kind: str = "skirmish") -> int:
    """Compute required cards for the next turn, optionally scaled by node type."""
    base = max(10, min(300, int(base_cards)))
    if not dynamic_stride:
        return base
    if next_node_kind == "boss":
        return max(15, round(base * 1.4))
    if next_node_kind in ("outpost", "convoy"):
        return max(10, round(base * 0.75))
    return base


def generate_region_map(
    continent_number: int,
    region_index: int,
    seed: int,
    ascension: int = 0,
    subdeck_name: Optional[str] = None,
) -> RegionMap:
    """Deterministically generate a 10-column (26-node) branching Region Map."""
    rng = random.Random(seed * 997 + region_index * 131 + continent_number * 37)
    biome = get_biome_for_region(continent_number, region_index)
    region_name = (
        f"{subdeck_name} — {biome.name}" if subdeck_name else f"{biome.name} ({region_index + 1}/{REGIONS_PER_CONTINENT})"
    )
    boss_name = rng.choice(biome.boss_titles)

    nodes: dict[str, MapNode] = {}
    start_id = "n_0_1"
    nodes[start_id] = MapNode(
        node_id=start_id,
        col=0,
        row=1,
        kind="start",
        title="Expedition Trailhead",
        next_ids=[],
        cleared=True,
    )

    # Middle columns 1..8
    kind_pool = ["skirmish", "skirmish", "outpost", "shrine", "convoy"]
    for col in range(1, REGION_COLUMNS - 1):
        for row in range(REGION_ROWS):
            nid = f"n_{col}_{row}"
            if col == 1:
                kind = ["skirmish", "outpost", "convoy"][row]
            elif col == REGION_COLUMNS - 2:
                kind = ["outpost", "shrine", "convoy"][row]
            else:
                kind = rng.choice(kind_pool)
            title = rng.choice(NODE_TITLES[kind])
            nodes[nid] = MapNode(
                node_id=nid,
                col=col,
                row=row,
                kind=kind,
                title=title,
                next_ids=[],
                cleared=False,
            )

    # Final column: Region Boss
    boss_id = f"n_{REGION_COLUMNS - 1}_1"
    # Boss HP scales smoothly across regions and continents so bosses feel substantial yet always beatable in 1-2 turns
    base_hp = 120 + (continent_number - 1) * 55 + region_index * 32 + ascension * 25
    nodes[boss_id] = MapNode(
        node_id=boss_id,
        col=REGION_COLUMNS - 1,
        row=1,
        kind="boss",
        title=f"Boss: {boss_name}",
        next_ids=[],
        cleared=False,
        boss_hp=base_hp,
        boss_max_hp=base_hp,
    )

    # Wire directed edges: col 0 -> all 3 nodes in col 1
    nodes[start_id].next_ids = [f"n_1_{r}" for r in range(REGION_ROWS)]

    # Cols 1..7 -> adjacent rows in col+1 (guaranteed connected DAG)
    for col in range(1, REGION_COLUMNS - 2):
        incoming_counts = {r: 0 for r in range(REGION_ROWS)}
        for row in range(REGION_ROWS):
            nid = f"n_{col}_{row}"
            candidates = [r for r in (row - 1, row, row + 1) if 0 <= r < REGION_ROWS]
            # Always keep straight-ahead + optionally 1 diagonal branch
            chosen = {row}
            diags = [r for r in candidates if r != row]
            if diags:
                chosen.add(rng.choice(diags))
            sorted_rows = sorted(chosen)
            nodes[nid].next_ids = [f"n_{col + 1}_{r}" for r in sorted_rows]
            for r in sorted_rows:
                incoming_counts[r] += 1

        # Guarantee every node in col+1 has at least 1 incoming edge
        for target_row, count in incoming_counts.items():
            if count == 0:
                src_row = max(0, min(REGION_ROWS - 1, target_row))
                src_id = f"n_{col}_{src_row}"
                target_id = f"n_{col + 1}_{target_row}"
                if target_id not in nodes[src_id].next_ids:
                    nodes[src_id].next_ids.append(target_id)

    # Col 8 -> Boss
    for row in range(REGION_ROWS):
        nodes[f"n_{REGION_COLUMNS - 2}_{row}"].next_ids = [boss_id]

    return RegionMap(
        region_index=region_index,
        name=region_name,
        biome_id=biome.biome_id,
        boss_name=boss_name,
        nodes=nodes,
        current_node_id=start_id,
        completed=False,
        turns_spent=0,
    )


def create_continent(
    continent_number: int,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> ContinentState:
    seed = 1000 + continent_number * 7919
    name_idx = (continent_number - 1) % len(CONTINENT_NAMES)
    cycle = (continent_number - 1) // len(CONTINENT_NAMES)
    base_name = CONTINENT_NAMES[name_idx]
    continent_name = f"{base_name} {['', 'II', 'III', 'IV', 'V', 'VI'][min(cycle, 5)]}".strip() if cycle > 0 else base_name

    subdeck = _pick_subdeck_name(0, config, calibration)
    region = generate_region_map(
        continent_number=continent_number,
        region_index=0,
        seed=seed,
        ascension=max(0, continent_number - 1),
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
    )


def _pick_subdeck_name(
    region_index: int,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration],
) -> Optional[str]:
    if not config.use_subdeck_region_names or calibration is None:
        return None
    if not calibration.top_due_subdecks:
        return None
    raw = calibration.top_due_subdecks[region_index % len(calibration.top_due_subdecks)]
    # Keep short leaf name for map legibility
    leaf = raw.split("::")[-1].strip()
    return leaf[:24] if leaf else None


def ensure_campaign_initialized(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> None:
    if state.continent is None:
        state.continent = create_continent(1, config, calibration)
    if state.current_turn_target < 10:
        state.current_turn_target = config.cards_per_turn


def apply_legacy_foundation(state: CampaignState, legacy: LegacyStats) -> bool:
    """One-time idempotent celebration of historical revlog count (e.g. 120k reviews)."""
    if state.citadel.legacy_imported:
        return False
    tier, title = resolve_foundation_tier(legacy.total_reviews)
    state.citadel.legacy_imported = True
    state.citadel.legacy_reviews = max(0, int(legacy.total_reviews))
    state.citadel.legacy_foundation_tier = tier
    state.citadel.legacy_foundation_title = title
    # Modest starting Expedition chest proportional to veteran tier (does NOT skip Continent I)
    if tier > 0:
        state.resources.add(
            ResourceBundle(
                gold=25.0 * tier,
                grit=15.0 * tier,
                insight=20.0 * tier,
                salvage=20.0 * tier,
            )
        )
    return True


def adjust_cards_per_turn(state: CampaignState, new_cards_per_turn: int, dynamic_stride: bool = False) -> int:
    """Dynamically change turn length without losing partial card progress.

    Returns number of newly banked turns if lowering the threshold completed a turn immediately.
    """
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
    # Award +1 free shop reroll if finishing the turn in Deep Flow or Transcendent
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
    """Process one answered Anki card in pure Python.

    Returns an event dict for the UI layer (flow delta, newly banked turn flag, yields).
    """
    ensure_campaign_initialized(state, config, calibration)
    mods = aggregate_party_and_citadel_mods(state)

    # 1. Update zero-reset Flow State
    updated_flow, flow_delta = update_flow_on_answer(
        state.flow,
        rating=rating,
        elapsed_sec=elapsed_sec,
        now_ts=now_ts,
        flow_gain_bonus=mods.get("flow_gain_bonus", 0.0),
    )
    state.flow = updated_flow

    # 2. Compute honesty-proof 4-resource reward
    rewards, difficulty = compute_card_rewards(
        snapshot=snapshot,
        rating=rating,
        flow_value=state.flow.value,
        elapsed_sec=elapsed_sec,
        mods=mods,
    )

    # 3. Apply Comet Encounter bonus if this card triggered a <=1% entrance
    if active_comet is not None and active_comet.card_id == snapshot.card_id:
        rewards.salvage += active_comet.bonus_salvage
        rewards.insight += active_comet.bonus_insight
        state.active_ledger.comet_titles.append(active_comet.title)

    # 4. Deposit resources & update counters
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

    # Update active turn ledger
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

    # 5. Advance turn counter & bank turn if threshold met
    state.cards_toward_next_turn += 1
    turn_banked = False
    if state.cards_toward_next_turn >= state.current_turn_target:
        state.cards_toward_next_turn -= state.current_turn_target
        _bank_current_ledger(state)
        turn_banked = True
        # Refresh next target according to config
        next_kind = _peek_next_node_kind(state)
        state.current_turn_target = compute_turn_target(
            config.cards_per_turn, config.dynamic_stride, next_kind
        )

    tier_name, flow_mult, tier_color = get_flow_tier(state.flow.value)
    return {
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
    if len(reachable) == 1:
        return reachable[0].kind
    return "skirmish"


def get_reachable_nodes(region: RegionMap) -> list[MapNode]:
    """Return the frontier MapNodes the player can select on their next turn."""
    current = region.nodes.get(region.current_node_id)
    if current is None:
        return []
    # If currently standing on an undefeated Region Boss, keep attacking it until slain
    if current.kind == "boss" and not current.cleared:
        return [current]
    return [region.nodes[nid] for nid in current.next_ids if nid in region.nodes]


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

    # Flow Tier + Observatory District boost rarer offerings
    flow_boost = 0.0
    if state.flow.value >= 85.0:
        flow_boost = 0.35
    elif state.flow.value >= 55.0:
        flow_boost = 0.18
    elif state.flow.value >= 25.0:
        flow_boost = 0.08
    obs_boost = mods.get("rare_relic_weight_bonus", 0.0)

    base_weights = {
        "common": 1.0,
        "uncommon": 0.65 + flow_boost * 0.5 + obs_boost * 0.4,
        "rare": 0.28 + flow_boost * 0.7 + obs_boost * 0.6,
        "mythic": 0.08 + flow_boost * 0.4 + obs_boost * 0.35,
    }

    pool = [
        r for r in RELICS.values()
        if r.relic_id not in owned and rarity_order[r.rarity] >= min_rank
    ]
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


def enter_map_node(
    state: CampaignState,
    node_id: str,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> tuple[bool, str]:
    """Spend 1 banked turn to enter a reachable map node and prepare its 30s decision offer."""
    ensure_campaign_initialized(state, config, calibration)
    assert state.continent is not None

    if state.active_node_offer is not None:
        return False, "Finish your current node decision first."

    region = state.continent.region
    reachable_ids = {n.node_id for n in get_reachable_nodes(region)}
    if node_id not in reachable_ids:
        return False, "That frontier node is not reachable yet."

    if state.banked_turns <= 0:
        return False, "No banked turns available. Complete more reviews to bank a turn!"

    # Consume 1 banked turn & pop oldest pending ledger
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
        relic_ids = _pick_shop_relics(state, count=3, rng_seed=rng_seed)
        items = []
        for rid in relic_ids:
            rdef = RELICS[rid]
            price = max(20, round(rdef.cost_gold * (1.0 - discount)))
            items.append({"relic_id": rid, "price_gold": price, "bought": False})
        state.active_node_offer = {
            "node_id": node_id,
            "kind": "outpost",
            "title": node.title,
            "subtitle": "Spend Gold on Expedition Relics or reroll offerings, then continue.",
            "items": items,
            "reroll_cost": 25,
            "ledger": ledger.to_dict(),
        }
        return True, f"Arrived at {node.title}."

    if node.kind == "skirmish":
        # Auto-resolve frontier skirmish fueled by Party Power + Turn Ledger!
        party_power = mods.get("boss_power", 30.0)
        effort_bonus = 1.0 + 0.04 * max(0.0, ledger.avg_difficulty - 4.0) + 0.02 * ledger.overdue_cards
        gold_loot = round((34.0 + party_power * 0.25) * effort_bonus)
        grit_loot = round((18.0 + ledger.hard_count * 1.2) * effort_bonus)
        salvage_loot = round((16.0 + ledger.overdue_cards * 0.9) * effort_bonus)
        state.resources.add(ResourceBundle(gold=gold_loot, grit=grit_loot, salvage=salvage_loot))
        draft_ids = _pick_shop_relics(state, count=3, rng_seed=rng_seed)
        state.active_node_offer = {
            "node_id": node_id,
            "kind": "skirmish",
            "title": f"Victory at {node.title}!",
            "subtitle": f"Skirmish cleared! Looted +{gold_loot} Gold, +{grit_loot} Grit, +{salvage_loot} Salvage. Draft 1 Relic or claim bonus Salvage:",
            "draft_relics": draft_ids,
            "skip_salvage_bonus": 35,
            "ledger": ledger.to_dict(),
        }
        return True, f"Cleared {node.title}!"

    if node.kind == "shrine":
        rng = random.Random(rng_seed)
        event = rng.choice(SHRINE_EVENTS)
        state.active_node_offer = {
            "node_id": node_id,
            "kind": "shrine",
            "event_id": event.event_id,
            "title": event.title,
            "subtitle": event.prompt,
            "choices": [
                {
                    "choice_id": c.choice_id,
                    "label": c.label,
                    "description": c.description,
                    "cost": dict(c.cost),
                }
                for c in event.choices
            ],
            "ledger": ledger.to_dict(),
        }
        return True, f"Discovered {event.title}."

    if node.kind == "convoy":
        scale = 1.0 + 0.12 * state.continent.ascension + 0.06 * state.continent.region_index
        state.active_node_offer = {
            "node_id": node_id,
            "kind": "convoy",
            "title": node.title,
            "subtitle": "A Citadel supply caravan intercepts your party. Choose 1 crate to claim:",
            "crates": [
                {
                    "crate_id": "gold_salvage",
                    "label": "Reclamation Treasury Crate",
                    "description": f"+{round(85 * scale)} Gold & +{round(55 * scale)} Salvage",
                    "reward": {"gold": round(85 * scale), "salvage": round(55 * scale)},
                },
                {
                    "crate_id": "insight_pack",
                    "label": "Observatory Research Folio",
                    "description": f"+{round(95 * scale)} Insight & +{round(30 * scale)} Gold",
                    "reward": {"insight": round(95 * scale), "gold": round(30 * scale)},
                },
                {
                    "crate_id": "grit_siege",
                    "label": "Tempered Siege Munitions",
                    "description": f"+{round(90 * scale)} Grit & weaken Region Boss by 15% HP",
                    "reward": {"grit": round(90 * scale)},
                    "boss_damage_pct": 0.15,
                },
            ],
            "ledger": ledger.to_dict(),
        }
        return True, f"Rendezvous with {node.title}."

    # Boss node! Auto-calculate Siege Strike (persistent HP so progress is always forward)
    party_power = mods.get("boss_power", 30.0)
    dmg_mult = 1.0 + mods.get("boss_damage_mult", 0.0)
    ledger_power = ledger.resources.grit * 0.45 + ledger.resources.gold * 0.25 + ledger.cards_reviewed * 0.65
    strike = max(35, round((party_power * 1.15 + ledger_power) * dmg_mult))
    prev_hp = node.boss_hp
    node.boss_hp = max(0, node.boss_hp - strike)
    slain = node.boss_hp <= 0

    if slain:
        node.cleared = True
        reward_scale = 1.0 + 0.18 * state.continent.ascension + 0.10 * state.continent.region_index
        boss_reward = ResourceBundle(
            gold=round(140 * reward_scale),
            grit=round(75 * reward_scale),
            insight=round(85 * reward_scale),
            salvage=round(110 * reward_scale),
        )
        state.resources.add(boss_reward)
        mythic_or_rare = _pick_shop_relics(state, count=3, rng_seed=rng_seed, min_rarity="rare")
        state.active_node_offer = {
            "node_id": node_id,
            "kind": "boss_victory",
            "title": f"{region.boss_name} Defeated!",
            "subtitle": (
                f"Your party dealt {strike} Siege Damage (HP {prev_hp} → 0)! "
                f"Looted +{int(boss_reward.gold)} Gold, +{int(boss_reward.grit)} Grit, "
                f"+{int(boss_reward.insight)} Insight, +{int(boss_reward.salvage)} Salvage. "
                f"Claim 1 Trophy Relic to advance!"
            ),
            "draft_relics": mythic_or_rare,
            "ledger": ledger.to_dict(),
        }
        return True, f"Defeated {region.boss_name}!"

    # Boss survived with reduced HP — save siege progress cleanly and let player continue!
    chip_reward = ResourceBundle(gold=40, grit=35, insight=35, salvage=30)
    state.resources.add(chip_reward)
    state.active_node_offer = {
        "node_id": node_id,
        "kind": "boss_siege",
        "title": f"Siege Against {region.boss_name}",
        "subtitle": (
            f"Your party struck for {strike} Siege Damage! Boss HP reduced from {prev_hp} → {node.boss_hp}/{node.boss_max_hp}. "
            f"Siege damage is permanent — strike again on your next turn to finish the Boss! "
            f"(Earned +40 Gold, +35 Grit, +35 Insight, +30 Salvage.)"
        ),
        "ledger": ledger.to_dict(),
    }
    return True, f"Dealt {strike} damage to {region.boss_name} ({node.boss_hp}/{node.boss_max_hp} HP left)."


def _grant_relic(state: CampaignState, relic_id: str) -> str:
    if state.continent is None or relic_id not in RELICS:
        return ""
    if relic_id not in state.continent.expedition_relics:
        state.continent.expedition_relics.append(relic_id)
    if relic_id not in state.citadel.discovered_relics:
        state.citadel.discovered_relics.append(relic_id)
    return RELICS[relic_id].name


def _damage_region_boss(state: CampaignState, pct: float) -> str:
    if state.continent is None or pct <= 0:
        return ""
    for node in state.continent.region.nodes.values():
        if node.kind == "boss" and not node.cleared and node.boss_hp > 0:
            dmg = max(10, round(node.boss_max_hp * pct))
            node.boss_hp = max(1, node.boss_hp - dmg)
            return f" Region Boss weakened by {dmg} HP ({node.boss_hp}/{node.boss_max_hp} remaining)!"
    return ""


def _advance_region_or_continent(
    state: CampaignState,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> str:
    assert state.continent is not None
    cont = state.continent
    cont.region.completed = True

    if cont.region_index + 1 < cont.total_regions:
        cont.region_index += 1
        subdeck = _pick_subdeck_name(cont.region_index, config, calibration)
        cont.region = generate_region_map(
            continent_number=cont.number,
            region_index=cont.region_index,
            seed=cont.seed,
            ascension=cont.ascension,
            subdeck_name=subdeck,
        )
        return f" Advanced to Region {cont.region_index + 1}/{cont.total_regions}: {cont.region.name}!"

    # Continent Completed! Construct permanent Monument and launch Continent N+1!
    mon_name = MONUMENT_NAMES[(cont.number - 1) % len(MONUMENT_NAMES)]
    monument = ContinentMonument(
        continent_number=cont.number,
        continent_name=cont.name,
        monument_name=mon_name,
        passive_summary="Permanent +4% to all 4 resources & +15 Party Siege Power.",
        completed_ts=time.time(),
        cards_reviewed=cont.cards_in_continent,
        overdue_cleared=cont.overdue_in_continent,
        turns_taken=cont.turns_in_continent,
    )
    state.monuments.append(monument)
    next_num = cont.number + 1
    state.continent = create_continent(next_num, config, calibration)
    return (
        f" CONTINENT RECLAIMED! Erected '{mon_name}' in your Grand Atlas and launched "
        f"Expedition to Continent {next_num}: {state.continent.name}!"
    )


def resolve_node_choice(
    state: CampaignState,
    action_id: str,
    config: AddonConfig,
    calibration: Optional[CollectionCalibration] = None,
) -> tuple[bool, str]:
    """Resolve a player decision inside the active Campfire node offer."""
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

        if action_id == "reroll":
            if state.free_shop_rerolls > 0:
                state.free_shop_rerolls -= 1
                msg = "Used 1 Deep Flow free reroll!"
            else:
                cost = ResourceBundle(gold=float(offer.get("reroll_cost", 25)))
                if not state.resources.spend(cost):
                    return False, "Not enough Gold to reroll."
                msg = f"Spent {int(cost.gold)} Gold to refresh offerings."
            mods = aggregate_party_and_citadel_mods(state)
            discount = mods.get("shop_discount", 0.0)
            new_relics = _pick_shop_relics(state, count=3, rng_seed=int(time.time() * 1000) ^ len(state.continent.expedition_relics))
            offer["items"] = [
                {
                    "relic_id": rid,
                    "price_gold": max(20, round(RELICS[rid].cost_gold * (1.0 - discount))),
                    "bought": False,
                }
                for rid in new_relics
            ]
            return True, msg

        if action_id.startswith("buy:"):
            target_rid = action_id.split(":", 1)[1]
            for item in offer.get("items", []):
                if item["relic_id"] == target_rid and not item["bought"]:
                    cost = ResourceBundle(gold=float(item["price_gold"]))
                    if not state.resources.spend(cost):
                        return False, "Not enough Gold for this Relic."
                    item["bought"] = True
                    rname = _grant_relic(state, target_rid)
                    return True, f"Acquired {rname} for {int(cost.gold)} Gold!"
            return False, "Item unavailable or already purchased."

        return False, "Unknown Outpost action."

    if kind == "skirmish":
        if action_id == "skip":
            bonus = float(offer.get("skip_salvage_bonus", 35))
            state.resources.salvage += bonus
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Salvaged battlefield for +{int(bonus)} Salvage."

        if action_id.startswith("draft:"):
            rid = action_id.split(":", 1)[1]
            if rid not in offer.get("draft_relics", []):
                return False, "Invalid Relic draft choice."
            rname = _grant_relic(state, rid)
            if node is not None:
                node.cleared = True
            state.active_node_offer = None
            return True, f"Claimed {rname}!"

        return False, "Unknown Skirmish action."

    if kind == "shrine":
        event_map = {e.event_id: e for e in SHRINE_EVENTS}
        event = event_map.get(offer.get("event_id", ""))
        if event is None:
            state.active_node_offer = None
            return True, "Left shrine."

        choice = next((c for c in event.choices if c.choice_id == action_id), None)
        if choice is None:
            return False, "Unknown shrine choice."

        cost = ResourceBundle.from_dict(choice.cost)
        if not state.resources.spend(cost):
            return False, "Not enough resources for that choice."

        reward = ResourceBundle.from_dict(choice.reward)
        state.resources.add(reward)
        extra = ""
        if choice.grant_relic_rarity:
            picked = _pick_shop_relics(state, count=1, min_rarity=choice.grant_relic_rarity)
            if picked:
                rname = _grant_relic(state, picked[0])
                extra += f" Claimed Relic: {rname}!"
        if choice.boss_damage_pct > 0:
            extra += _damage_region_boss(state, choice.boss_damage_pct)

        if node is not None:
            node.cleared = True
        state.active_node_offer = None
        return True, f"Resolved {event.title}: {choice.label}.{extra}"

    if kind == "convoy":
        crate = next((c for c in offer.get("crates", []) if c["crate_id"] == action_id), None)
        if crate is None:
            return False, "Unknown convoy crate."
        state.resources.add(ResourceBundle.from_dict(crate.get("reward")))
        extra = ""
        if crate.get("boss_damage_pct", 0.0) > 0:
            extra = _damage_region_boss(state, float(crate["boss_damage_pct"]))
        if node is not None:
            node.cleared = True
        state.active_node_offer = None
        return True, f"Claimed {crate['label']}!{extra}"

    if kind == "boss_siege":
        state.active_node_offer = None
        return True, "Siege progress saved. Return on your next turn to finish the Boss!"

    if kind == "boss_victory":
        if action_id.startswith("draft:"):
            rid = action_id.split(":", 1)[1]
            rname = _grant_relic(state, rid) if rid in offer.get("draft_relics", []) else ""
            state.active_node_offer = None
            adv_msg = _advance_region_or_continent(state, config, calibration)
            prefix = f"Claimed Trophy Relic: {rname}!" if rname else "Region Boss vanquished!"
            return True, prefix + adv_msg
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
    if rank >= 15:
        return False, f"{cdef.name} has reached Grandmaster Rank 15."
    cost = ResourceBundle(
        gold=round(90 * (1.38 ** (rank - 1))),
        grit=round(55 * (1.35 ** (rank - 1))),
        insight=round(45 * (1.35 ** (rank - 1))),
    )
    if not state.resources.spend(cost):
        return False, f"Need {int(cost.gold)} Gold, {int(cost.grit)} Grit, {int(cost.insight)} Insight to promote."
    state.citadel.class_ranks[class_id] = rank + 1
    return True, f"Promoted {cdef.name} to Rank {rank + 1}!"


def toggle_party_member(state: CampaignState, class_id: str) -> tuple[bool, str]:
    if class_id not in state.citadel.unlocked_classes:
        return False, "Unlock this class first."
    party = state.citadel.active_party
    if class_id in party:
        if len(party) <= 1:
            return False, "Your expedition party needs at least 1 hero."
        party.remove(class_id)
        return True, f"Moved {GUILD_CLASSES[class_id].name} to reserve."
    if len(party) >= 3:
        return False, "Party is full (max 3 heroes). Bench a hero first."
    party.append(class_id)
    return True, f"Added {GUILD_CLASSES[class_id].name} to your active party!"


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
        return True, f"GREAT WONDER COMPLETED: {wdef.name}! ({wdef.passive_summary})"
    return True, f"Contributed {amount} Salvage to {wdef.name} ({new_total}/{wdef.total_salvage_required})."
