"""Unit tests for Flow State invariants, honesty-proof rewards, and <=1% Comet rate cap."""

from __future__ import annotations

import unittest

from guild_crusade.engine.economy import (
    ACTIVE_SESSION_FLOW_FLOOR,
    apply_flow_idle_decay,
    compute_card_difficulty,
    compute_card_rewards,
    evaluate_comet_encounter,
    get_flow_tier,
    map_ease_to_rating,
    update_flow_on_answer,
)
from guild_crusade.engine.models import (
    AddonConfig,
    CollectionCalibration,
    FlowState,
    PreAnswerSnapshot,
    normalize_config,
)


class TestEconomyAndFlow(unittest.TestCase):
    def test_again_never_resets_or_drops_flow(self) -> None:
        flow = FlowState(value=62.0, last_answer_ts=1000.0, peak_session_flow=62.0)
        ts = 1005.0
        for _ in range(100):
            prev = flow.value
            flow, delta = update_flow_on_answer(flow, "again", elapsed_sec=4.0, now_ts=ts)
            self.assertGreaterEqual(flow.value, prev)
            self.assertGreaterEqual(delta, 0.0)
            ts += 4.0
        self.assertGreater(flow.value, 62.0)
        self.assertLessEqual(flow.value, 100.0)

    def test_spam_guard_prevents_subsecond_flow_farming(self) -> None:
        flow = FlowState(value=20.0, last_answer_ts=100.0, peak_session_flow=20.0)
        updated, delta = update_flow_on_answer(flow, "easy", elapsed_sec=0.3, now_ts=100.3)
        self.assertEqual(delta, 0.0)
        self.assertEqual(updated.value, 20.0)

    def test_idle_decay_is_gradual_with_session_floor(self) -> None:
        flow = FlowState(value=70.0, last_answer_ts=1000.0, peak_session_flow=70.0)
        # Within 90s grace window -> zero decay
        self.assertEqual(apply_flow_idle_decay(flow, 1085.0).value, 70.0)
        # 300s idle -> decays smoothly, respects active-session floor
        cooled = apply_flow_idle_decay(flow, 1300.0)
        self.assertLess(cooled.value, 70.0)
        self.assertGreaterEqual(cooled.value, ACTIVE_SESSION_FLOW_FLOOR)
        # Multi-hour break -> gentle exponential cool-down
        next_day = apply_flow_idle_decay(flow, 1000.0 + 3600 * 6)
        self.assertLess(next_day.value, 10.0)

    def test_difficulty_uses_fsrs_first_then_sm2_fallback(self) -> None:
        fsrs_snap = PreAnswerSnapshot(card_id=1, fsrs_difficulty=9.2, factor=2500, lapses=0)
        self.assertAlmostEqual(compute_card_difficulty(fsrs_snap), 9.2)

        sm2_hard = PreAnswerSnapshot(card_id=2, fsrs_difficulty=None, factor=1350, lapses=6)
        sm2_easy = PreAnswerSnapshot(card_id=3, fsrs_difficulty=None, factor=2600, lapses=0)
        self.assertGreater(compute_card_difficulty(sm2_hard), compute_card_difficulty(sm2_easy))

    def test_honesty_proof_rewards_for_again_hard_and_overdue(self) -> None:
        tough_overdue = PreAnswerSnapshot(
            card_id=10,
            queue=2,
            ivl=120,
            lapses=5,
            fsrs_difficulty=9.0,
            overdue_days=180,
        )
        r_again, _ = compute_card_rewards(tough_overdue, "again", flow_value=60.0, elapsed_sec=6.0)
        r_hard, _ = compute_card_rewards(tough_overdue, "hard", flow_value=60.0, elapsed_sec=6.0)
        r_good, _ = compute_card_rewards(tough_overdue, "good", flow_value=60.0, elapsed_sec=6.0)

        # Again must yield the strongest Insight (incentivizing honesty!)
        self.assertGreater(r_again.insight, r_hard.insight)
        self.assertGreater(r_again.insight, r_good.insight)
        # Hard must yield the strongest Grit
        self.assertGreater(r_hard.grit, r_good.grit)
        # Overdue Salvage is rich regardless of rating (Again gets nearly identical Salvage as Good)
        self.assertGreater(r_again.salvage, 2.0)
        self.assertAlmostEqual(r_again.salvage, r_good.salvage, delta=0.5)

        # Overdue card pays substantially more Salvage than non-overdue card
        fresh = PreAnswerSnapshot(card_id=11, queue=2, ivl=120, lapses=5, fsrs_difficulty=9.0, overdue_days=0)
        r_fresh, _ = compute_card_rewards(fresh, "good", flow_value=60.0, elapsed_sec=6.0)
        self.assertGreater(r_good.salvage, r_fresh.salvage * 2.0)

    def test_comet_encounter_strictly_capped_at_1_percent_and_tracks_rematches(self) -> None:
        config = normalize_config({"comet_enabled": True, "comet_min_cooldown": 90, "comet_max_rate_pct": 1.0})
        cal = CollectionCalibration(nemesis_min_difficulty=8.6, nemesis_min_lapses=5, titan_min_overdue_days=90, relic_min_ivl_days=730)

        cards_since = 999
        total_comets = 0
        min_gap_observed = 999999

        # Simulate 10,000 cards where 15% are extreme candidates (far above 1%)
        for i in range(10_000):
            is_candidate = (i % 7 == 0)
            snap = PreAnswerSnapshot(
                card_id=5000 + i,
                queue=2,
                ivl=1100 if (is_candidate and i % 3 == 0) else 60,
                lapses=9 if is_candidate else 1,
                fsrs_difficulty=9.4 if is_candidate else 4.5,
                overdue_days=220 if (is_candidate and i % 2 == 0) else 2,
            )
            comet = evaluate_comet_encounter(
                snapshot=snap,
                calibration=cal,
                config=config,
                cards_since_last_comet=cards_since,
                total_cards_reviewed=i,
                total_comets_triggered=total_comets,
                prior_chronicle_entry=None,
                now_ts=1_700_000_000.0 + i * 5.0,
            )
            if comet is not None:
                if total_comets > 0:
                    min_gap_observed = min(min_gap_observed, cards_since)
                total_comets += 1
                cards_since = 0
            else:
                cards_since += 1

        # Strictly <= 1.0% over 10,000 cards and cooldown respected
        self.assertLessEqual(total_comets, 100)
        self.assertGreater(total_comets, 50)
        self.assertGreaterEqual(min_gap_observed, config.comet_min_cooldown)

        # Cross-year rematch check (730 days later)
        prior = {
            "card_id": 42,
            "title": "Nemesis the Relentless",
            "encounter_count": 1,
            "last_seen_ts": 1_700_000_000.0,
        }
        rematch_snap = PreAnswerSnapshot(card_id=42, queue=2, lapses=8, fsrs_difficulty=9.5)
        rematch = evaluate_comet_encounter(
            snapshot=rematch_snap,
            calibration=cal,
            config=config,
            cards_since_last_comet=200,
            total_cards_reviewed=500,
            total_comets_triggered=2,
            prior_chronicle_entry=prior,
            now_ts=1_700_000_000.0 + 730 * 86400,
        )
        self.assertIsNotNone(rematch)
        assert rematch is not None
        self.assertEqual(rematch.encounter_count, 2)
        self.assertEqual(rematch.days_since_last, 730)
        self.assertIn("730d ago", rematch.subtitle)
        self.assertEqual(rematch.title, "Nemesis the Relentless")

    def test_ease_mapping_and_flow_tiers(self) -> None:
        self.assertEqual(map_ease_to_rating(1, 4), "again")
        self.assertEqual(map_ease_to_rating(2, 4), "hard")
        self.assertEqual(map_ease_to_rating(3, 4), "good")
        self.assertEqual(map_ease_to_rating(4, 4), "easy")
        self.assertEqual(map_ease_to_rating(2, 2), "good")
        self.assertEqual(get_flow_tier(90.0)[0], "Transcendent")
        self.assertEqual(get_flow_tier(60.0)[0], "Deep Flow")
        self.assertEqual(get_flow_tier(30.0)[0], "Focused")
        self.assertEqual(get_flow_tier(5.0)[0], "Stirring")


if __name__ == "__main__":
    unittest.main()
