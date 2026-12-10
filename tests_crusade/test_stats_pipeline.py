"""Phase 5: single-source Hero stat pipeline parity and breakdown tests."""

from __future__ import annotations

import unittest

from guild_crusade.engine.content import GUILD_CLASSES, RELICS, REGION_BLESSINGS, WAR_TONICS, compute_hero_combat_stats
from guild_crusade.engine.models import AddonConfig, CampaignState
from guild_crusade.engine.stats import STAT_ORDER, compute_hero_stats
from guild_crusade.engine.world import ensure_campaign_initialized


def _state() -> CampaignState:
    st = CampaignState()
    ensure_campaign_initialized(st, AddonConfig())
    return st


class TestStatsPipeline(unittest.TestCase):
    def _loaded_state(self) -> CampaignState:
        st = _state()
        cit = st.citadel
        cit.districts["hall_of_heroes"] = 4
        cit.districts["relic_forge"] = 3
        cit.unlocked_weapons = list(GUILD_CLASSES)[:4] + ["chronomancer"]
        cit.awakened_skills = list(GUILD_CLASSES)[:2]
        cit.forged_relic_levels = {rid: 2 for rid in list(RELICS)[:3]}
        assert st.continent is not None
        st.continent.expedition_relics = list(RELICS)[:4]
        st.continent.active_region_blessings = list(REGION_BLESSINGS)[:2]
        st.continent.active_tonics = list(WAR_TONICS)[:2]
        return st

    def test_final_matches_legacy_for_all_classes_and_ranks(self) -> None:
        for st in (_state(), self._loaded_state()):
            for cid in GUILD_CLASSES:
                for rank in (None, 1, 2, 4, 6):
                    for relics in (True, False):
                        legacy = compute_hero_combat_stats(st, cid, rank_override=rank, include_expedition_relics=relics)
                        new = compute_hero_stats(st, cid, rank_override=rank, include_expedition_relics=relics)
                        self.assertEqual(legacy, new.final, (cid, rank, relics))

    def test_sources_sum_to_final(self) -> None:
        for st in (_state(), self._loaded_state()):
            for cid in GUILD_CLASSES:
                bd = compute_hero_stats(st, cid)
                for stat in STAT_ORDER:
                    src = bd.sources[stat]
                    total = sum(v for k, v in src.items() if k != "tonics")
                    self.assertAlmostEqual(total, bd.final[stat], places=6, msg=(cid, stat, src))

    def test_equipment_source_reflects_mythic_weapon(self) -> None:
        st = _state()
        cid = next(iter(GUILD_CLASSES))
        before = compute_hero_stats(st, cid)
        self.assertIsNone(before.loadout["weapon"])
        self.assertEqual(before.sources["atk"]["equipment"], 0.0)
        st.citadel.unlocked_weapons.append(cid)
        after = compute_hero_stats(st, cid)
        self.assertEqual(after.loadout["weapon"], GUILD_CLASSES[cid].mythic_weapon_name)
        self.assertEqual(after.sources["atk"]["equipment"], GUILD_CLASSES[cid].mythic_weapon_atk)
        self.assertIsNone(after.loadout["armor"])
        self.assertIsNone(after.loadout["helm"])

    def test_tonics_are_itemized_but_not_in_final(self) -> None:
        st = self._loaded_state()
        cid = next(iter(GUILD_CLASSES))
        bd = compute_hero_stats(st, cid)
        self.assertEqual(bd.final, compute_hero_combat_stats(st, cid))
        tonic_total = sum(bd.sources[s]["tonics"] for s in STAT_ORDER)
        self.assertEqual(tonic_total != 0.0, any(
            k in WAR_TONICS[t].effects for t in st.continent.active_tonics for k in ("party_atk", "crit_bonus", "dodge_bonus", "skill_mult", "max_hp_bonus", "armor_bonus")
        ))


if __name__ == "__main__":
    unittest.main()
