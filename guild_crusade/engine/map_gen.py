"""Region DAG map generation & combat scaling curves for Guild Crusade.

Generates 10-step (26-node) bottom-to-top branching Region maps featuring:
- Guaranteed Col 1 starter trio (Skirmish / Convoy / Shrine)
- Guaranteed mid-Region Outpost checkpoint on Col 4
- Guaranteed Exploration POIs on distinct mid-Region branches:
  1 Forgotten Cavern (`cavern`), 1 Abandoned Town (`ruins`), and 1 Cursed Arena (`elite`)
- Guaranteed Summit Prep row before the Region Citadel Boss
"""

from __future__ import annotations

import random
from typing import Any, Optional

from .content import SHRINE_EVENTS, get_biome_for_region
from .models import MapNode, RegionMap

REGIONS_PER_CONTINENT = 5
REGION_COLUMNS = 10  # Row 0 (Start at bottom) .. Row 9 (Boss at top) = 26 nodes
REGION_ROWS = 3

NODE_TITLES: dict[str, tuple[str, ...]] = {
    "outpost": ("Frontier Outpost", "Wayfarer Bazaar", "Relic Trader", "Lantern Camp"),
    "skirmish": ("Border Skirmish", "Corrupted Watch", "Raider Ridge", "Ash Ambush"),
    "shrine": ("Ancient Shrine", "Forgotten Obelisk", "Echoing Ruin", "Sunken Vault"),
    "convoy": ("Supply Convoy", "Citadel Caravan", "Reclamation Cache", "Iron Wagon"),
    "cavern": ("Forgotten Cavern", "Crystal Delve", "Sunken Seam", "Deep Vein"),
    "ruins": ("Abandoned Town", "Ruined Hamlet", "Ashen Square", "Lantern Hollow"),
    "elite": ("Cursed Arena", "Champion's Pit", "Blood-Iron Gauntlet", "Warlord's Ring"),
}


def compute_boss_stats(
    continent_number: int,
    region_index: int,
    difficulty_scale: float,
    boss_intensity_mult: float,
) -> tuple[int, int, int]:
    """Compute Region Boss (hp, atk, defense) for a true upgrade-driven Escalating Wall."""
    region_curve = (1.00, 1.14, 1.30, 1.48, 1.68)[min(4, max(0, region_index))]
    scale = difficulty_scale * boss_intensity_mult * region_curve
    hp = max(340, round(610 * scale))
    atk = max(34, round(53 * (0.55 + 0.45 * scale) * (1.0 + 0.08 * region_index)))
    defense = max(7, round(10.8 * scale + region_index * 1.8))
    return hp, atk, defense


def compute_skirmish_stats(
    continent_number: int,
    region_index: int,
    difficulty_scale: float,
    boss_intensity_mult: float,
) -> tuple[int, int, int]:
    """Compute Skirmish (hp, atk, defense) for snappy clashes with real attritional chip damage."""
    region_curve = (0.86, 1.00, 1.15, 1.32, 1.50)[min(4, max(0, region_index))]
    scale = difficulty_scale * boss_intensity_mult * region_curve
    hp = max(175, round(320 * scale))
    atk = max(31, round(49 * (0.58 + 0.42 * scale) * (1.0 + 0.08 * region_index)))
    defense = max(4, round(5.5 * scale + region_index * 1.2))
    return hp, atk, defense


