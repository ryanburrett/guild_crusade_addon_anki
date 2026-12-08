# Guild Crusade — Long-Term Anki Gamification Add-on

A Qt6-native, non-intrusive long-term campaign add-on designed for multi-year Anki veterans (100k+ reviews) and large backlogs, with **zero impact on card scheduling, card templates, or honest grading**.

## Key Features

- **Zero-Interruption Review HUD:** Whisper-thin click-through **Flow State** edge bar + non-focus-stealing **Turn Ready** corner pill (`⚔ Turn Ready`).
- **Zero-Reset Flow Psychology:** Answering `Again` (`1`) **never** resets or drops your Flow bar (it gently pulses warm amber and channels bonus **Insight**). Only genuine inactivity cools Flow smoothly.
- **Honesty-Proof 4-Resource Simulation:** Reads pre-answer FSRS `difficulty`/`stability` (or SM-2 fallback), overdue backlog days, and multi-year maturity (100% read-only):
  - `Good` / `Easy` → strong **Gold**
  - `Hard` → strong **Grit**
  - `Again` → strong **Insight** (mandatory for permanent Citadel Observatory & Guild Class unlocks!)
  - Overdue & multi-year cards → **Salvage** regardless of button pressed!
- **Bankable ~50-Card Turns → 30-Second Campfire Decisions:** Adjustable anytime (`10`–`300` cards/turn + optional Dynamic Stride). Turns bank automatically if you stay in flow. Click the HUD pill or press `Ctrl+Shift+G` to take a fast 30-second Expedition turn on a branching Region Map (`Outpost Shop`, `Skirmish`, `Shrine`, `Supply Convoy`, persistent-HP `Region Boss`).
- **Multi-Year Campaign Longevity:** 5 Regions per Continent → permanent **Continent Monuments** → endless Continent `II, III, ...` scaling, 6 upgradeable **Citadel Districts**, 6 **Guild Classes**, **Great Wonders**, and one-time **Ancient Foundation** import of your historical `revlog` count.
- **≤ 1% Rare Card Entrances ("Comet Encounters"):** Dynamically calibrated against your deck with a hard cooldown and ≤ 1.0% lifetime cap for Dread Nemeses, Timeworn Titans, and multi-year Ancient Relics, logged in a persistent cross-year **Chronicle**.

## Installation

1. Open **Anki** (Qt6, Anki 23.10+ / 24.x / 25.x+).
2. Go to **Tools → Add-ons → Install from file...**
3. Select `dist/guild_crusade.ankiaddon`.
4. Restart Anki, open any deck, and press `Ctrl+Shift+G` (or click the corner pill) whenever a turn is ready!

## Development & Tests

```powershell
# Run Guild Crusade test suite
python -m unittest discover -s tests_crusade -v

# Rebuild .ankiaddon package
python build_crusade.py
```
