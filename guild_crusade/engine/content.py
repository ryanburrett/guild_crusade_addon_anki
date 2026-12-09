"""Static multi-year campaign content: 8 Heroes (with full RPG stats, Skills & Mythic Heirlooms),
8 Biomes (with Boss Traits), 22 Relics, 6 Citadel Districts, 4 Great Wonders."""

from __future__ import annotations

import html as _html
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class GuildClassDef:
    class_id: str
    name: str
    role: str
    tier: str  # "core" | "prestige"
    # Core 5 RPG Combat Stats at Rank 1
    base_hp: int
    base_atk: int
    base_def: int
    base_crit: float   # 0.10 = 10%
    base_dodge: float  # 0.08 = 8%
    aggro_weight: float  # Tanks ~2.2, Bruisers ~1.6, Backline ~0.8
    def_per_rank: int
    # Signature Skill + Evolved Awakening (Ultra-Rare Permanent Find)
    skill_id: str
    skill_name: str
    skill_cooldown: int
    skill_desc: str
    awakened_skill_name: str
    awakened_skill_desc: str
    # Ultra-Rare Permanent Signature Mythic Weapon
    mythic_weapon_name: str
    mythic_weapon_desc: str
    mythic_weapon_atk: int
    mythic_weapon_hp: int
    mythic_weapon_crit: float
    # Anki Campaign Economy Passives
    stat_tags: tuple[str, ...]
    description: str
    unlock_insight: int
    unlock_gold: int
    post_skirmish_heal: int = 0
    post_skirmish_heal_pct: float = 0.0
    gold_mult: float = 0.0
    grit_mult: float = 0.0
    insight_mult: float = 0.0
    salvage_mult: float = 0.0
    flow_bonus: float = 0.0
    shop_discount: float = 0.0
    comet_bonus: float = 0.0
    rare_relic_bonus: float = 0.0


@dataclass(frozen=True)
class RelicDef:
    relic_id: str
    name: str
    rarity: str
    cost_gold: int
    stat_tags: tuple[str, ...]
    description: str
    effects: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class ShrineChoiceDef:
    choice_id: str
    label: str
    stat_tags: tuple[str, ...]
    description: str
    cost: dict[str, float] = field(default_factory=dict)
    reward: dict[str, float] = field(default_factory=dict)
    hp_delta: int = 0
    grant_relic_rarity: str = ""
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
    primary_resource: str
    base_cost: dict[str, float]
    cost_growth: float
    max_level: int
    stat_tag: str


@dataclass(frozen=True)
class WonderDef:
    wonder_id: str
    name: str
    description: str
    total_salvage_required: int
    stat_tags: tuple[str, ...]
    passive_summary: str
    effects: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class BiomeDef:
    biome_id: str
    name: str
    accent_hex: str
    bg_tint_hex: str
    boss_titles: tuple[str, ...]
    boss_trait_id: str
    boss_trait_name: str
    boss_trait_desc: str


@dataclass(frozen=True)
class EnemyArchetypeDef:
    archetype_id: str
    label: str
    row: str  # "front" | "back"
    hp_mult: float
    atk_mult: float
    def_mult: float
    crit: float
    dodge: float
    aggro_weight: float
    vfx: str
    kit_desc: str


ENEMY_ARCHETYPES: dict[str, EnemyArchetypeDef] = {
    "raider": EnemyArchetypeDef(
        "raider", "Raider", "front",
        hp_mult=1.00, atk_mult=1.00, def_mult=1.00, crit=0.09, dodge=0.05, aggro_weight=1.3,
        vfx="enemy_strike", kit_desc="Frontline bruiser; Sunder Strikes deal +35% bonus damage to Shields.",
    ),
    "brute": EnemyArchetypeDef(
        "brute", "Brute", "front",
        hp_mult=1.35, atk_mult=0.90, def_mult=1.35, crit=0.06, dodge=0.02, aggro_weight=2.1,
        vfx="enemy_strike", kit_desc="Reactively Guards wounded or Marked allies; uses Crushing Blow when alone.",
    ),
    "marksman": EnemyArchetypeDef(
        "marksman", "Marksman", "back",
        hp_mult=0.72, atk_mult=1.10, def_mult=0.65, crit=0.20, dodge=0.12, aggro_weight=0.7,
        vfx="enemy_arrow", kit_desc="Snipes Healers & low-DEF backliners; fires Armor-Piercing Bodkin Shots into Taunt.",
    ),
    "hex_shaman": EnemyArchetypeDef(
        "hex_shaman", "Hex-Shaman", "back",
        hp_mult=0.78, atk_mult=0.86, def_mult=0.72, crit=0.08, dodge=0.08, aggro_weight=0.75,
        vfx="enemy_hex", kit_desc="Emergency-mends hurt allies, cleanses heavy Venom, or curses Heroes with Anti-Heal Bog Hex.",
    ),
    "stalker": EnemyArchetypeDef(
        "stalker", "Stalker", "front",
        hp_mult=0.76, atk_mult=1.02, def_mult=0.65, crit=0.16, dodge=0.18, aggro_weight=0.95,
        vfx="enemy_strike", kit_desc="High-dodge predator; pounces on wounded (<40% HP) Heroes with Blood-Scent Strikes.",
    ),
    "boss_guard": EnemyArchetypeDef(
        "boss_guard", "Boss Guard", "front",
        hp_mult=1.15, atk_mult=0.92, def_mult=1.22, crit=0.10, dodge=0.05, aggro_weight=1.8,
        vfx="enemy_strike", kit_desc="Elite Boss Escort intercepting to Guard wounded/Marked Bosses.",
    ),
    "cinder_acolyte": EnemyArchetypeDef(
        "cinder_acolyte", "Cinder Acolyte", "back",
        hp_mult=0.78, atk_mult=0.95, def_mult=0.68, crit=0.12, dodge=0.08, aggro_weight=0.75,
        vfx="enemy_ember", kit_desc="Pyromancer hurling Ember Volley to splash stacking Burn (6 Fire dmg/round) across Heroes.",
    ),
    "sapper_breaker": EnemyArchetypeDef(
        "sapper_breaker", "Sapper Breaker", "front",
        hp_mult=1.12, atk_mult=0.98, def_mult=1.08, crit=0.09, dodge=0.04, aggro_weight=1.65,
        vfx="enemy_strike", kit_desc="Siege specialist dealing 2.0× damage to Shields & inflicting Shattered Armor (-30% DEF).",
    ),
    "war_drummer": EnemyArchetypeDef(
        "war_drummer", "War Drummer", "back",
        hp_mult=0.88, atk_mult=0.80, def_mult=0.82, crit=0.07, dodge=0.06, aggro_weight=0.80,
        vfx="enemy_drum", kit_desc="Beats a War-Drum rallying ALL allies with Frenzy (+20% ATK for 2 turns); high-priority target.",
    ),
    "bone_colossus": EnemyArchetypeDef(
        "bone_colossus", "Bone Colossus", "front",
        hp_mult=1.42, atk_mult=0.88, def_mult=1.45, crit=0.05, dodge=0.02, aggro_weight=2.2,
        vfx="enemy_strike", kit_desc="Armored skeletal juggernaut that raises a heavy Bone Bastion Shield every 3rd turn.",
    ),
    "shadow_wraith": EnemyArchetypeDef(
        "shadow_wraith", "Shadow Wraith", "back",
        hp_mult=0.72, atk_mult=0.96, def_mult=0.60, crit=0.16, dodge=0.22, aggro_weight=0.70,
        vfx="enemy_hex", kit_desc="Elusive phantom (22% Dodge); Veil Strike chills Heroes with Weakened (-20% ATK for 2 turns).",
    ),
    "blood_cultist": EnemyArchetypeDef(
        "blood_cultist", "Blood Cultist", "back",
        hp_mult=0.82, atk_mult=0.92, def_mult=0.72, crit=0.11, dodge=0.09, aggro_weight=0.78,
        vfx="enemy_hex", kit_desc="Blood mage siphoning Hero Vitality to heal the most wounded enemy ally.",
    ),
}

# Biome-weighted thematic enemy pools (frontline, backline) so every Biome feels distinct!
BIOME_ENEMY_ROSTERS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "ashen_steppe": (("raider", "sapper_breaker", "brute"), ("cinder_acolyte", "war_drummer", "marksman")),
    "sunken_archives": (("bone_colossus", "brute", "stalker"), ("shadow_wraith", "hex_shaman", "blood_cultist")),
    "ironreach_peaks": (("sapper_breaker", "bone_colossus", "brute"), ("war_drummer", "marksman", "cinder_acolyte")),
    "verdant_bastion": (("stalker", "brute", "raider"), ("hex_shaman", "marksman", "war_drummer")),
    "obsidian_spire": (("bone_colossus", "stalker", "sapper_breaker"), ("shadow_wraith", "blood_cultist", "cinder_acolyte")),
    "amber_dunes": (("stalker", "raider", "sapper_breaker"), ("cinder_acolyte", "marksman", "shadow_wraith")),
    "frostveil_tundra": (("bone_colossus", "brute", "raider"), ("marksman", "war_drummer", "shadow_wraith")),
    "gilded_marsh": (("brute", "stalker", "raider"), ("hex_shaman", "blood_cultist", "war_drummer")),
}

# Second distinct Boss trait/kit per Biome (16 unique Boss kits total!)
BIOME_ALT_BOSS_TRAITS: dict[str, tuple[str, str, str]] = {
    "ashen_steppe": (
        "ash_storm",
        "Ash Storm",
        "Hurls a blazing ash cloud that splashes Fire damage and stacking Burn across ALL Heroes.",
    ),
    "sunken_archives": (
        "crushing_tide",
        "Crushing Tide",
        "Unleashes a tidal surge dealing 2.0× Shield damage and Shattered Armor (-30% DEF).",
    ),
    "ironreach_peaks": (
        "seismic_slam",
        "Seismic Slam",
        "Shatters the earth for heavy AoE impact and inflicts Shattered Armor (-30% DEF).",
    ),
    "verdant_bastion": (
        "spore_bloom",
        "Spore Bloom",
        "Releases toxic spores inflicting Bog Venom on all Heroes while mending its own Vitality.",
    ),
    "obsidian_spire": (
        "void_rift",
        "Void Rift",
        "Tears an armor-piercing shadow rift that Weakens (-20% ATK) afflicted Heroes.",
    ),
    "amber_dunes": (
        "sand_vortex",
        "Sand Vortex",
        "Whips up a scouring vortex that raises a Sand Shield and Weakens (-20% ATK) the squad.",
    ),
    "frostveil_tundra": (
        "avalanche_crash",
        "Avalanche Crash",
        "Crushes the frontline with glacial boulders, shattering armor (-30% DEF) & raising Frost Shield.",
    ),
    "gilded_marsh": (
        "hydra_regrowth",
        "Hydra Regrowth",
        "Rallies in Frenzy (+20% ATK) and regenerates missing Vitality each cycle.",
    ),
}


CORE_STARTER_IDS: tuple[str, ...] = (
    "vanguard",
    "archivist",
    "cartographer",
    "alchemist",
    "sentinel",
)

PRESTIGE_CLASS_IDS: tuple[str, ...] = (
    "chronomancer",
    "siegebreaker",
    "astral_warden",
)

