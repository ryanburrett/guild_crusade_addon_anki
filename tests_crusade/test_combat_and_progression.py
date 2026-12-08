"""Unit tests for v2 Auto-Battle Engine, Guided Escalation, Mythic Heirlooms, and Debug Sandbox."""

from __future__ import annotations

import random
import unittest

from guild_crusade.engine.combat import build_encounter_enemies, run_auto_battle
from guild_crusade.engine.content import (
    BIOMES,
    CITADEL_DISTRICTS,
    CITADEL_EXCHANGE_RATE,
    ENEMY_ARCHETYPES,
    GREAT_WONDERS,
    GUILD_CLASSES,
    HERO_MAX_RANK,
    MAX_RELIC_FORGE_TIER,
    RELICS,
    aggregate_party_and_citadel_mods,
    compute_hero_combat_stats,
    compute_party_combat_rating,
    district_upgrade_cost,
    eternal_spire_cost,
    format_relic_live_tags,
    get_relic_stat_breakdown,
    hero_promotion_cost,
    summarize_expedition_relic_buffs,
)
from guild_crusade.engine.models import (
    AddonConfig,
    CampaignState,
    ResourceBundle,
    TurnLedger,
    normalize_config,
)
from guild_crusade.engine.world import (
    ascend_eternal_spire,
    debug_advance_stage,
    debug_launch_test_battle,
    ensure_campaign_initialized,
    enter_map_node,
    evaluate_next_continent_difficulty,
    exchange_citadel_resources,
    get_reachable_nodes,
    grant_ultra_rare_heirloom,
    roll_ultra_rare_heirloom,
    sync_hero_hp_map,
    temper_relic,
    toggle_party_member,
)


