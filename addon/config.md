# Cat Answer Feedback Configuration

Changes take effect immediately on your next card answer (no restart required).

- **`enabled`** (`true` / `false`): Turn the cat answer overlay on or off.
- **`duration_ms`** (integer, default `1000`): Total time in milliseconds the image stays visible (including fade-out). Clamped between `200` and `10000`.
- **`fade_ms`** (integer, default `220`): Duration of the smooth fade-out at the end of `duration_ms`. Set to `0` for an instant hide.
- **`max_size_px`** (integer, default `140`): Maximum width/height of the displayed image in pixels. Clamped between `48` and `600`.
- **`corner`** (string, default `"bottom_right"`): Which corner of the Anki window to anchor the image to. Valid values:
  - `"bottom_right"`
  - `"bottom_left"`
  - `"top_right"`
  - `"top_left"`
- **`margin_x`** (integer, default `24`): Horizontal inset from the chosen left/right window edge in pixels.
- **`margin_y`** (integer, default `76`): Vertical inset from the chosen top/bottom window edge in pixels. Default `76` keeps the image above Anki's bottom answer bar.
- **`border_radius_px`** (integer, default `14`): Corner rounding radius in pixels (`0` for sharp square corners).

## Custom Images & GIFs

Drop your own files into this add-on's `user_files/` folder named:
- `again.gif` (or `.png`, `.jpg`, `.jpeg`, `.webp`)
- `hard.gif` (or `.png`, `.jpg`, `.jpeg`, `.webp`)
- `good.gif` (or `.png`, `.jpg`, `.jpeg`, `.webp`)
- `easy.gif` (or `.png`, `.jpg`, `.jpeg`, `.webp`)

Files in `user_files/` automatically override the bundled GIFs and are preserved by Anki across add-on updates.