GUILD_CLASSES: dict[str, GuildClassDef] = {
    "vanguard": GuildClassDef(
        class_id="vanguard",
        name="Iron Vanguard",
        role="Frontline Tank",
        tier="core",
        base_hp=125, base_atk=16, base_def=9, base_crit=0.10, base_dodge=0.05,
        aggro_weight=2.4, def_per_rank=2,
        skill_id="aegis_bulwark",
        skill_name="Aegis Bulwark",
        skill_cooldown=2,
        skill_desc="Shield-slams for 135% ATK, gains a heavy Shield, and Taunts ALL living enemies.",
        awakened_skill_name="Aegis Bastion",
        awakened_skill_desc="AWAKENED: Shield-slams for 165% ATK and shields ALL 3 allies while Taunting every foe.",
        mythic_weapon_name="Sunforged Bulwark",
        mythic_weapon_desc="+45 HP, +8 ATK, +4% Crit; starts every battle with +25 Shield.",
        mythic_weapon_atk=8, mythic_weapon_hp=45, mythic_weapon_crit=0.04,
        stat_tags=("Frontline Tank", "+14% Grit", "All-Foe Taunt"),
        description="Steadfast shieldbearer drawing enemy blows and boosting Grit.",
        unlock_insight=120, unlock_gold=160,
        grit_mult=0.14,
    ),
    "archivist": GuildClassDef(
        class_id="archivist",
        name="Grand Archivist",
        role="Armor-Shred Mage",
        tier="core",
        base_hp=88, base_atk=20, base_def=4, base_crit=0.16, base_dodge=0.10,
        aggro_weight=0.8, def_per_rank=1,
        skill_id="arcane_shatter",
        skill_name="Arcane Shatter",
        skill_cooldown=2,
        skill_desc="Blasts primary foe for 145% ATK (piercing DEF & shredding Armor) and splashes shards onto 2 other foes.",
        awakened_skill_name="Runic Cataclysm",
        awakened_skill_desc="AWAKENED: 185% ATK piercing blast + heavy Armor shred & arcane splash across ALL foes.",
        mythic_weapon_name="Whispering Grimoire",
        mythic_weapon_desc="+20 HP, +12 ATK, +6% Crit; Arcane Shatter shreds double Armor.",
        mythic_weapon_atk=12, mythic_weapon_hp=20, mythic_weapon_crit=0.06,
        stat_tags=("AoE Armor Shred", "+20% Insight", "+6% Rare Relics"),
        description="Channeler of forgotten lore extracting rich Insight from Again reviews.",
        unlock_insight=120, unlock_gold=160,
        insight_mult=0.20, rare_relic_bonus=0.06,
    ),
    "cartographer": GuildClassDef(
        class_id="cartographer",
        name="Wayfinder Cartographer",
        role="High-Crit Striker",
        tier="core",
        base_hp=90, base_atk=21, base_def=4, base_crit=0.24, base_dodge=0.16,
        aggro_weight=0.85, def_per_rank=1,
        skill_id="mark_volley",
        skill_name="Mark & Volley",
        skill_cooldown=2,
        skill_desc="Marks primary foe (+25% dmg taken for 2 rounds) and fires a high-crit volley hitting up to 3 enemies.",
        awakened_skill_name="Deadeye Horizon",
        awakened_skill_desc="AWAKENED: Guaranteed Critical Volley hitting up to 3 enemies + Marks primary for 3 rounds.",
        mythic_weapon_name="Comet-Glass Longbow",
        mythic_weapon_desc="+20 HP, +11 ATK, +10% Crit; critical hits deal 2.0× damage.",
        mythic_weapon_atk=11, mythic_weapon_hp=20, mythic_weapon_crit=0.10,
        stat_tags=("Multi-Volley Crit", "+20% Salvage", "Marks Target"),
        description="Eagle-eyed scout marking weak points and harvesting overdue Salvage.",
        unlock_insight=120, unlock_gold=160,
        salvage_mult=0.20,
    ),
    "alchemist": GuildClassDef(
        class_id="alchemist",
        name="Gilded Alchemist",
        role="Venom & Debuffer",
        tier="core",
        base_hp=94, base_atk=17, base_def=5, base_crit=0.14, base_dodge=0.12,
        aggro_weight=0.9, def_per_rank=1,
        skill_id="blight_flask",
        skill_name="Blight Flask",
        skill_cooldown=2,
        skill_desc="Hurls corrosive venom splashing up to 3 enemies with damage + stacking Poison DoT each round.",
        awakened_skill_name="Alchemical Plaguesurge",
        awakened_skill_desc="AWAKENED: Splashes heavy Venom onto up to 3 foes AND detonates existing Poison instantly.",
        mythic_weapon_name="Gilded Blight-Censer",
        mythic_weapon_desc="+28 HP, +10 ATK, +5% Crit; Poison stacks deal +40% damage.",
        mythic_weapon_atk=10, mythic_weapon_hp=28, mythic_weapon_crit=0.05,
        stat_tags=("Splash Venom", "+20% Gold", "-8% Shop Cost"),
        description="Alchemist melting Swarms and high-HP Bosses with venom while boosting Gold.",
        unlock_insight=140, unlock_gold=180,
        gold_mult=0.20, shop_discount=0.08,
    ),
    "sentinel": GuildClassDef(
        class_id="sentinel",
        name="Lantern Sentinel",
        role="Healer & Support",
        tier="core",
        base_hp=105, base_atk=14, base_def=6, base_crit=0.12, base_dodge=0.08,
        aggro_weight=1.1, def_per_rank=1,
        skill_id="beacon_mend",
        skill_name="Beacon Mend",
        skill_cooldown=3,
        skill_desc="Heals the most wounded ally (+25% Shield) AND fires a Radiant Smite (55% ATK, 20% DEF pierce) at the primary foe. Repeated casts suffer mild Healing Fatigue.",
        awakened_skill_name="Sanctuary Dawn",
        awakened_skill_desc="AWAKENED: Heals ALL wounded living allies (+25% Shield on lowest HP) AND blasts the primary foe with Radiant Smite (75% ATK, 20% DEF pierce).",
        mythic_weapon_name="Dawnbreaker Beacon",
        mythic_weapon_desc="+35 HP, +7 ATK, +5% Crit; heals are +35% stronger.",
        mythic_weapon_atk=7, mythic_weapon_hp=35, mythic_weapon_crit=0.05,
        stat_tags=("Healer + Smite", "+16% Flow", "+12% Insight"),
        description="Watchman sustaining party Vitality through brutal Regions while channeling Insight and Flow.",
        unlock_insight=140, unlock_gold=180,
        post_skirmish_heal_pct=0.06,
        flow_bonus=0.16, gold_mult=0.08, insight_mult=0.12,
    ),
    # 3 Prestige Citadel Classes
    "chronomancer": GuildClassDef(
        class_id="chronomancer",
        name="Chronomancer",
        role="Prestige • Haste",
        tier="prestige",
        base_hp=96, base_atk=20, base_def=5, base_crit=0.18, base_dodge=0.15,
        aggro_weight=0.85, def_per_rank=1,
        skill_id="time_warp",
        skill_name="Time Warp",
        skill_cooldown=2,
        skill_desc="Strikes for 125% ATK and grants your strongest ally an immediate bonus attack.",
        awakened_skill_name="Temporal Cascade",
        awakened_skill_desc="AWAKENED: Strikes for 145% ATK and grants TWO allies immediate bonus attacks.",
        mythic_weapon_name="Chrono-Astrolabe Staff",
        mythic_weapon_desc="+26 HP, +12 ATK, +7% Crit; +8% party Dodge.",
        mythic_weapon_atk=12, mythic_weapon_hp=26, mythic_weapon_crit=0.07,
        stat_tags=("Bonus Attacks", "+26% Flow", "+15% Insight"),
        description="Bends battle tempo to trigger extra ally strikes and amplify Deep Flow.",
        unlock_insight=300, unlock_gold=380,
        flow_bonus=0.26, insight_mult=0.15,
    ),
    "siegebreaker": GuildClassDef(
        class_id="siegebreaker",
        name="Obsidian Siegebreaker",
        role="Prestige • Bruiser",
        tier="prestige",
        base_hp=135, base_atk=25, base_def=8, base_crit=0.15, base_dodge=0.05,
        aggro_weight=1.9, def_per_rank=2,
        skill_id="molten_shatter",
        skill_name="Molten Shatter",
        skill_cooldown=3,
        skill_desc="Crushes primary foe for 185% ATK and unleashes a molten shockwave cleaving & weakening other foes.",
        awakened_skill_name="Cataclysmic Anvil",
        awakened_skill_desc="AWAKENED: Devastating 225% ATK slam (65% Stun on primary) + molten cleave across ALL foes.",
        mythic_weapon_name="Volcanic World-Cleaver",
        mythic_weapon_desc="+40 HP, +16 ATK, +6% Crit; heavy strikes ignore 30% DEF.",
        mythic_weapon_atk=16, mythic_weapon_hp=40, mythic_weapon_crit=0.06,
        stat_tags=("Cleave Bruiser", "+15% Grit", "Weakens Foes"),
        description="Volcanic juggernaut shattering Bosses & Swarms with molten warhammer shockwaves.",
        unlock_insight=420, unlock_gold=520,
        grit_mult=0.15, salvage_mult=0.08,
    ),
    "astral_warden": GuildClassDef(
        class_id="astral_warden",
        name="Astral Warden",
        role="Prestige • Executioner",
        tier="prestige",
        base_hp=108, base_atk=24, base_def=6, base_crit=0.22, base_dodge=0.14,
        aggro_weight=1.0, def_per_rank=1,
        skill_id="starfall_smite",
        skill_name="Starfall Smite",
        skill_cooldown=2,
        skill_desc="Calls down 160% ATK cosmic true damage (ignores all DEF), +25% vs. Bosses.",
        awakened_skill_name="Supernova Verdict",
        awakened_skill_desc="AWAKENED: 215% ATK true damage (+35% vs. Bosses) and heals self for 20% of damage.",
        mythic_weapon_name="Cometforged Halberd",
        mythic_weapon_desc="+30 HP, +15 ATK, +8% Crit; +15% true-damage bonus on crits.",
        mythic_weapon_atk=15, mythic_weapon_hp=30, mythic_weapon_crit=0.08,
        stat_tags=("True Damage", "+35% Comets", "+22% Salvage"),
        description="Celestial executioner slicing through armored Bosses and hunting ≤1% Comets.",
        unlock_insight=460, unlock_gold=560,
        salvage_mult=0.22, comet_bonus=0.35, rare_relic_bonus=0.14,
    ),
}