class TestCombatAndProgression(unittest.TestCase):
    def test_hero_stats_scale_with_rank_citadel_and_mythic_weapon(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)

        base_stats = compute_hero_combat_stats(state, "vanguard")
        self.assertGreater(base_stats["max_hp"], 100)
        self.assertGreater(base_stats["atk"], 10)
        self.assertGreater(base_stats["defense"], 5)

        state.citadel.class_ranks["vanguard"] = 5
        state.citadel.districts["hall_of_heroes"] = 4
        promoted_stats = compute_hero_combat_stats(state, "vanguard")
        self.assertGreater(promoted_stats["max_hp"], base_stats["max_hp"])
        self.assertGreater(promoted_stats["atk"], base_stats["atk"])

        state.citadel.unlocked_weapons.append("vanguard")
        mythic_stats = compute_hero_combat_stats(state, "vanguard")
        self.assertGreater(mythic_stats["max_hp"], promoted_stats["max_hp"])
        self.assertGreater(mythic_stats["atk"], promoted_stats["atk"])
        self.assertGreaterEqual(mythic_stats["crit"], promoted_stats["crit"])

    def test_auto_battle_victory_revives_downed_hero_at_25_percent(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Make archivist start at 1 HP so enemy can knock them out while the other 2 win
        state.continent.hero_hp["archivist"] = 1
        state.citadel.class_ranks["vanguard"] = 6
        state.citadel.class_ranks["cartographer"] = 6
        sync_hero_hp_map(state, full_heal=False)

        replay = run_auto_battle(
            state=state,
            enemy_name="Ashen Vanguard",
            is_boss=False,
            biome_id="ashen_steppe",
            enemy_hp=260,
            enemy_atk=22,
            enemy_def=4,
            ledger=TurnLedger(cards_reviewed=50),
            seed=4242,
        )
        self.assertTrue(replay["victory"])
        self.assertGreater(len(replay["events"]), 0)
        self.assertGreaterEqual(replay["rounds"], 1)
        self.assertEqual(len(replay["initial_heroes"]), 3)
        # Every surviving or revived hero has >= 1 HP after victory
        for cid in state.citadel.active_party:
            self.assertGreater(replay["final_hero_hp"][cid], 0)

    def test_auto_battle_triggers_awakened_skills_and_boss_traits(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        state.citadel.unlocked_weapons = list(state.citadel.active_party)
        state.citadel.awakened_skills = list(state.citadel.active_party)
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 4
        sync_hero_hp_map(state, full_heal=True)

        # Run against all 8 biome bosses to ensure zero exceptions across all 8 Boss Traits
        for idx, biome in enumerate(BIOMES):
            replay = run_auto_battle(
                state=state,
                enemy_name=biome.boss_titles[0],
                is_boss=True,
                biome_id=biome.biome_id,
                enemy_hp=420,
                enemy_atk=24,
                enemy_def=6,
                ledger=TurnLedger(cards_reviewed=50),
                seed=7000 + idx,
            )
            self.assertIn("events", replay)
            self.assertGreater(len(replay["events"]), 2)
            self.assertEqual(replay["biome_id"], biome.biome_id)
            self.assertEqual(replay["trait_name"], biome.boss_trait_name)
            first_ev = replay["events"][0]
            self.assertIn("vfx", first_ev)
            self.assertIn("pre_heroes", first_ev)
            self.assertIn("pre_enemy", first_ev)

    def test_relic_single_buff_clarity_and_summary_chips(self) -> None:
        for rdef in RELICS.values():
            if rdef.rarity in ("common", "uncommon"):
                self.assertEqual(len(rdef.effects), 1, f"{rdef.relic_id} should have exactly 1 buff")
                self.assertEqual(len(rdef.stat_tags), 1, f"{rdef.relic_id} should have 1 stat tag")
            elif rdef.rarity == "rare":
                self.assertEqual(len(rdef.stat_tags), 2, f"{rdef.relic_id} should have 2 stat tags")
            else:
                self.assertGreaterEqual(len(rdef.stat_tags), 2, f"{rdef.relic_id} should have 2+ stat tags")

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.continent.expedition_relics = ["whetstone_charm", "iron_pauldron", "merchant_seal"]
        chips = summarize_expedition_relic_buffs(state)
        texts = [t for t, _ in chips]
        self.assertTrue(any("+2 ATK" in t for t in texts))
        self.assertTrue(any("+2 DEF" in t for t in texts))
        self.assertTrue(any("+16% Gold" in t for t in texts))

        # Active War Tonics fold cleanly into combined expedition modifier chips
        state.continent.active_tonics = ["phoenix_ember_tonic", "boss_bane_elixir"]
        chips_with_tonics = summarize_expedition_relic_buffs(state)
        tonic_texts = [t for t, _ in chips_with_tonics]
        self.assertTrue(any("+6 ATK" in t for t in tonic_texts))
        self.assertTrue(any("+12% Boss DMG" in t for t in tonic_texts))
        self.assertTrue(any("1st KO Revive" in t for t in tonic_texts))

    def test_guided_escalation_between_continents(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Baseline fresh party moving from Continent 1 -> 2
        scale_base, note_base = evaluate_next_continent_difficulty(state, state.continent)
        self.assertGreater(scale_base, 0.85)
        self.assertTrue(len(note_base) > 10)

        # Heavily upgraded party should trigger upward Guided Escalation
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 8
        state.citadel.districts["hall_of_heroes"] = 6
        state.citadel.districts["relic_forge"] = 5
        rating_strong = compute_party_combat_rating(state)
        self.assertGreater(rating_strong, 600.0)

        scale_strong, note_strong = evaluate_next_continent_difficulty(state, state.continent)
        self.assertGreater(scale_strong, scale_base)
        self.assertTrue(len(note_strong) > 10)

        # Party that suffered multiple Region Resets gets a fair breathing-room reduction
        state.continent.resets_in_continent = 3
        scale_resets, _ = evaluate_next_continent_difficulty(state, state.continent)
        self.assertLess(scale_resets, scale_strong)

    def test_ultra_rare_mythic_heirloom_pity_and_uniqueness(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)

        # Simulate boss clears across ~3 continents (18 bosses); pity guarantees at least 1 find
        finds = []
        for i in range(18):
            found = roll_ultra_rare_heirloom(state, source="boss", rng_seed=1337 + i * 17)
            if found is not None:
                finds.append(found)
        self.assertGreaterEqual(len(finds), 1)
        self.assertLessEqual(len(finds), 5)

        # Granting repeatedly unlocks all 16 unique heirlooms (8 weapons + 8 awakenings), then returns None
        state2 = CampaignState()
        ensure_campaign_initialized(state2, cfg)
        unlocked = []
        for _ in range(20):
            res = grant_ultra_rare_heirloom(state2, rng=random.Random(99))
            if res is None:
                break
            unlocked.append((res["kind"], res["class_id"]))
        self.assertEqual(len(unlocked), len(GUILD_CLASSES) * 2)
        self.assertEqual(len(set(unlocked)), 16)
        self.assertIsNone(grant_ultra_rare_heirloom(state2))

    def test_debug_mode_config_and_sandbox_helpers(self) -> None:
        cfg_default = normalize_config({})
        self.assertFalse(cfg_default.debug_mode)
        cfg_dbg = normalize_config({"debug_mode": True})
        self.assertTrue(cfg_dbg.debug_mode)

        state = CampaignState()
        ensure_campaign_initialized(state, cfg_dbg)

        # Launch sandbox skirmish
        msg_sk = debug_launch_test_battle(state, cfg_dbg, is_boss=False, force_defeat=False)
        self.assertIn("Skirmish", msg_sk)
        self.assertIsNotNone(state.active_node_offer)

        # Force boss defeat triggers Region Checkpoint Reset
        msg_def = debug_launch_test_battle(state, cfg_dbg, is_boss=True, force_defeat=True)
        self.assertIn("Defeat", msg_def)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "region_defeat")

        # Advance whole continent triggers Guided Escalation & creates Continent 2
        assert state.continent is not None
        self.assertEqual(state.continent.number, 1)
        msg_adv = debug_advance_stage(state, cfg_dbg, whole_continent=True)
        self.assertIn("CONTINENT", msg_adv.upper())
        self.assertEqual(state.continent.number, 2)
        self.assertGreaterEqual(len(state.monuments), 1)
        self.assertNotEqual(state.continent.difficulty_eval_note, "")

    def test_multi_enemy_swarm_escorts_twins_and_aoe_events(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        state.citadel.active_party = ["vanguard", "archivist", "cartographer"]
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 3
        state.continent.expedition_relics = ["bloodfire_cleaver", "thornmail_sigil", "reapers_aegis"]
        sync_hero_hp_map(state, full_heal=True)

        # 5-Enemy Swarm
        swarm_specs = build_encounter_enemies("swarm", "ashen_steppe", "Cinder Swarm", 325, 37, 5, seed=123)
        self.assertEqual(len(swarm_specs), 5)
        rep_swarm = run_auto_battle(
            state, "Cinder Swarm", False, "ashen_steppe", 325, 37, 5,
            TurnLedger(cards_reviewed=50), seed=123, enemies_spec=swarm_specs, encounter_label="5-Enemy Swarm",
        )
        self.assertEqual(len(rep_swarm["initial_enemies"]), 5)
        self.assertTrue(len(rep_swarm["combat_summary"]) == 3)
        # Verify at least one simultaneous multi-target event (AoE skill or Bloodfire Cleaver) fired
        self.assertTrue(any(len(ev.get("targets", [])) >= 2 for ev in rep_swarm["events"]))
        # Verify events carry round numbers for the Action Log
        self.assertTrue(all(ev.get("round", 0) >= 1 for ev in rep_swarm["events"]))

        # Boss + 2 Escorts
        esc_specs = build_encounter_enemies("boss_escorts", "verdant_bastion", "Briarheart Ancient", 560, 48, 9, seed=77)
        self.assertEqual(len(esc_specs), 3)
        self.assertEqual(sum(1 for s in esc_specs if s["is_boss"]), 1)
        rep_esc = run_auto_battle(
            state, "Briarheart Ancient", True, "verdant_bastion", 560, 48, 9,
            TurnLedger(cards_reviewed=50), seed=77, enemies_spec=esc_specs, encounter_label="Boss + 2 Escorts",
        )
        self.assertEqual(len(rep_esc["initial_enemies"]), 3)

        # Twin Bosses
        twin_specs = build_encounter_enemies("boss_twins", "frostveil_tundra", "Glacier Sovereign", 560, 48, 9, seed=88)
        self.assertEqual(len(twin_specs), 2)
        self.assertEqual(sum(1 for s in twin_specs if s["is_boss"]), 2)
        rep_twins = run_auto_battle(
            state, "Glacier Sovereign", True, "frostveil_tundra", 560, 48, 9,
            TurnLedger(cards_reviewed=50), seed=88, enemies_spec=twin_specs, encounter_label="Twin Bosses",
        )
        self.assertEqual(len(rep_twins["initial_enemies"]), 2)
        # Glacial Ward fixed: should trigger frost chill boss trait on round 3+
        if rep_twins["rounds"] >= 3:
            self.assertTrue(any(ev.get("vfx") == "boss_chill" for ev in rep_twins["events"]))

    def test_sentinel_smart_heal_and_healing_fatigue(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        state.citadel.unlocked_classes.append("sentinel")
        state.citadel.active_party = ["vanguard", "sentinel", "cartographer"]
        state.citadel.class_ranks["sentinel"] = 2
        sync_hero_hp_map(state, full_heal=True)

        self.assertEqual(GUILD_CLASSES["sentinel"].skill_cooldown, 3)

        # Run a long fight so Sentinel casts Beacon Mend multiple times and never wastes it on Round 1
        boss_specs = build_encounter_enemies("boss_solo", "ironreach_peaks", "Anvil-Breaker Titan", 950, 40, 14, seed=55)
        rep = run_auto_battle(
            state, "Anvil-Breaker Titan", True, "ironreach_peaks", 950, 40, 14,
            TurnLedger(cards_reviewed=50), seed=55, enemies_spec=boss_specs,
        )
        heals = [ev for ev in rep["events"] if ev["kind"] == "heal" and ev["actor"] == "sentinel"]
        # Sentinel should never cast Beacon Mend on Round 1
        self.assertFalse(any(ev["round"] == 1 for ev in heals))
        if len(heals) >= 2:
            # Second cast should show Healing Fatigue percentage in log label
            self.assertIn("85%", heals[1]["label"])

    def test_bench_swap_preserves_wounded_hp_no_free_heal(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.citadel.unlocked_classes.append("alchemist")
        sync_hero_hp_map(state, full_heal=True)

        # Wound archivist to 17 HP, bench them, swap in alchemist, then swap archivist back
        state.continent.hero_hp["archivist"] = 17
        sync_hero_hp_map(state, full_heal=False)
        ok1, _ = toggle_party_member(state, "archivist")
        self.assertTrue(ok1)
        ok2, _ = toggle_party_member(state, "alchemist")
        self.assertTrue(ok2)
        self.assertEqual(state.continent.hero_hp["archivist"], 17)

        # Swap archivist back in — must still be at 17 HP (not 100%!)
        toggle_party_member(state, "alchemist")
        toggle_party_member(state, "archivist")
        self.assertEqual(state.continent.hero_hp["archivist"], 17)

    def test_mid_region_outpost_and_encounter_metadata_on_map(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        region = state.continent.region
        col4_kinds = [n.kind for n in region.nodes.values() if n.col == 4]
        self.assertIn("outpost", col4_kinds)
        skirmishes = [n for n in region.nodes.values() if n.kind == "skirmish"]
        self.assertTrue(all(n.encounter_style in ("pack", "swarm", "duo") for n in skirmishes))
        self.assertIn(region.boss_encounter_type, ("solo", "escorts", "twins"))
        self.assertGreaterEqual(len(ENEMY_ARCHETYPES), 6)

    def test_sandbox_multi_enemy_launchers(self) -> None:
        cfg = AddonConfig(debug_mode=True)
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        for style, is_boss, expected_n in (("swarm", False, 5), ("boss_escorts", True, 3), ("boss_twins", True, 2)):
            sync_hero_hp_map(state, full_heal=True)
            msg = debug_launch_test_battle(state, cfg, is_boss=is_boss, encounter_style=style)
            self.assertTrue(len(msg) > 5)
            assert state.active_node_offer is not None
            rep = state.active_node_offer["battle_replay"]
            self.assertEqual(len(rep["initial_enemies"]), expected_n)

    def test_no_unescaped_qt_mnemonic_ampersands_in_controls(self) -> None:
        import ast
        import pathlib
        import re

        targets = {"QPushButton", "addTab", "QAction", "QCheckBox", "QRadioButton"}
        root = pathlib.Path(__file__).resolve().parent.parent / "guild_crusade"
        bad: list[str] = []
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = (
                        node.func.id
                        if isinstance(node.func, ast.Name)
                        else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
                    )
                    if fn in targets:
                        for arg in node.args:
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                                # Single '&' (not part of '&&') renders an underlined space/char in Qt!
                                if re.search(r"(?<!&)&(?!&)", arg.value):
                                    bad.append(f"{path.name}:{node.lineno} {fn}({arg.value!r})")
        self.assertEqual(bad, [], f"Found unescaped Qt '&' mnemonics: {bad}")

    def test_relic_tempering_and_rebalanced_citadel_costs(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Verify Observatory, Relic Forge & Guildhall no longer bottleneck on Gold
        for did in ("observatory", "relic_forge", "guildhall"):
            self.assertNotIn("gold", CITADEL_DISTRICTS[did].base_cost)
        self.assertEqual(HERO_MAX_RANK, 25)

        # Equip & discover a combat relic, then temper it with Salvage + Grit + Gold + Insight
        state.continent.expedition_relics.append("aether_furnace")
        state.citadel.discovered_relics.append("aether_furnace")
        base_atk = compute_hero_combat_stats(state, "vanguard")["atk"]

        # Verify missing Gold/Insight blocks tempering cleanly
        state.resources = ResourceBundle(salvage=10000.0, grit=10000.0, gold=0.0, insight=0.0)
        ok_missing, msg_missing = temper_relic(state, "aether_furnace")
        self.assertFalse(ok_missing)
        self.assertIn("Gold", msg_missing)

        state.resources = ResourceBundle(salvage=10000.0, grit=10000.0, gold=20000.0, insight=10000.0)
        for expected_tier in range(1, MAX_RELIC_FORGE_TIER + 1):
            ok, msg = temper_relic(state, "aether_furnace")
            self.assertTrue(ok, msg)
            self.assertEqual(state.citadel.forged_relic_levels["aether_furnace"], expected_tier)
        # Cannot exceed MAX_RELIC_FORGE_TIER
        ok_over, _ = temper_relic(state, "aether_furnace")
        self.assertFalse(ok_over)
        tempered_atk = compute_hero_combat_stats(state, "vanguard")["atk"]
        self.assertGreater(tempered_atk, base_atk)

    def test_battle_speed_config_and_combat_records_roundtrip(self) -> None:
        self.assertEqual(normalize_config({}).battle_speed, 1.0)
        self.assertEqual(normalize_config({"battle_speed": 2.0}).battle_speed, 2.0)
        self.assertEqual(normalize_config({"battle_speed": 4.0}).battle_speed, 4.0)
        self.assertEqual(normalize_config({"battle_speed": 99}).battle_speed, 4.0)

        cfg = AddonConfig()
        state = CampaignState(banked_turns=2)
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        skirmish_node = next(n for n in get_reachable_nodes(state.continent.region) if n.kind == "skirmish")
        ok, _ = enter_map_node(state, skirmish_node.node_id, cfg)
        self.assertTrue(ok)
        self.assertGreaterEqual(
            state.combat_records["packs_cleared"] + state.combat_records["swarms_cleared"] + state.combat_records["duos_cleared"],
            1,
        )
        self.assertTrue(len(state.combat_records["hero_battles"]) >= 3)

        # Full dict serialization roundtrip preserves combat_records
        restored = CampaignState.from_dict(state.to_dict())
        self.assertEqual(restored.combat_records["packs_cleared"], state.combat_records["packs_cleared"])
        self.assertEqual(restored.combat_records["highest_crit"], state.combat_records["highest_crit"])

    def test_enemy_ai_brute_reactive_guard_and_solo_crushing_blow(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        sync_hero_hp_map(state, full_heal=True)

        # Solo Brute should NEVER waste turn guarding nobody; should unleash Crushing Blow!
        solo_brute = [
            {
                "enemy_id": "e_0", "name": "Lone Brute", "archetype": "brute", "row": "front",
                "is_boss": False, "biome_id": "ashen_steppe", "portrait_category": "enemies", "portrait_key": "brute",
                "hp": 320, "max_hp": 320, "atk": 25, "defense": 6, "crit": 0.05, "dodge": 0.0,
                "aggro_weight": 2.0, "trait_id": "brute", "trait_name": "Brute", "vfx": "enemy_strike", "shield": 0,
            }
        ]
        rep_solo = run_auto_battle(state, "Lone Brute", False, "ashen_steppe", 320, 25, 6, seed=10, enemies_spec=solo_brute)
        self.assertTrue(any("Crushing Blow" in ev["label"] for ev in rep_solo["events"]))
        self.assertFalse(any("intercepts to Guard" in ev["label"] for ev in rep_solo["events"]))

        # Brute + wounded ally should intercept to Guard immediately!
        pair = [
            solo_brute[0],
            {
                "enemy_id": "e_1", "name": "Hurt Shaman", "archetype": "hex_shaman", "row": "back",
                "is_boss": False, "biome_id": "ashen_steppe", "portrait_category": "enemies", "portrait_key": "hex_shaman",
                "hp": 60, "max_hp": 140, "atk": 18, "defense": 3, "crit": 0.05, "dodge": 0.0,
                "aggro_weight": 0.7, "trait_id": "hex_shaman", "trait_name": "Hex-Shaman", "vfx": "enemy_hex", "shield": 0,
            },
        ]
        rep_pair = run_auto_battle(state, "Brute & Shaman", False, "ashen_steppe", 320, 25, 6, seed=11, enemies_spec=pair)
        self.assertTrue(any("intercepts to Guard" in ev["label"] for ev in rep_pair["events"]))

    def test_enemy_ai_hex_shaman_cleanse_and_bog_hex_anti_heal(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        state.citadel.unlocked_classes.extend(["alchemist", "sentinel"])
        state.citadel.active_party = ["vanguard", "alchemist", "sentinel"]
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 2
        sync_hero_hp_map(state, full_heal=True)

        # High-HP Boss + Hex-Shaman vs Alchemist + Sentinel: verify Bog Hex (-20% Heal) or Mire Cleanse triggers!
        specs = [
            {
                "enemy_id": "e_0", "name": "Iron Titan", "archetype": "boss", "row": "front",
                "is_boss": True, "biome_id": "ironreach_peaks", "portrait_category": "bosses", "portrait_key": "ironreach_peaks",
                "hp": 800, "max_hp": 800, "atk": 32, "defense": 10, "crit": 0.10, "dodge": 0.0,
                "aggro_weight": 2.0, "trait_id": "molten_carapace", "trait_name": "Molten Carapace", "vfx": "enemy_strike", "shield": 120,
            },
            {
                "enemy_id": "e_1", "name": "Hex-Shaman", "archetype": "hex_shaman", "row": "back",
                "is_boss": False, "biome_id": "ironreach_peaks", "portrait_category": "enemies", "portrait_key": "hex_shaman",
                "hp": 420, "max_hp": 420, "atk": 24, "defense": 6, "crit": 0.08, "dodge": 0.0,
                "aggro_weight": 0.7, "trait_id": "hex_shaman", "trait_name": "Hex-Shaman", "vfx": "enemy_hex", "shield": 0,
            },
        ]
        rep = run_auto_battle(state, "Iron Titan", True, "ironreach_peaks", 800, 32, 10, seed=42, enemies_spec=specs)
        labels = [ev["label"] for ev in rep["events"]]
        self.assertTrue(any("Bog Hex" in l and "-20% Heal" in l for l in labels))
        # Verify Molten Carapace boss did NOT re-shield while still holding its opening shield
        for ev in rep["events"]:
            if "Molten Carapace" in ev["label"]:
                pre_boss = next(e for e in ev["pre_enemies"] if e["enemy_id"] == "e_0")
                self.assertEqual(pre_boss["shield"], 0)

    def test_enemy_ai_marksman_bodkin_raider_sunder_and_stalker_pounce(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        sync_hero_hp_map(state, full_heal=True)

        # Marksman + Raider vs Taunting Shielded Vanguard: Marksman must respect Taunt and fire Bodkin Shot; Raider must Sunder Shield!
        specs = [
            {
                "enemy_id": "e_0", "name": "Dusk Marksman", "archetype": "marksman", "row": "back",
                "is_boss": False, "biome_id": "ashen_steppe", "portrait_category": "enemies", "portrait_key": "marksman",
                "hp": 250, "max_hp": 250, "atk": 28, "defense": 3, "crit": 0.18, "dodge": 0.0,
                "aggro_weight": 0.7, "trait_id": "marksman", "trait_name": "Marksman", "vfx": "enemy_arrow", "shield": 0,
            },
            {
                "enemy_id": "e_1", "name": "Frontier Raider", "archetype": "raider", "row": "front",
                "is_boss": False, "biome_id": "ashen_steppe", "portrait_category": "enemies", "portrait_key": "raider",
                "hp": 250, "max_hp": 250, "atk": 26, "defense": 4, "crit": 0.08, "dodge": 0.0,
                "aggro_weight": 1.3, "trait_id": "raider", "trait_name": "Raider", "vfx": "enemy_strike", "shield": 0,
            },
        ]
        rep = run_auto_battle(state, "Ambush", False, "ashen_steppe", 250, 26, 4, seed=7, enemies_spec=specs)
        labels = [ev["label"] for ev in rep["events"]]
        self.assertTrue(any("Bodkin Shot" in l for l in labels))
        self.assertTrue(any("sunders the shield" in l for l in labels))

        # Stalker vs non-taunting squad with wounded Archivist (<40% HP): should trigger Blood-Scent pounce!
        state.citadel.unlocked_classes.append("alchemist")
        state.citadel.active_party = ["archivist", "cartographer", "alchemist"]
        sync_hero_hp_map(state, full_heal=True)
        state.continent.hero_hp["archivist"] = 20
        stalker_spec = [
            {
                "enemy_id": "e_0", "name": "Shadow Stalker", "archetype": "stalker", "row": "front",
                "is_boss": False, "biome_id": "ashen_steppe", "portrait_category": "enemies", "portrait_key": "stalker",
                "hp": 260, "max_hp": 260, "atk": 24, "defense": 3, "crit": 0.15, "dodge": 0.0,
                "aggro_weight": 1.0, "trait_id": "stalker", "trait_name": "Stalker", "vfx": "enemy_strike", "shield": 0,
            }
        ]
        rep_st = run_auto_battle(state, "Shadow Stalker", False, "ashen_steppe", 260, 24, 3, seed=3, enemies_spec=stalker_spec)
        self.assertTrue(any("Blood-Scent" in ev["label"] for ev in rep_st["events"]))

    def test_twin_boss_avenging_fury_triggers_when_first_twin_falls(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 4
        sync_hero_hp_map(state, full_heal=True)

        # Twin A has low HP so it falls early while Twin B is still alive -> Avenging Fury!
        twins = build_encounter_enemies("boss_twins", "ashen_steppe", "Cinderhorn Sovereign", 520, 40, 8, seed=19)
        twins[0]["hp"] = 35
        twins[1]["hp"] = 450
        twins[1]["max_hp"] = 450
        rep = run_auto_battle(state, "Twin Sovereigns", True, "ashen_steppe", 520, 40, 8, seed=19, enemies_spec=twins)
        self.assertTrue(any("Avenging Fury" in ev["label"] for ev in rep["events"]))
        fury_ev = next(ev for ev in rep["events"] if "Avenging Fury" in ev["label"])
        surv = next(e for e in fury_ev["enemies"] if e["enemy_id"] == "e_1")
        self.assertTrue(surv["enraged"])

    def test_two_stage_promotion_and_district_cost_curves(self) -> None:
        # Costs remain strictly increasing across all 24 Hero promotions and 24 Hall upgrades
        prev_g = 0
        cum_3_g = 0
        for r in range(1, HERO_MAX_RANK):
            c = hero_promotion_cost(r)
            self.assertGreater(c["gold"], prev_g)
            prev_g = c["gold"]
            cum_3_g += c["gold"] * 3
        # Rank 25 for 3 heroes must be realistically reachable (~1.03M G, far below old 7.17M G cliff)
        self.assertLess(cum_3_g, 1_200_000)

        prev_dg = 0
        for lv in range(1, CITADEL_DISTRICTS["hall_of_heroes"].max_level):
            dc = district_upgrade_cost("hall_of_heroes", lv)
            self.assertGreater(dc["gold"], prev_dg)
            prev_dg = dc["gold"]
        # Hall Lv24->25 step stays under 100k Gold (down from 527k Gold)
        self.assertLess(prev_dg, 100_000)

    def test_late_continent_difficulty_ceiling_prevents_runaway_wall(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 16
        for did in state.citadel.districts:
            state.citadel.districts[did] = 16
        state.continent.number = 11
        state.continent.difficulty_scale = 12.0
        state.continent.resets_in_continent = 3

        next_scale, _ = evaluate_next_continent_difficulty(state, state.continent)
        # Still advances at least +3%, but does NOT jump +15% blindly when already above power target
        self.assertGreaterEqual(next_scale, round(12.0 * 1.03, 3))
        self.assertLess(next_scale, round(12.0 * 1.15, 3))

    def test_eternal_spire_unlock_spend_modifiers_and_roundtrip(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)

        # Locked until all 4 Great Wonders are complete
        ok_locked, msg_locked = ascend_eternal_spire(state)
        self.assertFalse(ok_locked)
        self.assertIn("Great Wonders", msg_locked)

        # Complete all 4 Wonders and fund Tier 1
        state.citadel.completed_wonders = [w.wonder_id for w in GREAT_WONDERS]
        c0 = eternal_spire_cost(0)
        state.resources = ResourceBundle(
            gold=float(c0["gold"]),
            salvage=float(c0["salvage"]),
            grit=float(c0["grit"]),
            insight=float(c0["insight"]),
        )
        base_mods = aggregate_party_and_citadel_mods(state)
        ok, msg = ascend_eternal_spire(state)
        self.assertTrue(ok, msg)
        self.assertEqual(state.citadel.eternal_spire_tier, 1)

        after_mods = aggregate_party_and_citadel_mods(state)
        self.assertAlmostEqual(after_mods["party_atk"] - base_mods["party_atk"], 3.0)
        self.assertAlmostEqual(after_mods["max_hp_bonus"] - base_mods["max_hp_bonus"], 14.0)
        self.assertAlmostEqual(after_mods["gold_mult"] - base_mods["gold_mult"], 0.03)

        # Save / load round-trip preserves eternal_spire_tier
        restored = CampaignState.from_dict(state.to_dict())
        self.assertEqual(restored.citadel.eternal_spire_tier, 1)

    def test_v2_economy_sinks_difficulty_cap_and_citadel_exchange(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # 1. C1->C2 difficulty cap is 2.75x on clean sweep (and lower with resets)
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 12
        for did in state.citadel.districts:
            state.citadel.districts[did] = 10
        state.continent.number = 1
        state.continent.difficulty_scale = 1.0
        state.continent.resets_in_continent = 0
        c2_clean, _ = evaluate_next_continent_difficulty(state, state.continent)
        self.assertLessEqual(c2_clean, 2.75)

        state.continent.resets_in_continent = 2
        c2_reset, _ = evaluate_next_continent_difficulty(state, state.continent)
        self.assertLess(c2_reset, c2_clean)
        self.assertLessEqual(c2_reset, 2.20)

        # 2. Eternal Spire v2 ratios absorb Gold & Insight surpluses
        c0 = eternal_spire_cost(0)
        self.assertEqual(c0, {"gold": 7800, "salvage": 2700, "grit": 3200, "insight": 4600})

        # 3. Citadel Arcane Exchange (2.2:1) works & prevents round-trip arbitrage
        state.resources = ResourceBundle(gold=500.0, grit=0.0, insight=300.0, salvage=0.0)
        ok_bad, _ = exchange_citadel_resources(state, "salvage", "gold", 100)
        self.assertFalse(ok_bad)
        ok_same, _ = exchange_citadel_resources(state, "gold", "gold", 100)
        self.assertFalse(ok_same)

        ok_g, msg_g = exchange_citadel_resources(state, "gold", "salvage", 100)
        self.assertTrue(ok_g, msg_g)
        self.assertAlmostEqual(state.resources.gold, 500.0 - round(100 * CITADEL_EXCHANGE_RATE))
        self.assertAlmostEqual(state.resources.salvage, 100.0)

        ok_i, msg_i = exchange_citadel_resources(state, "insight", "grit", 100)
        self.assertTrue(ok_i, msg_i)
        self.assertAlmostEqual(state.resources.insight, 300.0 - round(100 * CITADEL_EXCHANGE_RATE))
        self.assertAlmostEqual(state.resources.grit, 100.0)

        # Insufficient balance rejected cleanly
        ok_low, _ = exchange_citadel_resources(state, "insight", "gold", 100)
        self.assertFalse(ok_low)

    def test_sentinel_beacon_mend_triggers_radiant_smite_and_insight_passive(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        self.assertGreaterEqual(GUILD_CLASSES["sentinel"].insight_mult, 0.12)
        state.citadel.unlocked_classes.append("sentinel")
        state.citadel.active_party = ["vanguard", "sentinel", "cartographer"]
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 4
        sync_hero_hp_map(state, full_heal=True)
        # Wound Vanguard so Sentinel casts Beacon Mend right away
        state.continent.hero_hp["vanguard"] = max(1, state.continent.hero_hp["vanguard"] // 2)

        rep = run_auto_battle(state, "Training Golem", False, "ashen_steppe", 700, 28, 6, seed=11)
        labels = [ev["label"] for ev in rep["events"]]
        self.assertTrue(any("Beacon Mend" in l for l in labels))
        self.assertTrue(any("Radiant Smite" in l for l in labels))

    def test_relic_stat_breakdown_and_live_tempered_tags(self) -> None:
        # Flat combat relic (Whetstone Charm +2 ATK) at T0 -> T1 and T5 (max)
        rows_t0 = get_relic_stat_breakdown("whetstone_charm", 0)
        self.assertEqual(len(rows_t0), 1)
        self.assertEqual(rows_t0[0]["base_str"], "+2")
        self.assertEqual(rows_t0[0]["cur_str"], "+2")
        self.assertEqual(rows_t0[0]["next_str"], "+2.3")
        self.assertEqual(rows_t0[0]["delta_str"], "+0.3")
        self.assertTrue(rows_t0[0]["has_fractional_flat"])

        rows_max = get_relic_stat_breakdown("whetstone_charm", MAX_RELIC_FORGE_TIER)
        self.assertEqual(rows_max[0]["cur_str"], "+3.5")
        self.assertIsNone(rows_max[0]["next_str"])

        # Negative shop discount + percentage yield (Gilded Vault Ledger at T2 = 1.30x)
        tags_vl = [t for t, _ in format_relic_live_tags("vault_ledger", 2)]
        self.assertIn("+41.6% Gold Yield", tags_vl)
        self.assertIn("-23.4% Outpost Prices", tags_vl)

        # Mythic Starforged Sextant collapses 4 identical yield multipliers cleanly at T4 (1.60x)
        tags_sx = [t for t, _ in format_relic_live_tags("starforged_sextant", 4)]
        self.assertIn("+9.6 Hero ATK", tags_sx)
        self.assertIn("+12.8% Crit Chance", tags_sx)
        self.assertIn("+40% All Yields", tags_sx)

    def test_defeat_protects_small_relic_packs_and_tiebreaks_by_forge_tier(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Pack of 2 Relics -> 100% protected on defeat (min 2 kept, 0 dismantled, baseline +45 I / +40 S)
        state.continent.expedition_relics = ["whetstone_charm", "brass_compass"]
        debug_launch_test_battle(state, cfg, is_boss=True, force_defeat=True)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "region_defeat")
        self.assertEqual(len(state.continent.expedition_relics), 2)
        self.assertEqual(state.active_node_offer["dismantled_relics"], [])
        self.assertEqual(state.active_node_offer["lessons_insight"], 45)
        self.assertEqual(state.active_node_offer["lessons_salvage"], 40)

        # Pack of 5 Relics -> keeps ceil(5/2) = 3; among 3 commons, higher Forge Temper Tier wins!
        state.active_node_offer = None
        state.continent.expedition_relics = [
            "whetstone_charm",   # common T0
            "iron_pauldron",     # common T4 -> kept over T0 commons!
            "starforged_sextant",  # mythic -> kept #1
            "aether_furnace",    # rare -> kept #2
            "brass_compass",     # common T0
        ]
        state.citadel.forged_relic_levels = {"iron_pauldron": 4, "whetstone_charm": 1}
        debug_launch_test_battle(state, cfg, is_boss=True, force_defeat=True)
        assert state.active_node_offer is not None
        self.assertEqual(
            state.continent.expedition_relics,
            ["starforged_sextant", "aether_furnace", "iron_pauldron"],
        )
        self.assertEqual(
            state.active_node_offer["dismantled_relics"],
            ["whetstone_charm", "brass_compass"],
        )
        # Dismantled relic's permanent Forge Tier stays untouched!
        self.assertEqual(state.citadel.forged_relic_levels["whetstone_charm"], 1)

    def test_continent_complete_report_retires_relics_and_preserves_forge(self) -> None:
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        state.continent.expedition_relics = ["aether_furnace", "whetstone_charm"]
        state.citadel.discovered_relics = ["aether_furnace", "whetstone_charm"]
        state.citadel.forged_relic_levels = {"aether_furnace": 3}
        state.continent.cards_in_continent = 1250

        debug_advance_stage(state, cfg, whole_continent=True)
        self.assertEqual(state.continent.number, 2)
        self.assertEqual(state.continent.expedition_relics, [])
        self.assertIsNotNone(state.active_node_offer)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "continent_complete")
        self.assertEqual(state.active_node_offer["prev_continent_number"], 1)
        self.assertEqual(state.active_node_offer["next_continent_number"], 2)
        self.assertEqual(state.active_node_offer["carry_relics"], ["aether_furnace", "whetstone_charm"])
        self.assertEqual(state.active_node_offer["cards_reviewed"], 1250)
        # Permanent Forge Temper Tier & Blueprints remain untouched!
        self.assertEqual(state.citadel.forged_relic_levels["aether_furnace"], 3)
        self.assertIn("aether_furnace", state.citadel.discovered_relics)

        # Must spin the Relic Carry Wheel before departing when carry_relics is non-empty!
        from guild_crusade.engine.world import resolve_node_choice
        ok_skip, _ = resolve_node_choice(state, "continue", cfg)
        self.assertFalse(ok_skip)

        ok_spin, msg_spin = resolve_node_choice(state, "spin_wheel", cfg)
        self.assertTrue(ok_spin, msg_spin)
        winner = state.active_node_offer["wheel_result_relic_id"]
        self.assertIn(winner, ("aether_furnace", "whetstone_charm"))

        ok, msg = resolve_node_choice(state, "continue", cfg)
        self.assertTrue(ok, msg)
        self.assertIsNone(state.active_node_offer)
        self.assertEqual(state.continent.expedition_relics, [winner])

    def test_outpost_three_mystery_slots_reroll_all_and_purchase_cap(self) -> None:
        from guild_crusade.engine.content import MAX_OUTPOST_PURCHASES
        from guild_crusade.engine.world import debug_preview_outpost, resolve_node_choice

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.resources.gold = 5000.0
        state.free_shop_rerolls = 0
        state.continent.expedition_relics = ["whetstone_charm", "iron_pauldron"]

        debug_preview_outpost(state, cfg)
        assert state.active_node_offer is not None
        self.assertEqual(len(state.active_node_offer["items"]), 3)
        self.assertEqual(state.active_node_offer["max_purchases"], MAX_OUTPOST_PURCHASES)

        # 1. First reroll costs 25G, refreshes ALL 3 slots, and escalates cost
        g0 = state.resources.gold
        ok1, _ = resolve_node_choice(state, "reroll", cfg)
        self.assertTrue(ok1)
        self.assertAlmostEqual(g0 - state.resources.gold, 25.0)
        self.assertEqual(len(state.active_node_offer["items"]), 3)
        c1 = state.active_node_offer["reroll_cost"]
        self.assertGreater(c1, 25)

        # 2. Buy slot 0 -> increments purchases_used to 1
        ok_b0, msg_b0 = resolve_node_choice(state, "buy_slot:0", cfg)
        self.assertTrue(ok_b0, msg_b0)
        self.assertTrue(state.active_node_offer["items"][0]["bought"])
        self.assertEqual(state.active_node_offer["purchases_used"], 1)

        # 3. Reroll with 1 purchase used -> refills ALL 3 slots (including slot 0!) & escalates cost
        g1 = state.resources.gold
        ok2, _ = resolve_node_choice(state, "reroll", cfg)
        self.assertTrue(ok2)
        self.assertAlmostEqual(g1 - state.resources.gold, float(c1))
        self.assertEqual(len(state.active_node_offer["items"]), 3)
        self.assertTrue(all(not it["bought"] for it in state.active_node_offer["items"]))
        c2 = state.active_node_offer["reroll_cost"]
        self.assertGreater(c2, c1)

        # 4. Buy 2 more items to reach the strict 3/3 Outpost purchase cap
        ok_b1, msg_b1 = resolve_node_choice(state, "buy_slot:0", cfg)
        self.assertTrue(ok_b1, msg_b1)
        ok_b2, msg_b2 = resolve_node_choice(state, "buy_slot:1", cfg)
        self.assertTrue(ok_b2, msg_b2)
        self.assertEqual(state.active_node_offer["purchases_used"], 3)

        # 5. Anti-farming: 4th buy AND reroll both rejected cleanly with Gold untouched!
        g2 = state.resources.gold
        ok_b3, msg_b3 = resolve_node_choice(state, "buy_slot:2", cfg)
        self.assertFalse(ok_b3)
        self.assertIn("purchase limit", msg_b3.lower())
        ok3, msg3 = resolve_node_choice(state, "reroll", cfg)
        self.assertFalse(ok3)
        self.assertIn("purchase limit", msg3.lower())
        self.assertAlmostEqual(state.resources.gold, g2)

    def test_region5_continent_boss_carries_chosen_owned_relic_to_next_continent(self) -> None:
        from guild_crusade.engine.world import resolve_node_choice

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # Place party at Region 5 (index 4) with 3 owned Relics and strong stats to beat Region 5 Boss
        state.continent.region_index = 4
        for cid in state.citadel.active_party:
            state.citadel.class_ranks[cid] = 10
        state.continent.expedition_relics = ["whetstone_charm", "aether_furnace", "brass_compass"]
        state.citadel.discovered_relics = list(state.continent.expedition_relics)
        state.citadel.forged_relic_levels = {"aether_furnace": 2}
        # Give 2 Banish Seals so we can banish the other 2 Relics and guarantee aether_furnace on the Wheel!
        state.continent.wheel_banishes = 2
        sync_hero_hp_map(state, full_heal=True)

        debug_launch_test_battle(state, cfg, is_boss=True, force_defeat=False)
        # Unified 1-step flow: Region 5 Boss victory goes straight to full-screen continent_complete Wheel!
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "continent_complete")
        self.assertIsNotNone(state.active_node_offer.get("battle_replay"))
        self.assertEqual(state.continent.number, 2)
        self.assertEqual(state.continent.expedition_relics, [])
        self.assertEqual(state.active_node_offer["banish_seals"], 2)
        self.assertEqual(
            set(state.active_node_offer["carry_relics"]),
            {"whetstone_charm", "aether_furnace", "brass_compass"},
        )

        # Cannot depart before spinning, and cannot banish all 3 (must keep >= 1!)
        ok_skip, _ = resolve_node_choice(state, "continue", cfg)
        self.assertFalse(ok_skip)
        self.assertTrue(resolve_node_choice(state, "toggle_banish:whetstone_charm", cfg)[0])
        self.assertTrue(resolve_node_choice(state, "toggle_banish:brass_compass", cfg)[0])
        self.assertFalse(resolve_node_choice(state, "toggle_banish:aether_furnace", cfg)[0])

        # Spin Wheel -> guaranteed to land on aether_furnace, then continue equips it onto Continent 2!
        ok_sp, msg_sp = resolve_node_choice(state, "spin_wheel", cfg)
        self.assertTrue(ok_sp, msg_sp)
        self.assertEqual(state.active_node_offer["wheel_result_relic_id"], "aether_furnace")
        # Anti-save-scum: cannot re-spin or toggle banishes after spin!
        self.assertFalse(resolve_node_choice(state, "spin_wheel", cfg)[0])
        self.assertFalse(resolve_node_choice(state, "toggle_banish:whetstone_charm", cfg)[0])

        ok_c, msg_c = resolve_node_choice(state, "continue", cfg)
        self.assertTrue(ok_c, msg_c)
        self.assertIsNone(state.active_node_offer)
        self.assertEqual(state.continent.expedition_relics, ["aether_furnace"])
        self.assertEqual(state.citadel.forged_relic_levels["aether_furnace"], 2)

    def test_six_relic_pack_cap_swap_and_dismantle_across_all_sources(self) -> None:
        from guild_crusade.engine.content import (
            MAX_EXPEDITION_RELICS,
            SHRINE_EVENTS,
            relic_dismantle_payout,
        )
        from guild_crusade.engine.world import debug_grant_sample_relics, resolve_node_choice

        self.assertEqual(MAX_EXPEDITION_RELICS, 6)
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None

        # 1. Sandbox sample helper fills pack cleanly to 6/6
        debug_grant_sample_relics(state, cfg)
        self.assertEqual(len(state.continent.expedition_relics), 6)
        old_slot0 = state.continent.expedition_relics[0]
        state.citadel.forged_relic_levels[old_slot0] = 3
        unowned = [r for r in RELICS if r not in state.continent.expedition_relics]
        inc_outpost, inc_skirmish, inc_boss = unowned[0], unowned[1], unowned[2]

        # 2. Outpost at 6/6: bare buy rejected (Gold untouched), buy:replace swaps in-place + awards dismantle loot
        state.resources.gold = 500.0
        ins0, sal0 = state.resources.insight, state.resources.salvage
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "outpost",
            "title": "Test Outpost",
            "items": [{"relic_id": inc_outpost, "price_gold": 80, "bought": False}],
            "reroll_cost": 25,
            "reroll_count": 0,
            "rest_cost": 35,
            "rest_heal_pct": 45,
            "rested": False,
        }
        ok_bare, _ = resolve_node_choice(state, f"buy:{inc_outpost}", cfg)
        self.assertFalse(ok_bare)
        self.assertAlmostEqual(state.resources.gold, 500.0)

        ok_swap, _ = resolve_node_choice(state, f"buy:{inc_outpost}:replace:{old_slot0}", cfg)
        self.assertTrue(ok_swap)
        self.assertAlmostEqual(state.resources.gold, 420.0)
        self.assertEqual(len(state.continent.expedition_relics), 6)
        self.assertEqual(state.continent.expedition_relics[0], inc_outpost)
        self.assertNotIn(old_slot0, state.continent.expedition_relics)
        self.assertIn(inc_outpost, state.citadel.discovered_relics)
        self.assertEqual(state.citadel.forged_relic_levels[old_slot0], 3)
        exp_i0, exp_s0 = relic_dismantle_payout(old_slot0)
        self.assertAlmostEqual(state.resources.insight, ins0 + exp_i0)
        self.assertAlmostEqual(state.resources.salvage, sal0 + exp_s0)

        # 3. Skirmish at 6/6: bare draft rejected, draft:dismantle keeps 6 pack + unlocks Forge BP + awards loot
        ins1, sal1 = state.resources.insight, state.resources.salvage
        pack_before = list(state.continent.expedition_relics)
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "skirmish",
            "title": "Test Skirmish",
            "draft_relics": [inc_skirmish],
            "spoils_choices": [],
        }
        ok_sk_bare, _ = resolve_node_choice(state, f"draft:{inc_skirmish}", cfg)
        self.assertFalse(ok_sk_bare)
        self.assertIsNotNone(state.active_node_offer)

        ok_sk_dism, _ = resolve_node_choice(state, f"draft:{inc_skirmish}:dismantle", cfg)
        self.assertTrue(ok_sk_dism)
        self.assertIsNone(state.active_node_offer)
        self.assertEqual(state.continent.expedition_relics, pack_before)
        self.assertIn(inc_skirmish, state.citadel.discovered_relics)
        exp_i1, exp_s1 = relic_dismantle_payout(inc_skirmish)
        self.assertAlmostEqual(state.resources.insight, ins1 + exp_i1)
        self.assertAlmostEqual(state.resources.salvage, sal1 + exp_s1)

        # 4. Boss Victory (Region 1) at 6/6: bare draft rejected, draft:replace swaps & advances to Region 2
        old_slot1 = state.continent.expedition_relics[1]
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "boss_victory",
            "title": "Region Boss Slain",
            "draft_relics": [inc_boss],
        }
        ok_b_bare, _ = resolve_node_choice(state, f"draft:{inc_boss}", cfg)
        self.assertFalse(ok_b_bare)
        ok_b_swap, _ = resolve_node_choice(state, f"draft:{inc_boss}:replace:{old_slot1}", cfg)
        self.assertTrue(ok_b_swap)
        self.assertIsNone(state.active_node_offer)
        self.assertEqual(state.continent.region_index, 1)
        self.assertEqual(len(state.continent.expedition_relics), 6)
        self.assertEqual(state.continent.expedition_relics[1], inc_boss)

        # 5. Shrine Relic at 6/6 transitions cleanly into kind == 'relic_swap' and resolves via replace/dismantle
        relic_event = next(e for e in SHRINE_EVENTS if any(c.grant_relic_rarity for c in e.choices))
        relic_choice = next(c for c in relic_event.choices if c.grant_relic_rarity)
        state.resources.gold = 500.0
        state.resources.grit = 500.0
        state.resources.insight = 500.0
        state.resources.salvage = 500.0
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "shrine",
            "event_id": relic_event.event_id,
            "title": relic_event.title,
        }
        ok_sh, _ = resolve_node_choice(state, relic_choice.choice_id, cfg)
        self.assertTrue(ok_sh)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_swap")
        shrine_rid = state.active_node_offer["incoming_relic_id"]
        self.assertIn(shrine_rid, state.citadel.discovered_relics)

        ins2, sal2 = state.resources.insight, state.resources.salvage
        old_slot2 = state.continent.expedition_relics[2]
        ok_sh_swap, _ = resolve_node_choice(state, f"replace:{old_slot2}", cfg)
        self.assertTrue(ok_sh_swap)
        self.assertIsNone(state.active_node_offer)
        self.assertEqual(len(state.continent.expedition_relics), 6)
        self.assertEqual(state.continent.expedition_relics[2], shrine_rid)
        exp_i2, exp_s2 = relic_dismantle_payout(old_slot2)
        self.assertAlmostEqual(state.resources.insight, ins2 + exp_i2)
        self.assertAlmostEqual(state.resources.salvage, sal2 + exp_s2)

    def test_outpost_tonics_blessings_caravan_and_forgemaster_lifecycles(self) -> None:
        from guild_crusade.engine.content import (
            MAX_ACTIVE_REGION_BLESSINGS,
            MAX_ACTIVE_TONICS,
            aggregate_party_and_citadel_mods,
        )
        from guild_crusade.engine.world import (
            _generate_outpost_slots,
            debug_advance_stage,
            resolve_node_choice,
        )

        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.resources.gold = 3000.0

        # 1. Forgemaster NEVER rolls when player holds 0 equipped Relics
        for seed in range(1, 35):
            rolled = _generate_outpost_slots(state, rng_seed=seed * 97, discount=0.0, count=3)
            self.assertEqual(len(rolled), 3)
            self.assertTrue(all(s["slot_type"] != "forgemaster" for s in rolled))

        # 2. With equipped Relics, Forgemaster ONLY targets currently equipped Relics
        state.continent.expedition_relics = ["whetstone_charm", "aether_furnace"]
        saw_forge = False
        for seed in range(1, 60):
            rolled = _generate_outpost_slots(state, rng_seed=seed * 131, discount=0.0, count=3)
            for s in rolled:
                if s["slot_type"] == "forgemaster":
                    saw_forge = True
                    self.assertTrue(set(s["target_relic_ids"]).issubset({"whetstone_charm", "aether_furnace"}))
        self.assertTrue(saw_forge)

        # 3. Buy Caravan, Forgemaster Polish, 3 Tonics (2/2 cap replaces oldest), and 3 Blessings (2/2 cap replaces oldest)
        atk_before = aggregate_party_and_citadel_mods(state)["party_atk"]
        sal_before = state.resources.salvage
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "outpost",
            "title": "Specialty Test Outpost",
            "purchases_used": 0,
            "max_purchases": 10,
            "reroll_cost": 25,
            "reroll_count": 0,
            "items": [
                {
                    "slot_type": "caravan",
                    "trade_id": "salvage_wagon",
                    "name": "Relic Salvage Cache",
                    "rarity": "uncommon",
                    "rewards": {"salvage": 85},
                    "stat_tags": ["+85 Salvage"],
                    "price_gold": 160,
                    "bought": False,
                },
                {
                    "slot_type": "forgemaster",
                    "polish_id": "masterwork_burnish",
                    "name": "Masterwork Polish (+2 Temp Tiers)",
                    "rarity": "rare",
                    "tier_bonus": 2,
                    "target_all": False,
                    "target_relic_ids": ["aether_furnace"],
                    "price_gold": 195,
                    "bought": False,
                },
                {
                    "slot_type": "tonic",
                    "effect_id": "ironbark_draught",
                    "name": "Ironbark Draught",
                    "rarity": "common",
                    "price_gold": 45,
                    "bought": False,
                },
                {
                    "slot_type": "tonic",
                    "effect_id": "sparkpowder_flask",
                    "name": "Sparkpowder Flask",
                    "rarity": "uncommon",
                    "price_gold": 80,
                    "bought": False,
                },
                {
                    "slot_type": "tonic",
                    "effect_id": "phoenix_ember_tonic",
                    "name": "Phoenix Ember Tonic",
                    "rarity": "mythic",
                    "price_gold": 165,
                    "bought": False,
                },
                {
                    "slot_type": "blessing",
                    "effect_id": "sharpened_banner",
                    "name": "Sharpened Banner",
                    "rarity": "common",
                    "price_gold": 75,
                    "bought": False,
                },
                {
                    "slot_type": "blessing",
                    "effect_id": "bounty_charter",
                    "name": "Bounty Charter",
                    "rarity": "rare",
                    "price_gold": 165,
                    "bought": False,
                },
                {
                    "slot_type": "blessing",
                    "effect_id": "vanguard_oath",
                    "name": "Vanguard Oath",
                    "rarity": "rare",
                    "price_gold": 165,
                    "bought": False,
                },
            ],
        }

        for idx in range(8):
            ok_i, msg_i = resolve_node_choice(state, f"buy_slot:{idx}", cfg)
            self.assertTrue(ok_i, f"slot {idx} failed: {msg_i}")

        # Caravan payout + Forgemaster temporary polish (permanent Forge Tier remains 0!)
        self.assertAlmostEqual(state.resources.salvage, sal_before + 85.0)
        self.assertEqual(state.continent.temp_relic_polish.get("aether_furnace"), 2)
        self.assertEqual(state.citadel.forged_relic_levels.get("aether_furnace", 0), 0)

        # Strict 2/2 cap on both Tonics & Region Blessings (oldest replaced cleanly)
        self.assertEqual(len(state.continent.active_tonics), MAX_ACTIVE_TONICS)
        self.assertEqual(state.continent.active_tonics, ["sparkpowder_flask", "phoenix_ember_tonic"])
        self.assertEqual(len(state.continent.active_region_blessings), MAX_ACTIVE_REGION_BLESSINGS)
        self.assertEqual(state.continent.active_region_blessings, ["bounty_charter", "vanguard_oath"])

        # Both Temp Polish (+2 tiers on Aether Furnace = +1.5 ATK) and Vanguard Oath (+3 ATK) apply live!
        atk_after = aggregate_party_and_citadel_mods(state)["party_atk"]
        self.assertGreaterEqual(atk_after, atk_before + 4.4)

        # Roundtrip persistence of active_tonics, active_region_blessings & temp_relic_polish
        rt = CampaignState.from_dict(state.to_dict())
        assert rt.continent is not None
        self.assertEqual(rt.continent.active_tonics, ["sparkpowder_flask", "phoenix_ember_tonic"])
        self.assertEqual(rt.continent.active_region_blessings, ["bounty_charter", "vanguard_oath"])
        self.assertEqual(rt.continent.temp_relic_polish, {"aether_furnace": 2})

        # 4. Combat triggers Sparkpowder Round-1 skills + Phoenix Ember 25% HP save, and consumes Tonics after 1 fight!
        state.active_node_offer = None
        state.continent.hero_hp["archivist"] = 1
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
        self.assertEqual(replay["tonics_used"], ["Sparkpowder Flask", "Phoenix Ember Tonic"])
        self.assertEqual([t["id"] for t in replay["active_tonics_info"]], ["sparkpowder_flask", "phoenix_ember_tonic"])
        self.assertEqual([b["id"] for b in replay["active_blessings_info"]], ["bounty_charter", "vanguard_oath"])
        self.assertEqual([r["relic_id"] for r in replay["equipped_relics_info"]], ["whetstone_charm", "aether_furnace"])
        self.assertEqual(replay["equipped_relics_info"][1]["temp_polish"], 2)

        from guild_crusade.engine.content import build_relic_tooltip_html
        tip = build_relic_tooltip_html("aether_furnace", tier=2, temp_polish=1, is_equipped=True, compact_footer=True)
        self.assertIn("Forge Lv 2/5 + 1 Temp Polish", tip)
        self.assertIn("Rare Relic", tip)
        tip0 = build_relic_tooltip_html("whetstone_charm", tier=0, compact_footer=True)
        self.assertIn("Forge Lv 0/5 (Base)", tip0)
        r1_hero_skills = [e for e in replay["events"] if e["round"] == 1 and e["kind"] in ("skill", "heal")]
        self.assertGreaterEqual(len(r1_hero_skills), 2)
        self.assertTrue(any("Phoenix Ember Tonic" in e["label"] for e in replay["events"]))

        # Sandbox skirmish consumes active_tonics automatically
        debug_launch_test_battle(state, cfg, is_boss=False, encounter_style="pack")
        self.assertEqual(state.continent.active_tonics, [])

        # 5. Advancing to next Region clears Region Blessings, while Temp Polish persists for the Continent!
        debug_advance_stage(state, cfg, whole_continent=False)
        self.assertEqual(state.continent.active_region_blessings, [])
        self.assertEqual(state.continent.temp_relic_polish.get("aether_furnace"), 2)

        # 6. Advancing to next Continent clears Temp Polish cleanly!
        debug_advance_stage(state, cfg, whole_continent=True)
        self.assertEqual(state.continent.temp_relic_polish, {})

        # 7. Sandbox Showcase & Relic Swap Debug helpers work cleanly in 1 click
        from guild_crusade.engine.world import debug_preview_outpost_showcase, debug_trigger_relic_swap

        debug_preview_outpost_showcase(state, cfg, mode="tonics_blessings")
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "outpost")
        self.assertEqual([it["slot_type"] for it in state.active_node_offer["items"]], ["tonic", "tonic", "blessing"])

        debug_preview_outpost_showcase(state, cfg, mode="caravan_polish")
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "outpost")
        self.assertEqual([it["slot_type"] for it in state.active_node_offer["items"]], ["forgemaster", "forgemaster", "caravan"])

        debug_trigger_relic_swap(state, cfg)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_swap")
        self.assertEqual(len(state.continent.expedition_relics), 6)
        self.assertNotIn(state.active_node_offer["incoming_relic_id"], state.continent.expedition_relics)

    def test_continent_wheel_banishes_outpost_cap_and_unused_refund(self) -> None:
        from guild_crusade.engine.content import (
            MAX_WHEEL_BANISHES,
            WHEEL_BANISH_REFUND_INSIGHT,
            WHEEL_BANISH_REFUND_SALVAGE,
        )
        from guild_crusade.engine.world import (
            _generate_outpost_slots,
            debug_advance_stage,
            resolve_node_choice,
        )

        self.assertEqual(MAX_WHEEL_BANISHES, 2)
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.resources.gold = 2000.0
        state.continent.expedition_relics = ["whetstone_charm", "aether_furnace", "brass_compass"]

        # 1. Banish Seals appear in Outpost rolls when < 2/2, and NEVER roll once at 2/2!
        saw_banish = False
        for s in range(1, 60):
            rolled = _generate_outpost_slots(state, rng_seed=s * 173, discount=0.0, count=3)
            if any(x["slot_type"] == "banish" for x in rolled):
                saw_banish = True
                break
        self.assertTrue(saw_banish)

        # Buy 2 Banish Seals via Outpost offer -> 2/2 cap reached; 3rd buy rejected & Outpost stops rolling banish!
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "outpost",
            "title": "Banish Shop",
            "purchases_used": 0,
            "max_purchases": 3,
            "reroll_cost": 25,
            "reroll_count": 0,
            "items": [
                {"slot_type": "banish", "banish_id": "wheel_banish_seal", "name": "Wheel Banish Seal", "rarity": "rare", "price_gold": 155, "bought": False},
                {"slot_type": "banish", "banish_id": "wheel_banish_seal", "name": "Wheel Banish Seal", "rarity": "rare", "price_gold": 155, "bought": False},
                {"slot_type": "banish", "banish_id": "wheel_banish_seal", "name": "Wheel Banish Seal", "rarity": "rare", "price_gold": 155, "bought": False},
            ],
        }
        self.assertTrue(resolve_node_choice(state, "buy_slot:0", cfg)[0])
        self.assertTrue(resolve_node_choice(state, "buy_slot:1", cfg)[0])
        self.assertEqual(state.continent.wheel_banishes, 2)
        self.assertFalse(resolve_node_choice(state, "buy_slot:2", cfg)[0])

        for s in range(1, 60):
            rolled = _generate_outpost_slots(state, rng_seed=s * 211, discount=0.0, count=3)
            self.assertTrue(all(x["slot_type"] != "banish" for x in rolled))

        # Roundtrip persistence of wheel_banishes
        rt = CampaignState.from_dict(state.to_dict())
        assert rt.continent is not None
        self.assertEqual(rt.continent.wheel_banishes, 2)

        # 2. Complete Continent with 2 Banish Seals, use only 1 -> unused 1 Seal refunds +35I / +30S on spin!
        debug_advance_stage(state, cfg, whole_continent=True)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["banish_seals"], 2)
        # New Continent resets wheel_banishes to 0
        self.assertEqual(state.continent.wheel_banishes, 0)

        # Toggle banish on and off cleanly
        self.assertTrue(resolve_node_choice(state, "toggle_banish:whetstone_charm", cfg)[0])
        self.assertEqual(state.active_node_offer["banished_relics"], ["whetstone_charm"])
        self.assertTrue(resolve_node_choice(state, "toggle_banish:whetstone_charm", cfg)[0])
        self.assertEqual(state.active_node_offer["banished_relics"], [])
        self.assertTrue(resolve_node_choice(state, "toggle_banish:brass_compass", cfg)[0])

        ins0, sal0 = state.resources.insight, state.resources.salvage
        ok_sp, _ = resolve_node_choice(state, "spin_wheel", cfg)
        self.assertTrue(ok_sp)
        winner = state.active_node_offer["wheel_result_relic_id"]
        self.assertIn(winner, ("whetstone_charm", "aether_furnace"))
        self.assertNotEqual(winner, "brass_compass")
        self.assertAlmostEqual(state.resources.insight, ins0 + WHEEL_BANISH_REFUND_INSIGHT)
        self.assertAlmostEqual(state.resources.salvage, sal0 + WHEEL_BANISH_REFUND_SALVAGE)

        ok_go, _ = resolve_node_choice(state, "continue", cfg)
        self.assertTrue(ok_go)
        self.assertEqual(state.continent.expedition_relics, [winner])

    def test_sealed_relic_crate_party_swap_and_unified_rarity_design(self) -> None:
        import ast
        from pathlib import Path

        from guild_crusade.engine.content import RARITY_COLORS, RELICS, SHRINE_EVENTS
        from guild_crusade.engine.world import (
            debug_grant_sample_relics,
            debug_trigger_relic_crate,
            reorder_party_member,
            resolve_node_choice,
            swap_party_member,
            unlock_guild_class,
        )

        # 1. Canonical 5-tier rarity palette with Ultra-Mythic red/orange and Mythic purple
        self.assertEqual(RARITY_COLORS["common"], "#CBD5E1")
        self.assertEqual(RARITY_COLORS["uncommon"], "#6BBF7A")
        self.assertEqual(RARITY_COLORS["rare"], "#56D4E0")
        self.assertEqual(RARITY_COLORS["mythic"], "#C084FC")
        self.assertEqual(RARITY_COLORS["ultra_mythic"], "#FF5A36")

        # 2. Sealed Relic Crate base cost balanced to 135G (no misleading "Free Rare Relic" label)
        caravan = next(e for e in SHRINE_EVENTS if e.event_id == "merchant_caravan")
        crate_choice = next(c for c in caravan.choices if c.choice_id == "buy_crate")
        self.assertEqual(crate_choice.cost.get("gold"), 135)
        self.assertFalse(any("Free" in t for t in crate_choice.stat_tags))

        # 3. Shrine Sealed Relic Crate (<6 pack) grants immediately & emits kind == "relic_crate" with spin pool
        cfg = AddonConfig()
        state = CampaignState()
        ensure_campaign_initialized(state, cfg)
        assert state.continent is not None
        state.resources.gold = 500.0
        state.continent.expedition_relics = ["whetstone_charm"]
        state.active_node_offer = {
            "node_id": state.continent.region.current_node_id,
            "kind": "shrine",
            "event_id": "merchant_caravan",
            "title": caravan.title,
            "choices": [{"choice_id": "buy_crate", "cost": {"gold": 150}}],
        }
        ok_c, _ = resolve_node_choice(state, "buy_crate", cfg)
        self.assertTrue(ok_c)
        self.assertAlmostEqual(state.resources.gold, 350.0)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_crate")
        win_rid = state.active_node_offer["winner_relic_id"]
        self.assertIn(win_rid, state.continent.expedition_relics)
        self.assertIn(win_rid, state.active_node_offer["crate_pool"])
        self.assertIn(RELICS[win_rid].rarity, ("rare", "mythic"))
        self.assertTrue(resolve_node_choice(state, "claim", cfg)[0])
        self.assertIsNone(state.active_node_offer)

        # 4. Sandbox Relic Crate launcher handles both <6 and 6/6 pack states
        debug_trigger_relic_crate(state, cfg)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_crate")
        self.assertTrue(resolve_node_choice(state, "claim", cfg)[0])

        debug_grant_sample_relics(state, cfg)
        debug_trigger_relic_crate(state, cfg)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "relic_swap")
        self.assertTrue(len(state.active_node_offer.get("crate_pool", [])) >= 4)
        self.assertTrue(resolve_node_choice(state, "dismantle_incoming", cfg)[0])

        # 5. Party drag-drop auto-swap & Active reorder preserve wounded HP (no free heal)
        state.resources.gold = 2000.0
        state.resources.insight = 2000.0
        ok_u, _ = unlock_guild_class(state, "alchemist")
        self.assertTrue(ok_u)
        self.assertEqual(len(state.citadel.active_party), 3)
        orig_slot1 = state.citadel.active_party[1]
        state.continent.hero_hp[orig_slot1] = 27
        ok_sw, _ = swap_party_member(state, "alchemist", orig_slot1)
        self.assertTrue(ok_sw)
        self.assertEqual(state.citadel.active_party[1], "alchemist")
        self.assertNotIn(orig_slot1, state.citadel.active_party)
        self.assertEqual(state.continent.hero_hp[orig_slot1], 27)

        slot0, slot2 = state.citadel.active_party[0], state.citadel.active_party[2]
        ok_ro, _ = reorder_party_member(state, slot0, slot2)
        self.assertTrue(ok_ro)
        self.assertEqual(state.citadel.active_party[0], slot2)
        self.assertEqual(state.citadel.active_party[2], slot0)

        # 6. UI hygiene: no float setPointSize calls & no purple Temp Polish border hijacks
        root = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui"
        for py_path in root.glob("*.py"):
            src = py_path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_path))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "setPointSize"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                ):
                    self.assertIsInstance(
                        node.args[0].value,
                        int,
                        f"Float setPointSize in {py_path.name}:{node.lineno}",
                    )
            self.assertNotIn('"#C084FC" if rpol > 0', src)
            self.assertNotIn('"#C084FC" if int(r.get("temp_polish", 0)) > 0', src)

        # 7. Rarity-scaled dismantle payouts, rich tooltip builder, & Shrine/Convoy sandbox previews
        from guild_crusade.engine.content import build_rich_tooltip_html, relic_dismantle_payout
        from guild_crusade.engine.world import debug_preview_convoy, debug_preview_shrine

        self.assertEqual(relic_dismantle_payout("whetstone_charm"), (25, 20))      # common
        self.assertEqual(relic_dismantle_payout("guild_banner"), (45, 35))         # uncommon
        self.assertEqual(relic_dismantle_payout("aether_furnace"), (75, 60))       # rare
        self.assertEqual(relic_dismantle_payout("starforged_sextant"), (125, 100)) # mythic

        tip = build_rich_tooltip_html(
            "Test Title",
            subtitle="SUBTITLE",
            bullets=[("+10", "ATK")],
            description="Italic body",
            footer="Footer note",
            accent_hex="#56D4E0",
        )
        self.assertIn("Test Title", tip)
        self.assertIn("#56D4E0", tip)
        self.assertIn("Footer note", tip)

        debug_preview_shrine(state, cfg)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "shrine")
        debug_preview_convoy(state, cfg)
        assert state.active_node_offer is not None
        self.assertEqual(state.active_node_offer["kind"], "convoy")

        camp_src = (root / "campfire_dialog.py").read_text(encoding="utf-8")
        self.assertIn("_RARITY_DUST_PALETTES", camp_src)
        self.assertIn("def _render_defeat_fullscreen", camp_src)
        self.assertIn("def _render_shrine_fullscreen", camp_src)
        self.assertIn("def _render_convoy_fullscreen", camp_src)
        self.assertIn("QToolTip {", camp_src)


if __name__ == "__main__":
    unittest.main()
