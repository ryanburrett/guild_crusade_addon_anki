"""Static multi-year campaign content tables for Guild Crusade."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class GuildClassDef:
    class_id: str
    name: str
    role: str
    description: str
    unlock_insight: int
    unlock_gold: int
    # Per-rank bonuses (applied when in active 3-hero party)
    boss_power: float = 0.0
    gold_mult: float = 0.0
    grit_mult: float = 0.0
    insight_mult: float = 0.0
    salvage_mult: float = 0.0
    flow_bonus: float = 0.0


@dataclass(frozen=True)
class RelicDef:
    relic_id: str
    name: str
    rarity: str  # "common" | "uncommon" | "rare" | "mythic"
    cost_gold: int
    description: str
    effects: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class ShrineChoiceDef:
    choice_id: str
    label: str
    description: str
    cost: dict[str, float] = field(default_factory=dict)
    reward: dict[str, float] = field(default_factory=dict)
    grant_relic_rarity: str = ""
    grant_boon: tuple[str, int] = ("", 0)
    boss_damage_pct: float = 0.0


@dataclass(frozen=True)
class ShrineEventDef:
    event_id: str
    title: str
    prompt: str
    choices: tuple[ShrineChoiceDef, ShrineChoiceDef]


@dataclass(frozen=True)
class DistrictDef:
    district_id: str
    name: str
    subtitle: str
    primary_resource: str  # "gold" | "grit" | "insight" | "salvage"
    base_cost: dict[str, float]
    cost_growth: float
    max_level: int
    effect_summary: str


@dataclass(frozen=True)
class WonderDef:
    wonder_id: str
    name: str
    description: str
    total_salvage_required: int
    passive_summary: str
    effects: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class BiomeDef:
    biome_id: str
    name: str
    accent_hex: str
    bg_tint_hex: str
    boss_titles: tuple[str, ...]


GUILD_CLASSES: dict[str, GuildClassDef] = {
    "vanguard": GuildClassDef(
        class_id="vanguard",
        name="Iron Vanguard",
        role="Bulwark & Siege",
        description="Bolsters Party Siege Power and extracts extra Grit from Hard & high-difficulty cards.",
        unlock_insight=0,
        unlock_gold=0,
        boss_power=18.0,
        grit_mult=0.14,
    ),
    "archivist": GuildClassDef(
        class_id="archivist",
        name="Grand Archivist",
        role="Lore & Research",
        description="Amplifies Insight harvested from honest Again answers and high-difficulty cards.",
        unlock_insight=0,
        unlock_gold=0,
        boss_power=10.0,
        insight_mult=0.18,
    ),
    "cartographer": GuildClassDef(
        class_id="cartographer",
        name="Wayfinder Cartographer",
        role="Reclamation & Overdue",
        description="Squeezes extra Salvage from overdue backlog cards and multi-year mature cards.",
        unlock_insight=0,
        unlock_gold=0,
        boss_power=10.0,
        salvage_mult=0.18,
    ),
    "alchemist": GuildClassDef(
        class_id="alchemist",
        name="Gilded Alchemist",
        role="Commerce & Synthesis",
        description="Boosts Gold flow and improves Shop efficiency across long expeditions.",
        unlock_insight=180,
        unlock_gold=260,
        boss_power=11.0,
        gold_mult=0.18,
    ),
    "chronomancer": GuildClassDef(
        class_id="chronomancer",
        name="Chronomancer",
        role="Flow & Cadence",
        description="Accelerates Flow State buildup and strengthens Deep Flow loot bonuses.",
        unlock_insight=320,
        unlock_gold=420,
        boss_power=12.0,
        flow_bonus=0.20,
        insight_mult=0.08,
    ),
    "siegebreaker": GuildClassDef(
        class_id="siegebreaker",
        name="Obsidian Siegebreaker",
        role="Boss Executioner",
        description="Massive Siege Power against Region Bosses and converts Grit into boss damage.",
        unlock_insight=480,
        unlock_gold=600,
        boss_power=32.0,
        grit_mult=0.10,
        salvage_mult=0.08,
    ),
}

RELICS: dict[str, RelicDef] = {
    # Common
    "brass_compass": RelicDef(
        "brass_compass", "Brass Compass", "common", 55,
        "+12% Salvage from overdue & mature cards.", {"salvage_mult": 0.12},
    ),
    "whetstone_charm": RelicDef(
        "whetstone_charm", "Whetstone Charm", "common", 50,
        "+14% Grit from Hard & tough reviews.", {"grit_mult": 0.14},
    ),
    "ink_stained_quill": RelicDef(
        "ink_stained_quill", "Ink-Stained Quill", "common", 50,
        "+15% Insight from Again & difficult cards.", {"insight_mult": 0.15},
    ),
    "merchant_seal": RelicDef(
        "merchant_seal", "Merchant's Wax Seal", "common", 55,
        "+12% Gold earned on all reviews.", {"gold_mult": 0.12},
    ),
    "campfire_kettle": RelicDef(
        "campfire_kettle", "Campfire Kettle", "common", 60,
        "+15% faster Flow State buildup.", {"flow_gain_bonus": 0.15},
    ),
    "iron_pauldron": RelicDef(
        "iron_pauldron", "Iron Pauldron", "common", 60,
        "+18 Party Siege Power vs. Region Bosses.", {"boss_power": 18.0},
    ),
    "lantern_oil": RelicDef(
        "lantern_oil", "Amber Lantern Oil", "common", 65,
        "+8% Gold and +8% Insight on every review.", {"gold_mult": 0.08, "insight_mult": 0.08},
    ),
    "salvager_hook": RelicDef(
        "salvager_hook", "Salvager's Hook", "common", 60,
        "+15% extra overdue backlog yield.", {"overdue_mult": 0.15},
    ),
    # Uncommon
    "silver_astrolabe": RelicDef(
        "silver_astrolabe", "Silver Astrolabe", "uncommon", 95,
        "+18% Salvage and +10% Gold across the Continent.", {"salvage_mult": 0.18, "gold_mult": 0.10},
    ),
    "scholars_monocle": RelicDef(
        "scholars_monocle", "Scholar's Monocle", "uncommon", 90,
        "+25% Insight and +10 Party Siege Power.", {"insight_mult": 0.25, "boss_power": 10.0},
    ),
    "tempered_buckler": RelicDef(
        "tempered_buckler", "Tempered Buckler", "uncommon", 95,
        "+24% Grit and +24 Party Siege Power.", {"grit_mult": 0.24, "boss_power": 24.0},
    ),
    "wayfarer_cloak": RelicDef(
        "wayfarer_cloak", "Wayfarer's Cloak", "uncommon", 100,
        "12% discount in Outpost Shops & +12% Flow gain.", {"shop_discount": 0.12, "flow_gain_bonus": 0.12},
    ),
    "hourglass_vial": RelicDef(
        "hourglass_vial", "Hourglass Vial", "uncommon", 105,
        "+25% bonus from overdue backlog cards.", {"overdue_mult": 0.25},
    ),
    "guild_banner": RelicDef(
        "guild_banner", "Guild Battle Standard", "uncommon", 110,
        "+34 Party Siege Power and +10% Grit.", {"boss_power": 34.0, "grit_mult": 0.10},
    ),
    # Rare
    "obsidian_codex": RelicDef(
        "obsidian_codex", "Obsidian Codex", "rare", 155,
        "+38% Insight and +18% Salvage.", {"insight_mult": 0.38, "salvage_mult": 0.18},
    ),
    "aether_furnace": RelicDef(
        "aether_furnace", "Aether Furnace", "rare", 160,
        "+35% Grit and +45 Party Siege Power.", {"grit_mult": 0.35, "boss_power": 45.0},
    ),
    "chronicle_prism": RelicDef(
        "chronicle_prism", "Chronicle Prism", "rare", 165,
        "+25% Flow gain and +22% Gold.", {"flow_gain_bonus": 0.25, "gold_mult": 0.22},
    ),
    "reclaimers_crown": RelicDef(
        "reclaimers_crown", "Reclaimer's Crown", "rare", 170,
        "+40% overdue backlog bonus and +22% Salvage.", {"overdue_mult": 0.40, "salvage_mult": 0.22},
    ),
    "vault_ledger": RelicDef(
        "vault_ledger", "Gilded Vault Ledger", "rare", 150,
        "+32% Gold and 15% Outpost Shop discount.", {"gold_mult": 0.32, "shop_discount": 0.15},
    ),
    # Mythic
    "starforged_sextant": RelicDef(
        "starforged_sextant", "Starforged Sextant", "mythic", 240,
        "+30% to ALL four resources & +40 Siege Power.",
        {"gold_mult": 0.30, "grit_mult": 0.30, "insight_mult": 0.30, "salvage_mult": 0.30, "boss_power": 40.0},
    ),
    "heart_of_the_atlas": RelicDef(
        "heart_of_the_atlas", "Heart of the Atlas", "mythic", 250,
        "+65% overdue backlog yield, +35% Salvage, +30% Flow gain.",
        {"overdue_mult": 0.65, "salvage_mult": 0.35, "flow_gain_bonus": 0.30},
    ),
    "crown_of_endurance": RelicDef(
        "crown_of_endurance", "Crown of Endurance", "mythic", 245,
        "+55% Insight, +40% Grit, +75 Party Siege Power.",
        {"insight_mult": 0.55, "grit_mult": 0.40, "boss_power": 75.0},
    ),
}

SHRINE_EVENTS: tuple[ShrineEventDef, ...] = (
    ShrineEventDef(
        "sunken_archive",
        "The Sunken Archive",
        "Your scouts uncover a flooded scriptorium sealed for centuries. Two chambers remain accessible before the tide rises.",
        (
            ShrineChoiceDef(
                "decode_scrolls", "Transcribe the Fragile Scrolls",
                "Gain +75 Insight & +35 Salvage.",
                reward={"insight": 75, "salvage": 35},
            ),
            ShrineChoiceDef(
                "salvage_brass", "Haul the Gilded Astrolabes",
                "Gain +110 Gold & +45 Grit.",
                reward={"gold": 110, "grit": 45},
            ),
        ),
    ),
    ShrineEventDef(
        "wandering_smith",
        "The Wandering Siege-Smith",
        "A soot-covered artisan offers to temper your party's arms over a glowing brazier.",
        (
            ShrineChoiceDef(
                "pay_temper", "Commission Master Tempering",
                "Spend 50 Gold → Permanently weaken the Region Boss by 22% HP & gain +55 Grit.",
                cost={"gold": 50},
                reward={"grit": 55},
                boss_damage_pct=0.22,
            ),
            ShrineChoiceDef(
                "trade_lore", "Share Field Notes",
                "Gain +60 Gold & +45 Insight for free.",
                reward={"gold": 60, "insight": 45},
            ),
        ),
    ),
    ShrineEventDef(
        "obsidian_obelisk",
        "The Obsidian Obelisk",
        "An ancient monolith hums with forgotten memories from older expeditions.",
        (
            ShrineChoiceDef(
                "commune", "Commune With the Obelisk",
                "Gain a free Uncommon Relic immediately.",
                grant_relic_rarity="uncommon",
            ),
            ShrineChoiceDef(
                "harvest_dust", "Harvest Resonance Shards",
                "Gain +85 Salvage & +50 Insight.",
                reward={"salvage": 85, "insight": 50},
            ),
        ),
    ),
    ShrineEventDef(
        "merchant_caravan",
        "Stranded Relic Caravan",
        "A merchant wagon's axle snapped on the frontier ridge. They offer gratitude or rare wares.",
        (
            ShrineChoiceDef(
                "buy_crate", "Acquire Sealed Relic Crate",
                "Spend 75 Gold → Claim a Rare Relic immediately.",
                cost={"gold": 75},
                grant_relic_rarity="rare",
            ),
            ShrineChoiceDef(
                "escort_free", "Repair Axle & Escort",
                "Gain +90 Gold, +40 Grit & +40 Salvage.",
                reward={"gold": 90, "grit": 40, "salvage": 40},
            ),
        ),
    ),
    ShrineEventDef(
        "watchtower_cache",
        "Forgotten Watchtower",
        "Atop a windswept crag sits an intact Imperial signal tower stocked with supply crates.",
        (
            ShrineChoiceDef(
                "light_beacon", "Light the Reclamation Beacon",
                "Gain +95 Salvage & +35 Gold.",
                reward={"salvage": 95, "gold": 35},
            ),
            ShrineChoiceDef(
                "study_charts", "Claim the Old Campaign Charts",
                "Gain +80 Insight & +55 Grit.",
                reward={"insight": 80, "grit": 55},
            ),
        ),
    ),
    ShrineEventDef(
        "echoing_vault",
        "The Echoing Vault",
        "Stone doors part as your banner approaches. Inside lie twin pedestals of amber and iron.",
        (
            ShrineChoiceDef(
                "amber_pedestal", "Claim the Amber Chalice",
                "Gain +100 Insight & +40 Gold.",
                reward={"insight": 100, "gold": 40},
            ),
            ShrineChoiceDef(
                "iron_pedestal", "Claim the Siege Standard",
                "Deal 25% damage to the Region Boss & gain +65 Grit.",
                reward={"grit": 65},
                boss_damage_pct=0.25,
            ),
        ),
    ),
)

BIOMES: tuple[BiomeDef, ...] = (
    BiomeDef(
        "ashen_steppe", "Ashen Steppe", "#E09F5A", "#2C241E",
        ("Cinderhorn Sovereign", "Ash-Crowned Warden", "Pyreback Colossus"),
    ),
    BiomeDef(
        "sunken_archives", "Sunken Archives", "#56B6C2", "#1B282E",
        ("Archivist of the Deep", "Tidebound Leviathan", "Ink-Veil Regent"),
    ),
    BiomeDef(
        "ironreach_peaks", "Ironreach Peaks", "#9BA8B4", "#22262B",
        ("Anvil-Breaker Titan", "Frostspire Matriarch", "Stormforged Sentinel"),
    ),
    BiomeDef(
        "verdant_bastion", "Verdant Bastion", "#6BBF7A", "#1E2B22",
        ("Briarheart Ancient", "Canopy Stag-Lord", "Mossbound Behemoth"),
    ),
    BiomeDef(
        "obsidian_spire", "Obsidian Spire", "#B07CE8", "#261E30",
        ("Starless Arbiter", "Obsidian Imperator", "Eclipse Warden"),
    ),
    BiomeDef(
        "amber_dunes", "Amber Dunes", "#E5C07B", "#2D271B",
        ("Sunscarred Pharaoh", "Mirage Wyrm", "Dune-Glass Monarch"),
    ),
    BiomeDef(
        "frostveil_tundra", "Frostveil Tundra", "#7EC8E3", "#1C2630",
        ("Glacier Sovereign", "Rime-Fang Alpha", "Boreal Automaton"),
    ),
    BiomeDef(
        "gilded_marsh", "Gilded Marsh", "#C9B063", "#26251C",
        ("Fen-Crown Hydra", "Gilded Heron-King", "Mireforged Knight"),
    ),
)

CONTINENT_NAMES: tuple[str, ...] = (
    "The Shattered Frontier",
    "The Sunken Archipelago",
    "The Ironbound Expanse",
    "The Astral Reach",
    "The Gilded Crownlands",
    "The Obsidian Wastes",
    "The Verdant Dominion",
    "The Chronos Basin",
)

MONUMENT_NAMES: tuple[str, ...] = (
    "Arch of the First Reclamation",
    "Lighthouse of the Endless Tide",
    "Bastion of Unbroken Iron",
    "Spire of the Astral Meridian",
    "Crown-Gate of the Sovereign",
    "Monolith of Tempered Resolve",
    "Canopy Obelisk of Renewal",
    "Orrery of Eternal Memory",
)

CITADEL_DISTRICTS: dict[str, DistrictDef] = {
    "hall_of_heroes": DistrictDef(
        "hall_of_heroes",
        "Hall of Heroes",
        "Trains your 3-hero Expedition Party for higher Siege Power.",
        "gold",
        {"gold": 120, "grit": 40},
        1.42,
        25,
        "+12 Party Siege Power per level",
    ),
    "observatory": DistrictDef(
        "observatory",
        "Grand Observatory",
        "Powered by Insight from honest Again reviews. Unlocks higher relic rarities & permanent Insight gain.",
        "insight",
        {"insight": 90, "gold": 50},
        1.40,
        25,
        "+8% Insight yield & higher Rare/Mythic shop odds per level",
    ),
    "relic_forge": DistrictDef(
        "relic_forge",
        "Relic Forge",
        "Powered by Grit from Hard & tough cards. Strengthens Grit yield and boss damage.",
        "grit",
        {"grit": 90, "gold": 50},
        1.40,
        25,
        "+8% Grit yield & +8% Boss damage per level",
    ),
    "guildhall": DistrictDef(
        "guildhall",
        "Reclamation Guildhall",
        "Powered by Salvage from overdue & mature cards. Boosts backlog Salvage yields.",
        "salvage",
        {"salvage": 95, "gold": 60},
        1.42,
        25,
        "+10% Salvage & overdue backlog bonus per level",
    ),
    "wayfarer_market": DistrictDef(
        "wayfarer_market",
        "Wayfarer Market",
        "Expands Guild commerce, raising Gold earned and lowering Outpost Shop prices.",
        "gold",
        {"gold": 130, "salvage": 40},
        1.42,
        20,
        "+8% Gold yield & +2% Shop discount per level",
    ),
    "chronicle_vault": DistrictDef(
        "chronicle_vault",
        "Chronicle Vault",
        "Preserves ancient memory. Amplifies Flow State buildup and Comet Encounter rewards.",
        "insight",
        {"insight": 85, "salvage": 65},
        1.45,
        20,
        "+6% Flow gain & +15% Comet Encounter bonus per level",
    ),
}

GREAT_WONDERS: tuple[WonderDef, ...] = (
    WonderDef(
        "great_library",
        "The Great Library of Recall",
        "A towering repository cataloging every hard-won memory across years of study.",
        total_salvage_required=1200,
        passive_summary="Permanent +15% Insight & +10% Gold across all Continents.",
        effects={"insight_mult": 0.15, "gold_mult": 0.10},
    ),
    WonderDef(
        "colossus_of_grit",
        "Colossus of Tempered Grit",
        "An iron guardian overlooking the harbor, forged from thousands of difficult reviews.",
        total_salvage_required=2400,
        passive_summary="Permanent +20% Grit & +40 Party Siege Power.",
        effects={"grit_mult": 0.20, "boss_power": 40.0},
    ),
    WonderDef(
        "astral_orrery",
        "The Astral Orrery",
        "Tracks multi-year intervals and Comet Encounters across the night sky.",
        total_salvage_required=4000,
        passive_summary="Permanent +25% Flow buildup & +20% Salvage.",
        effects={"flow_gain_bonus": 0.25, "salvage_mult": 0.20},
    ),
    WonderDef(
        "bridge_of_continents",
        "Grand Bridge of Continents",
        "Links every reclaimed frontier into a unified multi-year empire.",
        total_salvage_required=6500,
        passive_summary="Permanent +35% Overdue Backlog bonus & +15% to all yields.",
        effects={"overdue_mult": 0.35, "gold_mult": 0.15, "grit_mult": 0.15, "insight_mult": 0.15, "salvage_mult": 0.15},
    ),
)

ANCIENT_FOUNDATION_TIERS: tuple[tuple[int, int, str], ...] = (
    (250_000, 6, "Mythic Chronicler"),
    (150_000, 5, "Grand Sovereign"),
    (100_000, 4, "Elder Archmage"),
    (50_000, 3, "Veteran Wayfarer"),
    (15_000, 2, "Seasoned Scholar"),
    (1_000, 1, "Proven Initiate"),
    (0, 0, "Fresh Expeditionary"),
)

NEMESIS_EPITHETS: tuple[str, ...] = (
    "the Relentless",
    "the Twice-Forgotten",
    "of the Iron Knot",
    "the Unyielding",
    "the Labyrinthine",
    "the Shadowed",
    "of the Deep Vault",
    "the Briar-Crowned",
)

TITAN_EPITHETS: tuple[str, ...] = (
    "Timeworn Titan",
    "Slumbering Colossus",
    "Frontier Behemoth",
    "Buried Sovereign",
    "Echo of Past Seasons",
)

RELIC_EPITHETS: tuple[str, ...] = (
    "Multi-Year Relic",
    "Comet of Deep Memory",
    "Gilded Heirloom",
    "Starlight Remnant",
    "Timeless Artifact",
)


def district_upgrade_cost(district_id: str, current_level: int) -> dict[str, float]:
    """Compute scaled upgrade cost for a Citadel district."""
    defn = CITADEL_DISTRICTS[district_id]
    scale = defn.cost_growth ** max(0, current_level - 1)
    return {res: round(amount * scale) for res, amount in defn.base_cost.items()}


def resolve_foundation_tier(total_legacy_reviews: int) -> tuple[int, str]:
    for threshold, tier, title in ANCIENT_FOUNDATION_TIERS:
        if total_legacy_reviews >= threshold:
            return tier, title
    return 0, "Fresh Expeditionary"


def get_biome_for_region(continent_number: int, region_index: int) -> BiomeDef:
    idx = ((continent_number - 1) * 3 + region_index) % len(BIOMES)
    return BIOMES[idx]


def aggregate_party_and_citadel_mods(state: Any) -> dict[str, float]:
    """Aggregate all active passive modifiers from Party, Relics, Citadel, Wonders & Monuments."""
    mods: dict[str, float] = {
        "gold_mult": 0.0,
        "grit_mult": 0.0,
        "insight_mult": 0.0,
        "salvage_mult": 0.0,
        "overdue_mult": 0.0,
        "flow_gain_bonus": 0.0,
        "shop_discount": 0.0,
        "boss_power": 30.0,  # Baseline expedition party power
        "boss_damage_mult": 0.0,
        "comet_bonus_mult": 0.0,
        "rare_relic_weight_bonus": 0.0,
    }

    citadel = state.citadel
    # 1. Active 3-Hero Party
    for cid in citadel.active_party[:3]:
        cdef = GUILD_CLASSES.get(cid)
        if cdef is None:
            continue
        rank = max(1, citadel.class_ranks.get(cid, 1))
        rank_scale = 1.0 + 0.15 * (rank - 1)
        mods["boss_power"] += cdef.boss_power * rank_scale
        mods["gold_mult"] += cdef.gold_mult * rank_scale
        mods["grit_mult"] += cdef.grit_mult * rank_scale
        mods["insight_mult"] += cdef.insight_mult * rank_scale
        mods["salvage_mult"] += cdef.salvage_mult * rank_scale
        mods["flow_gain_bonus"] += cdef.flow_bonus * rank_scale

    # 2. Citadel Districts
    d = citadel.districts
    mods["boss_power"] += 12.0 * max(0, d.get("hall_of_heroes", 1) - 1)
    mods["insight_mult"] += 0.08 * max(0, d.get("observatory", 1) - 1)
    mods["rare_relic_weight_bonus"] += 0.08 * max(0, d.get("observatory", 1) - 1)
    mods["grit_mult"] += 0.08 * max(0, d.get("relic_forge", 1) - 1)
    mods["boss_damage_mult"] += 0.08 * max(0, d.get("relic_forge", 1) - 1)
    mods["salvage_mult"] += 0.10 * max(0, d.get("guildhall", 1) - 1)
    mods["overdue_mult"] += 0.10 * max(0, d.get("guildhall", 1) - 1)
    mods["gold_mult"] += 0.08 * max(0, d.get("wayfarer_market", 1) - 1)
    mods["shop_discount"] += 0.02 * max(0, d.get("wayfarer_market", 1) - 1)
    mods["flow_gain_bonus"] += 0.06 * max(0, d.get("chronicle_vault", 1) - 1)
    mods["comet_bonus_mult"] += 0.15 * max(0, d.get("chronicle_vault", 1) - 1)

    # 3. Completed Great Wonders
    wonder_map = {w.wonder_id: w for w in GREAT_WONDERS}
    for wid in citadel.completed_wonders:
        wdef = wonder_map.get(wid)
        if wdef is not None:
            for k, v in wdef.effects.items():
                mods[k] = mods.get(k, 0.0) + v

    # 4. Active Continent Expedition Relics
    if state.continent is not None:
        for rid in state.continent.expedition_relics:
            rdef = RELICS.get(rid)
            if rdef is None:
                continue
            forge_lvl = citadel.forged_relic_levels.get(rid, 0)
            forge_scale = 1.0 + 0.15 * forge_lvl
            for k, v in rdef.effects.items():
                mods[k] = mods.get(k, 0.0) + v * forge_scale

    # 5. Completed Continent Monuments (+4% all yields & +15 boss power each)
    monument_count = len(state.monuments)
    if monument_count > 0:
        mods["gold_mult"] += 0.04 * monument_count
        mods["grit_mult"] += 0.04 * monument_count
        mods["insight_mult"] += 0.04 * monument_count
        mods["salvage_mult"] += 0.04 * monument_count
        mods["boss_power"] += 15.0 * monument_count

    # 6. Modest Ancient Foundation veteran perk (celebrates 120k history without skipping progression)
    if citadel.legacy_foundation_tier > 0:
        ft = citadel.legacy_foundation_tier
        mods["gold_mult"] += 0.02 * ft
        mods["insight_mult"] += 0.02 * ft
        mods["salvage_mult"] += 0.02 * ft

    mods["shop_discount"] = min(0.45, mods["shop_discount"])
    return mods