RELICS: dict[str, RelicDef] = {
    # --- 8 Common Relics: strictly 1 clean, unmistakable buff each ---
    "whetstone_charm": RelicDef(
        "whetstone_charm", "Whetstone Charm", "common", 55,
        ("+2 Hero ATK",), "A river-smoothed sharpening stone hung from every veteran's belt.",
        {"party_atk": 2.0},
    ),
    "iron_pauldron": RelicDef(
        "iron_pauldron", "Iron Pauldron", "common", 55,
        ("+2 Hero DEF",), "Hammered frontier plate scarred by a hundred border skirmishes.",
        {"armor_bonus": 2.0},
    ),
    "campfire_kettle": RelicDef(
        "campfire_kettle", "Campfire Kettle", "common", 55,
        ("+12 Hero HP",), "A soot-blackened copper pot that turns hardtack and rain into warmth.",
        {"max_hp_bonus": 12.0},
    ),
    "brass_compass": RelicDef(
        "brass_compass", "Brass Compass", "common", 55,
        ("+4% Crit Chance",), "Its needle trembles toward the slightest crack in an enemy's stance.",
        {"crit_bonus": 0.04},
    ),
    "merchant_seal": RelicDef(
        "merchant_seal", "Merchant's Wax Seal", "common", 50,
        ("+16% Gold Yield",), "Stamped in gilded crimson by the Wayfarer Trade Syndicate.",
        {"gold_mult": 0.16},
    ),
    "ink_stained_quill": RelicDef(
        "ink_stained_quill", "Ink-Stained Quill", "common", 50,
        ("+18% Insight Yield",), "Every mistake inked in its margins becomes tomorrow's mastery.",
        {"insight_mult": 0.18},
    ),
    "lantern_oil": RelicDef(
        "lantern_oil", "Amber Lantern Oil", "common", 50,
        ("+18% Grit Yield",), "Burns steady and bright through the longest, hardest watch.",
        {"grit_mult": 0.18},
    ),
    "salvager_hook": RelicDef(
        "salvager_hook", "Salvager's Hook", "common", 55,
        ("+22% Overdue Salvage",), "Forged to haul forgotten treasures back out of buried ruins.",
        {"overdue_mult": 0.22},
    ),
    # --- 8 Uncommon Relics: strictly 1 stronger focused buff each ---
    "guild_banner": RelicDef(
        "guild_banner", "Guild Battle Standard", "uncommon", 95,
        ("+4 Hero ATK",), "Torn silk embroidered with the oaths of past expeditions.",
        {"party_atk": 4.0},
    ),
    "tempered_buckler": RelicDef(
        "tempered_buckler", "Tempered Buckler", "uncommon", 95,
        ("+14 Start Shield",), "Quenched in glacial run-off to turn aside the opening volley.",
        {"start_shield": 14.0},
    ),
    "scholars_monocle": RelicDef(
        "scholars_monocle", "Scholar's Monocle", "uncommon", 90,
        ("+12% Skill Power",), "A crystal lens ground in the Grand Observatory's upper spire.",
        {"skill_mult": 0.12},
    ),
    "wayfarer_cloak": RelicDef(
        "wayfarer_cloak", "Wayfarer's Cloak", "uncommon", 90,
        ("+6% Dodge Chance",), "Woven from mist-dyed wool that blurs a traveller's silhouette.",
        {"dodge_bonus": 0.06},
    ),
    "silver_astrolabe": RelicDef(
        "silver_astrolabe", "Silver Astrolabe", "uncommon", 95,
        ("+28% Salvage Yield",), "Nested silver rings tuned to locate sunken vaults and ancient wrecks.",
        {"salvage_mult": 0.28},
    ),
    "hourglass_vial": RelicDef(
        "hourglass_vial", "Hourglass Vial", "uncommon", 90,
        ("+30% Flow Speed",), "Fine quartz sand that falls in quiet rhythm with deep concentration.",
        {"flow_gain_bonus": 0.30},
    ),
    "bloodfire_cleaver": RelicDef(
        "bloodfire_cleaver", "Bloodfire Cleaver", "uncommon", 95,
        ("+20% Attack Cleave",), "A jagged ember-etched edge that sends sparks arcing across packed ranks.",
        {"cleave_ratio": 0.20},
    ),
    "thornmail_sigil": RelicDef(
        "thornmail_sigil", "Thornmail Sigil", "uncommon", 90,
        ("+6 Thorns Reflect",), "Briar-iron filigree that punishes every reckless blow.",
        {"thorns_damage": 6.0},
    ),
    # --- 6 Rare Relics: 2 synergistic buffs each ---
    "reapers_aegis": RelicDef(
        "reapers_aegis", "Reaper's Aegis", "rare", 155,
        ("+10 Shield on KO", "+14 Hero HP"), "An obsidian ward that drinks the fading resolve of fallen foes.",
        {"on_kill_shield": 10.0, "max_hp_bonus": 14.0},
    ),
    "aether_furnace": RelicDef(
        "aether_furnace", "Aether Furnace", "rare", 155,
        ("+5 Hero ATK", "+3 Hero DEF"), "A humming pocket-brazier that tempers steel mid-march.",
        {"party_atk": 5.0, "armor_bonus": 3.0},
    ),
    "obsidian_codex": RelicDef(
        "obsidian_codex", "Obsidian Codex", "rare", 155,
        ("+16% Skill Power", "+35% Insight"), "A clasped archive of forbidden margin notes from vanished scholars.",
        {"skill_mult": 0.16, "insight_mult": 0.35},
    ),
    "chronicle_prism": RelicDef(
        "chronicle_prism", "Chronicle Prism", "rare", 160,
        ("+7% Crit Chance", "+25% Gold"), "Splits lantern light into gilded facets that glint on hidden seams.",
        {"crit_bonus": 0.07, "gold_mult": 0.25},
    ),
    "reclaimers_crown": RelicDef(
        "reclaimers_crown", "Reclaimer's Crown", "rare", 165,
        ("+20 Hero HP", "+40% Overdue Salvage"), "A weathered circlet worn by those who return for what was left behind.",
        {"max_hp_bonus": 20.0, "overdue_mult": 0.40},
    ),
    "vault_ledger": RelicDef(
        "vault_ledger", "Gilded Vault Ledger", "rare", 150,
        ("+32% Gold", "-18% Outpost Prices"), "Every frontier quartermaster recognizes its counter-signed seal.",
        {"gold_mult": 0.32, "shop_discount": 0.18},
    ),
    # --- 3 Mythic Relics: 2-3 dramatic capstone buffs each ---
    "starforged_sextant": RelicDef(
        "starforged_sextant", "Starforged Sextant", "mythic", 240,
        ("+6 Hero ATK", "+8% Crit", "+25% All Yields"),
        "A celestial instrument hammered from fallen starlight to chart unknown skies.",
        {"party_atk": 6.0, "crit_bonus": 0.08, "gold_mult": 0.25, "grit_mult": 0.25, "insight_mult": 0.25, "salvage_mult": 0.25},
    ),
    "heart_of_the_atlas": RelicDef(
        "heart_of_the_atlas", "Heart of the Atlas", "mythic", 245,
        ("+28 Hero HP", "+7% Dodge", "+55% Overdue Salvage"),
        "A warm crystalline core said to beat in time with every forgotten frontier.",
        {"max_hp_bonus": 28.0, "dodge_bonus": 0.07, "overdue_mult": 0.55},
    ),
    "crown_of_endurance": RelicDef(
        "crown_of_endurance", "Crown of Endurance", "mythic", 245,
        ("+6 Hero ATK", "+4 Hero DEF", "+20 Start Shield"),
        "Unbroken sovereign gold carried across countless winters without a single crack.",
        {"party_atk": 6.0, "armor_bonus": 4.0, "start_shield": 20.0},
    ),
}

SHRINE_EVENTS: tuple[ShrineEventDef, ...] = (
    ShrineEventDef(
        "sunken_archive",
        "The Sunken Archive",
        "Flooded scriptorium doors stand ajar before the rising tide.",
        (
            ShrineChoiceDef(
                "decode_scrolls", "Transcribe Fragile Scrolls",
                ("+80 Insight", "+35 Salvage"),
                "Recover ancient research before the water rises.",
                reward={"insight": 80, "salvage": 35},
            ),
            ShrineChoiceDef(
                "salvage_brass", "Haul Gilded Astrolabes",
                ("+115 Gold", "+45 Grit"),
                "Fill your packs with heavy trade relics.",
                reward={"gold": 115, "grit": 45},
            ),
        ),
    ),
    ShrineEventDef(
        "wandering_smith",
        "The Wandering Siege-Smith",
        "A glowing brazier burns beside a lone frontier anvil.",
        (
            ShrineChoiceDef(
                "pay_temper", "Master-Temper Weapons",
                ("-50 Gold", "-20% Boss HP", "+60 Grit"),
                "Weaken the Region Boss before your showdown.",
                cost={"gold": 50},
                reward={"grit": 60},
                boss_damage_pct=0.20,
            ),
            ShrineChoiceDef(
                "rest_hearth", "Rest Beside the Forge",
                ("+22% Squad HP", "+45 Insight"),
                "Mend every hero's wounds and trade field notes by the fire.",
                reward={"insight": 45},
                hp_delta=22,
            ),
        ),
    ),
    ShrineEventDef(
        "obsidian_obelisk",
        "The Obsidian Obelisk",
        "Dark stone hums with memories of older expeditions.",
        (
            ShrineChoiceDef(
                "blood_oath", "Blood-Oath Communion",
                ("-18% Squad HP", "Mystery Rare+ Relic"),
                "Endure the obelisk's sting to crack open a sealed Rare or Mythic Relic.",
                hp_delta=-18,
                grant_relic_rarity="rare",
            ),
            ShrineChoiceDef(
                "harvest_dust", "Harvest Resonance Dust",
                ("+85 Salvage", "+55 Insight"),
                "Safely gather glowing shards around the base.",
                reward={"salvage": 85, "insight": 55},
            ),
        ),
    ),
    ShrineEventDef(
        "merchant_caravan",
        "Stranded Relic Caravan",
        "A gilded wagon's axle snapped on the frontier ridge.",
        (
            ShrineChoiceDef(
                "buy_crate", "Buy Sealed Relic Crate",
                ("-135 Gold", "Mystery Rare+ Relic"),
                "Crack open a sealed vault crate for a random Rare or Mythic Relic.",
                cost={"gold": 135},
                grant_relic_rarity="rare",
            ),
            ShrineChoiceDef(
                "escort_free", "Repair & Share Rations",
                ("+85 Gold", "+18% Squad HP", "+35 Salvage"),
                "Assist the merchants and share warm provisions.",
                reward={"gold": 85, "salvage": 35},
                hp_delta=18,
            ),
        ),
    ),
    ShrineEventDef(
        "watchtower_cache",
        "Forgotten Watchtower",
        "An intact Imperial signal tower overlooks the biome.",
        (
            ShrineChoiceDef(
                "light_beacon", "Ignite Reclamation Beacon",
                ("+95 Salvage", "+40 Gold"),
                "Signal Citadel scouts to drop Salvage supplies.",
                reward={"salvage": 95, "gold": 40},
            ),
            ShrineChoiceDef(
                "study_charts", "Claim Campaign Charts",
                ("+85 Insight", "-15% Boss HP"),
                "Uncover weaknesses in the Region Boss's defenses.",
                reward={"insight": 85},
                boss_damage_pct=0.15,
            ),
        ),
    ),
    ShrineEventDef(
        "echoing_vault",
        "The Echoing Vault",
        "Twin pedestals of amber and blackened iron gleam within.",
        (
            ShrineChoiceDef(
                "amber_pedestal", "Claim Amber Chalice",
                ("+100 Insight", "+16% Squad HP"),
                "Drink deeply of distilled lantern elixir.",
                reward={"insight": 100},
                hp_delta=16,
            ),
            ShrineChoiceDef(
                "iron_pedestal", "Claim Siege Standard",
                ("-22% Boss HP", "+70 Grit"),
                "Shatter the Boss's outer ward before arrival.",
                reward={"grit": 70},
                boss_damage_pct=0.22,
            ),
        ),
    ),
)

