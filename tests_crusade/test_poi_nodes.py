"""Phase 4: Forgotten Cavern, Abandoned Town and Cursed Arena POI nodes."""

from __future__ import annotations

import unittest

from guild_crusade.engine.map_gen import generate_region_map
from guild_crusade.engine.models import AddonConfig, CampaignState
from guild_crusade.engine.world import (
    debug_launch_poi_preview,
    ensure_campaign_initialized,
    resolve_node_choice,
)

POI_KINDS = ("cavern", "ruins", "elite")


def _fresh_state() -> tuple[CampaignState, AddonConfig]:
    cfg = AddonConfig()
    state = CampaignState()
    ensure_campaign_initialized(state, cfg)
    return state, cfg


class TestPoiMapGeneration(unittest.TestCase):
    def test_every_region_has_one_of_each_poi_and_reachable_graph(self) -> None:
        for cont in (1, 2, 3):
            for reg in range(5):
                for seed in range(1, 25):
                    m = generate_region_map(continent_number=cont, region_index=reg, seed=seed)
                    counts = {k: 0 for k in POI_KINDS}
                    for n in m.nodes.values():
                        if n.kind in counts:
                            counts[n.kind] += 1
                    self.assertEqual(counts, {"cavern": 1, "ruins": 1, "elite": 1}, (cont, reg, seed))
                    # every non-start node must be reachable from a predecessor
                    targets = {t for n in m.nodes.values() for t in n.next_ids}
                    for nid, n in m.nodes.items():
                        if n.kind != "start":
                            self.assertIn(nid, targets, (cont, reg, seed, nid))

    def test_poi_nodes_have_titles(self) -> None:
        m = generate_region_map(continent_number=1, region_index=0, seed=99)
        for n in m.nodes.values():
            if n.kind in POI_KINDS:
                self.assertTrue(n.title)


class TestPoiResolution(unittest.TestCase):
    def test_cavern_excavate_pays_out_and_clears_offer(self) -> None:
        state, cfg = _fresh_state()
        debug_launch_poi_preview(state, cfg, poi_kind="cavern")
        offer = state.active_node_offer
        assert offer is not None
        self.assertEqual(offer["kind"], "cavern")
        before = state.resources.salvage
        ok, _ = resolve_node_choice(state, "cavern_excavate", cfg, None)
        self.assertTrue(ok)
        self.assertGreater(state.resources.salvage, before)
        self.assertIsNone(state.active_node_offer)

    def test_ruins_offers_three_districts_and_vault_resolves(self) -> None:
        state, cfg = _fresh_state()
        debug_launch_poi_preview(state, cfg, poi_kind="ruins")
        offer = state.active_node_offer
        assert offer is not None
        self.assertEqual(offer["kind"], "ruins")
        ids = {d["district_id"] for d in offer["districts"]}
        self.assertEqual(ids, {"ruins_armory", "ruins_apothecary", "ruins_vault"})
        ok, _ = resolve_node_choice(state, "ruins_vault", cfg, None)
        self.assertTrue(ok)
        self.assertIsNone(state.active_node_offer)

    def test_ruins_rejects_unknown_district(self) -> None:
        state, cfg = _fresh_state()
        debug_launch_poi_preview(state, cfg, poi_kind="ruins")
        ok, _ = resolve_node_choice(state, "ruins_nonsense", cfg, None)
        self.assertFalse(ok)

    def test_cursed_arena_preview_yields_rare_plus_draft(self) -> None:
        state, cfg = _fresh_state()
        debug_launch_poi_preview(state, cfg, poi_kind="elite")
        offer = state.active_node_offer
        assert offer is not None
        # Victory -> skirmish-style trophy offer; defeat -> region checkpoint reset.
        if offer.get("is_elite_arena"):
            self.assertEqual(offer["kind"], "skirmish")
            self.assertTrue(offer["draft_relics"])


if __name__ == "__main__":
    unittest.main()
