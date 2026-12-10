"""Integration tests for FSRS adaptive worlds, Setup Wizard, Region Vitality, Boss defeat, storage & art."""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

import build_crusade
from guild_crusade.anki_bridge import (
    analyze_selected_decks,
    extract_pre_answer_snapshot,
    read_legacy_revlog_stats,
)
from guild_crusade.engine.content import (
    BIOMES,
    CITADEL_DISTRICTS,
    CORE_STARTER_IDS,
    GREAT_WONDERS,
    GUILD_CLASSES,
    MAX_EXPEDITION_RELICS,
    PRESTIGE_CLASS_IDS,
    RELICS,
)
from guild_crusade.engine.models import (
    AddonConfig,
    CampaignState,
    CollectionCalibration,
    CometEncounter,
    DeckProfile,
    LegacyStats,
    PreAnswerSnapshot,
    ResourceBundle,
    normalize_config,
)
from guild_crusade.engine.storage import CrusadeStorage
from guild_crusade.engine.world import (
    adjust_cards_per_turn,
    apply_legacy_foundation,
    contribute_to_wonder,
    ensure_campaign_initialized,
    enter_map_node,
    evaluate_deck_world_archetype,
    generate_region_map,
    get_reachable_nodes,
    initialize_campaign_from_wizard,
    process_card_answer,
    promote_guild_class,
    resolve_node_choice,
    should_track_snapshot,
    toggle_party_member,
    unlock_guild_class,
    upgrade_district,
)