BIOMES: tuple[BiomeDef, ...] = (
    BiomeDef(
        "ashen_steppe", "Ashen Steppe", "#E09F5A", "#241D18",
        ("Cinderhorn Sovereign", "Ash-Crowned Warden", "Pyreback Colossus"),
        "scorching_cleave", "Scorching Cleave",
        "Every 3rd round, sweeps flames across ALL living heroes.",
    ),
    BiomeDef(
        "sunken_archives", "Sunken Archives", "#56B6C2", "#162127",
        ("Archivist of the Deep", "Tidebound Leviathan", "Ink-Veil Regent"),
        "abyssal_undertow", "Abyssal Undertow",
        "Strikes siphon a portion of damage dealt back as Boss Vitality.",
    ),
    BiomeDef(
        "ironreach_peaks", "Ironreach Peaks", "#9BA8B4", "#1C2026",
        ("Anvil-Breaker Titan", "Frostspire Matriarch", "Stormforged Sentinel"),
        "molten_carapace", "Molten Carapace",
        "High natural Armor; periodically raises a heavy Stone Shield.",
    ),
    BiomeDef(
        "verdant_bastion", "Verdant Bastion", "#6BBF7A", "#18231B",
        ("Briarheart Ancient", "Canopy Stag-Lord", "Mossbound Behemoth"),
        "briar_thorns", "Briar Thorns",
        "Reflects minor thorn damage back onto attackers and regenerates slowly.",
    ),
    BiomeDef(
        "obsidian_spire", "Obsidian Spire", "#B07CE8", "#201929",
        ("Starless Arbiter", "Obsidian Imperator", "Eclipse Warden"),
        "eclipse_nova", "Eclipse Nova",
        "Charges dark energy for a heavy armor-piercing Eclipse Strike every 3rd round.",
    ),
    BiomeDef(
        "amber_dunes", "Amber Dunes", "#E5C07B", "#262016",
        ("Sunscarred Pharaoh", "Mirage Wyrm", "Dune-Glass Monarch"),
        "solar_mirage", "Solar Mirage",
        "Elusive desert veil grants bonus Dodge and searing single-target crits.",
    ),
    BiomeDef(
        "frostveil_tundra", "Frostveil Tundra", "#7EC8E3", "#17202A",
        ("Glacier Sovereign", "Rime-Fang Alpha", "Boreal Automaton"),
        "glacial_ward", "Glacial Ward",
        "Begins battle encased in Frost Armor and chills heroes for steady chip damage.",
    ),
    BiomeDef(
        "gilded_marsh", "Gilded Marsh", "#C9B063", "#201F17",
        ("Fen-Crown Hydra", "Gilded Heron-King", "Mireforged Knight"),
        "venomous_maw", "Venomous Maw",
        "Multi-headed strikes inflict lingering Bog Venom across the party.",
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
        "hall_of_heroes", "Hall of Heroes",
        "Trains every Hero in your roster for higher combat Vitality and Attack.",
        "gold", {"gold": 120, "grit": 50}, 1.44, 25,
        "+10 Hero Max HP & +2 Hero ATK per level",
    ),
    "observatory": DistrictDef(
        "observatory", "Grand Observatory",
        "Fueled by Insight from honest Again reviews. Boosts Insight & Rare/Mythic Shop odds.",
        "insight", {"insight": 110, "salvage": 55}, 1.42, 25,
        "+8% Insight yield & +8% Rare Relic odds per level",
    ),
    "relic_forge": DistrictDef(
        "relic_forge", "Relic Forge",
        "Fueled by Grit from Hard & tough reviews. Empowers Signature Skills & Critical damage.",
        "grit", {"grit": 110, "salvage": 55}, 1.42, 25,
        "+8% Grit yield & +8% Signature Skill power per level",
    ),
    "guildhall": DistrictDef(
        "guildhall", "Reclamation Guildhall",
        "Fueled by Salvage from overdue & mature cards. Amplifies backlog Salvage yields.",
        "salvage", {"salvage": 140, "grit": 45}, 1.44, 25,
        "+10% Salvage & +10% Overdue backlog yield per level",
    ),
    "wayfarer_market": DistrictDef(
        "wayfarer_market", "Wayfarer Market",
        "Expands Guild trade routes, raising Gold earned and cutting Outpost Shop prices.",
        "gold", {"gold": 130, "salvage": 50}, 1.44, 20,
        "+8% Gold yield & -2% Outpost prices per level",
    ),
    "chronicle_vault": DistrictDef(
        "chronicle_vault", "Chronicle Vault",
        "Preserves multi-year memory, speeding Flow buildup and boosting ≤1% Comet loot.",
        "insight", {"insight": 95, "salvage": 75}, 1.46, 20,
        "+6% Flow gain & +15% Comet Encounter rewards per level",
    ),
}

