"""Integration tests for multi-continent progression, Citadel, SQLite storage, bridge, and packaging."""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

import build_crusade
from guild_crusade.anki_bridge import (
    compute_collection_calibration,
    extract_pre_answer_snapshot,
    read_legacy_revlog_stats,
)
from guild_crusade.engine.models import (
    AddonConfig,
    CampaignState,
    CollectionCalibration,
    CometEncounter,
    LegacyStats,
    PreAnswerSnapshot,
    ResourceBundle,
)
from guild_crusade.engine.storage import CrusadeStorage
from guild_crusade.engine.world import (
    REGIONS_PER_CONTINENT,
    adjust_cards_per_turn,
    apply_legacy_foundation,
    contribute_to_wonder,
    ensure_campaign_initialized,
    enter_map_node,
    generate_region_map,
    get_reachable_nodes,
    process_card_answer,
    promote_guild_class,
    resolve_node_choice,
    toggle_party_member,
    unlock_guild_class,
    upgrade_district,
)


class TestWorldAndPersistence(unittest.TestCase):
    def test_region_map_is_fully_connected_to_boss(self) -> None:
        region = generate_region_map(continent_number=1, region_index=0, seed=12345)
        self.assertEqual(len(region.nodes), 26)  # 1 start + 8*3 + 1 boss
        visited: set[str] = set()
        stack = [region.current_node_id]
        while stack:
            nid = stack.pop()
            if nid in visited:
                continue
            visited.add(nid)
            stack.extend(region.nodes[nid].next_ids)
        self.assertEqual(len(visited), len(region.nodes))
        boss_nodes = [n for n in region.nodes.values() if n.kind == "boss"]
        self.assertEqual(len(boss_nodes), 1)
        self.assertIn(boss_nodes[0].node_id, visited)

    def test_dynamic_turn_resize_preserves_progress_and_banks_turns(self) -> None:
        cfg = AddonConfig(cards_per_turn=50)
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        state.cards_toward_next_turn = 42
        banked = adjust_cards_per_turn(state, 20)
        self.assertEqual(banked, 2)
        self.assertEqual(state.banked_turns, 2)
        self.assertEqual(state.cards_toward_next_turn, 2)
        self.assertEqual(state.current_turn_target, 20)

    def test_legacy_120k_foundation_import_is_idempotent(self) -> None:
        state = CampaignState()
        applied_first = apply_legacy_foundation(state, LegacyStats(total_reviews=120_000))
        applied_second = apply_legacy_foundation(state, LegacyStats(total_reviews=120_000))
        self.assertTrue(applied_first)
        self.assertFalse(applied_second)
        self.assertEqual(state.citadel.legacy_foundation_tier, 4)
        self.assertEqual(state.citadel.legacy_foundation_title, "Elder Archmage")
        self.assertGreater(state.resources.gold, 0)

    def test_multi_continent_10k_card_campaign_simulation(self) -> None:
        cfg = AddonConfig(cards_per_turn=50)
        cal = CollectionCalibration()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg, cal)
        apply_legacy_foundation(state, LegacyStats(total_reviews=120_000))

        ratings = ("good", "good", "hard", "again", "easy")
        now_ts = 1_700_000_000.0

        # Simulate 8,000 cards (160 turns -> conquers multiple Continents!)
        for i in range(8_000):
            snap = PreAnswerSnapshot(
                card_id=100 + (i % 5000),
                queue=2,
                ivl=180 if i % 5 == 0 else 30,
                lapses=3 if i % 4 == 0 else 0,
                fsrs_difficulty=7.8 if i % 3 == 0 else 4.5,
                overdue_days=45 if i % 2 == 0 else 0,
            )
            process_card_answer(
                state=state,
                snapshot=snap,
                rating=ratings[i % len(ratings)],
                elapsed_sec=4.5,
                now_ts=now_ts,
                config=cfg,
                calibration=cal,
            )
            now_ts += 5.0

            # Resolve banked turns immediately in simulation
            while state.banked_turns > 0:
                assert state.continent is not None
                reachable = get_reachable_nodes(state.continent.region)
                self.assertTrue(len(reachable) >= 1)
                ok, _ = enter_map_node(state, reachable[0].node_id, cfg, cal)
                self.assertTrue(ok)
                offer = state.active_node_offer
                self.assertIsNotNone(offer)
                assert offer is not None
                kind = offer["kind"]
                if kind == "outpost":
                    # Buy first affordable item if possible, then leave
                    for item in offer["items"]:
                        if state.resources.gold >= item["price_gold"]:
                            resolve_node_choice(state, f"buy:{item['relic_id']}", cfg, cal)
                            break
                    resolve_node_choice(state, "leave", cfg, cal)
                elif kind == "skirmish":
                    resolve_node_choice(state, f"draft:{offer['draft_relics'][0]}", cfg, cal)
                elif kind == "shrine":
                    # Pick second choice (always free)
                    resolve_node_choice(state, offer["choices"][1]["choice_id"], cfg, cal)
                elif kind == "convoy":
                    resolve_node_choice(state, offer["crates"][0]["crate_id"], cfg, cal)
                elif kind == "boss_siege":
                    resolve_node_choice(state, "continue", cfg, cal)
                elif kind == "boss_victory":
                    resolve_node_choice(state, f"draft:{offer['draft_relics'][0]}", cfg, cal)

        self.assertEqual(state.total_cards_reviewed, 8_000)
        self.assertGreaterEqual(len(state.monuments), 2)
        assert state.continent is not None
        self.assertGreaterEqual(state.continent.number, 3)

        # Verify Citadel progression works with accumulated multi-year resources
        ok_up, _ = upgrade_district(state, "observatory")
        self.assertTrue(ok_up)
        self.assertEqual(state.citadel.districts["observatory"], 2)

        ok_cls, _ = unlock_guild_class(state, "alchemist")
        self.assertTrue(ok_cls)
        ok_pro, _ = promote_guild_class(state, "vanguard")
        self.assertTrue(ok_pro)
        ok_bench, _ = toggle_party_member(state, "cartographer")
        self.assertTrue(ok_bench)
        ok_add, _ = toggle_party_member(state, "alchemist")
        self.assertTrue(ok_add)
        self.assertIn("alchemist", state.citadel.active_party)

        # Great Wonder contribution
        state.resources.salvage += 2000
        ok_w, _ = contribute_to_wonder(state, "great_library", max_salvage=5000)
        self.assertTrue(ok_w)
        self.assertIn("great_library", state.citadel.completed_wonders)

    def test_sqlite_storage_roundtrip_chronicle_and_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "crusade.sqlite3"
            store = CrusadeStorage(db_path)
            try:
                cfg = AddonConfig()
                state = CampaignState(
                    resources=ResourceBundle(gold=420.5, grit=180.0, insight=210.0, salvage=95.0),
                    banked_turns=2,
                    total_cards_reviewed=135,
                )
                ensure_campaign_initialized(state, cfg)
                store.save_state(state)

                reloaded = store.load_state()
                self.assertEqual(reloaded.total_cards_reviewed, 135)
                self.assertEqual(reloaded.banked_turns, 2)
                self.assertAlmostEqual(reloaded.resources.gold, 420.5)
                self.assertIsNotNone(reloaded.continent)

                snap = PreAnswerSnapshot(card_id=9001, deck_name="AnKing::Cardio", queue=2, ivl=400, lapses=7, fsrs_difficulty=9.3, overdue_days=120)
                comet = CometEncounter("dread_nemesis", 9001, "Nemesis the Relentless", "sub", 1, None, 18.0, 24.0, "#E06C75")
                store.record_comet_encounter(comet, snap, "again", 1_700_000_000.0)
                store.record_comet_encounter(comet, snap, "good", 1_750_000_000.0)

                entry = store.get_chronicle_entry(9001)
                self.assertIsNotNone(entry)
                assert entry is not None
                self.assertEqual(entry["encounter_count"], 2)
                self.assertEqual(entry["deck_name"], "AnKing::Cardio")

                store.append_turn_history(1, "Ashen Steppe", "outpost", "Frontier Outpost", "Bought Brass Compass")
                self.assertEqual(len(store.list_turn_history()), 1)

                backup_path = Path(tmp) / "backup.json"
                store.export_backup_json(backup_path)
                backup = json.loads(backup_path.read_text(encoding="utf-8"))
                self.assertEqual(backup["campaign"]["total_cards_reviewed"], 135)
                self.assertEqual(len(backup["chronicle"]), 1)
            finally:
                store.close()

    def test_anki_bridge_read_only_snapshot_and_filtered_deck_overdue(self) -> None:
        mock_col = SimpleNamespace(
            sched=SimpleNamespace(today=1500),
            decks=SimpleNamespace(name=lambda did: f"Deck::{did}"),
            db=SimpleNamespace(
                scalar=lambda *_a, **_kw: 500,
                all=lambda *_a, **_kw: [(10, 400)],
                first=lambda *_a, **_kw: (120_500, 1_500_000_000_000, 999_000_000),
            ),
        )
        filtered_card = SimpleNamespace(
            id=77,
            nid=12,
            did=99,
            odid=10,
            queue=2,
            due=1,
            odue=1380,  # 120 days overdue in home deck!
            ivl=90,
            lapses=4,
            reps=25,
            factor=2100,
            memory_state=SimpleNamespace(difficulty=8.4, stability=110.5),
        )
        snap = extract_pre_answer_snapshot(mock_col, filtered_card, shown_at_monotonic=10.0)
        self.assertIsNotNone(snap)
        assert snap is not None
        self.assertEqual(snap.overdue_days, 120)
        self.assertAlmostEqual(snap.fsrs_difficulty or 0.0, 8.4)
        self.assertEqual(snap.deck_name, "Deck::10")

        legacy = read_legacy_revlog_stats(mock_col)
        self.assertEqual(legacy.total_reviews, 120_500)

        cal = compute_collection_calibration(mock_col)
        self.assertEqual(cal.top_due_subdecks, ("Deck::10",))

    def test_build_crusade_produces_clean_ankiaddon_archive(self) -> None:
        out = build_crusade.build_package()
        self.assertTrue(out.is_file())
        with zipfile.ZipFile(out, "r") as zf:
            names = set(zf.namelist())
        self.assertIn("manifest.json", names)
        self.assertIn("config.json", names)
        self.assertIn("__init__.py", names)
        self.assertIn("engine/world.py", names)
        self.assertIn("ui/campfire_dialog.py", names)
        for name in names:
            self.assertNotIn("__pycache__", name)
            self.assertFalse(name.endswith(".pyc"))
            self.assertFalse(name.endswith(".sqlite3"))


if __name__ == "__main__":
    unittest.main()
