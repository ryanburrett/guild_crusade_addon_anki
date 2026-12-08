# Cat Answer Feedback (Anki Add-on)

A lightweight, Qt6-native Anki add-on that briefly flashes an animated cat GIF in the corner of the Anki window after every card answer:

| Answer | Bundled GIF |
| --- | --- |
| **Again** (`1`) | Cat aggressively banging a brass gong |
| **Hard** (`2`) | Sweating, stressed thinking cat |
| **Good** (`3`) | Happy nodding cat with hearts & sparkles |
| **Easy** (`4`) | Excited cat jumping up and down rapidly clapping |

## AnkiHub & AnKing Note Type Compatibility

This add-on is specifically built to coexist safely with large add-ons like **AnkiHub** and heavily scripted note types like **AnKing**:

- **Zero card HTML/CSS/JS injection:** The cat is rendered in a native Qt6 overlay widget parented to Anki's main window, completely outside the card `QWebEngineView`. It never touches note templates, never collides with AnkiHub's reviewer UI, and persists cleanly across the card-to-card reload.
- **Zero monkey-patching:** Uses only official `aqt.gui_hooks` (`reviewer_did_answer_card`, `reviewer_will_end`, `state_did_change`, `profile_will_close`).
- **Non-blocking & click-through:** Uses `WA_TransparentForMouseEvents` and `WA_ShowWithoutActivating` so it never intercepts mouse clicks or keyboard shortcuts (`Space`, `1`–`4`).
- **Safe Qt6 lifecycle:** Guards against deleted Qt objects on deck/profile transitions and renders smooth fade-out via direct `QPainter` opacity (avoiding `QGraphicsOpacityEffect` compositing glitches over `QWebEngineView` on Windows).

## Installation

1. Open **Anki** (Qt6, Anki 23.10+ / 24.x / 25.x+).
2. Go to **Tools → Add-ons → Install from file...**
3. Select `dist/cat_answer_feedback.ankiaddon`.
4. Restart Anki and start reviewing cards!

## Configuration

Go to **Tools → Add-ons → Cat Answer Feedback → Config** (changes apply immediately on your next card answer):

```json
{
  "enabled": true,
  "duration_ms": 1000,
  "fade_ms": 220,
  "max_size_px": 140,
  "corner": "bottom_right",
  "margin_x": 24,
  "margin_y": 76,
  "border_radius_px": 14
}
```

- Tip: If another add-on (such as an AnkiHub floating button) occupies the bottom-right corner, change `"corner"` to `"bottom_left"`, `"top_right"`, or `"top_left"`, or adjust `"margin_x"` / `"margin_y"`.

## Custom Images & GIFs

1. Open **Tools → Add-ons → Cat Answer Feedback → View Files**.
2. Open the `user_files/` folder.
3. Drop in your own files named `again`, `hard`, `good`, or `easy` with any supported extension (`.gif`, `.webp`, `.png`, `.jpg`, `.jpeg`).
4. Files in `user_files/` automatically override the bundled GIFs and are preserved across add-on updates.

## Development & Rebuilding

Run unit tests:

```powershell
python -m unittest discover -s tests -v
```

Rebuild `.ankiaddon` package:

```powershell
python build_addon.py
```