GREAT_WONDERS: tuple[WonderDef, ...] = (
    WonderDef(
        "great_library",
        "The Great Library of Recall",
        "A towering archive cataloging hard-won knowledge across years of study.",
        total_salvage_required=3200,
        stat_tags=("+15% Insight", "+10% Gold", "+10% Skill Power"),
        passive_summary="Permanent +15% Insight, +10% Gold & +10% Hero Skill Power.",
        effects={"insight_mult": 0.15, "gold_mult": 0.10, "skill_mult": 0.10},
    ),
    WonderDef(
        "colossus_of_grit",
        "Colossus of Tempered Grit",
        "Iron harbor guardian forged from thousands of difficult reviews.",
        total_salvage_required=7500,
        stat_tags=("+20% Grit", "+25 Hero HP", "+4 Party DEF"),
        passive_summary="Permanent +20% Grit, +25 Max HP & +4 DEF for all Heroes.",
        effects={"grit_mult": 0.20, "max_hp_bonus": 25.0, "armor_bonus": 4.0},
    ),
    WonderDef(
        "astral_orrery",
        "The Astral Orrery",
        "Tracks multi-year intervals and Comet sightings across the night sky.",
        total_salvage_required=15000,
        stat_tags=("+25% Flow", "+20% Salvage", "+6% Party Crit"),
        passive_summary="Permanent +25% Flow buildup, +20% Salvage & +6% Crit.",
        effects={"flow_gain_bonus": 0.25, "salvage_mult": 0.20, "crit_bonus": 0.06},
    ),
    WonderDef(
        "bridge_of_continents",
        "Grand Bridge of Continents",
        "Unites every reclaimed frontier into one multi-year empire.",
        total_salvage_required=28000,
        stat_tags=("+35% Overdue", "+15% All Yields", "+8 Party ATK"),
        passive_summary="Permanent +35% Overdue, +15% All Yields & +8 Party ATK.",
        effects={
            "overdue_mult": 0.35,
            "gold_mult": 0.15,
            "grit_mult": 0.15,
            "insight_mult": 0.15,
            "salvage_mult": 0.15,
            "party_atk": 8.0,
        },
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


HERO_MAX_RANK = 25
MAX_RELIC_FORGE_TIER = 5
MAX_EXPEDITION_RELICS = 6
RELIC_DISMANTLE_INSIGHT = 35
RELIC_DISMANTLE_SALVAGE = 30
MAX_OUTPOST_PURCHASES = 3
MAX_ACTIVE_TONICS = 2
MAX_ACTIVE_REGION_BLESSINGS = 2
MAX_WHEEL_BANISHES = 2
WHEEL_BANISH_BASE_GOLD = 155
WHEEL_BANISH_REFUND_INSIGHT = 35
WHEEL_BANISH_REFUND_SALVAGE = 30


@dataclass(frozen=True)
class ShopEffectDef:
    effect_id: str
    category: str  # "tonic" | "blessing"
    name: str
    rarity: str  # "common" | "uncommon" | "rare" | "mythic"
    base_gold: int
    duration_badge: str  # "NEXT BATTLE ONLY" | "THIS REGION ONLY"
    stat_tags: tuple[str, ...]
    description: str
    effects: dict[str, float]
    effect_family: str = "general"
    exclusive_source: str = ""  # "" (shop + loot) | "shrine" | "convoy" | "battle"
    persists_region: bool = False  # True for Mythic exclusive elixirs that last the whole Region


@dataclass(frozen=True)
class ExpeditionScrollDef:
    scroll_id: str
    name: str
    rarity: str  # "common" | "uncommon" | "rare"
    effect_family: str  # "heal" | "boss_ward" | "economy" | "atk_crit"
    duration_badge: str
    stat_tags: tuple[str, ...]
    description: str
    art_key: str  # Key inside assets/items/<art_key>.jpg
    boss_damage_pct: float = 0.0
    heal_lowest_hero_pct: int = 0
    free_rerolls: int = 0
    bonus_insight: int = 0
    temp_polish_best_relic: int = 0
    fallback_salvage: int = 0


WAR_TONICS: dict[str, ShopEffectDef] = {
    "ironbark_draught": ShopEffectDef(
        "ironbark_draught", "tonic", "Ironbark Draught", "common", 45,
        "NEXT BATTLE ONLY",
        ("+15 Start Shield", "1 Fight"),
        "All 3 Heroes open your next Skirmish or Boss battle with +15 Shield. Consumed after that fight.",
        {"start_shield": 15.0},
        effect_family="shield",
    ),
    "whetstone_oil": ShopEffectDef(
        "whetstone_oil", "tonic", "Whetstone Oil", "common", 45,
        "NEXT BATTLE ONLY",
        ("+3 Hero ATK", "1 Fight"),
        "All 3 Heroes gain +3 Attack for your next Skirmish or Boss battle. Consumed after that fight.",
        {"party_atk": 3.0},
        effect_family="atk_crit",
    ),
    "quickstep_oil": ShopEffectDef(
        "quickstep_oil", "tonic", "Quickstep Oil", "common", 45,
        "NEXT BATTLE ONLY",
        ("+6% Crit Chance", "1 Fight"),
        "All 3 Heroes gain +6% Critical Strike Chance for your next Skirmish or Boss battle. Consumed after that fight.",
        {"crit_bonus": 0.06},
        effect_family="atk_crit",
    ),
    "sappers_vial": ShopEffectDef(
        "sappers_vial", "tonic", "Sapper's Vial", "common", 45,
        "NEXT BATTLE ONLY",
        ("+12% Skill Power", "1 Fight"),
        "All 3 Heroes gain +12% Signature Skill Power for your next Skirmish or Boss battle. Consumed after that fight.",
        {"skill_mult": 0.12},
        effect_family="skill_burst",
    ),
    "purifying_phial": ShopEffectDef(
        "purifying_phial", "tonic", "Purifying Phial", "uncommon", 75,
        "NEXT BATTLE ONLY",
        ("Venom & Hex Immune", "+12% Heal Power"),
        "Squad is immune to enemy Venom & Bog Hex anti-heal and heals +12% stronger in your next battle.",
        {"debuff_immune": 1.0, "heal_mult": 0.12},
        effect_family="heal",
    ),
    "sparkpowder_flask": ShopEffectDef(
        "sparkpowder_flask", "tonic", "Sparkpowder Flask", "uncommon", 80,
        "NEXT BATTLE ONLY",
        ("Skills Ready Round 1", "1 Fight"),
        "All 3 Heroes start your next battle with their Signature Skill cooldown ready on Round 1.",
        {"round1_skills_ready": 1.0},
        effect_family="skill_burst",
    ),
    "boss_bane_elixir": ShopEffectDef(
        "boss_bane_elixir", "tonic", "Boss-Bane Elixir", "rare", 115,
        "NEXT BATTLE ONLY",
        ("+12% DMG vs Bosses", "+6% Crit"),
        "Heroes gain +6% Crit Chance and deal +12% bonus damage to Boss enemies in your next battle.",
        {"boss_dmg_mult": 0.12, "crit_bonus": 0.06},
        effect_family="boss_ward",
    ),
    "phantom_smoke": ShopEffectDef(
        "phantom_smoke", "tonic", "Phantom Smoke", "rare", 110,
        "NEXT BATTLE ONLY",
        ("+10% Dodge", "+12% Attack Cleave"),
        "All 3 Heroes gain +10% Dodge Chance and +12% Basic Attack Cleave splash in your next battle.",
        {"dodge_bonus": 0.10, "cleave_ratio": 0.12},
        effect_family="shield",
    ),
    "phoenix_ember_tonic": ShopEffectDef(
        "phoenix_ember_tonic", "tonic", "Phoenix Ember Tonic", "mythic", 165,
        "NEXT BATTLE ONLY",
        ("1st KO Survives 25% HP", "+4 Hero ATK"),
        "All Heroes gain +4 ATK, and the first Hero who would fall in your next battle revives at 25% HP once.",
        {"phoenix_save": 1.0, "party_atk": 4.0},
        effect_family="heal",
    ),
    "aether_overdrive": ShopEffectDef(
        "aether_overdrive", "tonic", "Aether Overdrive", "mythic", 170,
        "NEXT BATTLE ONLY",
        ("+20% Skill Power", "Skills Ready R1", "+12 Shield"),
        "Signature Skills are ready on Round 1 with +20% Skill Power and +12 Start Shield in your next battle.",
        {"skill_mult": 0.20, "round1_skills_ready": 1.0, "start_shield": 12.0},
        effect_family="skill_burst",
    ),
    # --- Rare Location-Exclusive Mythic Elixirs (Persist for the ENTIRE Region — Never Sold in Outposts!) ---
    "sanctuary_ambrosia": ShopEffectDef(
        "sanctuary_ambrosia", "tonic", "Sanctuary Ambrosia", "mythic", 210,
        "SHRINE MYTHIC • THIS REGION",
        ("1st KO Revives 40% HP", "+20% Heal", "Debuff Immune", "Whole Region"),
        "Rare Ancient Shrine exclusive elixir! Persists all Region: grants Venom/Hex immunity, +20% Heal Power, and revives the first fallen Hero at 40% HP each battle.",
        {"phoenix_save": 1.0, "phoenix_save_hp_pct": 0.40, "heal_mult": 0.20, "debuff_immune": 1.0},
        effect_family="heal",
        exclusive_source="shrine",
        persists_region=True,
    ),
    "imperial_reserve_flask": ShopEffectDef(
        "imperial_reserve_flask", "tonic", "Imperial Reserve Flask", "mythic", 210,
        "CONVOY MYTHIC • THIS REGION",
        ("+25% Boss DMG", "+12% Crit", "+20 Shield", "Whole Region"),
        "Rare Supply Convoy exclusive vintage! Persists all Region: grants +25% Boss Damage, +12% Crit Chance, and +20 Start Shield in every fight.",
        {"boss_dmg_mult": 0.25, "crit_bonus": 0.12, "start_shield": 20.0},
        effect_family="boss_ward",
        exclusive_source="convoy",
        persists_region=True,
    ),
    "warlords_blood_distillate": ShopEffectDef(
        "warlords_blood_distillate", "tonic", "Warlord's Blood-Distillate", "mythic", 210,
        "SKIRMISH MYTHIC • THIS REGION",
        ("Skills Ready R1", "+25% Skill Power", "+15% Cleave", "Whole Region"),
        "Rare Elite Skirmish trophy elixir! Persists all Region: Signature Skills start ready on Round 1 with +25% Skill Power and +15% Attack Cleave.",
        {"round1_skills_ready": 1.0, "skill_mult": 0.25, "cleave_ratio": 0.15},
        effect_family="skill_burst",
        exclusive_source="battle",
        persists_region=True,
    ),
}


EXPEDITION_SCROLLS: dict[str, ExpeditionScrollDef] = {
    "triage_field_kit": ExpeditionScrollDef(
        scroll_id="triage_field_kit",
        name="Triage Field Kit",
        rarity="common",
        effect_family="heal",
        duration_badge="INSTANT TACTICAL",
        stat_tags=("+45% HP Lowest Hero", "Instant"),
        description="Emergency field surgery: immediately restores +45% Max HP to your most injured Hero.",
        art_key="triage_field_kit",
        heal_lowest_hero_pct=45,
    ),
    "cartographers_flare": ExpeditionScrollDef(
        scroll_id="cartographers_flare",
        name="Cartographer's Flare",
        rarity="common",
        effect_family="economy",
        duration_badge="INSTANT TACTICAL",
        stat_tags=("+1 Free Outpost Reroll", "+35 Insight"),
        description="Signal Citadel scouts to gain +1 Free Outpost Reroll and +35 Insight immediately.",
        art_key="cartographers_flare",
        free_rerolls=1,
        bonus_insight=35,
    ),
    "siege_barrage_scroll": ExpeditionScrollDef(
        scroll_id="siege_barrage_scroll",
        name="Siege Barrage Scroll",
        rarity="uncommon",
        effect_family="boss_ward",
        duration_badge="INSTANT TACTICAL",
        stat_tags=("-18% Boss HP", "Long-Range Strike"),
        description="Call down a Citadel artillery volley that immediately shatters -18% of the Region Boss's HP.",
        art_key="siege_barrage_scroll",
        boss_damage_pct=0.18,
    ),
    "relic_tempering_kit": ExpeditionScrollDef(
        scroll_id="relic_tempering_kit",
        name="Relic Tempering Kit",
        rarity="rare",
        effect_family="atk_crit",
        duration_badge="THIS CONTINENT",
        stat_tags=("+1 Temp Tier Best Relic", "+15% Relic Stats"),
        description="Immediately polishes your highest-rarity equipped Relic by +1 Temp Tier for this Continent (or grants +55 Salvage if pack is empty).",
        art_key="relic_tempering_kit",
        temp_polish_best_relic=1,
        fallback_salvage=55,
    ),
}


REGION_BLESSINGS: dict[str, ShopEffectDef] = {
    "marching_rations": ShopEffectDef(
        "marching_rations", "blessing", "Marching Rations", "common", 70,
        "THIS REGION ONLY",
        ("+8% Post-Skirmish Heal", "Until Boss Falls"),
        "Squad recovers +8% extra Max HP after every Skirmish until this Region Boss is defeated or reset.",
        {"post_skirmish_heal_pct": 0.08},
        effect_family="heal",
    ),
    "sharpened_banner": ShopEffectDef(
        "sharpened_banner", "blessing", "Sharpened Banner", "common", 75,
        "THIS REGION ONLY",
        ("+2 Hero ATK", "Until Boss Falls"),
        "All 3 Heroes gain +2 Attack for the remainder of this Region. Clears when this Region ends.",
        {"party_atk": 2.0},
        effect_family="atk_crit",
    ),
    "ironhide_vow": ShopEffectDef(
        "ironhide_vow", "blessing", "Ironhide Vow", "common", 70,
        "THIS REGION ONLY",
        ("+2 Hero DEF", "Until Boss Falls"),
        "All 3 Heroes fortify their armor with +2 DEF for every clash until this Region Boss falls.",
        {"armor_bonus": 2.0},
        effect_family="shield",
    ),
    "scavengers_compass": ShopEffectDef(
        "scavengers_compass", "blessing", "Scavenger's Compass", "common", 75,
        "THIS REGION ONLY",
        ("+14% Gold", "+14% Salvage"),
        "Marks rich frontier caches: earn +14% Gold and +14% Salvage from reviews until this Region ends.",
        {"gold_mult": 0.14, "salvage_mult": 0.14},
        effect_family="economy",
    ),
    "triage_satchel": ShopEffectDef(
        "triage_satchel", "blessing", "Triage Satchel", "common", 75,
        "THIS REGION ONLY",
        ("+6% Post-Skirmish Heal", "+5 Hero HP"),
        "Grants +5 Max HP and recovers +6% Squad HP after every Skirmish until this Region ends.",
        {"post_skirmish_heal_pct": 0.06, "max_hp_bonus": 5.0},
        effect_family="heal",
    ),
    "wayfarers_ward": ShopEffectDef(
        "wayfarers_ward", "blessing", "Wayfarer's Ward", "uncommon", 115,
        "THIS REGION ONLY",
        ("+10 Start Shield", "+1 Hero DEF"),
        "All 3 Heroes gain +10 Opening Shield and +1 DEF in every fight until this Region ends.",
        {"start_shield": 10.0, "armor_bonus": 1.0},
        effect_family="shield",
    ),
    "scholars_candle": ShopEffectDef(
        "scholars_candle", "blessing", "Scholar's Candle", "uncommon", 115,
        "THIS REGION ONLY",
        ("+10% All Yields", "Until Boss Falls"),
        "Earn +10% Gold, Grit, Insight & Salvage from card reviews until this Region ends.",
        {"gold_mult": 0.10, "grit_mult": 0.10, "insight_mult": 0.10, "salvage_mult": 0.10},
        effect_family="economy",
    ),
    "siege_sapper_charter": ShopEffectDef(
        "siege_sapper_charter", "blessing", "Siege Sapper Charter", "uncommon", 115,
        "THIS REGION ONLY",
        ("+15% Boss DMG", "+2 Hero ATK"),
        "Sapper munitions deal +15% bonus damage to the Region Boss and +2 Hero ATK until this Region ends.",
        {"boss_dmg_mult": 0.15, "party_atk": 2.0},
        effect_family="boss_ward",
    ),
    "foresight_lantern": ShopEffectDef(
        "foresight_lantern", "blessing", "Foresight Lantern", "uncommon", 115,
        "THIS REGION ONLY",
        ("+8% Squad Crit", "+5% Squad Dodge"),
        "Pierces battlefield fog: all 3 Heroes gain +8% Crit Chance and +5% Dodge until this Region ends.",
        {"crit_bonus": 0.08, "dodge_bonus": 0.05},
        effect_family="atk_crit",
    ),
    "alchemists_censer": ShopEffectDef(
        "alchemists_censer", "blessing", "Alchemist's Censer", "uncommon", 115,
        "THIS REGION ONLY",
        ("Hex & Venom Immune", "+12% Heal Power"),
        "Purifying incense shields all 3 Heroes from Bog Hex & Bog Venom and boosts healing by +12% all Region.",
        {"debuff_immune": 1.0, "heal_mult": 0.12},
        effect_family="heal",
    ),
    "bounty_charter": ShopEffectDef(
        "bounty_charter", "blessing", "Bounty Charter", "rare", 165,
        "THIS REGION ONLY",
        ("+15% Gold", "+15% Salvage"),
        "Earn +15% Gold and +15% Salvage from card reviews until this Region ends.",
        {"gold_mult": 0.15, "salvage_mult": 0.15},
        effect_family="economy",
    ),
    "vanguard_oath": ShopEffectDef(
        "vanguard_oath", "blessing", "Vanguard Oath", "rare", 165,
        "THIS REGION ONLY",
        ("+3 Hero ATK", "+8 Hero HP"),
        "All 3 Heroes gain +3 Attack and +8 Max HP until this Region ends.",
        {"party_atk": 3.0, "max_hp_bonus": 8.0},
        effect_family="atk_crit",
    ),
    "sovereign_warhorn": ShopEffectDef(
        "sovereign_warhorn", "blessing", "Sovereign Warhorn", "mythic", 225,
        "THIS REGION ONLY",
        ("+4 Hero ATK", "+5% Crit", "+10% Skills"),
        "All 3 Heroes gain +4 ATK, +5% Crit Chance, and +10% Skill Power until this Region ends.",
        {"party_atk": 4.0, "crit_bonus": 0.05, "skill_mult": 0.10},
        effect_family="skill_burst",
    ),
    "atlas_benediction": ShopEffectDef(
        "atlas_benediction", "blessing", "Atlas Benediction", "mythic", 225,
        "THIS REGION ONLY",
        ("+12% All Yields", "+12% Skirmish Heal", "+2 DEF"),
        "Grants +12% to all 4 yields, +12% post-Skirmish Squad Heal, and +2 Hero DEF until this Region ends.",
        {
            "gold_mult": 0.12,
            "grit_mult": 0.12,
            "insight_mult": 0.12,
            "salvage_mult": 0.12,
            "post_skirmish_heal_pct": 0.12,
            "armor_bonus": 2.0,
        },
        effect_family="heal",
    ),
}


@dataclass(frozen=True)
class CaravanTradeDef:
    trade_id: str
    name: str
    rarity: str
    base_gold: int
    base_rewards: dict[str, int]
    description: str


CARAVAN_TRADES: dict[str, CaravanTradeDef] = {
    "grit_crate": CaravanTradeDef(
        "grit_crate", "Ironbark Grit Crate", "common", 95,
        {"grit": 45},
        "Exchange surplus Gold with the frontier caravan for instant Tempered Grit.",
    ),
    "insight_crate": CaravanTradeDef(
        "insight_crate", "Lantern Insight Satchel", "common", 95,
        {"insight": 45},
        "Exchange surplus Gold for instant Arcane Insight to fuel Observatory & Prestige Heroes.",
    ),
    "salvage_crate": CaravanTradeDef(
        "salvage_crate", "Reclaimer Salvage Pack", "common", 95,
        {"salvage": 45},
        "Exchange surplus Gold for instant Relic Salvage to temper Relics or build Wonders.",
    ),
    "grit_wagon": CaravanTradeDef(
        "grit_wagon", "Tempered Grit Shipment", "uncommon", 160,
        {"grit": 85},
        "Bulk caravan shipment offering a better Gold-to-Grit conversion rate.",
    ),
    "insight_wagon": CaravanTradeDef(
        "insight_wagon", "Archivist Scroll Chest", "uncommon", 160,
        {"insight": 85},
        "Bulk caravan shipment offering a better Gold-to-Insight conversion rate.",
    ),
    "salvage_wagon": CaravanTradeDef(
        "salvage_wagon", "Relic Salvage Cache", "uncommon", 160,
        {"salvage": 85},
        "Bulk caravan shipment offering a better Gold-to-Salvage conversion rate.",
    ),
    "forge_manifest": CaravanTradeDef(
        "forge_manifest", "Forgemaster's Manifest", "rare", 245,
        {"grit": 75, "salvage": 75},
        "Rare merchant manifest trading Gold for heavy Grit & Salvage supplies.",
    ),
    "citadel_manifest": CaravanTradeDef(
        "citadel_manifest", "Scholar's Tithe Chest", "rare", 245,
        {"insight": 75, "salvage": 75},
        "Rare merchant chest trading Gold for heavy Insight & Salvage supplies.",
    ),
    "imperial_vault": CaravanTradeDef(
        "imperial_vault", "Imperial Supply Vault", "mythic", 360,
        {"grit": 90, "insight": 90, "salvage": 90},
        "Mythic caravan treasury exchanging Gold for a rich bundle of Grit, Insight & Salvage.",
    ),
}


@dataclass(frozen=True)
class ForgemasterPolishDef:
    polish_id: str
    name: str
    rarity: str
    base_gold: int
    tier_bonus: int
    target_count: int  # 1, 2, or 0 for ALL equipped Relics
    description: str


FORGEMASTER_POLISHES: dict[str, ForgemasterPolishDef] = {
    "field_whetstone": ForgemasterPolishDef(
        "field_whetstone", "Field Polish (+1 Temp Tier)", "common", 95, 1, 1,
        "Temporarily boosts 1 equipped Relic by +1 Tier (+15% effect) for the rest of this Continent.",
    ),
    "dual_temper": ForgemasterPolishDef(
        "dual_temper", "Dual Field Polish (+1 Tier ×2)", "uncommon", 155, 1, 2,
        "Temporarily boosts 2 equipped Relics by +1 Tier (+15% each) for the rest of this Continent.",
    ),
    "masterwork_burnish": ForgemasterPolishDef(
        "masterwork_burnish", "Masterwork Polish (+2 Temp Tiers)", "rare", 195, 2, 1,
        "Temporarily supercharges 1 equipped Relic by +2 Tiers (+30% effect) for the rest of this Continent.",
    ),
    "guild_anointing": ForgemasterPolishDef(
        "guild_anointing", "Grand Anointing (+1 Tier ALL)", "mythic", 275, 1, 0,
        "Temporarily polishes EVERY equipped Relic by +1 Tier (+15% each) for the rest of this Continent.",
    ),
}


def district_upgrade_cost(district_id: str, current_level: int) -> dict[str, float]:
    defn = CITADEL_DISTRICTS[district_id]
    idx = max(0, current_level - 1)
    if idx <= 11:
        scale = defn.cost_growth ** idx
    else:
        late_growth = min(defn.cost_growth, 1.24)
        scale = (defn.cost_growth ** 11) * (late_growth ** (idx - 11))
    return {res: round(amount * scale) for res, amount in defn.base_cost.items()}


def hero_promotion_cost(current_rank: int) -> dict[str, int]:
    idx = max(0, current_rank - 1)

    def _stage(base: float, g1: float, g2: float) -> int:
        if idx <= 9:
            return round(base * (g1 ** idx))
        return round(base * (g1 ** 9) * (g2 ** (idx - 9)))

    return {
        "gold": _stage(125, 1.44, 1.24),
        "grit": _stage(85, 1.42, 1.23),
        "insight": _stage(75, 1.42, 1.23),
    }


CITADEL_EXCHANGE_RATE: float = 2.2  # Spend 2.2 surplus Gold or Insight for 1.0 target resource (never beats Caravan Trades)


def eternal_spire_cost(current_tier: int) -> dict[str, int]:
    """Uncapped post-Wonder endgame sink absorbing surplus Gold, Insight, Grit & Salvage."""
    t = max(0, int(current_tier))
    scale = 1.18 ** t
    return {
        "gold": round(7800 * scale),
        "salvage": round(2700 * scale),
        "grit": round(3200 * scale),
        "insight": round(4600 * scale),
    }


def relic_temper_cost(relic_id: str, current_tier: int) -> dict[str, int]:
    """Permanent 4-resource Forge sink to temper discovered Relics (+15% effect per tier)."""
    rdef = RELICS[relic_id]
    # (salvage, grit, gold, insight)
    base_by_rarity = {
        "common": (102, 62, 105, 28),
        "uncommon": (152, 92, 160, 42),
        "rare": (220, 132, 235, 62),
        "mythic": (320, 192, 340, 90),
    }
    base_s, base_gr, base_go, base_i = base_by_rarity.get(rdef.rarity, (125, 75, 130, 35))
    scale = 1.60 ** max(0, current_tier)
    return {
        "salvage": round(base_s * scale),
        "grit": round(base_gr * scale),
        "gold": round(base_go * scale),
        "insight": round(base_i * scale),
    }


def resolve_foundation_tier(total_legacy_reviews: int) -> tuple[int, str]:
    for threshold, tier, title in ANCIENT_FOUNDATION_TIERS:
        if total_legacy_reviews >= threshold:
            return tier, title
    return 0, "Fresh Expeditionary"


def get_biome_for_region(continent_number: int, region_index: int) -> BiomeDef:
    idx = ((continent_number - 1) * 3 + region_index) % len(BIOMES)
    return BIOMES[idx]


def get_biome_by_id(biome_id: str) -> BiomeDef:
    for b in BIOMES:
        if b.biome_id == biome_id:
            return b
    return BIOMES[0]


def aggregate_party_and_citadel_mods(state: Any, include_expedition_relics: bool = True) -> dict[str, float]:
    """Aggregate all active passive modifiers from Party, Relics, Citadel, Wonders, Monuments & FSRS."""
    mods: dict[str, float] = {
        "gold_mult": 0.0,
        "grit_mult": 0.0,
        "insight_mult": 0.0,
        "salvage_mult": 0.0,
        "overdue_mult": 0.0,
        "flow_gain_bonus": 0.0,
        "shop_discount": 0.0,
        "party_atk": 0.0,
        "skill_mult": 0.0,
        "crit_bonus": 0.0,
        "dodge_bonus": 0.0,
        "start_shield": 0.0,
        "max_hp_bonus": 0.0,
        "armor_bonus": 0.0,
        "post_skirmish_heal": 0.0,
        "post_skirmish_heal_pct": 0.0,
        "cleave_ratio": 0.0,
        "thorns_damage": 0.0,
        "on_kill_shield": 0.0,
        "comet_bonus_mult": 0.0,
        "rare_relic_weight_bonus": 0.0,
    }

    citadel = state.citadel
    for cid in citadel.active_party[:3]:
        cdef = GUILD_CLASSES.get(cid)
        if cdef is None:
            continue
        rank = max(1, citadel.class_ranks.get(cid, 1))
        rank_scale = 1.0 + 0.15 * (rank - 1)
        mods["post_skirmish_heal"] += cdef.post_skirmish_heal
        mods["post_skirmish_heal_pct"] += cdef.post_skirmish_heal_pct
        mods["gold_mult"] += cdef.gold_mult * rank_scale
        mods["grit_mult"] += cdef.grit_mult * rank_scale
        mods["insight_mult"] += cdef.insight_mult * rank_scale
        mods["salvage_mult"] += cdef.salvage_mult * rank_scale
        mods["flow_gain_bonus"] += cdef.flow_bonus * rank_scale
        mods["shop_discount"] += cdef.shop_discount
        mods["comet_bonus_mult"] += cdef.comet_bonus * rank_scale
        mods["rare_relic_weight_bonus"] += cdef.rare_relic_bonus * rank_scale
        if cid == "chronomancer" and cid in citadel.unlocked_weapons:
            mods["dodge_bonus"] += 0.08

    d = citadel.districts
    hall_extra = max(0, d.get("hall_of_heroes", 1) - 1)
    mods["max_hp_bonus"] += 10.0 * hall_extra
    mods["party_atk"] += 2.0 * hall_extra

    obs_extra = max(0, d.get("observatory", 1) - 1)
    mods["insight_mult"] += 0.08 * obs_extra
    mods["rare_relic_weight_bonus"] += 0.08 * obs_extra

    forge_extra = max(0, d.get("relic_forge", 1) - 1)
    mods["grit_mult"] += 0.08 * forge_extra
    mods["skill_mult"] += 0.08 * forge_extra

    guild_extra = max(0, d.get("guildhall", 1) - 1)
    mods["salvage_mult"] += 0.10 * guild_extra
    mods["overdue_mult"] += 0.10 * guild_extra

    mkt_extra = max(0, d.get("wayfarer_market", 1) - 1)
    mods["gold_mult"] += 0.08 * mkt_extra
    mods["shop_discount"] += 0.02 * mkt_extra

    vault_extra = max(0, d.get("chronicle_vault", 1) - 1)
    mods["flow_gain_bonus"] += 0.06 * vault_extra
    mods["comet_bonus_mult"] += 0.15 * vault_extra

    wonder_map = {w.wonder_id: w for w in GREAT_WONDERS}
    for wid in citadel.completed_wonders:
        wdef = wonder_map.get(wid)
        if wdef is not None:
            for k, v in wdef.effects.items():
                mods[k] = mods.get(k, 0.0) + v

    if include_expedition_relics and state.continent is not None:
        temp_polish_map = getattr(state.continent, "temp_relic_polish", {}) or {}
        for rid in state.continent.expedition_relics:
            rdef = RELICS.get(rid)
            if rdef is None:
                continue
            forge_lvl = citadel.forged_relic_levels.get(rid, 0) + max(0, int(temp_polish_map.get(rid, 0)))
            forge_scale = 1.0 + 0.15 * forge_lvl
            for k, v in rdef.effects.items():
                mods[k] = mods.get(k, 0.0) + v * forge_scale
        for bid in getattr(state.continent, "active_region_blessings", []) or []:
            bdef = REGION_BLESSINGS.get(bid)
            if bdef is not None:
                for k, v in bdef.effects.items():
                    mods[k] = mods.get(k, 0.0) + v

    monument_count = len(state.monuments)
    if monument_count > 0:
        mods["gold_mult"] += 0.04 * monument_count
        mods["grit_mult"] += 0.04 * monument_count
        mods["insight_mult"] += 0.04 * monument_count
        mods["salvage_mult"] += 0.04 * monument_count
        mods["party_atk"] += 2.0 * monument_count
        mods["max_hp_bonus"] += 8.0 * monument_count

    spire_tier = max(0, int(getattr(citadel, "eternal_spire_tier", 0)))
    if spire_tier > 0:
        mods["party_atk"] += 3.0 * spire_tier
        mods["max_hp_bonus"] += 14.0 * spire_tier
        mods["gold_mult"] += 0.03 * spire_tier
        mods["grit_mult"] += 0.03 * spire_tier
        mods["insight_mult"] += 0.03 * spire_tier
        mods["salvage_mult"] += 0.03 * spire_tier

    if citadel.legacy_foundation_tier > 0:
        ft = citadel.legacy_foundation_tier
        mods["gold_mult"] += 0.02 * ft
        mods["insight_mult"] += 0.02 * ft
        mods["salvage_mult"] += 0.02 * ft

    dp = getattr(citadel, "deck_profile", None)
    if dp is not None and dp.difficulty_yield_mult > 1.0:
        extra = dp.difficulty_yield_mult - 1.0
        mods["grit_mult"] += extra
        mods["insight_mult"] += extra

    mods["shop_discount"] = min(0.45, mods["shop_discount"])
    return mods


def compute_hero_combat_stats(
    state: Any,
    class_id: str,
    rank_override: Optional[int] = None,
    include_expedition_relics: bool = True,
) -> dict[str, Any]:
    """Single source of truth for a Hero's live RPG combat stats (used by Combat Engine & Inspector)."""
    cdef = GUILD_CLASSES[class_id]
    citadel = state.citadel
    rank = max(1, int(rank_override if rank_override is not None else citadel.class_ranks.get(class_id, 1)))
    mods = aggregate_party_and_citadel_mods(state, include_expedition_relics=include_expedition_relics)

    has_weapon = class_id in citadel.unlocked_weapons
    awakened = class_id in citadel.awakened_skills

    max_hp = (
        round(cdef.base_hp * (1.0 + 0.14 * (rank - 1)))
        + int(round(mods.get("max_hp_bonus", 0.0)))
        + (cdef.mythic_weapon_hp if has_weapon else 0)
    )
    atk = (
        round(cdef.base_atk * (1.0 + 0.15 * (rank - 1)))
        + int(round(mods.get("party_atk", 0.0)))
        + (cdef.mythic_weapon_atk if has_weapon else 0)
    )
    defense = (
        cdef.base_def
        + cdef.def_per_rank * (rank - 1)
        + int(round(mods.get("armor_bonus", 0.0)))
    )
    crit = min(
        0.65,
        cdef.base_crit
        + 0.015 * (rank - 1)
        + mods.get("crit_bonus", 0.0)
        + (cdef.mythic_weapon_crit if has_weapon else 0.0),
    )
    dodge = min(0.45, cdef.base_dodge + mods.get("dodge_bonus", 0.0))
    skill_power_mult = 1.0 + 0.15 * (rank - 1) + mods.get("skill_mult", 0.0)

    return {
        "class_id": class_id,
        "name": cdef.name,
        "role": cdef.role,
        "rank": rank,
        "max_hp": max(40, max_hp),
        "atk": max(8, atk),
        "defense": max(0, defense),
        "crit": round(crit, 4),
        "dodge": round(dodge, 4),
        "aggro_weight": cdef.aggro_weight,
        "skill_power_mult": round(skill_power_mult, 3),
        "has_weapon": has_weapon,
        "awakened": awakened,
        "skill_name": cdef.awakened_skill_name if awakened else cdef.skill_name,
        "skill_desc": cdef.awakened_skill_desc if awakened else cdef.skill_desc,
        "passive_scale_pct": round((1.0 + 0.15 * (rank - 1)) * 100),
    }


def compute_party_combat_rating(state: Any, include_expedition_relics: bool = True) -> float:
    """Compute a single scalar Combat Power Index for between-Continent Guided Escalation."""
    total = 0.0
    for cid in state.citadel.active_party[:3]:
        if cid not in GUILD_CLASSES:
            continue
        s = compute_hero_combat_stats(state, cid, include_expedition_relics=include_expedition_relics)
        # Weight skill_power_mult accurately (48%) so Rank + Relic Forge burst scales Continent 2-5 fairly
        eff_dps = s["atk"] * (1.0 + 0.75 * s["crit"]) * (0.52 + 0.48 * s["skill_power_mult"])
        eff_ehp = s["max_hp"] * (1.0 + s["defense"] * 0.03) / max(0.55, 1.0 - s["dodge"])
        total += eff_dps * 3.2 + eff_ehp * 0.45
    return max(100.0, round(total, 1))


def summarize_expedition_relic_buffs(state: Any) -> list[tuple[str, str]]:
    """Return compact human-readable (text, accent_hex) totals from active Relics, Region Blessings & War Tonics."""
    if state.continent is None:
        return []
    relics = state.continent.expedition_relics
    blessings = getattr(state.continent, "active_region_blessings", []) or []
    tonics = getattr(state.continent, "active_tonics", []) or []
    if not relics and not blessings and not tonics:
        return []
    totals: dict[str, float] = {}
    forged = state.citadel.forged_relic_levels
    temp_polish_map = getattr(state.continent, "temp_relic_polish", {}) or {}
    for rid in relics:
        rdef = RELICS.get(rid)
        if rdef is None:
            continue
        eff_tier = forged.get(rid, 0) + max(0, int(temp_polish_map.get(rid, 0)))
        scale = 1.0 + 0.15 * eff_tier
        for k, v in rdef.effects.items():
            totals[k] = totals.get(k, 0.0) + v * scale
    for bid in blessings:
        bdef = REGION_BLESSINGS.get(bid)
        if bdef is not None:
            for k, v in bdef.effects.items():
                totals[k] = totals.get(k, 0.0) + v
    for tid in tonics:
        tdef = WAR_TONICS.get(tid)
        if tdef is not None:
            for k, v in tdef.effects.items():
                totals[k] = totals.get(k, 0.0) + v

    chips: list[tuple[str, str]] = []
    if totals.get("party_atk", 0.0) >= 0.5:
        chips.append((f"⚔ +{round(totals['party_atk'])} ATK", "#F6C85F"))
    if totals.get("armor_bonus", 0.0) >= 0.5:
        chips.append((f"🛡 +{round(totals['armor_bonus'])} DEF", "#56D4E0"))
    if totals.get("max_hp_bonus", 0.0) >= 0.5:
        chips.append((f"♥ +{round(totals['max_hp_bonus'])} HP", "#6BBF7A"))
    if totals.get("start_shield", 0.0) >= 0.5:
        chips.append((f"◈ +{round(totals['start_shield'])} Shield", "#56D4E0"))
    if totals.get("crit_bonus", 0.0) >= 0.005:
        chips.append((f"✦ +{round(totals['crit_bonus'] * 100)}% Crit", "#F6C85F"))
    if totals.get("dodge_bonus", 0.0) >= 0.005:
        chips.append((f"💨 +{round(totals['dodge_bonus'] * 100)}% Dodge", "#A5B4FC"))
    if totals.get("skill_mult", 0.0) >= 0.005:
        chips.append((f"★ +{round(totals['skill_mult'] * 100)}% Skills", "#C084FC"))
    if totals.get("boss_dmg_mult", 0.0) >= 0.005:
        chips.append((f"☠ +{round(totals['boss_dmg_mult'] * 100)}% Boss DMG", "#FF8A4C"))
    if totals.get("cleave_ratio", 0.0) >= 0.005:
        chips.append((f"⚔ +{round(totals['cleave_ratio'] * 100)}% Cleave", "#FF8A4C"))
    if totals.get("thorns_damage", 0.0) >= 0.5:
        chips.append((f"✿ +{round(totals['thorns_damage'])} Thorns", "#6BBF7A"))
    if totals.get("on_kill_shield", 0.0) >= 0.5:
        chips.append((f"◈ +{round(totals['on_kill_shield'])} KO Shield", "#56D4E0"))
    if totals.get("heal_mult", 0.0) >= 0.005:
        chips.append((f"♥ +{round(totals['heal_mult'] * 100)}% Heal", "#6BBF7A"))
    if totals.get("round1_skills_ready", 0.0) >= 0.5:
        chips.append(("⚡ R1 Skills Ready", "#C084FC"))
    if totals.get("debuff_immune", 0.0) >= 0.5:
        chips.append(("🛡 Hex/Venom Immune", "#56D4E0"))
    if totals.get("phoenix_save", 0.0) >= 0.5:
        chips.append(("🔥 1st KO Revive", "#F6C85F"))
    if totals.get("gold_mult", 0.0) >= 0.005:
        chips.append((f"+{round(totals['gold_mult'] * 100)}% Gold", "#F6C85F"))
    if totals.get("grit_mult", 0.0) >= 0.005:
        chips.append((f"+{round(totals['grit_mult'] * 100)}% Grit", "#FF8A4C"))
    if totals.get("insight_mult", 0.0) >= 0.005:
        chips.append((f"+{round(totals['insight_mult'] * 100)}% Insight", "#56D4E0"))
    if totals.get("salvage_mult", 0.0) >= 0.005:
        chips.append((f"+{round(totals['salvage_mult'] * 100)}% Salvage", "#C084FC"))
    if totals.get("overdue_mult", 0.0) >= 0.005:
        chips.append((f"+{round(totals['overdue_mult'] * 100)}% Overdue", "#C084FC"))
    if totals.get("flow_gain_bonus", 0.0) >= 0.005:
        chips.append((f"+{round(totals['flow_gain_bonus'] * 100)}% Flow", "#6BBF7A"))
    if totals.get("shop_discount", 0.0) >= 0.005:
        chips.append((f"-{round(totals['shop_discount'] * 100)}% Shop", "#F6C85F"))
    if totals.get("post_skirmish_heal_pct", 0.0) >= 0.005:
        chips.append((f"♥ +{round(totals['post_skirmish_heal_pct'] * 100)}% Skirmish Heal", "#6BBF7A"))
    return chips


# Single source of truth for per-Relic live stat formatting (Forge, Shops, Drafts, Active Belt)
# Tuple: (stat_label, scope_hint, is_pct, sign, accent_hex)
RELIC_EFFECT_META: dict[str, tuple[str, str, bool, str, str]] = {
    "party_atk": ("Hero ATK", "all 3 Heroes", False, "+", "#F6C85F"),
    "armor_bonus": ("Hero DEF", "all 3 Heroes", False, "+", "#56D4E0"),
    "max_hp_bonus": ("Hero Max HP", "all 3 Heroes", False, "+", "#6BBF7A"),
    "start_shield": ("Start Shield", "all 3 Heroes", False, "+", "#56D4E0"),
    "thorns_damage": ("Thorns Reflect", "per hit taken", False, "+", "#6BBF7A"),
    "on_kill_shield": ("Shield on KO", "to killer", False, "+", "#56D4E0"),
    "crit_bonus": ("Crit Chance", "all 3 Heroes", True, "+", "#F6C85F"),
    "dodge_bonus": ("Dodge Chance", "all 3 Heroes", True, "+", "#A5B4FC"),
    "skill_mult": ("Skill Power", "dmg / heal / shield", True, "+", "#C084FC"),
    "cleave_ratio": ("Attack Cleave", "basic hit splash", True, "+", "#FF8A4C"),
    "gold_mult": ("Gold Yield", "from reviews", True, "+", "#F6C85F"),
    "grit_mult": ("Grit Yield", "from reviews", True, "+", "#FF8A4C"),
    "insight_mult": ("Insight Yield", "from reviews", True, "+", "#56D4E0"),
    "salvage_mult": ("Salvage Yield", "from reviews", True, "+", "#C084FC"),
    "overdue_mult": ("Overdue Salvage", "backlog cards", True, "+", "#C084FC"),
    "flow_gain_bonus": ("Flow Speed", "review buildup", True, "+", "#6BBF7A"),
    "shop_discount": ("Outpost Prices", "shop discount", True, "-", "#F6C85F"),
}


def _fmt_relic_effect_val(val: float, is_pct: bool, sign: str = "+") -> str:
    num = val * 100.0 if is_pct else val
    rounded = round(num, 1)
    if abs(rounded - round(rounded)) < 0.05:
        txt = f"{int(round(rounded))}"
    else:
        txt = f"{rounded:.1f}"
    suffix = "%" if is_pct else ""
    return f"{sign}{txt}{suffix}"


def get_relic_stat_breakdown(relic_id: str, tier: int = 0, temp_polish: int = 0) -> list[dict[str, Any]]:
    """Return exact Base -> Current -> Next stat rows for a Relic at a given Temper Tier (+ optional Temp Polish)."""
    rdef = RELICS.get(relic_id)
    if rdef is None:
        return []
    perm_t = max(0, min(MAX_RELIC_FORGE_TIER, int(tier)))
    eff_t = perm_t + max(0, int(temp_polish))
    cur_scale = 1.0 + 0.15 * eff_t
    has_next = perm_t < MAX_RELIC_FORGE_TIER
    nxt_scale = 1.0 + 0.15 * (eff_t + 1) if has_next else cur_scale

    rows: list[dict[str, Any]] = []
    for key, base_val in rdef.effects.items():
        label, scope, is_pct, sign, accent = RELIC_EFFECT_META.get(
            key, (key.replace("_", " ").title(), "", False, "+", "#CBD5E1")
        )
        cur_val = base_val * cur_scale
        nxt_val = base_val * nxt_scale
        delta_val = base_val * 0.15
        rows.append(
            {
                "key": key,
                "label": label,
                "scope": scope,
                "is_pct": is_pct,
                "accent_hex": accent,
                "base_val": base_val,
                "cur_val": cur_val,
                "next_val": nxt_val if has_next else None,
                "delta_val": delta_val if has_next else None,
                "base_str": _fmt_relic_effect_val(base_val, is_pct, sign),
                "cur_str": _fmt_relic_effect_val(cur_val, is_pct, sign),
                "next_str": _fmt_relic_effect_val(nxt_val, is_pct, sign) if has_next else None,
                "delta_str": _fmt_relic_effect_val(delta_val, is_pct, sign) if has_next else None,
                "has_fractional_flat": (not is_pct) and (
                    abs(cur_val - round(cur_val)) > 1e-4 or (has_next and abs(nxt_val - round(nxt_val)) > 1e-4)
                ),
            }
        )
    return rows


def format_relic_live_tags(relic_id: str, tier: int = 0, temp_polish: int = 0) -> list[tuple[str, str]]:
    """Return live scaled (pill_text, accent_hex) tags for a Relic at its current Temper Tier (+ optional Temp Polish)."""
    rows = get_relic_stat_breakdown(relic_id, tier, temp_polish=temp_polish)
    if not rows:
        return []
    # Collapse Starforged Sextant's 4 identical yield multipliers into one clean "+X% All Yields" chip
    yield_keys = ("gold_mult", "grit_mult", "insight_mult", "salvage_mult")
    by_key = {r["key"]: r for r in rows}
    if all(k in by_key for k in yield_keys) and len({by_key[k]["cur_str"] for k in yield_keys}) == 1:
        chips: list[tuple[str, str]] = []
        for r in rows:
            if r["key"] in yield_keys:
                continue
            chips.append((f"{r['cur_str']} {r['label']}", r["accent_hex"]))
        chips.append((f"{by_key['gold_mult']['cur_str']} All Yields", "#F6C85F"))
        return chips
    return [(f"{r['cur_str']} {r['label']}", r["accent_hex"]) for r in rows]


RARITY_COLORS: dict[str, str] = {
    "common": "#CBD5E1",       # Slate / Silver
    "uncommon": "#6BBF7A",     # Emerald Green
    "rare": "#56D4E0",         # Sky Cyan
    "mythic": "#C084FC",       # Royal Purple (arcane particle glow)
    "ultra_mythic": "#FF5A36", # Fiery Red-Orange (world heirlooms & ember aura)
}
# Backwards-compatible alias used across tooltip helpers
RELIC_RARITY_COLORS: dict[str, str] = RARITY_COLORS

# Rarity-scaled dismantle payouts: (Insight, Salvage) — scales gently by Continent (+10%/Ascension)
# and stays strictly below Outpost Relic gold-to-resource arbitrage at every Continent.
RELIC_DISMANTLE_PAYOUTS_BY_RARITY: dict[str, tuple[int, int]] = {
    "common": (25, 20),
    "uncommon": (45, 35),
    "rare": (75, 60),
    "mythic": (125, 100),
}

# Payout (Gold, Salvage) when converting a declined War Tonic or Region Blessing while 2/2 full
EFFECT_CONVERT_PAYOUTS_BY_RARITY: dict[str, tuple[int, int]] = {
    "common": (20, 10),
    "uncommon": (30, 20),
    "rare": (45, 30),
    "mythic": (75, 50),
}


def relic_dismantle_payout(
    relic_id: str,
    ascension: int = 0,
    temp_polish: int = 0,
) -> tuple[int, int]:
    """Return rarity- and ascension-scaled (insight, salvage) payout for dismantling a Relic."""
    rdef = RELICS.get(relic_id)
    base_ins, base_sal = (
        RELIC_DISMANTLE_PAYOUTS_BY_RARITY.get(rdef.rarity, (RELIC_DISMANTLE_INSIGHT, RELIC_DISMANTLE_SALVAGE))
        if rdef is not None
        else (RELIC_DISMANTLE_INSIGHT, RELIC_DISMANTLE_SALVAGE)
    )
    asc = max(0, int(ascension))
    pol = max(0, int(temp_polish))
    scale = 1.0 + 0.10 * asc
    ins = int(round((base_ins * scale) / 5.0) * 5) + 15 * pol
    sal = int(round((base_sal * scale) / 5.0) * 5) + 15 * pol
    return max(10, ins), max(10, sal)


def effect_convert_payout(rarity: str) -> tuple[int, int]:
    """Return (gold, salvage) payout when converting a declined Tonic or Region Blessing."""
    return EFFECT_CONVERT_PAYOUTS_BY_RARITY.get(rarity, (20, 10))


def build_rich_tooltip_html(
    title: str,
    *,
    subtitle: str = "",
    bullets: tuple[tuple[str, str], ...] | list[tuple[str, str]] = (),
    description: str = "",
    footer: str = "",
    accent_hex: str = "#F6C85F",
    width_px: int = 270,
) -> str:
    """Unified rich HTML tooltip matching Relic Forge quality (title, scope line, stat bullets, italic flavour, footer)."""
    parts: list[str] = [
        f"<div style='width:{int(width_px)}px; color:#E2E8F0; font-size:11px; line-height:1.38;'>",
        f"<div style='font-size:12px; font-weight:800; color:{accent_hex};'>{_html.escape(title)}</div>",
    ]
    if subtitle:
        parts.append(
            f"<div style='color:#94A3B8; font-size:10px; font-weight:700; margin-bottom:5px;'>"
            f"{_html.escape(subtitle)}</div>"
        )
    if bullets:
        b_lines: list[str] = []
        for lead, tail in bullets:
            if lead and tail:
                b_lines.append(f"• <b style='color:#F8FAFC;'>{_html.escape(lead)}</b> {_html.escape(tail)}")
            elif lead:
                b_lines.append(f"• <b style='color:#F8FAFC;'>{_html.escape(lead)}</b>")
            elif tail:
                b_lines.append(f"• {_html.escape(tail)}")
        if b_lines:
            parts.append(f"<div style='margin-bottom:5px;'>{'<br>'.join(b_lines)}</div>")
    if description:
        escaped_desc = _html.escape(description).replace("\n", "<br>")
        parts.append(
            f"<div style='color:#CBD5E1; font-size:10.5px; font-style:italic;'>{escaped_desc}</div>"
        )
    if footer:
        escaped_foot = _html.escape(footer).replace("\n", "<br>")
        parts.append(
            "<div style='margin-top:6px; padding-top:5px; border-top:1px solid #2A3346; "
            f"color:#94A3B8; font-size:10px;'>{escaped_foot}</div>"
        )
    parts.append("</div>")
    return "".join(parts)


def build_relic_tooltip_html(
    relic_id: str,
    tier: int = 0,
    *,
    temp_polish: int = 0,
    is_equipped: bool = False,
    is_new_bp: bool = False,
    compact_footer: bool = False,
) -> str:
    """Shared Relic Forge rich HTML tooltip (~275px wide) showing Rarity, Forge Lv, live stats & rules."""
    rdef = RELICS.get(relic_id)
    if rdef is None:
        return ""
    rcol = RELIC_RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
    perm_t = max(0, min(MAX_RELIC_FORGE_TIER, int(tier)))
    pol = max(0, int(temp_polish))
    rows = get_relic_stat_breakdown(relic_id, perm_t, temp_polish=pol)
    eff_tier = perm_t + pol

    if perm_t > 0 and pol > 0:
        forge_txt = f"Forge Lv {perm_t}/{MAX_RELIC_FORGE_TIER} + {pol} Temp Polish (+{eff_tier * 15}%)"
    elif pol > 0:
        forge_txt = f"Forge Lv 0/{MAX_RELIC_FORGE_TIER} + {pol} Temp Polish (+{eff_tier * 15}%)"
    elif perm_t > 0:
        forge_txt = f"Forge Lv {perm_t}/{MAX_RELIC_FORGE_TIER} (+{perm_t * 15}%)"
    else:
        forge_txt = f"Forge Lv 0/{MAX_RELIC_FORGE_TIER} (Base)"

    status_bits: list[str] = [
        f"<span style='color:{rcol}; font-weight:700;'>{rdef.rarity.title()} Relic</span>",
        f"<span style='color:#6BBF7A; font-weight:700;'>{forge_txt}</span>" if eff_tier > 0 else forge_txt,
    ]
    if is_equipped:
        status_bits.append("<span style='color:#F6C85F;'>Equipped</span>")
    elif is_new_bp:
        status_bits.append("<span style='color:#56D4E0;'>New Blueprint</span>")

    stat_lines: list[str] = []
    for r in rows:
        scope_sfx = f" <span style='color:#94A3B8;'>({_html.escape(r['scope'])})</span>" if r["scope"] else ""
        if eff_tier > 0:
            val_part = (
                f"<b style='color:{r['accent_hex']};'>{_html.escape(r['cur_str'])}</b> "
                f"<span style='color:#94A3B8;'>(base {_html.escape(r['base_str'])})</span>"
            )
        else:
            val_part = f"<b style='color:{r['accent_hex']};'>{_html.escape(r['cur_str'])}</b>"
        stat_lines.append(f"• {val_part} {_html.escape(r['label'])}{scope_sfx}")

    stats_html = "<br>".join(stat_lines)
    if compact_footer:
        footer = (
            "<div style='margin-top:6px; padding-top:5px; border-top:1px solid #2A3346; color:#94A3B8; font-size:10px;'>"
            "Permanent Citadel Forge levels never reset."
            "</div>"
        )
    else:
        footer = (
            "<div style='margin-top:6px; padding-top:5px; border-top:1px solid #2A3346; color:#94A3B8; font-size:10px;'>"
            "• <b>Defeat:</b> Top 50% highest-rarity (min 2) kept; rest dismantle.<br>"
            "• <b>Region 5 Clear:</b> Spin Wheel to carry 1 Relic to next Continent.<br>"
            "• <b>Citadel Forge Lv:</b> 100% permanent (never resets)."
            "</div>"
        )

    return (
        "<div style='width:275px; color:#E2E8F0; font-size:11px; line-height:1.35;'>"
        f"<div style='font-size:12px; font-weight:800; color:{rcol};'>{_html.escape(rdef.name)}</div>"
        f"<div style='color:#94A3B8; font-size:10px; margin-bottom:5px;'>{' • '.join(status_bits)}</div>"
        f"<div style='margin-bottom:5px;'>{stats_html}</div>"
        f"<div style='color:#94A3B8; font-size:10.5px; font-style:italic;'>{_html.escape(rdef.description)}</div>"
        f"{footer}"
        "</div>"
    )