class TestWorldAndPersistence(unittest.TestCase):
    def test_eight_guild_classes_and_complete_art_coverage(self) -> None:
        self.assertEqual(len(CORE_STARTER_IDS), 5)
        self.assertEqual(len(PRESTIGE_CLASS_IDS), 3)
        self.assertEqual(len(GUILD_CLASSES), 8)

        assets_dir = Path("guild_crusade/assets")
        exts = (".webp", ".jpg", ".jpeg", ".png", ".svg")

        def has_art(cat: str, name: str) -> bool:
            return any((assets_dir / cat / f"{name}{e}").is_file() for e in exts)

        for cid in GUILD_CLASSES:
            self.assertTrue(has_art("heroes", cid), f"Missing hero art: {cid}")
        for b in BIOMES:
            self.assertTrue(has_art("biomes", b.biome_id), f"Missing biome art: {b.biome_id}")
            self.assertTrue(has_art("bosses", b.biome_id), f"Missing boss art: {b.biome_id}")
        for rid in RELICS:
            self.assertTrue(has_art("relics", rid), f"Missing relic art: {rid}")
        for did in CITADEL_DISTRICTS:
            self.assertTrue(has_art("districts", did), f"Missing district art: {did}")
        for w in GREAT_WONDERS:
            self.assertTrue(has_art("wonders", w.wonder_id), f"Missing wonder art: {w.wonder_id}")
        for emb in (
            "res_gold", "res_grit", "res_insight", "res_salvage",
            "comet_dread_nemesis", "comet_timeworn_titan", "comet_ancient_relic",
            "node_start", "node_outpost", "node_skirmish", "node_shrine", "node_convoy", "node_boss",
            "defeat_banner", "atlas_monument",
        ):
            self.assertTrue(has_art("emblems", emb), f"Missing emblem art: {emb}")

    def test_draggable_turn_box_config_normalization(self) -> None:
        cfg = normalize_config({"turn_box_rel_x": 0.42, "turn_box_rel_y": 1.8})
        self.assertAlmostEqual(cfg.turn_box_rel_x or 0.0, 0.42)
        self.assertAlmostEqual(cfg.turn_box_rel_y or 0.0, 1.0)
        cfg_none = normalize_config({"turn_box_rel_x": None, "turn_box_rel_y": "bad"})
        self.assertIsNone(cfg_none.turn_box_rel_x)
        self.assertIsNone(cfg_none.turn_box_rel_y)

    def test_fsrs_adaptive_world_and_zero_history_fallback(self) -> None:
        # 1. Zero-history brand-new deck -> Uncharted Frontier
        empty_profile = DeckProfile(total_historical_reviews=0, has_history=False, has_fsrs_data=False)
        prof, cal = evaluate_deck_world_archetype(empty_profile)
        self.assertEqual(prof.world_archetype, "uncharted_frontier")
        self.assertLess(prof.boss_intensity_mult, 1.0)
        self.assertLessEqual(cal.titan_min_overdue_days, 45)

        # 2. High-backlog + hard FSRS veteran deck -> Backlog Siege
        vet_profile = DeckProfile(
            total_historical_reviews=120_000,
            overdue_backlog_count=6_000,
            mean_fsrs_difficulty=7.2,
            p99_fsrs_difficulty=9.2,
            has_history=True,
            has_fsrs_data=True,
        )
        prof2, cal2 = evaluate_deck_world_archetype(vet_profile)
        self.assertEqual(prof2.world_archetype, "backlog_siege")
        self.assertGreater(prof2.boss_intensity_mult, 1.0)
        self.assertGreater(prof2.difficulty_yield_mult, 1.0)
        self.assertAlmostEqual(cal2.nemesis_min_difficulty, 9.2)

    def test_wizard_initialization_and_live_deck_filter(self) -> None:
        cfg = AddonConfig(cards_per_turn=40)
        state = CampaignState()
        dp = DeckProfile(
            selected_deck_ids=[10, 11],
            selected_deck_names=["AnKing"],
            restrict_live_tracking=True,
            total_historical_reviews=120_000,
            overdue_backlog_count=6_000,
            mean_fsrs_difficulty=6.9,
            has_history=True,
            has_fsrs_data=True,
        )
        initialize_campaign_from_wizard(
            state=state,
            guild_name="Obsidian Lanterns",
            starter_party=["vanguard", "sentinel", "alchemist"],
            deck_profile=dp,
            config=cfg,
            reset_progress=True,
        )
        self.assertTrue(state.citadel.setup_completed)
        self.assertEqual(state.citadel.guild_name, "Obsidian Lanterns")
        self.assertEqual(state.citadel.active_party, ["vanguard", "sentinel", "alchemist"])
        self.assertEqual(state.citadel.legacy_foundation_tier, 4)

        # Selected deck tracked, unselected deck ignored
        tracked_snap = PreAnswerSnapshot(card_id=1, deck_id=10, home_deck_id=10)
        ignored_snap = PreAnswerSnapshot(card_id=2, deck_id=99, home_deck_id=99)
        self.assertTrue(should_track_snapshot(state, tracked_snap))
        self.assertFalse(should_track_snapshot(state, ignored_snap))

        res = process_card_answer(state, ignored_snap, "good", 4.0, 1000.0, cfg)
        self.assertFalse(res["tracked"])
        self.assertEqual(state.total_cards_reviewed, 0)

    def test_boss_defeat_triggers_region_checkpoint_reset_preserving_citadel(self) -> None:
        cfg = AddonConfig(cards_per_turn=50)
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Simulate already being in Region 2 (index 1) with 4 mixed-rarity Relics and low HP right before Boss
        state.continent.region_index = 1
        state.continent.region = generate_region_map(1, 1, state.continent.seed)
        state.continent.expedition_relics = [
            "brass_compass",      # common
            "aether_furnace",     # rare (kept #1)
            "iron_pauldron",      # common
            "guild_banner",       # uncommon (kept #2)
        ]
        state.citadel.discovered_relics = list(state.continent.expedition_relics)
        state.citadel.forged_relic_levels = {"brass_compass": 2, "aether_furnace": 1}
        state.citadel.districts["observatory"] = 3

        boss_node = next(n for n in state.continent.region.nodes.values() if n.kind == "boss")
        # Position party directly before Boss with critically low individual hero HP & boosted boss stats to guarantee defeat
        pre_boss = next(n for n in state.continent.region.nodes.values() if boss_node.node_id in n.next_ids)
        state.continent.region.current_node_id = pre_boss.node_id
        boss_node.boss_hp = 1800
        boss_node.boss_max_hp = 1800
        boss_node.boss_attack = 95
        for cid in state.citadel.active_party:
            state.continent.hero_hp[cid] = 10
        state.continent.party_hp = 30
        state.banked_turns = 1

        ok, _ = enter_map_node(state, boss_node.node_id, cfg)
        self.assertTrue(ok)
        self.assertIsNotNone(state.active_node_offer)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "region_defeat")
        self.assertIn("battle_replay", state.active_node_offer)
        self.assertFalse(state.active_node_offer["battle_replay"]["victory"])

        # Region index stayed at 1 (earlier Region 0 stays conquered!), route reset to start, HP restored, Citadel intact
        self.assertEqual(state.continent.region_index, 1)
        self.assertEqual(state.continent.region.current_node_id, "n_0_1")
        self.assertEqual(state.continent.region.reset_count, 1)
        # Top 50% highest-rarity Relics (aether_furnace + guild_banner) KEPT; bottom 2 commons dismantled!
        self.assertEqual(state.continent.expedition_relics, ["aether_furnace", "guild_banner"])
        self.assertEqual(state.active_node_offer["kept_relics"], ["aether_furnace", "guild_banner"])
        self.assertEqual(state.active_node_offer["dismantled_relics"], ["brass_compass", "iron_pauldron"])
        # Relic Forge Temper Tiers & discovered blueprints are 100% permanent across death!
        self.assertEqual(state.citadel.forged_relic_levels.get("brass_compass"), 2)
        self.assertEqual(state.citadel.forged_relic_levels.get("aether_furnace"), 1)
        self.assertIn("brass_compass", state.citadel.discovered_relics)
        self.assertEqual(state.continent.party_hp, state.continent.party_max_hp)
        self.assertEqual(state.citadel.districts["observatory"], 3)
        # 2 dismantled Common Relics: 2 * (25 Insight, 20 Salvage) = 50 Insight, 40 Salvage
        self.assertGreaterEqual(state.resources.insight, 50.0)
        self.assertGreaterEqual(state.resources.salvage, 40.0)
        self.assertEqual(state.active_node_offer["dismantled_payouts"]["brass_compass"], [25, 20])
        self.assertEqual(state.active_node_offer["dismantled_payouts"]["iron_pauldron"], [25, 20])

        ok_res, _ = resolve_node_choice(state, "continue", cfg)
        self.assertTrue(ok_res)
        self.assertIsNone(state.active_node_offer)

    def test_region_map_is_fully_connected_to_boss(self) -> None:
        region = generate_region_map(continent_number=1, region_index=0, seed=12345)
        self.assertEqual(len(region.nodes), 26)
        visited: set[str] = set()
        stack = [region.current_node_id]
        while stack:
            nid = stack.pop()
            if nid in visited:
                continue
            visited.add(nid)
            stack.extend(region.nodes[nid].next_ids)
        self.assertEqual(len(visited), len(region.nodes))

    def test_dynamic_turn_resize_preserves_progress_and_banks_turns(self) -> None:
        cfg = AddonConfig(cards_per_turn=50)
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        state.cards_toward_next_turn = 42
        banked = adjust_cards_per_turn(state, 20)
        self.assertEqual(banked, 2)
        self.assertEqual(state.banked_turns, 2)
        self.assertEqual(state.cards_toward_next_turn, 2)

    def test_multi_continent_campaign_with_vitality_and_prestige_classes(self) -> None:
        cfg = AddonConfig(cards_per_turn=50)
        cal = CollectionCalibration()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg, cal)
        apply_legacy_foundation(state, LegacyStats(total_reviews=120_000))

        ratings = ("good", "good", "hard", "again", "easy")
        now_ts = 1_700_000_000.0

        for i in range(9_000):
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

            # Invest in Citadel periodically like a real player (saving Insight/Gold for Prestige classes)
            if i % 600 == 599:
                upgrade_district(state, "hall_of_heroes")
                upgrade_district(state, "relic_forge")
                for cid in state.citadel.active_party:
                    if state.citadel.class_ranks.get(cid, 1) < 4:
                        promote_guild_class(state, cid)

            while state.banked_turns > 0:
                assert state.continent is not None
                reachable = get_reachable_nodes(state.continent.region)
                ok, _ = enter_map_node(state, reachable[0].node_id, cfg, cal)
                self.assertTrue(ok)
                offer = state.active_node_offer
                assert offer is not None
                kind = offer["kind"]
                if kind == "outpost":
                    if state.continent.party_hp < state.continent.party_max_hp * 0.75:
                        resolve_node_choice(state, "rest", cfg, cal)
                    for idx, item in enumerate(offer["items"]):
                        if state.resources.gold >= item["price_gold"]:
                            if item.get("slot_type", "relic") == "relic":
                                if len(state.continent.expedition_relics) >= MAX_EXPEDITION_RELICS:
                                    old_r = state.continent.expedition_relics[0]
                                    resolve_node_choice(state, f"buy_slot:{idx}:replace:{old_r}", cfg, cal)
                                else:
                                    resolve_node_choice(state, f"buy_slot:{idx}", cfg, cal)
                            else:
                                resolve_node_choice(state, f"buy_slot:{idx}", cfg, cal)
                            break
                    resolve_node_choice(state, "leave", cfg, cal)
                elif kind == "skirmish":
                    if offer.get("draft_relics"):
                        rid = offer["draft_relics"][0]
                        if len(state.continent.expedition_relics) >= MAX_EXPEDITION_RELICS:
                            old_r = state.continent.expedition_relics[0]
                            resolve_node_choice(state, f"draft:{rid}:replace:{old_r}", cfg, cal)
                        else:
                            resolve_node_choice(state, f"draft:{rid}", cfg, cal)
                    elif state.continent.party_hp < state.continent.party_max_hp * 0.8:
                        resolve_node_choice(state, "spoils:field_bandage", cfg, cal)
                    else:
                        resolve_node_choice(state, "spoils:war_chest", cfg, cal)
                elif kind == "shrine":
                    resolve_node_choice(state, offer["choices"][1]["choice_id"], cfg, cal)
                    if state.active_node_offer and state.active_node_offer.get("kind") == "relic_crate":
                        resolve_node_choice(state, "claim", cfg, cal)
                    elif state.active_node_offer and state.active_node_offer.get("kind") == "relic_swap":
                        resolve_node_choice(state, "dismantle_incoming", cfg, cal)
                elif kind == "convoy":
                    resolve_node_choice(state, offer["crates"][2]["crate_id"], cfg, cal)
                    if state.active_node_offer and state.active_node_offer.get("kind") == "relic_crate":
                        resolve_node_choice(state, "claim", cfg, cal)
                    elif state.active_node_offer and state.active_node_offer.get("kind") == "relic_swap":
                        resolve_node_choice(state, "dismantle_incoming", cfg, cal)
                elif kind == "cavern":
                    resolve_node_choice(state, "cavern_excavate", cfg, cal)
                elif kind == "ruins":
                    dist_ids = [d["district_id"] for d in offer["districts"]]
                    pick = dist_ids[i % len(dist_ids)]
                    resolve_node_choice(state, pick, cfg, cal)
                    if state.active_node_offer and state.active_node_offer.get("kind") == "relic_crate":
                        resolve_node_choice(state, "claim", cfg, cal)
                    elif state.active_node_offer and state.active_node_offer.get("kind") == "relic_swap":
                        resolve_node_choice(state, "dismantle_incoming", cfg, cal)
                elif kind == "region_defeat":
                    resolve_node_choice(state, "continue", cfg, cal)
                elif kind == "continent_complete":
                    carry_pool = offer.get("carry_relics", [])
                    if carry_pool:
                        resolve_node_choice(state, "spin_wheel", cfg, cal)
                    resolve_node_choice(state, "continue", cfg, cal)
                elif kind == "boss_victory":
                    rid = offer["draft_relics"][0]
                    if len(state.continent.expedition_relics) >= MAX_EXPEDITION_RELICS:
                        old_r = state.continent.expedition_relics[0]
                        resolve_node_choice(state, f"draft:{rid}:replace:{old_r}", cfg, cal)
                    else:
                        resolve_node_choice(state, f"draft:{rid}", cfg, cal)
                self.assertLessEqual(len(state.continent.expedition_relics), MAX_EXPEDITION_RELICS)

        self.assertGreaterEqual(len(state.monuments), 1)
        self.assertGreaterEqual(state.total_bosses_slain, 5)

        # Unlock Prestige class Astral Warden & toggle into party
        ok_cls, _ = unlock_guild_class(state, "astral_warden")
        self.assertTrue(ok_cls)
        ok_bench, _ = toggle_party_member(state, "cartographer")
        self.assertTrue(ok_bench)
        ok_add, _ = toggle_party_member(state, "astral_warden")
        self.assertTrue(ok_add)
        self.assertIn("astral_warden", state.citadel.active_party)

        state.resources.salvage += 2000
        ok_w, _ = contribute_to_wonder(state, "great_library", max_salvage=5000)
        self.assertTrue(ok_w)
        self.assertIn("great_library", state.citadel.completed_wonders)

    def test_sqlite_storage_roundtrip_and_anki_bridge_fsrs_scan(self) -> None:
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
                self.assertIsNotNone(reloaded.continent)

                snap = PreAnswerSnapshot(card_id=9001, deck_name="AnKing::Cardio", queue=2, ivl=400, lapses=7, fsrs_difficulty=9.3, overdue_days=120)
                comet = CometEncounter("dread_nemesis", 9001, "Nemesis the Relentless", "sub", 1, None, 18.0, 24.0, "#E06C75")
                store.record_comet_encounter(comet, snap, "again", 1_700_000_000.0)
                self.assertEqual(store.get_chronicle_entry(9001)["encounter_count"], 1)  # type: ignore[index]

                backup_path = Path(tmp) / "backup.json"
                store.export_backup_json(backup_path)
                backup = json.loads(backup_path.read_text(encoding="utf-8"))
                self.assertEqual(backup["campaign"]["total_cards_reviewed"], 135)
            finally:
                store.close()

        # Verify anki_bridge parses FSRS JSON data + filtered deck odue cleanly
        sample_cards = [
            ('{"d": 7.6, "s": 120.0}', 2100, 4, 120, 1400),
            ('{"d": 8.9, "s": 45.0}', 1700, 8, 45, 1320),
            ('{"d": 6.2, "s": 240.0}', 2400, 1, 240, 1480),
        ] * 25
        mock_col = SimpleNamespace(
            sched=SimpleNamespace(today=1500),
            decks=SimpleNamespace(
                name=lambda did: "AnKing" if did == 10 else f"Deck::{did}",
                all_names_and_ids=lambda include_filtered=False: [
                    SimpleNamespace(id=10, name="AnKing"),
                    SimpleNamespace(id=11, name="AnKing::Cardio"),
                ],
            ),
            db=SimpleNamespace(
                scalar=lambda sql, *_a: 120_000 if "revlog" in sql else 6_000,
                all=lambda sql, *_a: sample_cards if "SELECT data" in sql else [(10, 400)],
                first=lambda *_a, **_kw: (120_000, 1_500_000_000_000, 999_000_000),
            ),
        )
        profile, cal = analyze_selected_decks(mock_col, [10], restrict_live_tracking=True)
        self.assertTrue(profile.has_fsrs_data)
        self.assertEqual(profile.world_archetype, "backlog_siege")
        self.assertEqual(profile.selected_deck_ids, [10, 11])
        self.assertGreater(profile.mean_fsrs_difficulty, 7.0)
        self.assertGreater(cal.nemesis_min_difficulty, 8.0)

        filtered_card = SimpleNamespace(
            id=77, nid=12, did=99, odid=10, queue=2, due=1, odue=1380,
            ivl=90, lapses=4, reps=25, factor=2100,
            memory_state=SimpleNamespace(difficulty=8.4, stability=110.5),
        )
        snap = extract_pre_answer_snapshot(mock_col, filtered_card, 10.0)
        assert snap is not None
        self.assertEqual(snap.overdue_days, 120)
        self.assertEqual(snap.home_deck_id, 10)
        self.assertEqual(read_legacy_revlog_stats(mock_col, [10]).total_reviews, 120_000)

    def test_build_crusade_produces_clean_ankiaddon_with_art(self) -> None:
        out = build_crusade.build_package()
        self.assertTrue(out.is_file())
        with zipfile.ZipFile(out, "r") as zf:
            names = set(zf.namelist())
        self.assertIn("manifest.json", names)
        self.assertIn("ui/setup_wizard.py", names)
        self.assertIn("ui/battle_arena.py", names)
        self.assertIn("ui/assets.py", names)
        self.assertIn("assets/biomes/ashen_steppe.jpg", names)
        self.assertIn("assets/heroes/vanguard.jpg", names)
        self.assertIn("assets/relics/starforged_sextant.jpg", names)
        for name in names:
            self.assertNotIn("__pycache__", name)
            self.assertFalse(name.endswith(".pyc"))
            self.assertFalse(name.endswith(".sqlite3"))

    def test_battle_watched_flag_persists_in_active_node_offer_across_reopen(self) -> None:
        cfg = AddonConfig()
        with tempfile.TemporaryDirectory() as tmp:
            store = CrusadeStorage(Path(tmp) / "battle_watched.sqlite3")
            try:
                state = CampaignState(banked_turns=2)
                ensure_campaign_initialized(state, cfg)
                state.active_node_offer = {
                    "node_id": "n1",
                    "kind": "boss_victory",
                    "title": "Boss Vanquished",
                    "draft_relics": ["bloodstone_sigil", "aegis_of_quiet_hours"],
                    "battle_replay": {"victory": True, "rounds": []},
                    "battle_watched": True,
                }
                store.save_state(state)

                reloaded = store.load_state()
                self.assertIsNotNone(reloaded.active_node_offer)
                assert reloaded.active_node_offer is not None
                self.assertTrue(reloaded.active_node_offer.get("battle_watched"))
                self.assertEqual(
                    reloaded.active_node_offer.get("draft_relics"),
                    ["bloodstone_sigil", "aegis_of_quiet_hours"],
                )
                self.assertIsNotNone(reloaded.active_node_offer.get("battle_replay"))
            finally:
                store.close()

    def test_relic_swap_close_guards_and_rewatch_hooks_present(self) -> None:
        import ast

        src_path = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "campfire_dialog.py"
        src = src_path.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(src_path))

        classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
        self.assertIn("RelicSwapDialog", classes)
        swap_methods = {
            n.name for n in classes["RelicSwapDialog"].body if isinstance(n, ast.FunctionDef)
        }
        self.assertTrue({"reject", "closeEvent", "_finish_dissolve_commit"}.issubset(swap_methods))
        self.assertIn("WindowCloseButtonHint, False", src)
        self.assertIn("self._committed", src)
        self.assertIn("battle_watched", src)
        self.assertIn("_force_rewatch_token", src)
        self.assertIn("_jump_to_citadel_hero", src)
        self.assertNotIn("_select_expedition_relic", src)

        # Ensure _DustDissolveWidget.stop() never prematurely sets _done=True before _tick() fires _on_finished
        self.assertIn("_DustDissolveWidget", classes)
        dissolve_stop = next(
            n for n in classes["_DustDissolveWidget"].body if isinstance(n, ast.FunctionDef) and n.name == "stop"
        )
        stop_src = ast.get_source_segment(src, dissolve_stop) or ""
        self.assertNotIn("_done = True", stop_src)

    def test_battle_rewards_anti_save_scum_persists_identical_rewards_across_reopen(self) -> None:
        """Closing and reopening Anki after a battle (before claiming rewards) must never change rewards."""
        import copy

        cfg = AddonConfig()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "anti_save_scum.sqlite3"

            # 1. Real Skirmish Victory: lock rewards on enter_map_node -> save -> close -> reopen twice
            state = CampaignState(banked_turns=10)
            ensure_campaign_initialized(state, cfg)
            assert state.continent is not None
            # Power up heroes so the battle wins decisively
            for cid in state.citadel.active_party:
                state.citadel.class_ranks[cid] = 8
            region = state.continent.region
            skirmish_node = next(n for n in region.nodes.values() if n.kind == "skirmish")
            # Position player directly before this skirmish node so it is reachable
            predecessor = next(
                (n for n in region.nodes.values() if skirmish_node.node_id in n.next_ids),
                None,
            )
            assert predecessor is not None
            region.current_node_id = predecessor.node_id
            predecessor.cleared = True

            ok, _msg = enter_map_node(state, skirmish_node.node_id, cfg)
            self.assertTrue(ok)
            self.assertIsNotNone(state.active_node_offer)
            assert state.active_node_offer is not None
            self.assertEqual(state.active_node_offer["kind"], "skirmish")
            original_skirmish_offer = copy.deepcopy(state.active_node_offer)
            turns_after_enter = state.banked_turns

            # Save right after battle entry (simulating immediate persistence before battle finishes)
            store = CrusadeStorage(db_path)
            try:
                store.save_state(state)
            finally:
                store.close()

            # Reopen app BEFORE battle_watched is set: offer & rewards must be 100% identical
            store2 = CrusadeStorage(db_path)
            try:
                reloaded = store2.load_state()
                self.assertEqual(reloaded.active_node_offer, original_skirmish_offer)
                self.assertEqual(reloaded.banked_turns, turns_after_enter)

                # Attempting to re-enter the same node (or any node) while reward is unclaimed must fail
                ok_re, _ = enter_map_node(reloaded, skirmish_node.node_id, cfg)
                self.assertFalse(ok_re)
                self.assertEqual(reloaded.active_node_offer, original_skirmish_offer)
                self.assertEqual(reloaded.banked_turns, turns_after_enter)

                # Simulate battle animation finishing and persisting battle_watched=True before user closes app
                assert reloaded.active_node_offer is not None
                reloaded.active_node_offer["battle_watched"] = True
                store2.save_state(reloaded)
            finally:
                store2.close()

            # Reopen app AFTER seeing rewards (battle_watched=True): exact same rewards, zero reroll
            store3 = CrusadeStorage(db_path)
            try:
                reloaded2 = store3.load_state()
                assert reloaded2.active_node_offer is not None
                self.assertTrue(reloaded2.active_node_offer.get("battle_watched"))
                for key in (
                    "kind",
                    "node_id",
                    "draft_relics",
                    "spoils_choices",
                    "skip_salvage_bonus",
                    "heirloom_found",
                    "battle_replay",
                ):
                    self.assertEqual(reloaded2.active_node_offer.get(key), original_skirmish_offer.get(key))

                # Claiming the persisted reward resolves cleanly and clears active_node_offer
                if reloaded2.active_node_offer.get("draft_relics"):
                    action = f"draft:{reloaded2.active_node_offer['draft_relics'][0]}"
                else:
                    action = "spoils:war_chest"
                ok_claim, _ = resolve_node_choice(reloaded2, action, cfg)
                self.assertTrue(ok_claim)
                self.assertIsNone(reloaded2.active_node_offer)

                # 2. Real Region Boss Victory (3 Trophy Draft Relics): same anti-save-scum guarantee
                assert reloaded2.continent is not None
                boss_region = reloaded2.continent.region
                boss_node = next(n for n in boss_region.nodes.values() if n.kind == "boss")
                boss_pred = next(
                    (n for n in boss_region.nodes.values() if boss_node.node_id in n.next_ids),
                    None,
                )
                assert boss_pred is not None
                boss_region.current_node_id = boss_pred.node_id
                boss_pred.cleared = True

                ok_boss, _ = enter_map_node(reloaded2, boss_node.node_id, cfg)
                self.assertTrue(ok_boss)
                assert reloaded2.active_node_offer is not None
                self.assertEqual(reloaded2.active_node_offer["kind"], "boss_victory")
                self.assertEqual(len(reloaded2.active_node_offer.get("draft_relics", [])), 3)
                original_boss_offer = copy.deepcopy(reloaded2.active_node_offer)
                reloaded2.active_node_offer["battle_watched"] = True
                store3.save_state(reloaded2)
            finally:
                store3.close()

            store4 = CrusadeStorage(db_path)
            try:
                reloaded_boss = store4.load_state()
                assert reloaded_boss.active_node_offer is not None
                self.assertTrue(reloaded_boss.active_node_offer.get("battle_watched"))
                self.assertEqual(
                    reloaded_boss.active_node_offer.get("draft_relics"),
                    original_boss_offer.get("draft_relics"),
                )
                self.assertEqual(
                    reloaded_boss.active_node_offer.get("heirloom_found"),
                    original_boss_offer.get("heirloom_found"),
                )
                self.assertEqual(
                    reloaded_boss.active_node_offer.get("battle_replay"),
                    original_boss_offer.get("battle_replay"),
                )

                # Re-entering the boss node while trophy draft is pending must be rejected
                ok_boss_re, _ = enter_map_node(reloaded_boss, boss_node.node_id, cfg)
                self.assertFalse(ok_boss_re)
                self.assertEqual(
                    reloaded_boss.active_node_offer.get("draft_relics"),
                    original_boss_offer.get("draft_relics"),
                )
            finally:
                store4.close()

    def test_in_battle_rewards_and_static_map_right_panel_structure(self) -> None:
        import ast

        root_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui"
        arena_path = root_dir / "battle_arena.py"
        camp_path = root_dir / "campfire_dialog.py"

        arena_src = arena_path.read_text(encoding="utf-8")
        camp_src = camp_path.read_text(encoding="utf-8")

        arena_tree = ast.parse(arena_src, filename=str(arena_path))
        arena_classes = {n.name: n for n in arena_tree.body if isinstance(n, ast.ClassDef)}
        self.assertIn("_LootChestOverlayWidget", arena_classes)
        self.assertIn("_BattleStageHost", arena_classes)
        self.assertIn("set_frosted", arena_src)
        self.assertIn("reward_widget_factory", arena_src)
        self.assertIn("start_at_rewards", arena_src)
        self.assertIn("on_battle_watched", arena_src)
        self.assertIn("is_boss_chest", arena_src)
        self.assertNotIn("QGraphicsBlurEffect", arena_src)
        self.assertNotIn("QGraphicsOpacityEffect", arena_src)

        camp_tree = ast.parse(camp_src, filename=str(camp_path))
        camp_classes = {n.name: n for n in camp_tree.body if isinstance(n, ast.ClassDef)}
        camp_methods = {
            n.name for n in camp_classes["CampfireDialog"].body if isinstance(n, ast.FunctionDef)
        }
        self.assertIn("_build_battle_reward_overlay", camp_methods)
        self.assertIn("reward_widget_factory=", camp_src)
        self.assertIn("Expedition Progress", camp_src)
        # Ensure legacy right-panel reward branches were fully removed
        self.assertNotIn('elif kind in ("skirmish", "boss_victory"):', camp_src)
        self.assertNotIn('elif kind == "outpost":', camp_src)
        self.assertNotIn('elif kind == "shrine":', camp_src)
        self.assertNotIn('elif kind == "convoy":', camp_src)

    def test_convoy_contraband_odds_and_ultra_mythic_resolution(self) -> None:
        from guild_crusade.engine.world import (
            CONVOY_CONTRABAND_RARITY_WEIGHTS,
            CONVOY_CONTRABAND_SPAWN_CHANCE,
            SHRINE_CRATE_RARITY_WEIGHTS,
            build_weighted_crate_reel_strip,
            roll_convoy_contraband_crate,
        )

        self.assertAlmostEqual(CONVOY_CONTRABAND_SPAWN_CHANCE, 0.05, places=6)
        self.assertAlmostEqual(sum(CONVOY_CONTRABAND_RARITY_WEIGHTS.values()), 100.0, places=6)
        self.assertEqual(CONVOY_CONTRABAND_RARITY_WEIGHTS["common"], 58.0)
        self.assertEqual(CONVOY_CONTRABAND_RARITY_WEIGHTS["uncommon"], 25.0)
        self.assertEqual(CONVOY_CONTRABAND_RARITY_WEIGHTS["rare"], 11.0)
        self.assertEqual(CONVOY_CONTRABAND_RARITY_WEIGHTS["mythic"], 5.8)
        self.assertEqual(CONVOY_CONTRABAND_RARITY_WEIGHTS["ultra_mythic"], 0.2)

        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # 1. Verify ~5% spawn rate across 2,000 seeds
        spawns = sum(1 for s in range(2000) if roll_convoy_contraband_crate(state, s) is not None)
        self.assertGreaterEqual(spawns, 60)   # >= 3.0%
        self.assertLessEqual(spawns, 150)     # <= 7.5%

        # 2. Verify nested rarity ordering across 1,000 forced spawns
        counts: dict[str, int] = {"common": 0, "uncommon": 0, "rare": 0, "mythic": 0, "ultra_mythic": 0}
        for s in range(1000):
            c = roll_convoy_contraband_crate(state, 50_000 + s, force_spawn=True)
            assert c is not None
            counts[str(c["winner_rarity"])] += 1
        self.assertGreater(counts["common"], counts["uncommon"])
        self.assertGreater(counts["uncommon"], counts["rare"])
        self.assertGreater(counts["rare"], counts["mythic"])
        # Non-mutating check: rolling 1,000 crates must never mutate citadel heirlooms
        self.assertEqual(len(state.citadel.unlocked_weapons), 0)
        self.assertEqual(len(state.citadel.awakened_skills), 0)

        # 3. Verify Ultra-Mythic Contraband unlock ONLY triggers when player claims Contraband
        sample_heirloom = {
            "kind": "weapon",
            "class_id": "vanguard",
            "hero_name": "Vanguard",
            "title": "Mythic Weapon: Dawnbreaker",
            "detail": "Permanent Hero Weapon",
        }
        contraband_crate = {
            "crate_id": "imperial_contraband",
            "label": "Imperial Contraband Crate",
            "is_contraband": True,
            "winner_rarity": "ultra_mythic",
            "winner_relic_id": "",
            "winner_heirloom": sample_heirloom,
            "crate_pool": list(RELICS.keys()),
            "rarity_weights": dict(CONVOY_CONTRABAND_RARITY_WEIGHTS),
        }
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "convoy",
            "title": "Imperial Supply Convoy",
            "has_contraband": True,
            "crates": [
                {"crate_id": "gold_salvage", "label": "Treasury", "reward": {"gold": 85}},
                contraband_crate,
            ],
        }
        # Picking Core Crate must NOT unlock the Ultra-Mythic heirloom
        ok_core, _ = resolve_node_choice(state, "gold_salvage", cfg)
        self.assertTrue(ok_core)
        self.assertNotIn("vanguard", state.citadel.unlocked_weapons)

        # Picking Contraband unlocks heirloom and creates odds-weighted relic_crate spin offer
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "convoy",
            "title": "Imperial Supply Convoy",
            "has_contraband": True,
            "crates": [contraband_crate],
        }
        ok_um, _ = resolve_node_choice(state, "imperial_contraband", cfg)
        self.assertTrue(ok_um)
        self.assertIn("vanguard", state.citadel.unlocked_weapons)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_crate")
        self.assertTrue(state.active_node_offer.get("is_ultra_mythic"))
        self.assertEqual(state.active_node_offer.get("rarity_weights"), CONVOY_CONTRABAND_RARITY_WEIGHTS)
        ok_claim, _ = resolve_node_choice(state, "claim", cfg)
        self.assertTrue(ok_claim)
        self.assertIsNone(state.active_node_offer)

        # 4. Pack-full (6/6) Contraband Relic Crate hands off to relic_swap preserving rarity_weights
        all_rids = list(RELICS.keys())
        state.continent.expedition_relics = all_rids[:MAX_EXPEDITION_RELICS]
        incoming = all_rids[MAX_EXPEDITION_RELICS]
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "convoy",
            "title": "Imperial Supply Convoy",
            "has_contraband": True,
            "crates": [
                {
                    "crate_id": "imperial_contraband",
                    "label": "Imperial Contraband Crate",
                    "is_contraband": True,
                    "winner_rarity": RELICS[incoming].rarity,
                    "winner_relic_id": incoming,
                    "winner_heirloom": None,
                    "crate_pool": all_rids,
                    "rarity_weights": dict(CONVOY_CONTRABAND_RARITY_WEIGHTS),
                }
            ],
        }
        ok_full, _ = resolve_node_choice(state, "imperial_contraband", cfg)
        self.assertTrue(ok_full)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_swap")
        self.assertEqual(state.active_node_offer["incoming_relic_id"], incoming)
        self.assertEqual(state.active_node_offer.get("rarity_weights"), CONVOY_CONTRABAND_RARITY_WEIGHTS)

        # 5. Odds-weighted reel strip dynamically matches Convoy 5-tier & Shrine Rare+ odds
        convoy_strip = build_weighted_crate_reel_strip(
            pool_ids=all_rids,
            winner_relic_id=incoming,
            rarity_weights=CONVOY_CONTRABAND_RARITY_WEIGHTS,
            length=40,
            winner_idx=31,
            rng_seed=12345,
        )
        self.assertEqual(convoy_strip[31]["relic_id"], incoming)
        low_tier = sum(1 for t in convoy_strip if t["rarity"] in ("common", "uncommon"))
        self.assertGreaterEqual(low_tier, 24)  # Majority Common/Uncommon on 60/25/10/4.99/0.01 reel

        um_strip = build_weighted_crate_reel_strip(
            pool_ids=all_rids,
            winner_relic_id="",
            rarity_weights=CONVOY_CONTRABAND_RARITY_WEIGHTS,
            winner_heirloom=sample_heirloom,
            length=40,
            winner_idx=31,
            rng_seed=999,
        )
        self.assertEqual(um_strip[31]["kind"], "ultra_mythic")
        self.assertEqual(um_strip[31]["rarity"], "ultra_mythic")

        rare_plus_pool = [r for r in all_rids if RELICS[r].rarity in ("rare", "mythic")]
        shrine_strip = build_weighted_crate_reel_strip(
            pool_ids=rare_plus_pool,
            winner_relic_id=rare_plus_pool[0],
            rarity_weights=SHRINE_CRATE_RARITY_WEIGHTS,
            length=40,
            winner_idx=31,
            rng_seed=54321,
        )
        self.assertTrue(all(t["rarity"] in ("rare", "mythic") for t in shrine_strip))

    def test_shrine_and_convoy_anti_save_scum_and_animation_structure(self) -> None:
        import ast
        import copy

        cfg = AddonConfig()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "shrine_convoy_persist.sqlite3"
            state = CampaignState(banked_turns=5)
            ensure_campaign_initialized(state, cfg)
            assert state.continent is not None

            # Lock Convoy offer with Contraband crate across SQLite close & reopen
            from guild_crusade.engine.world import roll_convoy_contraband_crate

            contra = roll_convoy_contraband_crate(state, 7777, force_spawn=True)
            assert contra is not None
            state.active_node_offer = {
                "node_id": "convoy_1",
                "kind": "convoy",
                "title": "Imperial Supply Convoy",
                "has_contraband": True,
                "convoy_seen": True,
                "crates": [
                    {"crate_id": "gold_salvage", "label": "Treasury", "reward": {"gold": 85}},
                    contra,
                ],
            }
            orig_convoy = copy.deepcopy(state.active_node_offer)
            store = CrusadeStorage(db_path)
            try:
                store.save_state(state)
            finally:
                store.close()

            store2 = CrusadeStorage(db_path)
            try:
                reloaded = store2.load_state()
                self.assertEqual(reloaded.active_node_offer, orig_convoy)
                self.assertTrue(reloaded.active_node_offer.get("convoy_seen"))  # type: ignore[union-attr]
            finally:
                store2.close()

        # Verify pure-QPainter Shrine & Convoy animation architecture (zero QGraphics effects)
        ui_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui"
        fx_src = (ui_dir / "node_effects.py").read_text(encoding="utf-8")
        camp_src = (ui_dir / "campfire_dialog.py").read_text(encoding="utf-8")

        fx_tree = ast.parse(fx_src, filename=str(ui_dir / "node_effects.py"))
        fx_classes = {n.name: n for n in fx_tree.body if isinstance(n, ast.ClassDef)}
        self.assertTrue(
            {
                "RarePrismaticCard",
                "ShrineStageBackdrop",
                "ShrineEntranceOverlay",
                "ShrineResolveOverlay",
                "ConvoyStageBackdrop",
                "ConvoyCrateDropCover",
                "ConvoyResolveOverlay",
                "OutpostStageBackdrop",
                "OutpostActionBurstOverlay",
                "BattleRewardBackdrop",
                "BattleRewardClaimOverlay",
                "DefeatBloodFillOverlay",
                "DefeatStageBackdrop",
                "BloodFillSummaryCard",
                "RelicShatterTile",
                "ContinentCeremonyBackdrop",
            }.issubset(fx_classes.keys())
        )
        # Regression checks: centered resize sync + crash-safe deferred callbacks after deleteLater()
        self.assertIn("_sync_to_parent", fx_src)
        for ov_name in (
            "ShrineEntranceOverlay",
            "ShrineResolveOverlay",
            "ConvoyCrateDropCover",
            "ConvoyResolveOverlay",
            "OutpostActionBurstOverlay",
            "BattleRewardClaimOverlay",
            "DefeatBloodFillOverlay",
        ):
            skip_fn = next(
                n for n in fx_classes[ov_name].body if isinstance(n, ast.FunctionDef) and n.name == "skip_now"
            )
            skip_src = ast.get_source_segment(fx_src, skip_fn) or ""
            self.assertIn("self.deleteLater()", skip_src)
            self.assertIn("QTimer.singleShot(0, cb)", skip_src)
            self.assertLess(skip_src.index("self.deleteLater()"), skip_src.index("QTimer.singleShot(0, cb)"))

        arena_src = (ui_dir / "battle_arena.py").read_text(encoding="utf-8")
        self.assertIn("defeat_widget_factory", arena_src)
        self.assertIn("DefeatBloodFillOverlay", arena_src)
        self.assertIn("_begin_defeat_blood_fill", arena_src)
        self.assertIn("def _build_battle_defeat_overlay", camp_src)
        self.assertIn("BloodFillSummaryCard", camp_src)
        self.assertIn("RelicShatterTile", camp_src)
        self.assertIn("def _clamp01", fx_src)

        # Static guard: every _-prefixed helper called in guild_crusade/ui/*.py must be defined or imported
        import builtins

        for py_path in sorted(ui_dir.glob("*.py")):
            p_src = py_path.read_text(encoding="utf-8")
            p_tree = ast.parse(p_src, filename=str(py_path))
            defined = set(dir(builtins))
            for n in ast.walk(p_tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    defined.add(n.name)
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        defined.add(a.asname or a.name.split(".")[0])
                elif isinstance(n, ast.ImportFrom):
                    for a in n.names:
                        defined.add(a.asname or a.name)
                elif isinstance(n, ast.Assign):
                    for t in n.targets:
                        if isinstance(t, ast.Name):
                            defined.add(t.id)
                elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                    defined.add(n.target.id)
            for n in ast.walk(p_tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id.startswith("_"):
                    self.assertIn(
                        n.func.id,
                        defined,
                        f"Undefined private helper {n.func.id!r} in {py_path.name}:{n.lineno}",
                    )

        fx_ids = {
            *(n.id for n in ast.walk(fx_tree) if isinstance(n, ast.Name)),
            *(alias.name for n in ast.walk(fx_tree) if isinstance(n, ast.ImportFrom) for alias in n.names),
        }
        self.assertNotIn("QGraphicsOpacityEffect", fx_ids)
        self.assertNotIn("QGraphicsBlurEffect", fx_ids)
        self.assertIn("ShrineStageBackdrop", camp_src)
        self.assertIn("ConvoyStageBackdrop", camp_src)
        self.assertIn("OutpostStageBackdrop", camp_src)
        self.assertIn("BattleRewardBackdrop", camp_src)
        self.assertIn("RarePrismaticCard", camp_src)
        self.assertIn('"rare_box"', camp_src)
        self.assertNotIn('"blood_oath": ("districts", "relic_forge", "#E06C75"', camp_src)
        self.assertIn("rarity_weights", camp_src)
        self.assertIn("winner_heirloom", camp_src)

        # Verify painted scenic backdrops & dedicated Arcane Exchange icon exist
        scenes_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "assets" / "scenes"
        self.assertTrue((scenes_dir / "convoy_caravan.jpg").is_file())
        self.assertTrue((scenes_dir / "ancient_shrine.jpg").is_file())
        self.assertTrue((scenes_dir / "outpost_bazaar.jpg").is_file())
        self.assertTrue((scenes_dir / "continent_monument.jpg").is_file())
        self.assertTrue(
            (Path(__file__).resolve().parents[1] / "guild_crusade" / "assets" / "districts" / "arcane_exchange.jpg").is_file()
        )
        self.assertIn("ContinentCeremonyBackdrop", camp_src)
        self.assertIn("def _make_stat_chip", camp_src)

    def test_complete_painted_item_and_enemy_art_coverage(self) -> None:
        from guild_crusade.engine.content import (
            CARAVAN_TRADES,
            FORGEMASTER_POLISHES,
            REGION_BLESSINGS,
            WAR_TONICS,
        )

        assets_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "assets"
        # Every Relic, Enemy, War Tonic, Region Blessing, Forgemaster Polish, Caravan Trade & Specialty Item has painted JPEG art
        for rid in RELICS:
            self.assertTrue((assets_dir / "relics" / f"{rid}.jpg").is_file(), f"Missing painted relic: {rid}")
        for eid in ("raider", "brute", "marksman", "hex_shaman", "stalker", "boss_guard"):
            self.assertTrue((assets_dir / "enemies" / f"{eid}.jpg").is_file(), f"Missing painted enemy: {eid}")
        for tid in WAR_TONICS:
            self.assertTrue((assets_dir / "tonics" / f"{tid}.jpg").is_file(), f"Missing painted tonic: {tid}")
        for bid in REGION_BLESSINGS:
            self.assertTrue((assets_dir / "blessings" / f"{bid}.jpg").is_file(), f"Missing painted blessing: {bid}")
        for pid in FORGEMASTER_POLISHES:
            self.assertTrue((assets_dir / "polishes" / f"{pid}.jpg").is_file(), f"Missing painted polish: {pid}")
        for cid in CARAVAN_TRADES:
            self.assertTrue((assets_dir / "caravan" / f"{cid}.jpg").is_file(), f"Missing painted caravan trade: {cid}")
        for item_id in (
            "wheel_banish_seal",
            "sealed_relic_crate",
            "imperial_contraband",
            "war_chest",
            "field_bandage",
            "blood_oath_chalice",
            "siege_provisions",
        ):
            self.assertTrue((assets_dir / "items" / f"{item_id}.jpg").is_file(), f"Missing painted item: {item_id}")
        # Superseded SVGs are cleanly removed
        self.assertEqual(list(assets_dir.rglob("*.svg")), [])

    def test_dismantle_rebalance_and_late_game_anti_exploit(self) -> None:
        from guild_crusade.engine.content import CARAVAN_TRADES, relic_dismantle_payout

        # Base payouts at Continent 1 (asc=0)
        self.assertEqual(relic_dismantle_payout("whetstone_charm", ascension=0), (25, 20))
        self.assertEqual(relic_dismantle_payout("guild_banner", ascension=0), (45, 35))
        self.assertEqual(relic_dismantle_payout("aether_furnace", ascension=0), (75, 60))
        self.assertEqual(relic_dismantle_payout("starforged_sextant", ascension=0), (125, 100))

        # Temp Polish refund adds +15 Insight / +15 Salvage per tier
        i0, s0 = relic_dismantle_payout("aether_furnace", ascension=0, temp_polish=0)
        i2, s2 = relic_dismantle_payout("aether_furnace", ascension=0, temp_polish=2)
        self.assertEqual((i2 - i0, s2 - s0), (30, 30))

        # Anti-exploit check across Continents 1..25 (asc=0..24) at max -30% Wayfarer Market discount:
        # Outpost Relic purchase + immediate dismantle must stay strictly below Rare/Mythic Caravan Trade res/Gold!
        rare_caravan = CARAVAN_TRADES["forge_manifest"]
        rare_caravan_eff = sum(rare_caravan.base_rewards.values()) / float(rare_caravan.base_gold)
        max_discount = 0.30
        for asc in range(25):
            relic_price_scale = 2.20 + 0.30 * asc
            for rid, rdef in RELICS.items():
                discounted_price = max(35, round(rdef.cost_gold * relic_price_scale * (1.0 - max_discount)))
                d_ins, d_sal = relic_dismantle_payout(rid, ascension=asc, temp_polish=0)
                eff = (d_ins + d_sal) / float(discounted_price)
                self.assertLess(
                    eff,
                    rare_caravan_eff,
                    f"Arbitrage exploit detected for {rid} at asc={asc}: {eff:.3f} >= {rare_caravan_eff:.3f}",
                )

    def test_tightened_healing_curve_across_all_nodes(self) -> None:
        from guild_crusade.engine.content import SHRINE_EVENTS
        from guild_crusade.engine.world import (
            _build_convoy_offer,
            _build_outpost_offer,
            debug_launch_test_battle,
        )

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # 1. Outpost Paid Campfire Rest == 38%
        outpost = _build_outpost_offer(state, "n_out", "Outpost", rng_seed=101, discount=0.0)
        self.assertEqual(outpost["rest_heal_pct"], 38)

        # 2. Supply Convoy Slot 1 Protected Heal == 25%
        convoy = _build_convoy_offer(state, "n_conv", "Convoy", rng_seed=202)
        self.assertEqual(convoy["crates"][0]["crate_id"], "provisions_siege")
        self.assertEqual(convoy["crates"][0]["hp_delta"], 25)

        # 3. Ancient Shrine heals == 22% / 18% / 16%
        shrine_heals = sorted(
            c.hp_delta for ev in SHRINE_EVENTS for c in ev.choices if c.hp_delta > 0
        )
        self.assertEqual(shrine_heals, [16, 18, 22])

        # 4. Skirmish Field Bandage == 15%
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 8
        debug_launch_test_battle(state, cfg, is_boss=False, encounter_style="pack")
        assert state.active_node_offer is not None
        bandage = next(
            c for c in state.active_node_offer["spoils_choices"] if c["spoils_id"] == "field_bandage"
        )
        self.assertEqual(bandage["heal_pct"], 15)

    def test_unified_shrine_and_convoy_rarity_tables_and_anti_redundancy(self) -> None:
        from guild_crusade.engine.content import WAR_TONICS
        from guild_crusade.engine.world import (
            CONVOY_SLOT_RARITY_WEIGHTS,
            SHRINE_SLOT_RARITY_WEIGHTS,
            _build_convoy_offer,
            _build_shrine_offer,
            _generate_outpost_slots,
        )

        # Exact Phase 2 unified 58 / 25 / 10.75 / 5.0 / 1.25 distribution
        for tbl in (SHRINE_SLOT_RARITY_WEIGHTS, CONVOY_SLOT_RARITY_WEIGHTS):
            self.assertAlmostEqual(sum(tbl.values()), 100.0, places=6)
            self.assertEqual(tbl["fixed"], 58.0)
            self.assertEqual(tbl["common"], 25.0)
            self.assertEqual(tbl["uncommon"], 10.75)
            self.assertEqual(tbl["rare"], 5.0)
            self.assertEqual(tbl["mythic"], 1.25)

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Outpost NEVER rolls any of the 3 location-exclusive 0.1% Mythic Tonics
        exclusive_ids = {tid for tid, t in WAR_TONICS.items() if t.exclusive_source}
        self.assertEqual(
            exclusive_ids,
            {"sanctuary_ambrosia", "imperial_reserve_flask", "warlords_blood_distillate"},
        )
        for s in range(1, 250):
            slots = _generate_outpost_slots(state, rng_seed=s * 73, discount=0.0, count=3)
            for sl in slots:
                if sl.get("slot_type") == "tonic":
                    self.assertNotIn(sl.get("effect_id"), exclusive_ids)

        # Shrine: 2 independent slots, NO heal protection (majority have no heal), no duplicate effect_family, Slot 1 always Gold-free
        shrine_tier_counts: dict[str, int] = {"fixed": 0, "common": 0, "uncommon": 0, "rare": 0, "mythic": 0}
        shrines_with_heal = 0
        for s in range(1, 601):
            sh = _build_shrine_offer(state, "n_sh", rng_seed=10_000 + s, include_heirloom=False)
            chs = sh["choices"]
            self.assertEqual(len(chs), 2)
            # Slot 1 is always Gold-free (anti-softlock)
            self.assertEqual(float((chs[1].get("cost") or {}).get("gold", 0)), 0.0)
            # Distinct choice IDs and distinct effect families
            self.assertNotEqual(chs[0]["choice_id"], chs[1]["choice_id"])
            self.assertNotEqual(chs[0]["effect_family"], chs[1]["effect_family"])
            if any(int(c.get("hp_delta", 0)) > 0 for c in chs):
                shrines_with_heal += 1
            for c in chs:
                shrine_tier_counts[str(c["rarity"])] += 1
        self.assertGreater(shrine_tier_counts["fixed"], shrine_tier_counts["common"])
        self.assertGreater(shrine_tier_counts["common"], shrine_tier_counts["uncommon"])
        self.assertGreater(shrine_tier_counts["uncommon"], shrine_tier_counts["rare"])
        # Unprotected heal RNG: strictly below 65% of shrines offer a heal (expected ~30-45% with affinities)
        self.assertLess(shrines_with_heal, 400)
        self.assertGreater(shrines_with_heal, 90)

        # Convoy: Slot 1 always protected Heal; Slots 2 & 3 never duplicate heal family or each other
        convoy_tier_counts: dict[str, int] = {"fixed": 0, "common": 0, "uncommon": 0, "rare": 0, "mythic": 0}
        for s in range(1, 401):
            cv = _build_convoy_offer(state, "n_cv", "Convoy", rng_seed=20_000 + s, allow_contraband=False)
            cr = cv["crates"]
            self.assertEqual(len(cr), 3)
            self.assertEqual(cr[0]["crate_id"], "provisions_siege")
            self.assertEqual(cr[0]["hp_delta"], 25)
            self.assertNotEqual(cr[1]["crate_id"], cr[2]["crate_id"])
            for c in cr[1:]:
                self.assertNotEqual(c.get("effect_family"), "heal")
                convoy_tier_counts[str(c["rarity"])] += 1
        self.assertGreater(convoy_tier_counts["fixed"], convoy_tier_counts["common"])
        self.assertGreater(convoy_tier_counts["common"], convoy_tier_counts["uncommon"])
        self.assertGreater(convoy_tier_counts["uncommon"], convoy_tier_counts["rare"])

    def test_fixed_reward_variance_and_anti_save_scum(self) -> None:
        import copy

        from guild_crusade.engine.world import _build_convoy_offer, _build_shrine_offer

        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Verify ±10% organic variance produces distinct amounts & Rich Haul flags on Convoy/Shrine
        prov_grits: set[int] = set()
        saw_rich = False
        for s in range(1, 80):
            cv = _build_convoy_offer(state, "n_cv", "Convoy", rng_seed=30_000 + s, allow_contraband=False)
            grit_val = int(cv["crates"][0]["reward"]["grit"])
            var_pct = int(cv["crates"][0]["variance_pct"])
            self.assertGreaterEqual(grit_val, 58)  # 65 * 0.90 = 58.5
            self.assertLessEqual(grit_val, 72)     # 65 * 1.10 = 71.5
            self.assertGreaterEqual(var_pct, -10)
            self.assertLessEqual(var_pct, 10)
            prov_grits.add(grit_val)
            if cv["crates"][0].get("is_rich_haul"):
                self.assertGreaterEqual(var_pct, 6)
                saw_rich = True
        self.assertGreaterEqual(len(prov_grits), 8)
        self.assertTrue(saw_rich)

        # Verify Rich Haul hover helpers & sandbox preview helpers work cleanly
        from guild_crusade.engine.world import (
            debug_fill_tonics_and_blessings,
            debug_preview_rich_battle_rewards,
            debug_preview_rich_haul_convoy,
            debug_preview_rich_haul_shrine,
        )

        debug_fill_tonics_and_blessings(state, cfg)
        self.assertEqual(len(state.continent.active_tonics), 2)
        self.assertEqual(len(state.continent.active_region_blessings), 2)

        debug_preview_rich_haul_shrine(state, cfg)
        assert state.active_node_offer is not None
        self.assertTrue(state.active_node_offer["choices"][0]["is_rich_haul"])
        self.assertEqual(state.active_node_offer["choices"][0]["variance_pct"], 9)
        self.assertEqual(state.active_node_offer["choices"][1]["effect_id"], "sanctuary_ambrosia")

        debug_preview_rich_haul_convoy(state, cfg)
        assert state.active_node_offer is not None
        self.assertTrue(state.active_node_offer["crates"][0]["is_rich_haul"])
        self.assertTrue(state.active_node_offer["crates"][1]["is_rich_haul"])
        self.assertEqual(state.active_node_offer["crates"][2]["effect_id"], "imperial_reserve_flask")

        debug_preview_rich_battle_rewards(state, cfg)
        assert state.active_node_offer is not None
        self.assertTrue(state.active_node_offer["base_loot_rich_haul"])
        self.assertEqual(state.active_node_offer["base_loot_variance_pct"], 9)
        self.assertEqual(state.active_node_offer["bonus_tonic_id"], "warlords_blood_distillate")

        camp_src = (Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "campfire_dialog.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("def _build_rich_haul_pill_tooltip", camp_src)
        self.assertIn("def _rich_haul_card_callout", camp_src)
        self.assertIn("Non-Resource Effects Fixed", camp_src)

        # Verify locked variance persists identically across SQLite close & reopen
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "variance_lock.sqlite3"
            sh_offer = _build_shrine_offer(state, "n_sh", rng_seed=424242, include_heirloom=False)
            state.active_node_offer = sh_offer
            snap_offer = copy.deepcopy(sh_offer)
            store = CrusadeStorage(db_path)
            try:
                store.save_state(state)
            finally:
                store.close()
            store2 = CrusadeStorage(db_path)
            try:
                reloaded = store2.load_state()
                self.assertEqual(reloaded.active_node_offer, snap_offer)
            finally:
                store2.close()

    def test_tonic_blessing_explicit_swap_and_exclusive_combat_hooks(self) -> None:
        import ast

        from guild_crusade.engine.combat import run_auto_battle
        from guild_crusade.engine.content import WAR_TONICS, effect_convert_payout
        from guild_crusade.engine.models import TurnLedger
        from guild_crusade.engine.world import sync_hero_hp_map

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.resources.gold = 1000.0

        # 1. Explicit Slot 2 (:replace:<slot1_id>) swap on Outpost keeps Slot 1 intact!
        state.continent.active_tonics = ["ironbark_draught", "whetstone_oil"]
        state.active_node_offer = {
            "node_id": "n_out",
            "kind": "outpost",
            "title": "Swap Test Outpost",
            "purchases_used": 0,
            "max_purchases": 3,
            "items": [
                {
                    "slot_type": "tonic",
                    "effect_id": "quickstep_oil",
                    "name": "Quickstep Oil",
                    "rarity": "common",
                    "price_gold": 45,
                    "bought": False,
                }
            ],
        }
        ok_sw, _ = resolve_node_choice(state, "buy_slot:0:replace:whetstone_oil", cfg)
        self.assertTrue(ok_sw)
        self.assertEqual(state.continent.active_tonics, ["ironbark_draught", "quickstep_oil"])

        # 2. Explicit :convert on Battle Bonus Tonic awards effect_convert_payout without touching belt
        g0, s0 = state.resources.gold, state.resources.salvage
        exp_g, exp_s = effect_convert_payout("mythic")
        state.active_node_offer = {
            "node_id": "n_sk",
            "kind": "skirmish",
            "title": "Skirmish",
            "spoils_choices": [],
            "draft_relics": [],
            "bonus_tonic_id": "warlords_blood_distillate",
            "bonus_tonic_claimed": False,
        }
        ok_conv, _ = resolve_node_choice(state, "claim_bonus_tonic:convert", cfg)
        self.assertTrue(ok_conv)
        self.assertTrue(state.active_node_offer["bonus_tonic_claimed"])
        self.assertEqual(state.continent.active_tonics, ["ironbark_draught", "quickstep_oil"])
        self.assertAlmostEqual(state.resources.gold, g0 + exp_g)
        self.assertAlmostEqual(state.resources.salvage, s0 + exp_s)

        # 3. Sanctuary Ambrosia triggers 40% HP Phoenix Revive in combat!
        state.active_node_offer = None
        state.continent.active_tonics = ["sanctuary_ambrosia"]
        state.continent.hero_hp["archivist"] = 1
        sync_hero_hp_map(state, full_heal=False)
        replay = run_auto_battle(
            state=state,
            enemy_name="Lethal Tester",
            is_boss=True,
            biome_id="ashen_steppe",
            enemy_hp=900,
            enemy_atk=180,
            enemy_def=10,
            ledger=TurnLedger(cards_reviewed=50),
            seed=42,
        )
        self.assertTrue(any("Sanctuary Ambrosia" in str(ev.get("label", "")) for ev in replay["events"]))

        # 4. All 13 WAR_TONICS have painted JPEG art & TonicBlessingSwapDialog exists in campfire_dialog.py
        self.assertEqual(len(WAR_TONICS), 13)
        assets_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "assets"
        for tid in WAR_TONICS:
            self.assertTrue((assets_dir / "tonics" / f"{tid}.jpg").is_file(), f"Missing tonic art: {tid}")
        camp_src = (Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "campfire_dialog.py").read_text(
            encoding="utf-8"
        )
        camp_tree = ast.parse(camp_src)
        camp_classes = {n.name for n in camp_tree.body if isinstance(n, ast.ClassDef)}
        self.assertIn("TonicBlessingSwapDialog", camp_classes)
        self.assertIn("✦ Rich Haul", camp_src)

    def test_arcane_exchange_fix_and_citadel_material_panel(self) -> None:
        import ast
        from guild_crusade.engine.content import CITADEL_DISTRICTS, CITADEL_EXCHANGE_RATE
        from guild_crusade.engine.world import exchange_citadel_resources

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)

        # 1. Valid Gold -> Salvage & Insight -> Grit exchanges at 2.2:1
        state.resources.gold = 500.0
        state.resources.salvage = 10.0
        ok1, msg1 = exchange_citadel_resources(state, "gold", "salvage", 100)
        self.assertTrue(ok1, msg1)
        self.assertAlmostEqual(state.resources.gold, 500.0 - round(100 * CITADEL_EXCHANGE_RATE))
        self.assertAlmostEqual(state.resources.salvage, 110.0)

        state.resources.insight = 1200.0
        state.resources.grit = 25.0
        ok2, msg2 = exchange_citadel_resources(state, "insight", "grit", 500)
        self.assertTrue(ok2, msg2)
        self.assertAlmostEqual(state.resources.insight, 1200.0 - round(500 * CITADEL_EXCHANGE_RATE))
        self.assertAlmostEqual(state.resources.grit, 525.0)

        # 2. Invalid pairs & insufficient balance rejected cleanly
        ok_same, _ = exchange_citadel_resources(state, "gold", "gold", 100)
        self.assertFalse(ok_same)
        ok_bad_src, _ = exchange_citadel_resources(state, "grit", "salvage", 100)
        self.assertFalse(ok_bad_src)
        state.resources.gold = 21.0
        ok_short, _ = exchange_citadel_resources(state, "gold", "salvage", 10)
        self.assertFalse(ok_short)

        # 3. Verify Max exchange math matches exchange_citadel_resources without ever overspending
        def _max_gain(avail: float, rate: float = CITADEL_EXCHANGE_RATE) -> int:
            if rate <= 0.0:
                return 0
            g = int((max(0.0, avail) + 1.0) // rate) + 1
            while g >= 10 and int(round(g * rate)) > avail + 1e-6:
                g -= 1
            return g if g >= 10 else 0

        self.assertEqual(_max_gain(0.0), 0)
        self.assertEqual(_max_gain(21.9), 0)
        self.assertEqual(_max_gain(22.0), 10)
        self.assertEqual(_max_gain(220.0), 100)
        self.assertEqual(_max_gain(1100.0), 500)
        for sample_avail in (22.0, 23.0, 99.0, 220.0, 537.0, 1100.0, 9999.0):
            g_max = _max_gain(sample_avail)
            self.assertGreaterEqual(g_max, 10)
            state.resources.gold = sample_avail
            ok_m, msg_m = exchange_citadel_resources(state, "gold", "salvage", g_max)
            self.assertTrue(ok_m, f"Max gain {g_max} failed for avail {sample_avail}: {msg_m}")
            self.assertGreaterEqual(state.resources.gold, 0.0)
            self.assertLess(state.resources.gold, CITADEL_EXCHANGE_RATE + 1.0)

        # 4. Every Citadel District has both a primary and secondary/sub material in base_cost
        for did, ddef in CITADEL_DISTRICTS.items():
            self.assertIn(ddef.primary_resource, ddef.base_cost, f"District {did} missing primary_resource in base_cost")
            self.assertGreaterEqual(len(ddef.base_cost), 2, f"District {did} should have primary + sub material")

        # 5. Static AST & source regression checks on campfire_dialog.py
        camp_path = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "campfire_dialog.py"
        camp_src = camp_path.read_text(encoding="utf-8")
        camp_tree = ast.parse(camp_src, filename=str(camp_path))
        top_funcs = {n.name: n for n in camp_tree.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("_build_material_cost_panel", top_funcs)
        self.assertIn("_max_citadel_exchange_gain", top_funcs)

        camp_cls = next(n for n in camp_tree.body if isinstance(n, ast.ClassDef) and n.name == "CampfireDialog")
        methods = {n.name: n for n in camp_cls.body if isinstance(n, ast.FunctionDef)}

        # _handle_citadel MUST accept *args so multi-arg actions like exchange_citadel_resources never crash
        self.assertIsNotNone(methods["_handle_citadel"].args.vararg)

        # _select_district MUST handle "arcane_exchange" without KeyError into CITADEL_DISTRICTS
        sel_src = ast.get_source_segment(camp_src, methods["_select_district"]) or ""
        self.assertIn('"arcane_exchange"', sel_src)

        # Districts view uses 2-column grid & shows sub materials; Forge/Hero/District/Spire use _build_material_cost_panel
        dist_src = ast.get_source_segment(camp_src, methods["_render_citadel_districts_view"]) or ""
        self.assertIn("d_grid.addWidget(card, idx // 2, idx % 2)", dist_src)
        self.assertIn("ddef.base_cost", dist_src)
        self.assertIn("TEMPERING COST", camp_src)
        self.assertIn("UPGRADE COST", camp_src)
        roster_src = (camp_path.parent / "tabs" / "roster_tab.py").read_text(encoding="utf-8")
        self.assertIn("PROMOTION COST", roster_src)
        self.assertIn("ASCENSION COST", camp_src)
        self.assertIn("_set_exchange_source", methods)

    def test_chronicle_details_migration_and_two_level_collapse_structure(self) -> None:
        import ast
        import sqlite3

        # 1. Verify seamless migration of a legacy turn_history table lacking details_json
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy_chronicle.sqlite3"
            conn = sqlite3.connect(str(db_path))
            conn.executescript(
                """
                CREATE TABLE turn_history (
                    turn_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    resolved_ts REAL NOT NULL,
                    continent_num INTEGER NOT NULL,
                    region_name TEXT NOT NULL,
                    node_kind TEXT NOT NULL,
                    node_title TEXT NOT NULL,
                    summary TEXT NOT NULL
                );
                INSERT INTO turn_history (resolved_ts, continent_num, region_name, node_kind, node_title, summary)
                VALUES (1700000000.0, 1, 'Ashen Steppe', 'outpost', 'Frontier Outpost', 'Departed Outpost.');
                """
            )
            conn.commit()
            conn.close()

            store = CrusadeStorage(db_path)
            try:
                store.append_turn_history(
                    2,
                    "Obsidian Spire",
                    "boss_victory",
                    "Region Boss — Ash Warden",
                    "Defeated Ash Warden!",
                    now_ts=1700003600.0,
                    details={
                        "enemy_name": "Ash Warden",
                        "rounds": 6,
                        "rich_loot_pct": 9,
                        "squad_hp": [{"name": "Vanguard", "hp": 84, "max_hp": 110}],
                    },
                )
                rows = store.list_turn_history(limit=None)
                self.assertEqual(len(rows), 2)
                self.assertEqual(len(store.list_turn_history(limit=1)), 1)
                # Newest row has parsed details dict
                self.assertEqual(rows[0]["continent_num"], 2)
                self.assertEqual(rows[0]["details"]["enemy_name"], "Ash Warden")
                self.assertEqual(rows[0]["details"]["rounds"], 6)
                self.assertEqual(rows[0]["details"]["rich_loot_pct"], 9)
                # Legacy row gracefully has empty dict
                self.assertEqual(rows[1]["continent_num"], 1)
                self.assertEqual(rows[1]["details"], {})
            finally:
                store.close()

        # 2. Static AST checks on campfire_dialog.py Chronicle two-level collapse & inline drawers
        camp_path = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "campfire_dialog.py"
        camp_src = camp_path.read_text(encoding="utf-8")
        camp_tree = ast.parse(camp_src, filename=str(camp_path))
        top_funcs = {n.name: n for n in camp_tree.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("_format_ts_verbose", top_funcs)
        self.assertIn("_build_chronicle_event_details", top_funcs)
        self.assertIn("_has_chronicle_details", top_funcs)

        camp_cls = next(n for n in camp_tree.body if isinstance(n, ast.ClassDef) and n.name == "CampfireDialog")
        methods = {n.name: n for n in camp_cls.body if isinstance(n, ast.FunctionDef)}
        for expected_method in (
            "_refresh_chronicle_preserve_scroll",
            "_toggle_chron_continent",
            "_toggle_chron_region",
            "_toggle_chron_turn",
            "_toggle_chron_comet",
            "_set_all_chron_collapsed",
            "_populate_chronicle_detail_drawer",
        ):
            self.assertIn(expected_method, methods)

        on_act_src = ast.get_source_segment(camp_src, methods["_on_node_action"]) or ""
        self.assertIn("prev_continent_number", on_act_src)
        self.assertIn("visit_items", on_act_src)
        self.assertIn("origin_context", on_act_src)
        self.assertIn("details=log_details", on_act_src)
        self.assertIn("_extract_battle_scorecard", top_funcs)

    def test_campaign_and_sandbox_reset_clears_all_stale_state_and_chronicle(self) -> None:
        from guild_crusade.engine.models import CometEncounter, DeckProfile, FlowState, PreAnswerSnapshot
        from guild_crusade.engine.world import initialize_campaign_from_wizard

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        # Dirty every state counter & progression field
        state.flow = FlowState(value=88.5)
        state.total_cards_reviewed = 4200
        state.total_overdue_cleared = 310
        state.total_turns_resolved = 95
        state.total_bosses_slain = 12
        state.total_region_resets = 4
        state.cards_since_last_comet = 3
        state.total_comets_triggered = 19
        state.free_shop_rerolls = 4
        state.citadel.eternal_spire_tier = 2
        state.citadel.unlocked_weapons = ["vanguard"]
        state.citadel.awakened_skills = ["archivist"]

        initialize_campaign_from_wizard(
            state=state,
            guild_name="Fresh Guild",
            starter_party=["vanguard", "archivist", "cartographer"],
            deck_profile=DeckProfile(),
            config=cfg,
            reset_progress=True,
        )
        self.assertEqual(state.flow.value, 0.0)
        self.assertEqual(state.total_cards_reviewed, 0)
        self.assertEqual(state.total_overdue_cleared, 0)
        self.assertEqual(state.total_turns_resolved, 0)
        self.assertEqual(state.total_bosses_slain, 0)
        self.assertEqual(state.total_region_resets, 0)
        self.assertEqual(state.total_comets_triggered, 0)
        self.assertEqual(state.cards_since_last_comet, 999)
        self.assertEqual(state.free_shop_rerolls, 0)
        self.assertEqual(state.citadel.eternal_spire_tier, 0)
        self.assertEqual(state.citadel.unlocked_weapons, [])
        self.assertEqual(state.citadel.awakened_skills, [])

        # Storage clear_campaign_history wipes both turn_history and comet_chronicle atomically
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "reset_check.sqlite3"
            store = CrusadeStorage(db_path)
            try:
                store.save_state(state)
                store.append_turn_history(1, "Ashen Steppe", "skirmish", "Raider", "Victory!", details={"scorecard": {"rounds": 4}})
                store.record_comet_encounter(
                    CometEncounter(
                        archetype="dread_nemesis",
                        card_id=12345,
                        title="Test Nemesis",
                        subtitle="Sub",
                        encounter_count=1,
                        days_since_last=10,
                        bonus_salvage=12.0,
                        bonus_insight=15.0,
                        accent_hex="#E06C75",
                    ),
                    PreAnswerSnapshot(card_id=12345, deck_name="Deck A"),
                    rating="again",
                    now_ts=1700000000.0,
                )
                self.assertEqual(len(store.list_turn_history(limit=None)), 1)
                self.assertEqual(len(store.list_chronicle_entries(limit=None)), 1)

                store.clear_campaign_history()
                self.assertEqual(store.list_turn_history(limit=None), [])
                self.assertEqual(store.list_chronicle_entries(limit=None), [])
            finally:
                store.close()

        # Verify controller calls clear_campaign_history in both reset paths
        ctrl_src = (Path(__file__).resolve().parents[1] / "guild_crusade" / "controller.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(ctrl_src.count("clear_campaign_history()"), 2)

    def test_chronicle_skirmish_defeat_polish_and_victory_squad_hp_dock(self) -> None:
        import ast
        from guild_crusade.engine.content import GUILD_CLASSES
        from guild_crusade.engine.world import SKIRMISH_ENEMY_NAMES

        # 1. No skirmish pack name should reuse a playable Hero class name (e.g. Vanguard / Sentinel)
        hero_names = {c.name.lower() for c in GUILD_CLASSES.values()}
        for biome, pack_names in SKIRMISH_ENEMY_NAMES.items():
            for pname in pack_names:
                words = {w.lower() for w in pname.replace("-", " ").split()}
                overlap = words & hero_names
                self.assertFalse(
                    overlap,
                    f"Skirmish pack {pname!r} in {biome} collides with hero class name(s): {overlap}",
                )

        # 2. Verify campfire_dialog.py fixes: humanized lost buffs, explicit slain text, spoils: keys, Squad Vitality Dock
        camp_path = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "campfire_dialog.py"
        camp_src = camp_path.read_text(encoding="utf-8")
        camp_tree = ast.parse(camp_src, filename=str(camp_path))
        top_funcs = {n.name: n for n in camp_tree.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("_humanize_tonic_name", top_funcs)
        self.assertIn("_humanize_blessing_name", top_funcs)

        det_src = ast.get_source_segment(camp_src, top_funcs["_build_chronicle_event_details"]) or ""
        self.assertIn("You have been slain", det_src)
        self.assertIn("returned to the Citadel", det_src)
        self.assertIn('action_id.startswith("spoils:")', det_src)
        self.assertIn('action_id.startswith("draft:")', det_src)
        self.assertIn('"is_rich_haul"', det_src)
        self.assertNotIn('int(offer.get("kept_temp_polish"', det_src)

        camp_cls = next(n for n in camp_tree.body if isinstance(n, ast.ClassDef) and n.name == "CampfireDialog")
        methods = {n.name: n for n in camp_cls.body if isinstance(n, ast.FunctionDef)}
        rew_src = ast.get_source_segment(camp_src, methods["_build_battle_reward_overlay"]) or ""
        self.assertIn("SQUAD VITALITY", rew_src)
        self.assertIn("Heal restores +", rew_src)

    def test_tabletop_map_shrine_preassignment_assets_and_tilt_shift_architecture(self) -> None:
        import ast
        from guild_crusade.engine.content import SHRINE_EVENTS
        from guild_crusade.engine.models import MapNode
        from guild_crusade.engine.world import enter_map_node, generate_region_map

        valid_shrine_ids = {ev.event_id for ev in SHRINE_EVENTS}

        # 1. Every Shrine node generated on a RegionMap has a valid pre-assigned shrine_event_id & persists
        reg = generate_region_map(continent_number=1, region_index=0, seed=4242)
        shrine_nodes = [n for n in reg.nodes.values() if n.kind == "shrine"]
        self.assertGreaterEqual(len(shrine_nodes), 1)
        for sn in shrine_nodes:
            self.assertIn(sn.shrine_event_id, valid_shrine_ids)
            rt = MapNode.from_dict(sn.to_dict())
            self.assertEqual(rt.shrine_event_id, sn.shrine_event_id)

        # 2. Landing on a pre-assigned Shrine node opens THAT exact Shrine archetype
        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        first_shrine = next(n for n in state.continent.region.nodes.values() if n.kind == "shrine" and n.col == 1)
        expected_eid = first_shrine.shrine_event_id
        self.assertIn(expected_eid, valid_shrine_ids)
        ok, _ = enter_map_node(state, first_shrine.node_id, cfg)
        self.assertTrue(ok)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer.get("kind"), "shrine")
        self.assertEqual(state.active_node_offer.get("event_id"), expected_eid)

        # 3. All 9 dedicated painted tabletop node icons exist in assets/emblems/
        emblems_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "assets" / "emblems"
        for fname in (
            "skirmish_pack.jpg",
            "skirmish_swarm.jpg",
            "skirmish_duo.jpg",
            "shrine_sunken_archive.jpg",
            "shrine_wandering_smith.jpg",
            "shrine_obsidian_obelisk.jpg",
            "shrine_merchant_caravan.jpg",
            "shrine_watchtower_cache.jpg",
            "shrine_echoing_vault.jpg",
        ):
            self.assertTrue((emblems_dir / fname).is_file(), f"Missing tabletop map icon: {fname}")

        # 4. Pure-QPainter tilt-shift, winding trails, 3-Hero miniature & march animation checks
        ui_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui"
        map_src = (ui_dir / "map_canvas.py").read_text(encoding="utf-8")
        map_tree = ast.parse(map_src, filename=str(ui_dir / "map_canvas.py"))
        self.assertNotIn("QGraphicsBlurEffect", map_src)
        self.assertNotIn("QGraphicsOpacityEffect", map_src)
        map_cls = next(n for n in map_tree.body if isinstance(n, ast.ClassDef) and n.name == "RegionMapCanvas")
        map_methods = {n.name for n in map_cls.body if isinstance(n, ast.FunctionDef)}
        for expected in (
            "set_viewport_window",
            "stop_animations",
            "_build_winding_trail",
            "_draw_tilt_shift_dof_overlay",
            "_draw_party_miniature",
            "_start_march_to",
            "_finish_march_now",
        ):
            self.assertIn(expected, map_methods)

        camp_src = (ui_dir / "campfire_dialog.py").read_text(encoding="utf-8")
        self.assertIn("on_camera_follow=self._on_map_camera_follow", camp_src)
        self.assertIn("self._sync_map_viewport_window", camp_src)
        self.assertIn("party_ids=list(st.citadel.active_party[:3])", camp_src)
        self.assertIn("self._map_canvas.stop_animations()", camp_src)

    def test_battle_debuff_snapshots_skill_callouts_and_showcase_debug(self) -> None:
        import ast
        from guild_crusade.engine.world import debug_launch_ultimates_debuffs_showcase
        from guild_crusade.engine.content import WAR_TONICS

        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        prev_tonics = list(state.continent.active_tonics)
        prev_awakened = list(state.citadel.awakened_skills)
        msg = debug_launch_ultimates_debuffs_showcase(state, cfg)
        self.assertIn("Showcase", msg)
        # Temporary showcase buffs must be cleanly restored after simulation
        self.assertEqual(state.continent.active_tonics, prev_tonics)
        self.assertEqual(state.citadel.awakened_skills, prev_awakened)

        offer = state.active_node_offer
        self.assertIsNotNone(offer)
        assert offer is not None
        self.assertEqual(offer.get("kind"), "skirmish")
        replay = offer.get("battle_replay")
        self.assertIsInstance(replay, dict)
        events = replay.get("events", [])
        self.assertGreater(len(events), 3)

        # Verify per-character snapshot fields for hoverable status badges
        first_ev = events[0]
        self.assertTrue(first_ev.get("heroes"))
        self.assertTrue(first_ev.get("enemies"))
        h0 = first_ev["heroes"][0]
        for key in ("atk", "defense", "crit", "dodge", "skill_name", "cooldown_left", "skill_cooldown", "taunt_rounds", "hex_rounds", "venom_dmg"):
            self.assertIn(key, h0, f"Hero snapshot missing {key}")
        e0 = first_ev["enemies"][0]
        for key in ("atk", "crit", "dodge", "marked_rounds", "guard_rounds", "weakened_rounds", "stunned_rounds", "venom_dmg"):
            self.assertIn(key, e0, f"Enemy snapshot missing {key}")

        # Verify Ultimate/Awakened/Enemy skill callout metadata is emitted
        skill_events = [ev for ev in events if ev.get("skill_name")]
        self.assertGreaterEqual(len(skill_events), 2)
        self.assertTrue(any(ev.get("skill_tier") == "awakened" for ev in skill_events))
        self.assertTrue(any(ev.get("skill_tier") in ("hero", "boss", "enemy") for ev in skill_events))

        # Verify hover accuracy fixes & Battle Arena UI hooks
        self.assertNotIn("0.1%", WAR_TONICS["sanctuary_ambrosia"].description)
        self.assertNotIn("0.1%", WAR_TONICS["imperial_reserve_flask"].description)

        ui_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui"
        arena_src = (ui_dir / "battle_arena.py").read_text(encoding="utf-8")
        arena_tree = ast.parse(arena_src, filename=str(ui_dir / "battle_arena.py"))
        self.assertNotIn("QGraphicsOpacityEffect", arena_src)
        self.assertNotIn("QGraphicsBlurEffect", arena_src)
        arena_cls = next(n for n in arena_tree.body if isinstance(n, ast.ClassDef) and n.name == "_BattleStageCanvas")
        arena_methods = {n.name for n in arena_cls.body if isinstance(n, ast.FunctionDef)}
        for expected in (
            "mouseMoveEvent",
            "leaveEvent",
            "_draw_status_badge",
            "_build_hero_hover_html",
            "_build_enemy_hover_html",
        ):
            self.assertIn(expected, arena_methods)
        self.assertIn("self._skill_callouts", arena_src)
        self.assertIn("Weakened", arena_src)

        # Verify all adef.<attr> and cdef.<attr> references match actual dataclass fields
        import dataclasses
        from guild_crusade.engine.content import EnemyArchetypeDef, GuildClassDef
        valid_adef_fields = {f.name for f in dataclasses.fields(EnemyArchetypeDef)}
        valid_cdef_fields = {f.name for f in dataclasses.fields(GuildClassDef)}
        for node in ast.walk(arena_tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id == "adef":
                    self.assertIn(node.attr, valid_adef_fields, f"Invalid EnemyArchetypeDef attribute: adef.{node.attr}")
                elif node.value.id == "cdef":
                    self.assertIn(node.attr, valid_cdef_fields, f"Invalid GuildClassDef attribute: cdef.{node.attr}")

        map_src = (ui_dir / "map_canvas.py").read_text(encoding="utf-8")
        self.assertIn("variable rewards", map_src)

        camp_src = (ui_dir / "campfire_dialog.py").read_text(encoding="utf-8")
        self.assertIn("_dbg_ultimates_debuffs_battle", camp_src)

    def test_phase1_relic_dismantle_banish_rarity_and_turn_pip_badges(self) -> None:
        from guild_crusade.engine.world import _generate_outpost_slots
        from guild_crusade.engine.content import relic_dismantle_payout

        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # 1. Skirmish & Boss Relic dismantle action works cleanly, grants rarity-scaled Insight + Salvage, and discovers Blueprint
        state.citadel.discovered_relics.clear()
        state.resources.insight = 0.0
        state.resources.salvage = 0.0
        target_rid = "aether_furnace"  # rare
        exp_ins, exp_sal = relic_dismantle_payout(target_rid, ascension=state.continent.ascension)
        state.active_node_offer = {
            "node_id": "n_1_0",
            "kind": "skirmish",
            "draft_relics": [target_rid],
            "spoils_choices": [],
            "skip_salvage_bonus": exp_sal,
        }
        ok, msg = resolve_node_choice(state, f"draft:{target_rid}:dismantle", cfg)
        self.assertTrue(ok, msg)
        self.assertEqual(int(state.resources.insight), exp_ins)
        self.assertEqual(int(state.resources.salvage), exp_sal)
        self.assertIn(target_rid, state.citadel.discovered_relics)
        self.assertNotIn(target_rid, state.continent.expedition_relics)

        # 2. Wheel Banish Seal Outpost frequency is rare (~9-15% per Outpost across 800 rolls, down from ~34%)
        state.continent.expedition_relics = ["whetstone_charm"]
        state.continent.wheel_banishes = 0
        banish_hits = 0
        trials = 800
        for s in range(trials):
            slots = _generate_outpost_slots(state, rng_seed=5000 + s * 17, discount=0.0, count=3)
            if any(sl.get("slot_type") == "banish" for sl in slots):
                banish_hits += 1
        rate = banish_hits / float(trials)
        self.assertGreaterEqual(rate, 0.05, f"Banish Seal too rare: {rate:.3f}")
        self.assertLessEqual(rate, 0.18, f"Banish Seal still too common: {rate:.3f}")

        # 3. UI verification: Skirmish & Boss Relic Dismantle cards wired + Turn-pip badges replace cramped 'r' suffix
        ui_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui"
        camp_src = (ui_dir / "campfire_dialog.py").read_text(encoding="utf-8")
        self.assertIn("DISMANTLE RELIC • KEEP BLUEPRINT", camp_src)
        self.assertIn("draft:{r_}:dismantle", camp_src)

        arena_src = (ui_dir / "battle_arena.py").read_text(encoding="utf-8")
        self.assertIn("rounds: int = 0", arena_src)
        self.assertIn("stacks: int = 0", arena_src)
        self.assertNotIn('f"{tr}r"', arena_src)
        self.assertNotIn('f"{hr}r"', arena_src)
        self.assertNotIn('f"{mr}r"', arena_src)

    def test_phase2_unified_loot_engine_pity_and_blessing_rebalance(self) -> None:
        from guild_crusade.engine.models import CitadelState
        from guild_crusade.engine.content import EXPEDITION_SCROLLS, REGION_BLESSINGS, WAR_TONICS
        from guild_crusade.engine.loot import (
            LootEntry,
            LootRollContext,
            LootTableDef,
            PITY_TRACKS,
            get_pity,
            roll_loot_table,
        )
        from guild_crusade.engine.world import (
            _apply_expedition_scroll,
            _build_convoy_offer,
            _build_shrine_offer,
            _consume_single_battle_tonics,
            roll_ultra_rare_heirloom,
        )

        # 1. All 14 Region Blessings & 4 Expedition Scrolls have painted JPEG art
        assets_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "assets"
        self.assertEqual(len(REGION_BLESSINGS), 14)
        for bid in REGION_BLESSINGS:
            self.assertTrue((assets_dir / "blessings" / f"{bid}.jpg").is_file(), f"Missing blessing art: {bid}")
        self.assertEqual(len(EXPEDITION_SCROLLS), 4)
        for sid, sdef in EXPEDITION_SCROLLS.items():
            self.assertTrue((assets_dir / "items" / f"{sdef.art_key}.jpg").is_file(), f"Missing scroll art: {sid}")

        # 2. Legacy heirloom_pity migrates seamlessly into pity_tracks["ultra_mythic"]
        legacy_cit = CitadelState.from_dict({"heirloom_pity": 9})
        self.assertAlmostEqual(legacy_cit.pity_tracks["ultra_mythic"], 50.0, places=1)
        rt_cit = CitadelState.from_dict(legacy_cit.to_dict())
        self.assertAlmostEqual(rt_cit.pity_tracks["ultra_mythic"], 50.0, places=1)

        # 3. Exclusive Mythic Elixirs persist across Skirmishes while standard 1-battle Tonics clear
        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        for ex_id in ("sanctuary_ambrosia", "imperial_reserve_flask", "warlords_blood_distillate"):
            self.assertTrue(WAR_TONICS[ex_id].persists_region)
        state.continent.active_tonics = ["whetstone_oil", "sanctuary_ambrosia"]
        _consume_single_battle_tonics(state)
        self.assertEqual(state.continent.active_tonics, ["sanctuary_ambrosia"])

        # 4. All 4 Expedition Scrolls resolve cleanly with real effects
        state.continent.expedition_relics = ["aether_furnace"]
        state.continent.hero_hp["vanguard"] = 10
        ok1, _ = _apply_expedition_scroll(state, "triage_field_kit")
        self.assertTrue(ok1)
        self.assertGreater(state.continent.hero_hp["vanguard"], 10)
        prev_rerolls = state.free_shop_rerolls
        ok2, _ = _apply_expedition_scroll(state, "cartographers_flare")
        self.assertTrue(ok2)
        self.assertEqual(state.free_shop_rerolls, prev_rerolls + 1)
        ok3, _ = _apply_expedition_scroll(state, "siege_barrage_scroll")
        self.assertTrue(ok3)
        ok4, _ = _apply_expedition_scroll(state, "relic_tempering_kit")
        self.assertTrue(ok4)
        self.assertEqual(state.continent.temp_relic_polish.get("aether_furnace"), 1)

        # 5. Monte Carlo: Shrine & Convoy slots strongly favor Region Blessings over War Tonics (>2.0 : 1)
        state.continent.active_tonics.clear()
        state.continent.active_region_blessings.clear()
        blessing_hits = 0
        tonic_hits = 0
        scroll_hits = 0
        for s in range(1, 1201):
            sh = _build_shrine_offer(state, "n_sh", rng_seed=30_000 + s, include_heirloom=False)
            for ch in sh["choices"]:
                sk = ch.get("slot_kind")
                if sk == "blessing":
                    blessing_hits += 1
                elif sk == "tonic" and ch.get("rarity") != "mythic":
                    tonic_hits += 1
                elif sk == "scroll":
                    scroll_hits += 1
            cv = _build_convoy_offer(state, "n_cv", "Convoy", rng_seed=40_000 + s, allow_contraband=False)
            for cr in cv["crates"][1:]:
                sk = cr.get("slot_kind")
                if sk == "blessing":
                    blessing_hits += 1
                elif sk == "tonic" and cr.get("rarity") != "mythic":
                    tonic_hits += 1
                elif sk == "scroll":
                    scroll_hits += 1
        self.assertGreater(blessing_hits, tonic_hits * 2.0, f"Blessings ({blessing_hits}) should strongly outnumber Tonics ({tonic_hits})")
        self.assertGreater(scroll_hits, 50, "Expedition Scrolls should appear meaningfully across Shrines & Convoys")

        # 6. Monte Carlo: Unified Ultra-Mythic Pity averages ~1 per 1.8–3.0 Continents with ZERO droughts >3 Continents
        drops = 0
        max_dry_continents = 0
        dry_run = 0
        sim_state = CampaignState()
        ensure_campaign_initialized(sim_state, cfg)
        for cont_idx in range(90):
            # Ensure unlockable pool stays non-empty for long Monte Carlo simulation
            sim_state.citadel.unlocked_weapons.clear()
            sim_state.citadel.awakened_skills.clear()
            got_this_cont = False
            # Typical Continent: 4 Region Bosses + 1 Continent Boss + 6 Shrines
            for r_i in range(4):
                if roll_ultra_rare_heirloom(sim_state, "boss", 70_000 + cont_idx * 97 + r_i):
                    drops += 1
                    got_this_cont = True
            for s_i in range(6):
                if roll_ultra_rare_heirloom(sim_state, "shrine", 80_000 + cont_idx * 131 + s_i):
                    drops += 1
                    got_this_cont = True
            if roll_ultra_rare_heirloom(sim_state, "continent_boss", 90_000 + cont_idx * 173):
                drops += 1
                got_this_cont = True
            if got_this_cont:
                dry_run = 0
            else:
                dry_run += 1
                max_dry_continents = max(max_dry_continents, dry_run)
        avg_conts_per_drop = 90.0 / max(1, drops)
        self.assertGreaterEqual(avg_conts_per_drop, 1.5, f"Ultra-Mythic too frequent: 1 per {avg_conts_per_drop:.2f} Continents")
        self.assertLessEqual(avg_conts_per_drop, 3.1, f"Ultra-Mythic too rare: 1 per {avg_conts_per_drop:.2f} Continents")
        self.assertLessEqual(max_dry_continents, 3, f"Ultra-Mythic drought exceeded 3 Continents: {max_dry_continents}")

        # 7. Declarative LootTableDef roller advances background pity cleanly
        import random
        tbl = LootTableDef(
            table_id="test.cavern",
            tier_weights={"common": 70.0, "rare": 30.0},
            entries=(
                LootEntry("e1", "fixed_bundle", "common", 1.0, ("delve",)),
                LootEntry("e2", "relic", "rare", 1.0, ("armory",)),
            ),
            pity_contributions={"hero_gear": 10.0, "ultra_mythic": 1.5},
        )
        t_cit = CitadelState()
        picked = roll_loot_table(tbl, LootRollContext(citadel=t_cit), random.Random(42), count=2)
        self.assertEqual(len(picked), 2)
        self.assertAlmostEqual(get_pity(t_cit, "hero_gear"), 10.0, places=2)
        self.assertAlmostEqual(get_pity(t_cit, "ultra_mythic"), 1.5, places=2)
        self.assertIn("hero_gear", PITY_TRACKS)

        # 8. Boss victory code NEVER sets a boss_bonus_tonic_id
        world_src = (Path(__file__).resolve().parents[1] / "guild_crusade" / "engine" / "world.py").read_text(encoding="utf-8")
        self.assertIn("boss_bonus_tonic_id: Optional[str] = None", world_src)

    def test_phase3_enemy_archetypes_alt_bosses_and_phase2_mechanics(self) -> None:
        from guild_crusade.engine.combat import build_encounter_enemies, run_auto_battle
        from guild_crusade.engine.models import TurnLedger
        from guild_crusade.engine.content import (
            BIOME_ALT_BOSS_TRAITS,
            BIOME_ENEMY_ROSTERS,
            BIOMES,
            ENEMY_ARCHETYPES,
        )

        # 1. All 12 Enemy Archetypes have painted JPEG portraits in assets/enemies/
        assets_dir = Path(__file__).resolve().parents[1] / "guild_crusade" / "assets"
        self.assertEqual(len(ENEMY_ARCHETYPES), 12)
        for aid in ENEMY_ARCHETYPES:
            self.assertTrue((assets_dir / "enemies" / f"{aid}.jpg").is_file(), f"Missing enemy portrait: {aid}")
        self.assertTrue((assets_dir / "emblems" / "node_elite.jpg").is_file())

        # 2. All 8 Biomes have Biome-Weighted Enemy Rosters and 2nd Alternate Boss Kits (16 total Boss kits)
        self.assertEqual(len(BIOME_ENEMY_ROSTERS), len(BIOMES))
        self.assertEqual(len(BIOME_ALT_BOSS_TRAITS), len(BIOMES))
        for b in BIOMES:
            twins = build_encounter_enemies("boss_twins", b.biome_id, b.boss_titles[0], 600, 30, 10, seed=42)
            self.assertEqual(len(twins), 2)
            self.assertNotEqual(twins[0]["trait_id"], twins[1]["trait_id"])

        # 3. Battle simulation exercises all 6 new enemy archetypes & emits their skills + new snapshot keys
        cfg = AddonConfig()
        state = CampaignState(banked_turns=5)
        ensure_campaign_initialized(state, cfg)
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 4

        new_archs = ("cinder_acolyte", "sapper_breaker", "war_drummer", "bone_colossus", "shadow_wraith", "blood_cultist")
        specs = []
        for idx, aid in enumerate(new_archs[:5]):
            adef = ENEMY_ARCHETYPES[aid]
            specs.append(
                {
                    "enemy_id": f"e_{idx}",
                    "name": adef.label,
                    "archetype": aid,
                    "row": adef.row,
                    "is_boss": False,
                    "biome_id": "ashen_steppe",
                    "portrait_category": "enemies",
                    "portrait_key": aid,
                    "hp": 140,
                    "max_hp": 140,
                    "atk": 18,
                    "defense": 5,
                    "crit": adef.crit,
                    "dodge": adef.dodge,
                    "aggro_weight": adef.aggro_weight,
                    "trait_id": aid,
                    "trait_name": adef.label,
                    "vfx": adef.vfx,
                    "shield": 0,
                }
            )
        rep = run_auto_battle(
            state, "New Archetype Test", False, "ashen_steppe", 140, 18, 5, TurnLedger(cards_reviewed=50), seed=777, enemies_spec=specs
        )
        evs = rep["events"]
        self.assertGreater(len(evs), 5)
        h0 = evs[0]["heroes"][0]
        for k in ("burn", "burn_dmg", "shattered", "shattered_rounds", "weakened", "weakened_rounds"):
            self.assertIn(k, h0)
        e0 = evs[0]["enemies"][0]
        for k in ("frenzied", "frenzy_rounds", "phase2"):
            self.assertIn(k, e0)

        # 4. All 8 Alternate Boss Kits + Phase II Shift run cleanly without exceptions
        phase2_seen = False
        for idx, b in enumerate(BIOMES):
            alt_id, alt_name, _ = BIOME_ALT_BOSS_TRAITS[b.biome_id]
            boss_spec = [
                {
                    "enemy_id": "e_0",
                    "name": b.boss_titles[0],
                    "archetype": "boss",
                    "row": "front",
                    "is_boss": True,
                    "biome_id": b.biome_id,
                    "portrait_category": "bosses",
                    "portrait_key": b.biome_id,
                    "hp": 320,
                    "max_hp": 420,
                    "atk": 22,
                    "defense": 6,
                    "crit": 0.14,
                    "dodge": 0.06,
                    "aggro_weight": 2.0,
                    "trait_id": alt_id,
                    "trait_name": alt_name,
                    "vfx": "enemy_strike",
                    "shield": 0,
                }
            ]
            brep = run_auto_battle(
                state, b.boss_titles[0], True, b.biome_id, 420, 22, 6, TurnLedger(cards_reviewed=50), seed=900 + idx, enemies_spec=boss_spec
            )
            self.assertGreater(len(brep["events"]), 2)
            if any("Phase II:" in str(ev.get("skill_name", "")) for ev in brep["events"]):
                phase2_seen = True
        self.assertTrue(phase2_seen, "Boss Phase II shift should trigger when Boss drops below 50% HP")


if __name__ == "__main__":
    unittest.main()
