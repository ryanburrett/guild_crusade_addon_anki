"""Flow State, algorithmic card difficulty, honesty-proof rewards, and <=1% Comet logic."""

from __future__ import annotations

import hashlib
import math
from typing import Any, Mapping, Optional

from .content import NEMESIS_EPITHETS, RELIC_EPITHETS, TITAN_EPITHETS
from .models import (
    AddonConfig,
    CollectionCalibration,
    CometEncounter,
    FlowState,
    PreAnswerSnapshot,
    ResourceBundle,
)

# Minimum answer interval to prevent mindless double-tap farming without hurting fast recall.
SPAM_THRESHOLD_SEC = 0.8
IDLE_GRACE_SEC = 90.0
IDLE_DECAY_PER_SEC = 0.25
ACTIVE_SESSION_FLOW_FLOOR = 15.0
LONG_BREAK_SEC = 1800.0  # 30 minutes -> smooth cross-session cool-down

FLOW_TIERS: tuple[tuple[float, str, float, str], ...] = (
    (85.0, "Transcendent", 1.30, "#F6C85F"),
    (55.0, "Deep Flow", 1.20, "#56D4E0"),
    (25.0, "Focused", 1.10, "#6BBF7A"),
    (0.0, "Stirring", 1.00, "#94A3B8"),
)

# Zero-reset answer gains: 'again' NEVER drops or resets Flow.
BASE_FLOW_GAIN: dict[str, float] = {
    "again": 1.0,
    "hard": 3.0,
    "good": 3.5,
    "easy": 4.0,
}


def map_ease_to_rating(ease: int, button_count: int = 4) -> Optional[str]:
    """Map Anki's numeric ease button to 'again', 'hard', 'good', or 'easy'."""
    if button_count == 2:
        mapping = {1: "again", 2: "good"}
    elif button_count == 3:
        mapping = {1: "again", 2: "good", 3: "easy"}
    else:
        mapping = {1: "again", 2: "hard", 3: "good", 4: "easy"}
    return mapping.get(ease)


def compute_card_difficulty(snapshot: PreAnswerSnapshot) -> float:
    """Return normalized algorithmic difficulty in [1.0, 10.0].

    Uses FSRS memory_state.difficulty when available; falls back cleanly to SM-2
    ease factor + lapse history.
    """
    if snapshot.fsrs_difficulty is not None:
        return max(1.0, min(10.0, float(snapshot.fsrs_difficulty)))

    # SM-2 fallback: factor typically 1300 (hardest) to 2500+ (easiest)
    factor = snapshot.factor if snapshot.factor > 0 else 2500
    factor_clamped = max(1300, min(2800, factor))
    base_d = 10.0 - ((factor_clamped - 1300.0) / 1500.0) * 7.5
    lapse_bump = min(2.0, max(0, snapshot.lapses) * 0.25)
    return max(1.0, min(10.0, base_d + lapse_bump))


def get_flow_tier(flow_value: float) -> tuple[str, float, str]:
    """Return (tier_name, yield_multiplier, accent_hex) for a Flow value in [0, 100]."""
    val = max(0.0, min(100.0, float(flow_value)))
    for threshold, name, mult, color in FLOW_TIERS:
        if val >= threshold:
            return name, mult, color
    return "Stirring", 1.0, "#94A3B8"


def apply_flow_idle_decay(flow: FlowState, now_ts: float) -> FlowState:
    """Apply smooth idle cool-down only after genuine inactivity (never harsh instant reset)."""
    if flow.last_answer_ts <= 0.0 or now_ts <= flow.last_answer_ts:
        return flow

    idle_sec = now_ts - flow.last_answer_ts
    if idle_sec <= IDLE_GRACE_SEC:
        return flow

    if idle_sec >= LONG_BREAK_SEC:
        # Multi-hour break cools gently toward 0 over ~4 hours instead of an abrupt cliff.
        hours = idle_sec / 3600.0
        decayed = flow.value * math.exp(-0.55 * hours)
        new_val = max(0.0, min(100.0, decayed))
    else:
        decay_sec = idle_sec - IDLE_GRACE_SEC
        decayed = flow.value - (decay_sec * IDLE_DECAY_PER_SEC)
        floor = min(flow.value, ACTIVE_SESSION_FLOW_FLOOR)
        new_val = max(floor, min(100.0, decayed))

    return FlowState(
        value=new_val,
        last_answer_ts=flow.last_answer_ts,
        peak_session_flow=flow.peak_session_flow,
    )


