"""Pure logic for Cat Answer Feedback (no Qt/Anki imports for easy testing)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple

SUPPORTED_EXTENSIONS: Tuple[str, ...] = (".gif", ".webp", ".png", ".jpg", ".jpeg")
VALID_CORNERS: Tuple[str, ...] = ("bottom_right", "bottom_left", "top_right", "top_left")
RATING_NAMES: Tuple[str, ...] = ("again", "hard", "good", "easy")

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "duration_ms": 1000,
    "fade_ms": 220,
    "max_size_px": 140,
    "corner": "bottom_right",
    "margin_x": 24,
    "margin_y": 76,
    "border_radius_px": 14,
}


@dataclass(frozen=True)
class AddonConfig:
    enabled: bool = True
    duration_ms: int = 1000
    fade_ms: int = 220
    max_size_px: int = 140
    corner: str = "bottom_right"
    margin_x: int = 24
    margin_y: int = 76
    border_radius_px: int = 14

    @property
    def hold_ms(self) -> int:
        return max(0, self.duration_ms - self.fade_ms)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        if isinstance(value, bool):
            return default
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def normalize_config(raw: Optional[Mapping[str, Any]]) -> AddonConfig:
    """Validate and clamp raw config dict into an AddonConfig."""
    data = raw if isinstance(raw, Mapping) else {}

    enabled_raw = data.get("enabled", DEFAULT_CONFIG["enabled"])
    enabled = enabled_raw if isinstance(enabled_raw, bool) else bool(DEFAULT_CONFIG["enabled"])

    duration_ms = _clamp_int(data.get("duration_ms"), DEFAULT_CONFIG["duration_ms"], 200, 10000)
    fade_ms = _clamp_int(data.get("fade_ms"), DEFAULT_CONFIG["fade_ms"], 0, duration_ms)
    max_size_px = _clamp_int(data.get("max_size_px"), DEFAULT_CONFIG["max_size_px"], 48, 600)

    corner_raw = data.get("corner", DEFAULT_CONFIG["corner"])
    corner = corner_raw if isinstance(corner_raw, str) and corner_raw in VALID_CORNERS else DEFAULT_CONFIG["corner"]

    margin_x = _clamp_int(data.get("margin_x"), DEFAULT_CONFIG["margin_x"], 0, 400)
    margin_y = _clamp_int(data.get("margin_y"), DEFAULT_CONFIG["margin_y"], 0, 400)
    border_radius_px = _clamp_int(
        data.get("border_radius_px"), DEFAULT_CONFIG["border_radius_px"], 0, 64
    )

    return AddonConfig(
        enabled=enabled,
        duration_ms=duration_ms,
        fade_ms=fade_ms,
        max_size_px=max_size_px,
        corner=corner,
        margin_x=margin_x,
        margin_y=margin_y,
        border_radius_px=border_radius_px,
    )


def map_ease_to_rating(ease: int, button_count: int = 4) -> Optional[str]:
    """Map Anki's numeric ease value to 'again', 'hard', 'good', or 'easy'.

    Modern Anki (v3 scheduler) always uses 4 answer buttons:
        1 = Again, 2 = Hard, 3 = Good, 4 = Easy.
    Also handles 2-button and 3-button cards defensively.
    """
    if button_count == 2:
        mapping = {1: "again", 2: "good"}
    elif button_count == 3:
        mapping = {1: "again", 2: "good", 3: "easy"}
    else:
        mapping = {1: "again", 2: "hard", 3: "good", 4: "easy"}
    return mapping.get(ease)


def _find_in_directory(directory: Path, rating: str) -> Optional[Path]:
    """Find `<rating>.<ext>` in directory (case-insensitive, extension-priority ordered)."""
    if not directory.is_dir():
        return None

    # Build lowercase filename map once so case-insensitive matching works across all OSes.
    entries: dict[str, Path] = {}
    try:
        for child in directory.iterdir():
            if child.is_file():
                entries[child.name.lower()] = child
    except OSError:
        return None

    rating_lower = rating.lower()
    for ext in SUPPORTED_EXTENSIONS:
        candidate = entries.get(f"{rating_lower}{ext}")
        if candidate is not None:
            return candidate
    return None


def resolve_asset_path(addon_dir: Path, rating: str) -> Optional[Path]:
    """Resolve the image/GIF path for a rating, preferring user_files/ over assets/."""
    if rating not in RATING_NAMES:
        return None

    user_match = _find_in_directory(addon_dir / "user_files", rating)
    if user_match is not None:
        return user_match

    return _find_in_directory(addon_dir / "assets", rating)


def is_animated_extension(path: Path) -> bool:
    """Return True for file types that should be played via QMovie when possible."""
    return path.suffix.lower() in (".gif", ".webp")


def compute_overlay_position(
    parent_width: int,
    parent_height: int,
    widget_width: int,
    widget_height: int,
    corner: str,
    margin_x: int,
    margin_y: int,
) -> Tuple[int, int]:
    """Compute clamped (x, y) top-left position inside the parent window."""
    if corner in ("bottom_right", "top_right"):
        x = parent_width - widget_width - margin_x
    else:
        x = margin_x

    if corner in ("bottom_right", "bottom_left"):
        y = parent_height - widget_height - margin_y
    else:
        y = margin_y

    max_x = max(0, parent_width - widget_width)
    max_y = max(0, parent_height - widget_height)
    return max(0, min(x, max_x)), max(0, min(y, max_y))


def compute_scaled_size(
    source_width: int, source_height: int, max_size_px: int
) -> Tuple[int, int]:
    """Scale source dimensions proportionally to fit within max_size_px x max_size_px."""
    if source_width <= 0 or source_height <= 0:
        return max_size_px, max_size_px

    scale = min(max_size_px / source_width, max_size_px / source_height)
    width = max(1, round(source_width * scale))
    height = max(1, round(source_height * scale))
    return width, height
