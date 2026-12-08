# Guild Crusade Configuration

- **`enabled`** (`true`/`false`): Master toggle for overlays and review tracking.
- **`cards_per_turn`** (`10`–`300`, default `50`): Number of reviewed cards needed to bank one 30-second Campfire Expedition Turn. Can also be adjusted live inside the Campfire modal.
- **`dynamic_stride`** (`false`/`true`): Optional mode where Outposts/Convoys take `0.75×` cards and Region Bosses take `1.4×` cards.
- **`use_subdeck_region_names`** (`false`/`true`): Optionally labels new Regions after your top due subdecks.
- **`show_flow_bar`** (`true`/`false`): Show the subtle 5px click-through Flow State inertia strip along the edge of the Anki window.
- **`flow_bar_edge`** (`"top"` | `"bottom"`): Which edge displays the Flow strip.
- **`hud_corner`** (`"bottom_right"` | `"bottom_left"` | `"top_right"` | `"top_left"`): Where the non-focus-stealing Turn Ready pill sits.
- **`margin_x` / `margin_y`** (`0`–`400`): Pixel offsets for the Turn Ready pill (adjust if another add-on occupies the corner).
- **`hotkey`** (default `"Ctrl+Shift+G"`): Keyboard shortcut to open the Campfire & Grand Atlas modal (requires Anki restart after changing).
- **`comet_enabled`** (`true`/`false`): Enable ≤ 1% rare Comet Entrance crests for Dread Nemeses, Timeworn Titans, and multi-year Ancient Relics.
- **`comet_min_cooldown`** (`30`–`300`, default `90`): Minimum cards reviewed between Comet Entrances.
- **`comet_max_rate_pct`** (`0.1`–`1.0`, default `1.0`): Hard lifetime rate ceiling (%) for Comet Entrances.
- **`comet_duration_ms`** (`600`–`4000`, default `1600`): Display duration of the click-through Comet crest (dismissed immediately on answer).
