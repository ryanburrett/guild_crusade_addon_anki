# Guild Crusade Configuration

- **`enabled`** (`true`/`false`): Master toggle for overlays and review tracking.
- **`cards_per_turn`** (`10`–`300`, default `50`): Number of reviewed cards needed to bank one 30-second Campfire Expedition Turn. Adjustable live inside the Campfire modal and Setup Wizard.
- **`dynamic_stride`** (`false`/`true`): Optional mode where Outposts/Convoys take `0.75×` cards and Region Bosses take `1.4×` cards.
- **`use_subdeck_region_names`** (`false`/`true`): Optionally labels new Regions after your top due subdecks.
- **`show_flow_bar`** (`true`/`false`): Show the subtle 5px click-through Flow State inertia strip along the edge of the Anki window.
- **`flow_bar_edge`** (`"top"` | `"bottom"`): Which edge displays the Flow strip.
- **`hud_corner` / `margin_x` / `margin_y`**: Default anchor for the pulsing-amber **Turn Ready** box before it is dragged.
- **`turn_box_rel_x` / `turn_box_rel_y`** (`null` or `0.0`–`1.0`): Normalized window coordinates saved automatically whenever you left-click-drag the **Turn Ready** box to a custom location. Reset to `null` to restore corner anchoring.
- **`hotkey`** (default `"Ctrl+Shift+G"`): Keyboard shortcut to open the Campfire & Grand Atlas modal.
- **`comet_enabled` / `comet_min_cooldown` / `comet_max_rate_pct` / `comet_duration_ms`**: Controls for ≤ 1% rare Comet Entrance crests.
- **`debug_mode`** (`false`/`true`): Switches Guild Crusade into an isolated **Sandbox Debug Environment** backed by `user_files/crusade_sandbox.sqlite3` (leaving your real `user_files/crusade.sqlite3` campaign 100% untouched) and adds a **🧪 Debug Sandbox** tab inside the Campfire modal. Also toggleable live via **Tools → Guild Crusade — Toggle Sandbox Debug Mode**.
