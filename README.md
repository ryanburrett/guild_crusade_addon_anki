# Guild Crusade — Long-Term Anki Campaign Add-on

A Qt6-native, multi-year RPG campaign add-on for **Anki** designed for serious, high-volume learners (`0 → 100,000+` cards). Every real card review fuels an honesty-proof 4-resource economy, builds Flow State inertia, and banks **Campfire Expedition Turns** that you spend between study sessions on branching Continent maps, tactical multi-enemy auto-battles, and permanent Citadel progression.

---

## Core Design Pillars

### 1. Zero-Distraction Study & Honesty-Proof Economy
- **Zero interruptions during reviews:** Only a subtle 5px click-through **Flow State** bar along the window edge and a draggable pulsing **Turn Ready** badge (default: every `50` cards, adjustable `10–300`).
- **Flow State Inertia (`1.00× → 1.30×`):** Answering cards builds Flow across four tiers (*Stirring* `1.00×`, *Focused* `1.10×`, *Deep Flow* `1.20×`, *Transcendent* `1.30×` at `≥ 85%`). Pressing **`Again` never resets or drops Flow**, and sub-`0.8s` accidental double-taps are dampened to prevent spam farming.
- **4-Resource Honesty Routing (FSRS & SM-2 aware):** Every button feeds essential progression so honest grading always wins:

| Rating / Card Property | Primary Yield | Secondary Yields |
| :--- | :--- | :--- |
| **`Good` / `Easy`** | **Gold Crowns** (Outpost Relics, Campfire Rest, Promotions) | Steady Grit, light Insight & Salvage |
| **`Hard`** & High-FSRS Difficulty | **Tempered Grit** (Relic Forge, Promotions, Districts) | Solid Gold & Insight |
| **`Again`** | **Arcane Insight** (Observatory, Prestige Classes, Promotions) | Solid Grit & Gold |
| **Overdue Backlog & Multi-Year Mature** | **Relic Salvage** (Great Wonders, Relic Tempering, Guildhall) | Scales objectively regardless of rating |

- **Rare Comet Entrances (`≤ 1%` rolling cap):** Deck-calibrated crests celebrate extreme cards without clutter — *Dread Nemesis* (high-difficulty leeches with rematch tracking), *Timeworn Titan* (deeply overdue backlog cards), and *Ancient Relic* (multi-year mature memories).

---

### 2. Frontier Expeditions & Multi-Enemy Auto-Battler
Open the **Campfire & Grand Atlas** modal anytime (`Ctrl+Shift+G` or click **Turn Ready**) to spend banked turns:

- **Branching 10-Step Region Maps & 3-Slot Mystery Outposts:** Chart paths through **Skirmishes**, **Frontier Outposts**, **Ancient Shrines**, **Supply Convoys**, and **Region Bosses** across 5 Regions per Continent and 8 distinct Biomes (*Ashen Steppe*, *Sunken Archives*, *Ironreach Peaks*, *Verdant Bastion*, *Obsidian Spire*, *Amber Dunes*, *Frostveil Tundra*, *Gilded Marsh*). Every Outpost opens a full-width **3-Column Bazaar** rolling rarity-tiered **Relics**, **Next-Battle War Tonics** (max 2), **This-Region Blessings** (max 2), **Caravan Resource Exchange**, **Traveling Forgemaster Temporary Polish**, and rare **Wheel Banish Seals** (max 2/Continent) — buy up to **3 items per Outpost** with an escalating Reroll (`25G → 40G → 70G...`) that refreshes all 3 slots, plus **Campfire Rest**.
- **6-Slot Active Relic Pack & Swap / Dismantle:** Carry up to **6 active Expedition Relics** at once to keep builds focused and synergistic. Acquiring a 7th Relic opens a calm 3×2 **Swap / Dismantle Popup** where you can replace any equipped Relic (or dismantle the incoming Relic instead) with a 2.5s arcane dust-dissolve animation — awarding **`+35 Insight` & `+30 Salvage`** while always permanently unlocking Forge Blueprints & preserving Citadel Forge levels.
- **End-of-Continent Relic Carry Wheel & Banish Seals:** Defeating the **Region 5 Continent Boss** opens a zero-scroll **Continent Reclaimed Ceremony** featuring a painted equal-slice **Spinning Relic Wheel**. Spend up to **2 Outpost-bought Banish Seals** before spinning to cross unwanted Relics off the wheel (unused seals refund **`+35 Insight` & `+30 Salvage`** each), then spin once to carry the winning Relic into Continent `N+1` while permanent Citadel Forge levels stay 100% intact.
- **Multi-Enemy Formations:** Battle **3-Enemy Packs**, **5-Enemy Swarms**, **Elite Duos**, **Solo Titans**, **Boss + 2 Escorts**, and **Twin Bosses** (where slaying one Twin triggers **Avenging Fury `+20% ATK`** on the survivor).
- **Situational & Comp-Aware Enemy AI:** Six enemy archetypes (*Raider*, *Brute*, *Marksman*, *Hex-Shaman*, *Stalker*, *Boss Guard*) act in tactical role order — Guards shield wounded/Marked allies, Hex-Shamans cleanse heavy Venom or cast `-20% Heal` Bog Hex, Marksmen snipe backliners or fire armor-piercing Bodkin Shots into Taunt, Raiders sunder shields, and Stalkers pounce on wounded Heroes.
- **Interactive Battle Arena:** Full-stage dark painted & SVG arena with saved `1× / 2× / 4×` playback speed, scrollable color-coded **Action Log**, MVP stats strip, stage status badges, and keyboard shortcuts (`Space` Play/Pause, `1/2/4` Speed, `S` Skip, `R` Replay, `Enter` Continue).
- **Region Checkpoint Reset:** Defeat resets only the current Region, **keeping your top 50% highest-rarity Expedition Relics (minimum 2)** while dismantling the rest into bonus Insight & Salvage — and preserving 100% of your Citadel, Relic Forge Temper Tiers, Hero Ranks, Heirlooms, and earlier conquered Regions.

---

### 3. Citadel & Multi-Year Meta-Progression (`0 → 100k+` Cards)
- **8 Guild Heroes (3-Hero Active Party):**
  - *5 Core Starters:* **Iron Vanguard** (All-Foe Taunt Tank), **Grand Archivist** (AoE Armor-Shred Mage), **Wayfinder Cartographer** (Multi-Volley Crit Striker), **Gilded Alchemist** (Splash Venom Debuffer), **Lantern Sentinel** (Party Healer + Radiant Smite + `+12%` Insight).
  - *3 Prestige Classes:* **Chronomancer**, **Siegebreaker**, **Astral Warden**.
  - **Hero Ranks `1 → 25`** using a two-stage promotion curve designed to remain rewarding across 50,000–100,000+ cards.
  - **16 Ultra-Rare Mythic Heirlooms:** Permanent Signature Mythic Weapons and Evolved Skill Awakenings (8 each) with boss pity pacing (~1 discovery every 2–4 months of study).
- **6 Citadel Districts (`Lv 1 → 20/25`):** *Hall of Heroes*, *Grand Observatory*, *Relic Forge*, *Reclamation Guildhall*, *Wayfarer Market*, and *Chronicle Vault*.
- **Relic Forge (Relic Tempering):** Permanently temper any of the 25 discovered Relics from **Tier `0 → 5`** (`+15%` effect per tier) using Salvage + Grit.
- **4 Great Wonders & Uncapped Endgame Sink:** Construct *The Great Library of Recall*, *Colossus of Tempered Grit*, *The Astral Orrery*, and *Grand Bridge of Continents* (`53,700` total Salvage), unlocking the uncapped **Eternal Spire of Mastery** (`+3 Party ATK`, `+14 Hero Max HP`, `+3% All Yields` per tier) to absorb late-campaign surpluses indefinitely.
- **Guided Continent Escalation & Grand Atlas:** Between Continents, permanent Party Combat Power is evaluated with a reset-aware, power-capped scaling curve alongside lifetime Combat Records and Continent Monuments.

---

## AnkiHub & AnKing Compatibility

Built to coexist safely with large add-ons like **AnkiHub** and heavily scripted note types like **AnKing**:

- **Zero card HTML/CSS/JS injection:** All reviewer overlays are native Qt6 widgets parented to Anki's main window, never touching card `QWebEngineView` DOM or note templates.
- **Zero monkey-patching:** Uses only official `aqt.gui_hooks` (`reviewer_did_show_question`, `reviewer_did_answer_card`, `reviewer_will_end`, `state_did_change`, `profile_will_close`).
- **Non-blocking & click-through:** Flow Strip and Comet Crests use `WA_TransparentForMouseEvents` and `WA_ShowWithoutActivating` so they never steal focus or keyboard shortcuts (`Space`, `1`–`4`).
- **Safe Local Persistence & Sandbox Mode:** Campaign progress is stored atomically in `user_files/crusade.sqlite3` (preserved across add-on updates). Toggle **Sandbox Debug Mode** (`Tools → Guild Crusade — Toggle Sandbox Debug Mode`) to test battles and progression in an isolated `user_files/crusade_sandbox.sqlite3` database without touching your real campaign.

---

## Installation

1. Open **Anki** (Qt6, Anki `23.10+` / `24.x` / `25.x+`).
2. Go to **Tools → Add-ons → Install from file...**
3. Select [`dist/guild_crusade.ankiaddon`](dist/guild_crusade.ankiaddon).
4. Restart Anki, complete the 1-minute Guild Setup Wizard (which calibrates Continent I to your FSRS/SM-2 collection history), and start reviewing!

---

## Configuration

Go to **Tools → Add-ons → Guild Crusade → Config** (or adjust live inside the Campfire modal):

```json
{
  "enabled": true,
  "cards_per_turn": 50,
  "dynamic_stride": false,
  "use_subdeck_region_names": false,
  "show_flow_bar": true,
  "flow_bar_edge": "top",
  "hud_corner": "bottom_right",
  "margin_x": 24,
  "margin_y": 72,
  "turn_box_rel_x": null,
  "turn_box_rel_y": null,
  "hotkey": "Ctrl+Shift+G",
  "comet_enabled": true,
  "comet_min_cooldown": 90,
  "comet_max_rate_pct": 1.0,
  "comet_duration_ms": 1600,
  "battle_speed": 1.0,
  "debug_mode": false
}
```

See [`guild_crusade/config.md`](guild_crusade/config.md) for full descriptions of each option.

---

## Project Structure

```text
guild_crusade/
  __init__.py           # Anki add-on entry point & menu actions
  anki_bridge.py        # Safe FSRS/SM-2 card snapshot & deck profile scanner
  controller.py         # Reviewer hook orchestration & overlay lifecycle
  engine/
    models.py           # CampaignState, CitadelState, ContinentState, Config dataclasses
    content.py          # 8 Heroes, 25 Relics, 6 Districts, 4 Wonders, 8 Biomes, cost curves
    economy.py          # Flow State, card difficulty, honesty-proof rewards, <=1% Comets
    world.py            # Region map generator, Guided Escalation, Citadel & Spire actions
    combat.py           # Multi-enemy auto-battle engine & situational enemy AI
    storage.py          # Atomic SQLite persistence (live & sandbox databases)
  ui/
    hud_overlay.py      # Click-through Flow Strip, Comet Crest, draggable Turn Ready HUD
    campfire_dialog.py  # 3-tab Campfire modal (Expedition Map, Citadel, Grand Atlas + Sandbox)
    battle_arena.py     # Interactive multi-enemy auto-battle replay stage & Action Log
    map_canvas.py       # Branching Region Map QPainter canvas
    setup_wizard.py     # First-run FSRS collection calibration & starter party wizard
    assets.py           # Art loader with automatic JPG/PNG/SVG fallback
  assets/               # Dark painted fantasy & SVG art (heroes, bosses, enemies, relics, biomes)
scripts/
  generate_painted_art.py           # Gemini image-generation pipeline for painted artwork
  generate_crusade_svg_art.py       # Procedural fallback SVG asset generator
  generate_enemy_and_relic_svgs.py  # Enemy archetype & Swarm-Synergy Relic SVG generator
tests_crusade/          # 40 unit & regression tests (economy, combat AI, progression, storage, Qt checks)
build_crusade.py        # Packages guild_crusade/ -> dist/guild_crusade.ankiaddon
```

---

## Development, Testing & Rebuilding

Run the full unit and regression test suites:

```powershell
python -m unittest discover -s tests_crusade -v
python -m unittest discover -s tests -v
python -m compileall -q guild_crusade
```

Rebuild [`dist/guild_crusade.ankiaddon`](dist/guild_crusade.ankiaddon):

```powershell
python build_crusade.py
```