def update_flow_on_answer(
    flow: FlowState,
    rating: str,
    elapsed_sec: float,
    now_ts: float,
    flow_gain_bonus: float = 0.0,
) -> tuple[FlowState, float]:
    """Advance Flow State after an answer.

    Invariants:
    - Answering 'again' NEVER reduces Flow or resets it to 0.
    - Ultra-fast spam (< 0.8s) adds 0 Flow.
    - Long thinking times (>= 0.8s, even minutes) still add full Flow once engaged.
    """
    cooled = apply_flow_idle_decay(flow, now_ts)
    if elapsed_sec < SPAM_THRESHOLD_SEC:
        updated = FlowState(
            value=cooled.value,
            last_answer_ts=now_ts,
            peak_session_flow=max(cooled.peak_session_flow, cooled.value),
        )
        return updated, 0.0

    base_gain = BASE_FLOW_GAIN.get(rating, 2.0)
    delta = base_gain * (1.0 + max(0.0, flow_gain_bonus))
    new_val = max(0.0, min(100.0, cooled.value + delta))
    updated = FlowState(
        value=new_val,
        last_answer_ts=now_ts,
        peak_session_flow=max(cooled.peak_session_flow, new_val),
    )
    return updated, new_val - cooled.value


def compute_card_rewards(
    snapshot: PreAnswerSnapshot,
    rating: str,
    flow_value: float,
    elapsed_sec: float,
    mods: Optional[Mapping[str, float]] = None,
) -> tuple[ResourceBundle, float]:
    """Compute honesty-proof 4-resource yield from pre-answer algorithmic state + rating.

    Every rating feeds critical resources:
    - Good / Easy -> strong Gold + steady Grit
    - Hard        -> strong Grit + solid Gold & Insight
    - Again       -> strong Insight (mandatory for Citadel research!) + solid Salvage if overdue
    - Overdue / Multi-year cards -> Salvage regardless of rating
    """
    m = mods or {}
    difficulty = compute_card_difficulty(snapshot)
    _, flow_mult, _ = get_flow_tier(flow_value)

    # Anti-spam dampener for accidental < 0.8s double-taps
    cadence_mult = 0.25 if elapsed_sec < SPAM_THRESHOLD_SEC else 1.0

    # Algorithmic card weight components (objective, independent of rating)
    diff_mult = 1.0 + 0.08 * (difficulty - 1.0)  # 1.00 .. 1.72
    overdue_days = max(0, snapshot.overdue_days) if snapshot.queue == 2 else 0
    overdue_raw = 0.35 * math.log1p(overdue_days) if overdue_days > 0 else 0.0
    overdue_bonus = overdue_raw * (1.0 + m.get("overdue_mult", 0.0))

    ivl_days = max(0, snapshot.ivl)
    maturity_bonus = 0.25 * math.log1p(ivl_days / 30.0) if ivl_days >= 21 else 0.0

    base_weight = (1.0 * diff_mult + 0.45 * overdue_bonus + 0.40 * maturity_bonus) * flow_mult * cadence_mult

    # Rating routing (balanced total economic value across all 4 buttons so honesty always wins)
    if rating == "again":
        gold = 0.85 * base_weight
        grit = 0.45 * base_weight + 0.12 * difficulty * cadence_mult
        insight = 2.15 * base_weight + 0.18 * difficulty * cadence_mult
        salvage_base = 0.20 * base_weight
    elif rating == "hard":
        gold = 1.35 * base_weight
        grit = 1.65 * base_weight + 0.14 * difficulty * cadence_mult
        insight = 0.75 * base_weight + 0.08 * difficulty * cadence_mult
        salvage_base = 0.22 * base_weight
    elif rating == "easy":
        gold = 1.85 * base_weight
        grit = 0.55 * base_weight
        insight = 0.30 * base_weight
        salvage_base = 0.22 * base_weight
    else:  # "good"
        gold = 1.75 * base_weight
        grit = 0.70 * base_weight + 0.05 * difficulty * cadence_mult
        insight = 0.40 * base_weight
        salvage_base = 0.22 * base_weight

    # Direct backlog & multi-year Salvage payout (100% independent of which button you pressed!)
    salvage = salvage_base + (1.35 * overdue_bonus + 1.10 * maturity_bonus) * flow_mult * cadence_mult

    bundle = ResourceBundle(
        gold=gold * (1.0 + m.get("gold_mult", 0.0)),
        grit=grit * (1.0 + m.get("grit_mult", 0.0)),
        insight=insight * (1.0 + m.get("insight_mult", 0.0)),
        salvage=salvage * (1.0 + m.get("salvage_mult", 0.0)),
    )
    return bundle, difficulty


def _deterministic_pick(seed_int: int, options: tuple[str, ...]) -> str:
    digest = hashlib.sha256(str(seed_int).encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "big") % len(options)
    return options[idx]


