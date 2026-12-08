"""Unified asset loader for Guild Crusade (WebP/JPG/PNG priority with crisp Qt6 SVG rendering)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aqt.qt import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRectF,
    Qt,
)

try:
    from aqt.qt import QSvgRenderer  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    try:
        from PyQt6.QtSvg import QSvgRenderer  # type: ignore[no-redef]
    except ImportError:
        QSvgRenderer = None  # type: ignore[assignment]

_ADDON_DIR = Path(__file__).resolve().parent.parent
_ASSETS_DIR = _ADDON_DIR / "assets"
_USER_ART_DIR = _ADDON_DIR / "user_files" / "art"
_EXT_PRIORITY = (".webp", ".jpg", ".jpeg", ".png", ".svg")

_PIXMAP_CACHE: dict[tuple[str, str, int, int, int, str], QPixmap] = {}


def resolve_art_path(category: str, name: str) -> Optional[Path]:
    """Find best art file for (category, name), preferring user_files/art/ and raster over SVG."""
    for base in (_USER_ART_DIR, _ASSETS_DIR):
        folder = base / category
        if not folder.is_dir():
            continue
        for ext in _EXT_PRIORITY:
            candidate = folder / f"{name}{ext}"
            if candidate.is_file():
                return candidate
    return None


def load_pixmap(
    category: str,
    name: str,
    width: int,
    height: Optional[int] = None,
    border_radius: int = 0,
    border_hex: str = "",
) -> QPixmap:
    """Load, scale/render, optionally round-clip and frame an art asset into a cached QPixmap."""
    w = max(8, int(width))
    h = max(8, int(height if height is not None else width))
    key = (category, name, w, h, border_radius, border_hex)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None and not cached.isNull():
        return cached

    path = resolve_art_path(category, name)
    raw = QPixmap(w, h)
    raw.fill(Qt.GlobalColor.transparent)

    if path is not None:
        if path.suffix.lower() == ".svg":
            if QSvgRenderer is not None:
                renderer = QSvgRenderer(str(path))
                if renderer.isValid():
                    painter = QPainter(raw)
                    try:
                        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                        renderer.render(painter, QRectF(0.0, 0.0, float(w), float(h)))
                    finally:
                        painter.end()
        else:
            loaded = QPixmap(str(path))
            if not loaded.isNull():
                scaled = loaded.scaled(
                    w,
                    h,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                # Center-crop cleanly to exact target w x h
                cx = max(0, (scaled.width() - w) // 2)
                cy = max(0, (scaled.height() - h) // 2)
                raw = scaled.copy(cx, cy, w, h)

    if border_radius > 0 or border_hex:
        framed = QPixmap(w, h)
        framed.fill(Qt.GlobalColor.transparent)
        painter = QPainter(framed)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            rect = QRectF(1.0, 1.0, max(1.0, w - 2.0), max(1.0, h - 2.0))
            path_shape = QPainterPath()
            if border_radius > 0:
                path_shape.addRoundedRect(rect, float(border_radius), float(border_radius))
            else:
                path_shape.addRect(rect)
            painter.save()
            painter.setClipPath(path_shape)
            painter.drawPixmap(0, 0, raw)
            painter.restore()
            if border_hex:
                painter.setPen(QPen(QColor(border_hex), 1.6))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path_shape)
        finally:
            painter.end()
        raw = framed

    _PIXMAP_CACHE[key] = raw
    return raw


def load_icon(category: str, name: str, size: int = 32, border_radius: int = 6) -> QIcon:
    return QIcon(load_pixmap(category, name, size, size, border_radius=border_radius))


def clear_asset_cache() -> None:
    _PIXMAP_CACHE.clear()
