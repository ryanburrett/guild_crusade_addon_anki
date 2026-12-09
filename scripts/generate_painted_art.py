"""Generate cohesive Dark Painted Fantasy Atlas artwork via Google AI Studio (Gemini API).

Uses only Python stdlib (urllib + json + base64) and Windows .NET System.Drawing
for slicing/resizing into guild_crusade/assets/ (JPEG Q88).

Usage:
    python scripts/generate_painted_art.py --key-file <secret_file>
    # or with env var:
    $env:GEMINI_API_KEY="..."; python scripts/generate_painted_art.py
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "guild_crusade" / "assets"
DEFAULT_RAW_DIR = REPO_ROOT / ".art_raw_cache"

PREFERRED_IMAGE_MODELS = (
    "gemini-3.1-flash-lite-image",
    "gemini-3.1-flash-lite-image-preview",
    "gemini-3.1-flash-image-preview",
    "gemini-2.5-flash-image",
    "gemini-2.5-flash-image-preview",
    "gemini-2.0-flash-exp-image-generation",
)

STYLE_ICON = (
    "Dark Painted Fantasy Atlas RPG illustration inspired by Darkest Dungeon, Slay the Spire, "
    "and The Banner Saga. Hand-painted digital oil and gouache with bold dark ink contours, "
    "dramatic chiaroscuro lighting, warm amber lantern-gold highlights (#F6C85F), deep obsidian-slate "
    "backgrounds (#141821 to #232B3B). CRITICAL RULE: Pure artwork only — ABSOLUTELY NO text, NO captions, "
    "NO titles, NO labels, NO letters, NO numbers, NO watermarks anywhere in or beneath any panel. "
    "EXACT LAYOUT: Perfect 2x2 grid of 4 equal square panels touching edge-to-edge "
    "(top-left, top-right, bottom-left, bottom-right) separated only by a razor-thin dark slate "
    "divider line (#141821), each subject cleanly centered inside its quadrant."
)

STYLE_BIOME = (
    "FULL-BLEED edge-to-edge 16:9 panoramic painting filling the ENTIRE rectangular canvas from "
    "the very top pixel to the very bottom pixel and left edge to right edge — ABSOLUTELY NO "
    "black bars, NO letterboxing, NO widescreen matte bars, NO borders, NO frames. "
    "Dark Painted Fantasy Atlas landscape backdrop inspired by The Banner Saga and Darkest Dungeon. "
    "Moody hand-painted digital gouache and bold ink contours seen from an elevated sweeping vista, "
    "intentionally darkened and low-contrast across the center so glowing game map nodes and gold "
    "routes drawn on top stay highly legible. Deep slate shadows (#141821) with subtle biome-tinted "
    "horizon glow. Strictly NO text, NO letters, NO compass words, NO UI icons."
)

# Each job: (raw_name, aspect_ratio, prompt, crops)
# crops: list of (dest_rel_path, rx, ry, rw, rh, out_w, out_h)
JOBS: list[tuple[str, str, str, list[tuple[str, float, float, float, float, int, int]]]] = [
    (
        "heroes_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy hero bust portraits in a 2x2 grid:\n"
        "- Top-Left: Lantern Sentinel — steadfast medieval watchman in hooded iron-trimmed mantle gripping a tall blazing golden beacon-lantern staff.\n"
        "- Top-Right: Chronomancer — majestic prestige mystic in starlit midnight indigo robes surrounded by orbiting golden clockwork rings and glowing hourglass staff.\n"
        "- Bottom-Left: Obsidian Siegebreaker — formidable prestige juggernaut in volcanic black obsidian plate armor holding a massive ember-glowing forge hammer.\n"
        "- Bottom-Right: Astral Warden — noble prestige celestial knight in silver-and-violet cloak with a radiant starlight comet halo behind their helm.",
        [
            ("heroes/sentinel.jpg", 0.030, 0.015, 0.440, 0.440, 256, 256),
            ("heroes/chronomancer.jpg", 0.530, 0.015, 0.440, 0.440, 256, 256),
            ("heroes/siegebreaker.jpg", 0.042, 0.512, 0.415, 0.415, 256, 256),
            ("heroes/astral_warden.jpg", 0.542, 0.512, 0.415, 0.415, 256, 256),
        ],
    ),
    (
        "bosses_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 menacing dark painted fantasy monster bust portraits in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Monolithic winged obsidian dark knight standing before a glowing violet eclipse.\n"
        "- Top-Right: Imposing gilded sandstone desert monarch with cracked golden burial mask and blazing amber solar aura.\n"
        "- Bottom-Left: Colossal crowned crystalline ice titan emerging from howling blue-white blizzard mist.\n"
        "- Bottom-Right: Terrifying three-headed dark swamp dragon draped in tarnished gold crowns and eerie marsh lantern mist.",
        [
            ("bosses/obsidian_spire.jpg", 0.015, 0.015, 0.470, 0.470, 256, 256),
            ("bosses/amber_dunes.jpg", 0.515, 0.015, 0.470, 0.470, 256, 256),
            ("bosses/frostveil_tundra.jpg", 0.015, 0.515, 0.470, 0.470, 256, 256),
            ("bosses/gilded_marsh.jpg", 0.515, 0.515, 0.470, 0.470, 256, 256),
        ],
    ),
    (
        "biome_sunken_archives",
        "16:9",
        STYLE_BIOME
        + "\nScene: Sunken Archives — flooded ancient marble ruins and half-submerged gothic libraries rising out of calm dark teal sea mist, faint glowing teal and amber lantern buoys on flanks.",
        [("biomes/sunken_archives.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "biome_ironreach_peaks",
        "16:9",
        STYLE_BIOME
        + "\nScene: Ironreach Peaks — jagged dark-slate alpine mountain peaks in misty storm clouds, ancient iron bridges spanning chasms, faint warm forge beacons on distant crags.",
        [("biomes/ironreach_peaks.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "biome_verdant_bastion",
        "16:9",
        STYLE_BIOME
        + "\nScene: Verdant Bastion — deep nocturnal ancient pine and giant-root forest canopy with mossy ruined stone aqueducts and faint golden lantern glow through misty woods.",
        [("biomes/verdant_bastion.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "biome_obsidian_spire",
        "16:9",
        STYLE_BIOME
        + "\nScene: Obsidian Spire — towering jagged black basalt monoliths and ruined star-citadel spires beneath a moody dark violet-indigo astral twilight sky.",
        [("biomes/obsidian_spire.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "biome_amber_dunes",
        "16:9",
        STYLE_BIOME
        + "\nScene: Amber Dunes — twilight rolling dark-ochre desert dunes, half-buried gilded stone obelisks and ancient caravan ruins under deep dusk sky.",
        [("biomes/amber_dunes.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "biome_frostveil_tundra",
        "16:9",
        STYLE_BIOME
        + "\nScene: Frostveil Tundra — vast moonlit frozen glacial valley, dark blue-slate ice cliffs, faint pale-cyan aurora sheen and a lone warm campfire beacon in snow mist.",
        [("biomes/frostveil_tundra.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "biome_gilded_marsh",
        "16:9",
        STYLE_BIOME
        + "\nScene: Gilded Marsh — moody misty cypress wetlands with sunken tarnished-gold statues, mossy wooden causeways, and soft amber bog-lantern reflections on dark water.",
        [("biomes/gilded_marsh.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "districts_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted gothic fantasy citadel building illustrations in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Grand vaulted gothic stone guild hall with glowing banners, warm golden doorway and braziers.\n"
        "- Top-Right: Domed dark stone astronomy tower with giant brass telescope and glowing cyan-gold starlight dome.\n"
        "- Bottom-Left: Roaring dark-stone subterranean smithy with giant glowing molten furnace, iron anvil, and rising amber sparks.\n"
        "- Bottom-Right: Imposing cartographer's fortress hall with giant illuminated brass world globe and lantern-lit portico.",
        [
            ("districts/hall_of_heroes.jpg", 0.025, 0.025, 0.450, 0.450, 256, 256),
            ("districts/observatory.jpg", 0.525, 0.025, 0.450, 0.450, 256, 256),
            ("districts/relic_forge.jpg", 0.037, 0.515, 0.425, 0.425, 256, 256),
            ("districts/guildhall.jpg", 0.537, 0.515, 0.425, 0.425, 256, 256),
        ],
    ),
    (
        "districts_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted gothic fantasy architectural scenes in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Cozy nocturnal medieval bazaar with gilded cloth awnings, warm hanging lanterns, and treasure carts.\n"
        "- Top-Right: Towering circular ancient library tower filled with glowing shelves, stained glass, and mystical violet-gold light.\n"
        "- Bottom-Left: Grand victorious marble and gold triumphal arch standing proudly on a coastal cliff at twilight.\n"
        "- Bottom-Right: Warm glowing guild campfire with crossed brass spyglass and medieval expedition banner at dusk.",
        [
            ("districts/wayfarer_market.jpg", 0.015, 0.015, 0.470, 0.470, 256, 256),
            ("districts/chronicle_vault.jpg", 0.515, 0.015, 0.470, 0.470, 256, 256),
            ("emblems/atlas_monument.jpg", 0.015, 0.515, 0.470, 0.470, 256, 256),
            ("emblems/node_start.jpg", 0.515, 0.515, 0.470, 0.470, 256, 256),
        ],
    ),
    (
        "wonders",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 monumental dark painted fantasy world wonder illustrations in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Colossal terraced gothic citadel-library rising into clouds with golden lantern-lit arches.\n"
        "- Top-Right: Monumental dark-iron and bronze armored guardian statue towering over a misty harbor holding a blazing brazier.\n"
        "- Bottom-Left: Breathtaking gigantic golden mechanical celestial sphere rotating atop a mountain sanctuary under starry sky.\n"
        "- Bottom-Right: Awe-inspiring monumental stone-and-gold aqueduct bridge spanning an endless misty chasm.",
        [
            ("wonders/great_library.jpg", 0.015, 0.015, 0.470, 0.470, 256, 256),
            ("wonders/colossus_of_grit.jpg", 0.515, 0.015, 0.470, 0.470, 256, 256),
            ("wonders/astral_orrery.jpg", 0.015, 0.515, 0.470, 0.470, 256, 256),
            ("wonders/bridge_of_continents.jpg", 0.515, 0.515, 0.470, 0.470, 256, 256),
        ],
    ),
    (
        "resources",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 bold iconic RPG emblems in a 2x2 grid, crisp readable silhouettes on dark slate (no captions or titles):\n"
        "- Top-Left: Gleaming stack of antique stamped gold sovereign coins and tiny golden crown with warm glow.\n"
        "- Top-Right: Heavy forged dark-iron shield and glowing red-ember forge sparks.\n"
        "- Bottom-Left: Luminous glowing cyan crystal prism hovering above an open inked arcane scroll.\n"
        "- Bottom-Right: Mystical violet-and-gold crystalline relic shards and antique fractured brass astrolabe gear.",
        [
            ("emblems/res_gold.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/res_grit.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/res_insight.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("emblems/res_salvage.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "comets",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dramatic heraldic RPG crests in a 2x2 grid on dark obsidian slate (no captions or titles):\n"
        "- Top-Left: Menacing crimson-flamed horned iron skull emblem wreathed in dark smoke.\n"
        "- Top-Right: Ancient cracked gilded hourglass overflowing with glowing amber sand and iron chains.\n"
        "- Bottom-Left: Radiant golden comet-starburst framing an antique celestial medallion.\n"
        "- Bottom-Right: Intimidating golden-crowned iron skull emblem inside a dark gilded circular ring.",
        [
            ("emblems/comet_dread_nemesis.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/comet_timeworn_titan.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/comet_ancient_relic.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("emblems/node_boss.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "nodes",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted RPG map-node scene icons in a 2x2 grid on a SOLID DARK OBSIDIAN-SLATE (#141821) background filling every corner (ABSOLUTELY NO white background, NO white corners, no captions or titles):\n"
        "- Top-Left: Cozy warm-lit medieval merchant tent with hanging golden lantern on dark obsidian slate.\n"
        "- Top-Right: Crossed blackened steel broadswords over a crimson heraldic shield on dark obsidian slate.\n"
        "- Bottom-Left: Mysterious glowing violet rune-carved stone obelisk on dark obsidian slate.\n"
        "- Bottom-Right: Sturdy gilded armored expedition supply chest and iron wagon wheel on dark obsidian slate.",
        [
            ("emblems/node_outpost.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/node_skirmish.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/node_shrine.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("emblems/node_convoy.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relics_1",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 hand-painted RPG artifact icons in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Ornate antique brass pocket compass with glowing amber needle.\n"
        "- Top-Right: Rune-etched volcanic sharpening stone trailing tiny ember sparks.\n"
        "- Bottom-Left: Dark raven feather quill dipped in luminous cyan-gold inkpot.\n"
        "- Bottom-Right: Heavy crimson wax stamp and antique brass signet ring.",
        [
            ("relics/brass_compass.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("relics/whetstone_charm.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("relics/ink_stained_quill.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("relics/merchant_seal.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relics_2",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 hand-painted RPG artifact icons in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Blackened iron traveler's kettle steaming with warm golden aroma.\n"
        "- Top-Right: Riveted medieval steel shoulder pauldron armor etched with gilded filigree.\n"
        "- Bottom-Left: Faceted glass flask glowing with liquid golden lantern fire.\n"
        "- Bottom-Right: Rugged iron grappling hook wrapped in weathered rope and brass links.",
        [
            ("relics/campfire_kettle.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("relics/iron_pauldron.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("relics/lantern_oil.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("relics/salvager_hook.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relics_3",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 hand-painted RPG artifact icons in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Intricate tarnished silver astronomical astrolabe ring instrument glowing faintly emerald.\n"
        "- Top-Right: Antique brass-framed scholar's monocle lens glinting with arcane cyan light.\n"
        "- Bottom-Left: Round riveted iron buckler shield glowing with forged golden runes.\n"
        "- Bottom-Right: Dramatic dark hooded traveler's cloak clasped with a golden leaf brooch.",
        [
            ("relics/silver_astrolabe.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("relics/scholars_monocle.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("relics/tempered_buckler.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("relics/wayfarer_cloak.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relics_4",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 hand-painted RPG artifact icons in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Ornate miniature brass hourglass vial filled with glowing golden sand.\n"
        "- Top-Right: Tattered crimson-and-gold medieval war banner on an iron spear.\n"
        "- Bottom-Left: Heavy black-stone bound obsidian grimoire glowing with violet-cyan runes.\n"
        "- Bottom-Right: Miniature wrought-iron portable forge core blazing with molten cyan-gold fire.",
        [
            ("relics/hourglass_vial.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("relics/guild_banner.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("relics/obsidian_codex.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("relics/aether_furnace.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relics_5",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 hand-painted RPG artifact icons in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Floating multifaceted crystal prism refracting beams of cyan and gold light.\n"
        "- Top-Right: Weathered antique iron-and-gold frontier crown adorned with amber gemstones.\n"
        "- Bottom-Left: Thick leather-and-gold locked merchant ledger bound with brass clasps.\n"
        "- Bottom-Right: Mythic golden celestial sextant sparkling with tiny violet stardust.",
        [
            ("relics/chronicle_prism.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("relics/reclaimers_crown.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("relics/vault_ledger.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("relics/starforged_sextant.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relics_6",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 mythic hand-painted RPG artifact & banner icons in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Mythic pulsing golden crystalline globe cradled in antique bronze rings.\n"
        "- Top-Right: Mythic spiked obsidian-and-gold imperial crown wreathed in warm ember glow.\n"
        "- Bottom-Left: Dramatic broken iron guild banner glowing faintly with rising amber embers.\n"
        "- Bottom-Right: Ornate antique gilded sanctuary lantern radiating warm golden-amber mist.",
        [
            ("relics/heart_of_the_atlas.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("relics/crown_of_endurance.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("emblems/defeat_banner.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "enemies_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 menacing dark painted fantasy enemy raider & monster bust portraits in a 2x2 grid (no captions or titles):\n"
        "- Top-Left: Frontier Raider — fierce hooded brigand warrior in weathered dark iron-plate pauldrons wielding a jagged notched blade against warm embers.\n"
        "- Top-Right: Ironhide Brute — massive hunched armored ogre-knight juggernaut in heavy spiked dark steel tower-shield and horned helm with crimson rim light.\n"
        "- Bottom-Left: Dusk Marksman — sinister cloaked crossbow sniper with glowing amber goggles aiming a dark recurve bow from shadow.\n"
        "- Bottom-Right: Mire Hex-Shaman — eerie masked dark cultist mystic in tattered moss-and-obsidian robes holding a glowing violet-green skull-totem staff emitting toxic mist.",
        [
            ("enemies/raider.jpg", 0.015, 0.015, 0.470, 0.470, 256, 256),
            ("enemies/brute.jpg", 0.515, 0.015, 0.470, 0.470, 256, 256),
            ("enemies/marksman.jpg", 0.015, 0.515, 0.470, 0.470, 256, 256),
            ("enemies/hex_shaman.jpg", 0.515, 0.515, 0.470, 0.470, 256, 256),
        ],
    ),
    (
        "enemies_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy icons in a 2x2 grid — 2 menacing enemy portraits on top row, 2 RPG relic icons on bottom row (no captions or titles):\n"
        "- Top-Left: Shadow Stalker — feral gaunt dark-furred dire-hound shadow-beast predator with glowing golden eyes and obsidian spines lunging from mist.\n"
        "- Top-Right: Citadel Boss Guard — menacing elite dark sentinel knight in gilded obsidian plate armor gripping a halberd with glowing furnace visor.\n"
        "- Bottom-Left: Bloodfire Cleaver Relic — ornate molten-edged heavy fantasy battle-axe medallion glowing with warm ember cleave energy on dark obsidian.\n"
        "- Bottom-Right: Reaper's Aegis Relic — dark iron kite-shield etched with luminous spectral cyan barrier runes and golden crest on dark obsidian.",
        [
            ("enemies/stalker.jpg", 0.015, 0.015, 0.470, 0.470, 256, 256),
            ("enemies/boss_guard.jpg", 0.515, 0.015, 0.470, 0.470, 256, 256),
            ("relics/bloodfire_cleaver.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("relics/reapers_aegis.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "relic_thornmail",
        "1:1",
        "Dark Painted Fantasy Atlas RPG artifact icon inspired by Darkest Dungeon, Slay the Spire, and The Banner Saga. "
        "Hand-painted digital oil and gouache with bold dark ink contours, dramatic chiaroscuro lighting, warm amber lantern-gold highlights (#F6C85F), "
        "centered cleanly on a deep obsidian-slate background (#141821). CRITICAL RULE: Pure artwork only — ABSOLUTELY NO text, NO captions, NO letters, NO borders.\n"
        "Subject: Thornmail Sigil Relic — intricately forged dark metallic briar-thorn ring and armored spiked gauntlet crest glowing with emerald-amber venom sparks.",
        [
            ("relics/thornmail_sigil.jpg", 0.02, 0.02, 0.96, 0.96, 192, 192),
        ],
    ),
    (
        "scene_convoy_caravan",
        "16:9",
        STYLE_BIOME
        + "\nScene: Citadel Frontier Supply Convoy — heavy medieval canvas-covered supply wagons halted along a twilight mountain pass camp, "
        "glowing warm brass hanging lanterns illuminating iron-banded timber cargo crates and tarps framing the left and right edges, "
        "soft warm campfire haze and faint distant mountain silhouettes across a calm dark midnight-navy center sky so foreground UI cards stay clean and legible.",
        [("scenes/convoy_caravan.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "scene_ancient_shrine",
        "16:9",
        STYLE_BIOME
        + "\nScene: Ancient Runic Stone Shrine Sanctuary — weathered gothic obsidian-slate stone archways and carved monolith pillars framing the left and right edges "
        "of a quiet misty ruin at night, faint luminous cyan (#56D4E0) and soft violet (#C084FC) ancient runes etched on a distant central altar dais, "
        "moody dark indigo atmospheric haze across the center so foreground UI cards remain effortlessly legible.",
        [("scenes/ancient_shrine.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    (
        "scene_outpost_bazaar",
        "16:9",
        STYLE_BIOME
        + "\nScene: Medieval Frontier Outpost Bazaar & Campfire Hearth at twilight — rustic timber trading stalls with dark weathered cloth awnings, "
        "glowing warm brass hanging lanterns, shelves of glass apothecary bottles, scrolls, and forged iron goods framing the left and right edges, "
        "and a warm crackling stone-ringed guild campfire burning in the upper-middle clearing beneath a dark starry alpine twilight sky, "
        "intentionally low-contrast dark slate across the lower-center foreground so floating shop cards remain crisp and effortlessly readable.",
        [("scenes/outpost_bazaar.jpg", 0.0, 0.0, 1.0, 1.0, 960, 540)],
    ),
    # --- 8 War Tonics (Rarity-Harmonized Lighting) ---
    (
        "tonics_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG alchemical war tonic potion bottles in a 2x2 grid (no text, no labels):\n"
        "- Top-Left (Common Slate-Iron lighting): Ironbark Draught — sturdy squat dark-glass apothecary flask wrapped in leather straps and riveted iron bands filled with thick metallic iron-grey bark brew.\n"
        "- Top-Right (Common Warm-Iron lighting): Whetstone Oil — honed steel oil cruet and dripping amber-grey sharpening oil flask resting beside a dark whetstone shard.\n"
        "- Bottom-Left (Uncommon Emerald lighting): Purifying Phial — faceted green-tinted glass alchemical phial corked with silver filigree, glowing softly with emerald herbal cleansing mist.\n"
        "- Bottom-Right (Uncommon Emerald-Amber lighting): Sparkpowder Flask — brass-collared glass bomb-flask filled with crackling emerald-gold alchemical spark powder and glowing embers.",
        [
            ("tonics/ironbark_draught.jpg", 0.065, 0.065, 0.405, 0.405, 192, 192),
            ("tonics/whetstone_oil.jpg", 0.530, 0.065, 0.405, 0.405, 192, 192),
            ("tonics/purifying_phial.jpg", 0.065, 0.530, 0.405, 0.405, 192, 192),
            ("tonics/sparkpowder_flask.jpg", 0.530, 0.530, 0.405, 0.405, 192, 192),
        ],
    ),
    (
        "tonics_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dramatic dark painted fantasy RPG rare & mythic elixir bottles in a 2x2 grid (no text, no labels):\n"
        "- Top-Left (Rare Sky-Cyan lighting): Boss-Bane Elixir — ornate gilded crystal decanter glowing with fierce glacial cyan (#56D4E0) titan-slaying venom and frost-gold filigree.\n"
        "- Top-Right (Rare Sky-Cyan lighting): Phantom Smoke — dark faceted glass sphere bottle swirling with luminous spectral cyan mist and silver shadow wisps.\n"
        "- Bottom-Left (Mythic Royal-Purple & Gold lighting): Phoenix Ember Tonic — majestic ornate purple-and-gold chalice-vial swirling with luminous royal violet (#C084FC) arcane fire and golden phoenix plumes.\n"
        "- Bottom-Right (Mythic Royal-Purple lighting): Aether Overdrive — levitating rune-etched crystal ampoule crackling with intense royal violet (#C084FC) and starlight lightning arcs.",
        [
            ("tonics/boss_bane_elixir.jpg", 0.065, 0.055, 0.385, 0.380, 192, 192),
            ("tonics/phantom_smoke.jpg", 0.550, 0.055, 0.385, 0.380, 192, 192),
            ("tonics/phoenix_ember_tonic.jpg", 0.065, 0.550, 0.385, 0.380, 192, 192),
            ("tonics/aether_overdrive.jpg", 0.550, 0.550, 0.385, 0.380, 192, 192),
        ],
    ),
    (
        "tonics_c",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG war tonic & exclusive mythic elixir bottles in a 2x2 grid (PURE ART ONLY — ABSOLUTELY NO text, NO captions, NO letters anywhere):\n"
        "- Top-Left (Common Slate-Silver lighting): Quickstep Oil — sleek slender iron-capped leather-bound glass vial filled with shimmering silver-grey mercury oil and wind wisps.\n"
        "- Top-Right (Common Warm-Iron lighting): Sapper's Vial — rugged riveted dark-iron alchemical grenade-vial filled with glowing molten orange-amber siege powder.\n"
        "- Bottom-Left (Mythic Royal-Purple & Sanctuary Gold lighting): Sanctuary Ambrosia — radiant ancient temple chalice-flask crowned with golden laurel filigree overflowing with luminous royal-purple (#C084FC) and warm golden healing nectar.\n"
        "- Bottom-Right (Mythic Royal-Purple & Imperial Gold lighting): Imperial Reserve Flask — majestic imperial royal crystal decanter bound in gilded crown collars glowing with intense royal-violet (#C084FC) and golden starburst essence.",
        [
            ("tonics/quickstep_oil.jpg", 0.068, 0.065, 0.402, 0.402, 192, 192),
            ("tonics/sappers_vial.jpg", 0.525, 0.065, 0.402, 0.402, 192, 192),
            ("tonics/sanctuary_ambrosia.jpg", 0.068, 0.525, 0.402, 0.402, 192, 192),
            ("tonics/imperial_reserve_flask.jpg", 0.525, 0.525, 0.402, 0.402, 192, 192),
        ],
    ),
    (
        "tonic_warlord",
        "1:1",
        "Dark Painted Fantasy Atlas RPG mythic artifact potion icon inspired by Darkest Dungeon, Slay the Spire, and The Banner Saga. "
        "Hand-painted digital oil and gouache with bold dark ink contours, dramatic chiaroscuro lighting, royal purple (#C084FC) arcane energy and warm gold highlights (#F6C85F), "
        "centered cleanly on a deep obsidian-slate background (#141821). CRITICAL RULE: Pure artwork only — ABSOLUTELY NO text, NO captions, NO letters, NO borders.\n"
        "Subject: Warlord's Blood-Distillate — imposing spiked obsidian-and-gilded warlord battle-flask crackling with fierce royal-purple (#C084FC) lightning and crimson-gold battle aura.",
        [
            ("tonics/warlords_blood_distillate.jpg", 0.02, 0.02, 0.96, 0.96, 192, 192),
        ],
    ),
    # --- 8 Region Blessings (Rarity-Harmonized Lighting) ---
    (
        "blessings_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG expedition blessing emblems in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Common Slate-Warm lighting): Marching Rations — waxed canvas travel bundle, iron canteen, and warm hearth bread tied with hemp cord on dark slate.\n"
        "- Top-Right (Common Steel-Slate lighting): Sharpened Banner — weathered iron-tipped cloth guild pennant crossed with a honed steel spearhead.\n"
        "- Bottom-Left (Uncommon Emerald lighting): Wayfarer's Ward — carved oak and bronze trail talisman charm emitting a protective emerald-green (#6BBF7A) warding ring.\n"
        "- Bottom-Right (Uncommon Emerald-Amber lighting): Scholar's Candle — antique brass chamberstick holding a tall wax candle burning with a bright emerald-gold flame and swirling knowledge sparks.",
        [
            ("blessings/marching_rations.jpg", 0.075, 0.060, 0.380, 0.375, 192, 192),
            ("blessings/sharpened_banner.jpg", 0.540, 0.060, 0.380, 0.375, 192, 192),
            ("blessings/wayfarers_ward.jpg", 0.075, 0.520, 0.380, 0.375, 192, 192),
            ("blessings/scholars_candle.jpg", 0.540, 0.520, 0.380, 0.375, 192, 192),
        ],
    ),
    (
        "blessings_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 majestic dark painted fantasy RPG rare & mythic blessing artifacts in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Rare Sky-Cyan lighting): Bounty Charter — rolled dark parchment scroll sealed with a luminous sky-cyan (#56D4E0) wax crest and braided golden ribbon.\n"
        "- Top-Right (Rare Sky-Cyan lighting): Vanguard Oath — ceremonial knight's iron-and-silver vow shield medallion blazing with crisp cyan (#56D4E0) battle runes.\n"
        "- Bottom-Left (Mythic Royal-Purple & Gold lighting): Sovereign Warhorn — massive curved gilded battle horn inlaid with glowing royal-purple (#C084FC) runes emitting arcane shockwaves.\n"
        "- Bottom-Right (Mythic Royal-Purple & Gold lighting): Atlas Benediction — radiant celestial astrolabe halo and golden sunburst sigil wreathed in royal-violet (#C084FC) starlight.",
        [
            ("blessings/bounty_charter.jpg", 0.035, 0.025, 0.415, 0.405, 192, 192),
            ("blessings/vanguard_oath.jpg", 0.545, 0.025, 0.415, 0.405, 192, 192),
            ("blessings/sovereign_warhorn.jpg", 0.035, 0.525, 0.415, 0.405, 192, 192),
            ("blessings/atlas_benediction.jpg", 0.545, 0.525, 0.415, 0.405, 192, 192),
        ],
    ),
    # --- 4 Forgemaster Polishes (Rarity-Harmonized Lighting) ---
    (
        "polishes_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG blacksmith tempering & polish tools in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Common Slate lighting): Field Polish — rugged dark slate whetstone block and oiled leather buffing cloth with faint iron sparks.\n"
        "- Top-Right (Uncommon Emerald lighting): Dual Field Polish — twin crossed artisan burnishing files resting on an emerald-lit oilstone with green-gold sharpening sparks.\n"
        "- Bottom-Left (Rare Sky-Cyan lighting): Masterwork Polish — gleaming silver-and-cyan (#56D4E0) runic tempering hammer striking a glowing arcane gem anvil.\n"
        "- Bottom-Right (Mythic Royal-Purple & Gold lighting): Grand Anointing — ornate ceremonial golden censer and royal-violet (#C084FC) glowing anointing oil flask radiating mythic forge aura.",
        [
            ("polishes/field_whetstone.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("polishes/dual_temper.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("polishes/masterwork_burnish.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("polishes/guild_anointing.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    # --- 8 Caravan Trades (Common -> Uncommon -> Rare) ---
    (
        "caravan_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG supply crates & satchels in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Common Slate lighting): Ironbark Grit Crate — humble sturdy iron-banded wooden crate cracked open showing rough dark forged ore ingots and ember dust.\n"
        "- Top-Right (Common Slate lighting): Lantern Insight Satchel — weathered stitched leather courier satchel bulging with rolled parchment notes and a tiny glowing lantern charm.\n"
        "- Bottom-Left (Common Slate lighting): Reclaimer Salvage Pack — rugged canvas field backpack packed with brass gears, salvaged relic fragments, and grappling hooks.\n"
        "- Bottom-Right (Uncommon Emerald lighting): Tempered Grit Shipment — reinforced heavy iron-bound supply trunk stacked with glowing tempered red-amber forge bars and emerald guild seals.",
        [
            ("caravan/grit_crate.jpg", 0.050, 0.050, 0.425, 0.425, 192, 192),
            ("caravan/insight_crate.jpg", 0.525, 0.050, 0.425, 0.425, 192, 192),
            ("caravan/salvage_crate.jpg", 0.050, 0.525, 0.425, 0.425, 192, 192),
            ("caravan/grit_wagon.jpg", 0.525, 0.525, 0.425, 0.425, 192, 192),
        ],
    ),
    (
        "caravan_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG high-tier caravan chests & manifests in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Uncommon Emerald lighting): Archivist Scroll Chest — dark mahogany scholar's coffer filled with luminous emerald-trimmed vellum scrolls and brass astrolabe lenses.\n"
        "- Top-Right (Uncommon Emerald lighting): Relic Salvage Cache — riveted copper-and-iron salvage strongbox overflowing with glowing antique clockwork relics and emerald dust.\n"
        "- Bottom-Left (Rare Sky-Cyan lighting): Forgemaster's Manifest — gilded heavy iron-and-cyan (#56D4E0) masterwork supply coffer brimming with glowing forge ingots and salvage crystals.\n"
        "- Bottom-Right (Rare Sky-Cyan lighting): Scholar's Tithe Chest — ornate sapphire-and-gold observatory reliquary chest radiating crisp cyan (#56D4E0) arcane light and scrolls.",
        [
            ("caravan/insight_wagon.jpg", 0.075, 0.105, 0.370, 0.365, 192, 192),
            ("caravan/salvage_wagon.jpg", 0.550, 0.105, 0.370, 0.365, 192, 192),
            ("caravan/forge_manifest.jpg", 0.075, 0.585, 0.370, 0.365, 192, 192),
            ("caravan/citadel_manifest.jpg", 0.550, 0.585, 0.370, 0.365, 192, 192),
        ],
    ),
    # --- Specialty Items, Mythic Vault, Sealed Crates & Spoils ---
    (
        "specialty_a",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 iconic dark painted fantasy RPG treasure & seal artifacts in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Mythic Royal-Purple & Gold lighting): Imperial Supply Vault — grand ornate imperial gilded vault chest bursting with glowing royal-purple (#C084FC) arcane gems, golden ingots, and ancient scrolls.\n"
        "- Top-Right (Rare Sky-Cyan lighting): Wheel Banish Seal — mystical dark iron and cyan (#56D4E0) wax signet medallion with a glowing slashed-wheel rune banishing curse energy.\n"
        "- Bottom-Left (Rare-to-Mythic Cyan & Purple lighting): Sealed Rare+ Relic Box — ornate obsidian lockbox bound in glowing sky-cyan (#56D4E0) and royal-purple (#C084FC) rune chains radiating prismatic light from its seam.\n"
        "- Bottom-Right (Mythic Royal-Purple & Gold lighting): Imperial Contraband Crate — mysterious gilded black-iron smuggler's strongbox wrapped in glowing royal-violet (#C084FC) and amber wax seals leaking arcane mist.",
        [
            ("caravan/imperial_vault.jpg", 0.015, 0.015, 0.470, 0.470, 192, 192),
            ("items/wheel_banish_seal.jpg", 0.515, 0.015, 0.470, 0.470, 192, 192),
            ("items/sealed_relic_crate.jpg", 0.015, 0.515, 0.470, 0.470, 192, 192),
            ("items/imperial_contraband.jpg", 0.515, 0.515, 0.470, 0.470, 192, 192),
        ],
    ),
    (
        "specialty_b",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 dark painted fantasy RPG battlefield spoils & shrine items in a 2x2 grid (no text, no letters):\n"
        "- Top-Left (Gold & Cyan lighting): War Chest — heavy iron-strapped military treasury chest propped open revealing gleaming gold crowns and salvaged battle gear.\n"
        "- Top-Right (Emerald healing lighting): Field Bandage and Trophies — clean linen battlefield bandage rolls beside a glowing emerald herbal healing salve jar and knight's medal.\n"
        "- Bottom-Left (Rare-to-Mythic Cyan & Purple lighting): Obsidian Obelisk Chalice — ancient carved dark-obsidian ritual goblet glowing with twin cyan (#56D4E0) and royal-purple (#C084FC) arcane essence.\n"
        "- Bottom-Right (Emerald & Amber Siege lighting): Field Provisions and Siege Charges — bundled frontier rations crate beside iron-banded glowing amber siege mortar powder kegs.",
        [
            ("items/war_chest.jpg", 0.045, 0.045, 0.430, 0.430, 192, 192),
            ("items/field_bandage.jpg", 0.520, 0.045, 0.430, 0.430, 192, 192),
            ("items/blood_oath_chalice.jpg", 0.045, 0.520, 0.430, 0.430, 192, 192),
            ("items/siege_provisions.jpg", 0.520, 0.520, 0.430, 0.520 if False else 0.430, 192, 192),
        ],
    ),
    (
        "scene_continent_monument",
        "16:9",
        "Dark painted painterly fantasy RPG triumph landscape in the style of Darkest Dungeon meets Guild Wars 2 and Slay the Spire. "
        "Rich oil brushwork, atmospheric lighting, cohesive deep obsidian-slate shadows and warm antique-gold sunset highlights. "
        "STRICTLY NO TEXT, NO LETTERS, NO SYMBOLS, NO BORDERS, NO UI.\n"
        "Wide 16:9 scenic illustration of a colossal sunlit antique-marble and gilded-bronze Triumphal Monument Arch standing high atop a coastal ridge overlooking a vast reclaimed fantasy continent, misty golden valleys, distant lighthouse coast, and warm dawn sky breaking through twilight clouds. "
        "The grand arch sits slightly above center with dramatic shafts of warm golden light streaming through it, while the lower half is calm, shadowed dark carved-stone courtyard paving so UI panels float cleanly above it.",
        [
            ("scenes/continent_monument.jpg", 0.0, 0.0, 1.0, 1.0, 1280, 720),
        ],
    ),
    (
        "district_arcane_exchange",
        "1:1",
        STYLE_ICON
        + "\nGenerate ONE single centered dark painted fantasy RPG architectural/artifact icon filling the frame on a solid dark obsidian-slate (#141821) background (STRICTLY NO TEXT, NO LETTERS, NO FRAMES, NO WHITE BORDERS):\n"
        "Ornate gilded brass Arcane Exchange balance scales resting inside a vaulted dark-stone treasury alcove, weighing gleaming gold crowns and luminous cyan insight crystals against glowing violet salvage shards and crimson ember ingots, lit by warm golden lantern light.",
        [
            ("districts/arcane_exchange.jpg", 0.015, 0.015, 0.465, 0.465, 192, 192),
        ],
    ),
    (
        "map_nodes_1",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 distinct dark painted fantasy tabletop map node emblems in a 2x2 grid (bold readable silhouettes, NO text, NO numbers, NO letters):\n"
        "- Top-Left (Skirmish Pack — crimson-ember lighting): Three crossed jagged iron raider blades and a tattered crimson war-pennant jutting from a dark crag.\n"
        "- Top-Right (Skirmish Swarm — wild orange-crimson glow): Dense bristling cluster of five jagged dark spears, wolf-pack silhouettes and swarming ember eyes in smoky mist.\n"
        "- Bottom-Left (Skirmish Elite Duo — gilded crimson-gold lighting): Twin massive ornate gilded-iron horned war-helms and crossed twin heavy battleaxes glowing with molten gold.\n"
        "- Bottom-Right (Shrine Sunken Archive — luminous aqua-teal glow): Flooded ancient marble lectern rising from dark water with glowing cyan parchment scrolls and a brass astrolabe.",
        [
            ("emblems/skirmish_pack.jpg", 0.055, 0.020, 0.380, 0.380, 192, 192),
            ("emblems/skirmish_swarm.jpg", 0.555, 0.020, 0.380, 0.380, 192, 192),
            ("emblems/skirmish_duo.jpg", 0.065, 0.515, 0.360, 0.360, 192, 192),
            ("emblems/shrine_sunken_archive.jpg", 0.565, 0.515, 0.360, 0.360, 192, 192),
        ],
    ),
    (
        "map_nodes_2",
        "1:1",
        STYLE_ICON
        + "\nGenerate 4 distinct dark painted fantasy tabletop Shrine map node emblems in a 2x2 grid (bold readable silhouettes, NO text, NO numbers, NO letters):\n"
        "- Top-Left (Wandering Siege-Smith — warm orange hearth & emerald ember glow): Glowing medieval frontier iron anvil, master smithing hammer, and warm healing hearth brazier.\n"
        "- Top-Right (Obsidian Obelisk — royal purple & crimson arcane glow): Towering carved black obsidian monolith cracked with luminous violet and blood-crimson runes.\n"
        "- Bottom-Left (Stranded Relic Caravan — warm antique gold lantern glow): Ornate gilded relic chest and glowing brass lantern beside a broken carved wooden caravan wheel.\n"
        "- Bottom-Right (Forgotten Watchtower — amber beacon fire & slate stone): Ancient stone frontier watchtower crowned with a roaring golden signal beacon flame against night clouds.",
        [
            ("emblems/shrine_wandering_smith.jpg", 0.055, 0.030, 0.385, 0.385, 192, 192),
            ("emblems/shrine_obsidian_obelisk.jpg", 0.555, 0.025, 0.385, 0.385, 192, 192),
            ("emblems/shrine_merchant_caravan.jpg", 0.055, 0.525, 0.385, 0.385, 192, 192),
            ("emblems/shrine_watchtower_cache.jpg", 0.555, 0.515, 0.385, 0.385, 192, 192),
        ],
    ),
    (
        "map_node_echoing_vault",
        "1:1",
        "Dark Painted Fantasy Atlas RPG illustration inspired by Darkest Dungeon, Slay the Spire, and The Banner Saga. "
        "Hand-painted digital oil and gouache with bold dark ink contours, dramatic chiaroscuro lighting, warm amber lantern-gold highlights (#F6C85F), deep obsidian-slate background (#141821). "
        "CRITICAL RULE: Generate ONE single centered artwork filling the entire square canvas — NO grid, NO split panels, NO text, NO captions, NO letters, NO borders.\n"
        "Subject (The Echoing Vault Shrine): Twin ancient carved stone pedestals inside a vaulted dark chamber — one holding a luminous golden amber elixir chalice glowing with healing light, the other holding a blackened iron siege war-standard.",
        [
            ("emblems/shrine_echoing_vault.jpg", 0.02, 0.02, 0.96, 0.96, 192, 192),
        ],
    ),
]


def _read_api_key(key_file: Optional[str]) -> str:
    if key_file:
        text = Path(key_file).read_text(encoding="utf-8").strip()
        if text:
            return text
    env_key = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
    if env_key:
        return env_key
    raise RuntimeError("No API key found. Pass --key-file or set GEMINI_API_KEY.")


def _http_json(url: str, api_key: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc


def discover_image_model(api_key: str, requested_model: Optional[str]) -> str:
    if requested_model:
        return requested_model
    resp = _http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", api_key)
    names = [
        m.get("name", "").replace("models/", "")
        for m in resp.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
    ]
    for pref in PREFERRED_IMAGE_MODELS:
        if pref in names:
            return pref
    # Match any flash/nano-banana image generation model
    image_candidates = [n for n in names if "image" in n.lower() and "imagen" not in n.lower()]
    if image_candidates:
        # Prefer lite/flash models first
        image_candidates.sort(key=lambda s: (0 if "lite" in s else 1, 0 if "flash" in s else 1, s))
        return image_candidates[0]
    raise RuntimeError(f"No Gemini image-generation model found on this key. Available image-like: {[n for n in names if 'image' in n.lower()]}")


def generate_image_bytes(api_key: str, model: str, prompt: str, aspect_ratio: str) -> tuple[bytes, str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload: dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect_ratio},
        },
    }
    try:
        resp = _http_json(url, api_key, payload)
    except RuntimeError as exc:
        # Fallback if a specific model does not accept imageConfig.aspectRatio
        if "imageConfig" in str(exc) or "aspectRatio" in str(exc) or "400" in str(exc):
            payload["generationConfig"] = {"responseModalities": ["IMAGE"]}
            resp = _http_json(url, api_key, payload)
        else:
            raise

    for cand in resp.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = str(inline.get("mimeType") or inline.get("mime_type") or "image/png")
                return base64.b64decode(inline["data"]), mime
    raise RuntimeError(f"No image returned in API response: {str(resp)[:300]}")


def slice_and_save_crops(raw_path: Path, crops: list[tuple[str, float, float, float, float, int, int]]) -> None:
    """Slice crops while strictly preserving target aspect ratio (zero stretching/squishing)."""
    lines = [
        "Add-Type -AssemblyName System.Drawing",
        '$jpgCodec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq "image/jpeg" }',
        "$encParams = New-Object System.Drawing.Imaging.EncoderParameters(1)",
        "$encParams.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, 88L)",
        f'$img = [System.Drawing.Image]::FromFile("{raw_path}")',
    ]
    for dest_rel, rx, ry, rw, rh, out_w, out_h in crops:
        out_path = ASSETS_DIR / dest_rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        lines.extend(
            [
                f"$bx = $img.Width * {rx}; $by = $img.Height * {ry}",
                f"$bw = $img.Width * {rw}; $bh = $img.Height * {rh}",
                f"$targetRatio = {out_w}.0 / {out_h}.0",
                "$boxRatio = $bw / $bh",
                "if ($boxRatio -gt $targetRatio) { $newW = $bh * $targetRatio; $bx = $bx + ($bw - $newW) / 2.0; $bw = $newW } elseif ($boxRatio -lt $targetRatio) { $newH = $bw / $targetRatio; $by = $by + ($bh - $newH) / 2.0; $bh = $newH }",
                "$sx = [int][math]::Round($bx); $sy = [int][math]::Round($by)",
                "$sw = [int][math]::Max(1, [math]::Round($bw)); $sh = [int][math]::Max(1, [math]::Round($bh))",
                f"$bmp = New-Object System.Drawing.Bitmap({out_w}, {out_h})",
                "$g = [System.Drawing.Graphics]::FromImage($bmp)",
                "$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic",
                "$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality",
                "$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality",
                f"$g.DrawImage($img, (New-Object System.Drawing.Rectangle(0, 0, {out_w}, {out_h})), (New-Object System.Drawing.Rectangle($sx, $sy, $sw, $sh)), [System.Drawing.GraphicsUnit]::Pixel)",
                f'$bmp.Save("{out_path}", $jpgCodec, $encParams)',
                "$g.Dispose(); $bmp.Dispose()",
            ]
        )
    lines.append("$img.Dispose()")
    ps_script = "; ".join(lines)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate painted Guild Crusade assets via Gemini API.")
    parser.add_argument("--key-file", help="Path to file containing Google AI Studio API key.")
    parser.add_argument("--model", help="Explicit Gemini image model ID (auto-detected if omitted).")
    parser.add_argument("--raw-dir", default=str(DEFAULT_RAW_DIR), help="Directory for raw generated sheets.")
    parser.add_argument("--only", nargs="*", help="Only run specific job names (e.g. heroes_b relics_1).")
    parser.add_argument("--force", action="store_true", help="Regenerate even if raw sheet already exists.")
    parser.add_argument("--list-models", action="store_true", help="List available image models on key and exit.")
    args = parser.parse_args()

    api_key = _read_api_key(args.key_file)
    if args.list_models:
        resp = _http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", api_key)
        for m in resp.get("models", []):
            name = m.get("name", "").replace("models/", "")
            if "image" in name.lower():
                print(name, m.get("supportedGenerationMethods", []))
        return

    model = discover_image_model(api_key, args.model)
    print(f"Using Gemini image model: {model}")

    raw_dir = Path(args.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)

    selected = set(args.only) if args.only else None
    done = 0
    for raw_name, aspect, prompt, crops in JOBS:
        if selected is not None and raw_name not in selected:
            continue

        existing_raw = next((raw_dir / f"{raw_name}{ext}" for ext in (".png", ".jpg", ".webp") if (raw_dir / f"{raw_name}{ext}").is_file()), None)
        if existing_raw is not None and not args.force:
            print(f"[SKIP GEN -> SLICE] {raw_name} (using cached {existing_raw.name})")
            slice_and_save_crops(existing_raw, crops)
            done += 1
            continue

        print(f"[GEN] {raw_name} ({aspect}) ...", flush=True)
        fallback_models = [model]
        for fb in ("gemini-3.1-flash-lite-image", "gemini-3.1-flash-image", "gemini-2.5-flash-image"):
            if fb not in fallback_models:
                fallback_models.append(fb)
        last_err: Optional[Exception] = None
        for attempt in range(1, 4):
            use_model = fallback_models[min(attempt - 1, len(fallback_models) - 1)]
            try:
                img_bytes, mime = generate_image_bytes(api_key, use_model, prompt, aspect)
                ext = ".jpg" if "jpeg" in mime or "jpg" in mime else (".webp" if "webp" in mime else ".png")
                raw_path = raw_dir / f"{raw_name}{ext}"
                raw_path.write_bytes(img_bytes)
                slice_and_save_crops(raw_path, crops)
                print(f"  -> saved {raw_path.name} via {use_model} ({len(img_bytes):,} bytes) & sliced {len(crops)} asset(s)", flush=True)
                done += 1
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                print(f"  ! attempt {attempt} ({use_model}) failed: {exc}", file=sys.stderr, flush=True)
                if attempt < 3:
                    time.sleep(2.0 * attempt)
        if last_err is not None:
            print(f"  ! FAILED job {raw_name}: {last_err}", file=sys.stderr, flush=True)

    print(f"Completed {done} sheet job(s).")


if __name__ == "__main__":
    main()