def generate_region_map(
    continent_number: int,
    region_index: int,
    seed: int,
    ascension: int = 0,
    boss_intensity_mult: float = 1.0,
    difficulty_scale: float = 1.0,
    reset_count: int = 0,
    subdeck_name: Optional[str] = None,
) -> RegionMap:
    """Deterministically generate a 10-step (26-node) branching Region Map (bottom-to-top)."""
    rng = random.Random(seed * 997 + region_index * 131 + continent_number * 37 + reset_count * 503)
    biome = get_biome_for_region(continent_number, region_index)
    region_name = (
        f"{subdeck_name} — {biome.name}" if subdeck_name else f"{biome.name} ({region_index + 1}/{REGIONS_PER_CONTINENT})"
    )
    boss_name = rng.choice(biome.boss_titles)

    nodes: dict[str, MapNode] = {}
    start_id = "n_0_1"
    nodes[start_id] = MapNode(
        node_id=start_id, col=0, row=1, kind="start", title="Expedition Trailhead", next_ids=[], cleared=True
    )

    kind_pool = ["skirmish", "skirmish", "skirmish", "shrine", "convoy"]
    summit_row_kinds = ["outpost", "shrine", "convoy"]
    rng.shuffle(summit_row_kinds)
    # Guarantee a mid-region Outpost checkpoint on col 4 so bruised squads have a tactical rest/shop route!
    mid_outpost_row = rng.randrange(REGION_ROWS)

    # Guarantee 3 high-identity Exploration POIs on distinct mid-region columns (2, 3, 5, 6, 7):
    # 1 Forgotten Cavern, 1 Abandoned Town, and 1 Cursed Arena!
    poi_cols = [2, 3, 5, 6, 7]
    rng.shuffle(poi_cols)
    poi_rows = [0, 1, 2]
    rng.shuffle(poi_rows)
    guaranteed_pois: dict[tuple[int, int], str] = {
        (poi_cols[0], poi_rows[0]): "cavern",
        (poi_cols[1], poi_rows[1]): "ruins",
        (poi_cols[2], poi_rows[2]): "elite",
    }

    skirmish_styles = ("pack", "pack", "pack", "swarm", "swarm", "duo")
    style_meta = {
        "pack": (3, "Pack"),
        "swarm": (5, "Swarm"),
        "duo": (2, "Elite Duo"),
    }
    shrine_bag: list[Any] = list(SHRINE_EVENTS)
    rng.shuffle(shrine_bag)
    shrine_idx = 0

    for col in range(1, REGION_COLUMNS - 1):
        for row in range(REGION_ROWS):
            nid = f"n_{col}_{row}"
            if col == 1:
                kind = ["skirmish", "convoy", "shrine"][row]
            elif col == 4 and row == mid_outpost_row:
                kind = "outpost"
            elif (col, row) in guaranteed_pois:
                kind = guaranteed_pois[(col, row)]
            elif col == REGION_COLUMNS - 2:
                kind = summit_row_kinds[row]
            else:
                kind = rng.choice(kind_pool)

            enc_style = ""
            enemy_cnt = 0
            shrine_eid = ""
            title = rng.choice(NODE_TITLES[kind])
            if kind == "skirmish":
                enc_style = "pack" if col == 1 else rng.choice(skirmish_styles)
                enemy_cnt, style_lbl = style_meta[enc_style]
                title = f"{title} — {style_lbl} ({enemy_cnt} Foes)"
            elif kind == "elite":
                enc_style = "elite_champion"
                enemy_cnt = 3
                title = f"{title} — Champion Trial (3 Foes)"
            elif kind == "shrine":
                if shrine_idx >= len(shrine_bag):
                    shrine_bag = list(SHRINE_EVENTS)
                    rng.shuffle(shrine_bag)
                    shrine_idx = 0
                sev = shrine_bag[shrine_idx]
                shrine_idx += 1
                shrine_eid = sev.event_id
                title = sev.title

            nodes[nid] = MapNode(
                node_id=nid,
                col=col,
                row=row,
                kind=kind,
                title=title,
                next_ids=[],
                cleared=False,
                encounter_style=enc_style,
                enemy_count=enemy_cnt,
                shrine_event_id=shrine_eid,
            )

    # Rotate Boss encounter formats across the Continent so Solo, Boss + Escorts & Twin Bosses all shine!
    if continent_number == 1:
        boss_format_schedule = ("solo", "escorts", "twins", "escorts", "twins")
        boss_enc_type = boss_format_schedule[region_index % len(boss_format_schedule)]
    else:
        boss_enc_type = rng.choice(("solo", "escorts", "twins"))

    boss_id = f"n_{REGION_COLUMNS - 1}_1"
    boss_hp, boss_atk, _boss_def = compute_boss_stats(
        continent_number, region_index, difficulty_scale, boss_intensity_mult
    )
    boss_fmt_tag = {
        "solo": "Solo Titan",
        "escorts": "Boss + 2 Escorts",
        "twins": "Twin Bosses",
    }.get(boss_enc_type, "Solo Titan")
    nodes[boss_id] = MapNode(
        node_id=boss_id,
        col=REGION_COLUMNS - 1,
        row=1,
        kind="boss",
        title=f"Boss: {boss_name} ({boss_fmt_tag})",
        next_ids=[],
        cleared=False,
        boss_hp=boss_hp,
        boss_max_hp=boss_hp,
        boss_attack=boss_atk,
        encounter_style=f"boss_{boss_enc_type}",
        enemy_count=1 if boss_enc_type == "solo" else (3 if boss_enc_type == "escorts" else 2),
    )

    nodes[start_id].next_ids = [f"n_1_{r}" for r in range(REGION_ROWS)]

    for col in range(1, REGION_COLUMNS - 2):
        incoming_counts = {r: 0 for r in range(REGION_ROWS)}
        for row in range(REGION_ROWS):
            nid = f"n_{col}_{row}"
            candidates = [r for r in (row - 1, row, row + 1) if 0 <= r < REGION_ROWS]
            chosen = {row}
            diags = [r for r in candidates if r != row]
            if diags:
                chosen.add(rng.choice(diags))
            sorted_rows = sorted(chosen)
            nodes[nid].next_ids = [f"n_{col + 1}_{r}" for r in sorted_rows]
            for r in sorted_rows:
                incoming_counts[r] += 1

        for target_row, count in incoming_counts.items():
            if count == 0:
                src_row = max(0, min(REGION_ROWS - 1, target_row))
                src_id = f"n_{col}_{src_row}"
                target_id = f"n_{col + 1}_{target_row}"
                if target_id not in nodes[src_id].next_ids:
                    nodes[src_id].next_ids.append(target_id)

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
        reset_count=reset_count,
        boss_encounter_type=boss_enc_type,
    )