def evaluate_comet_encounter(
    snapshot: PreAnswerSnapshot,
    calibration: CollectionCalibration,
    config: AddonConfig,
    cards_since_last_comet: int,
    total_cards_reviewed: int,
    total_comets_triggered: int,
    prior_chronicle_entry: Optional[Mapping[str, Any]],
    now_ts: float,
    comet_bonus_mult: float = 0.0,
) -> Optional[CometEncounter]:
    """Decide whether this card merits a <= 1% rare Comet Entrance.

    Strictly enforces:
    1. Config enabled flag
    2. Minimum cooldown since last Comet Encounter
    3. Rolling global rate cap <= config.comet_max_rate_pct (default 1.0%)
    4. Deck-calibrated rarity threshold (Nemesis / Timeworn Titan / Ancient Relic)
    """
    if not config.comet_enabled:
        return None
    if cards_since_last_comet < config.comet_min_cooldown:
        return None

    # Rolling rate cap: guaranteed <= comet_max_rate_pct over the life of the campaign
    max_rate = config.comet_max_rate_pct / 100.0
    denominator = max(100, total_cards_reviewed + 1)
    if (total_comets_triggered + 1) / denominator > max_rate + 1e-9:
        return None

    difficulty = compute_card_difficulty(snapshot)
    overdue_days = max(0, snapshot.overdue_days) if snapshot.queue == 2 else 0
    ivl_days = max(0, snapshot.ivl)

    archetype: Optional[str] = None
    if (
        difficulty >= calibration.nemesis_min_difficulty
        and snapshot.lapses >= calibration.nemesis_min_lapses
    ):
        archetype = "dread_nemesis"
    elif overdue_days >= calibration.titan_min_overdue_days:
        archetype = "timeworn_titan"
    elif ivl_days >= calibration.relic_min_ivl_days:
        archetype = "ancient_relic"

    if archetype is None:
        return None

    prior_count = int(prior_chronicle_entry.get("encounter_count", 0)) if prior_chronicle_entry else 0
    last_seen_ts = float(prior_chronicle_entry.get("last_seen_ts", 0.0)) if prior_chronicle_entry else 0.0
    encounter_count = prior_count + 1
    days_since_last: Optional[int] = None
    if prior_count > 0 and last_seen_ts > 0 and now_ts > last_seen_ts:
        days_since_last = int((now_ts - last_seen_ts) // 86400)

    bonus_scale = 1.0 + max(0.0, comet_bonus_mult)
    if archetype == "dread_nemesis":
        epithet = (
            str(prior_chronicle_entry.get("title", ""))
            if prior_chronicle_entry and prior_chronicle_entry.get("title")
            else f"Nemesis {_deterministic_pick(snapshot.card_id, NEMESIS_EPITHETS)}"
        )
        if days_since_last is not None:
            subtitle = f"Rematch #{encounter_count} • Last met {days_since_last}d ago • D {difficulty:.1f}"
        else:
            subtitle = f"Dread Nemesis • Difficulty {difficulty:.1f} • {snapshot.lapses} lapses"
        return CometEncounter(
            archetype=archetype,
            card_id=snapshot.card_id,
            title=epithet,
            subtitle=subtitle,
            encounter_count=encounter_count,
            days_since_last=days_since_last,
            bonus_salvage=round(18.0 * bonus_scale, 2),
            bonus_insight=round(24.0 * bonus_scale, 2),
            accent_hex="#E06C75",
        )

    if archetype == "timeworn_titan":
        title = _deterministic_pick(snapshot.card_id, TITAN_EPITHETS)
        subtitle = f"Overdue {overdue_days:,}d • Backlog Reclamation Titan"
        return CometEncounter(
            archetype=archetype,
            card_id=snapshot.card_id,
            title=title,
            subtitle=subtitle,
            encounter_count=encounter_count,
            days_since_last=days_since_last,
            bonus_salvage=round((24.0 + 4.0 * math.log1p(overdue_days)) * bonus_scale, 2),
            bonus_insight=round(10.0 * bonus_scale, 2),
            accent_hex="#E5A54B",
        )

    # ancient_relic
    years = ivl_days / 365.0
    title = _deterministic_pick(snapshot.card_id, RELIC_EPITHETS)
    subtitle = f"Interval {years:.1f} yrs ({ivl_days:,}d) • Enduring Memory"
    return CometEncounter(
        archetype=archetype,
        card_id=snapshot.card_id,
        title=title,
        subtitle=subtitle,
        encounter_count=encounter_count,
        days_since_last=days_since_last,
        bonus_salvage=round((22.0 + 5.0 * years) * bonus_scale, 2),
        bonus_insight=round(14.0 * bonus_scale, 2),
        accent_hex="#F6C85F",
    )
