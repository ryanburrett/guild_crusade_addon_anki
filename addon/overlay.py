"""Native Qt6 click-through overlay widget for Cat Answer Feedback.

Designed to stay 100% outside Anki's card QWebEngineView DOM so it never conflicts
with AnkiHub or AnKing note types, survives card-to-card reloads, and avoids
QGraphicsOpacityEffect compositing glitches on Windows Qt6.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from aqt.qt import (
    QColor,
    QEvent,
    QMovie,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRectF,
    Qt,
    QTimer,
    QWidget,
)

from .logic import (
    AddonConfig,
    compute_overlay_position,
    compute_scaled_size,
    is_animated_extension,
)

try:
    from aqt.qt import sip as _qt_sip  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    try:
        from PyQt6 import sip as _qt_sip  # type: ignore[no-redef]
    except ImportError:
        _qt_sip = None

_FADE_TICK_MS = 16  # ~60fps fade step


def is_qt_object_alive(obj: Optional[object]) -> bool:
    """Return True if a PyQt/QObject wrapper still has a live underlying C++ object."""
    if obj is None:
        return False
    if _qt_sip is not None:
        try:
            return not _qt_sip.isdeleted(obj)
        except TypeError:
            return True
    return True


class CatOverlayWidget(QWidget):
    """Frameless, click-through, non-focus-stealing image/GIF overlay."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._config: AddonConfig = AddonConfig()
        self._opacity: float = 1.0
        self._movie: Optional[QMovie] = None
        self._static_pixmap: Optional[QPixmap] = None
        self._fade_elapsed_ms: int = 0

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._begin_fade_out)

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(_FADE_TICK_MS)
        self._fade_timer.timeout.connect(self._step_fade_out)

        parent.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            if self.isVisible():
                self._reposition()
        return super().eventFilter(watched, event)

    def show_image(self, image_path: Path, config: AddonConfig) -> None:
        """Display an animated GIF or static image and restart the hide timer."""
        if not is_qt_object_alive(self) or not is_qt_object_alive(self.parent()):
            return

        self._stop_timers()
        self._clear_media()
        self._config = config
        self._opacity = 1.0
        self._fade_elapsed_ms = 0

        loaded_size = self._load_media(image_path)
        if loaded_size is None:
            self.hide()
            return

        src_w, src_h = loaded_size
        target_w, target_h = compute_scaled_size(src_w, src_h, config.max_size_px)
        self.resize(target_w, target_h)
        self._reposition()
        self.show()
        self.raise_()
        self.update()

        hold_ms = config.hold_ms
        if hold_ms > 0:
            self._hold_timer.start(hold_ms)
        else:
            self._begin_fade_out()

    def dismiss(self) -> None:
        """Immediately hide the overlay and release active animation resources."""
        if not is_qt_object_alive(self):
            return
        self._stop_timers()
        self._clear_media()
        self._opacity = 1.0
        self.hide()

    def cleanup(self) -> None:
        """Detach event filter and stop timers/media before Anki closes."""
        if not is_qt_object_alive(self):
            return
        parent = self.parent()
        if is_qt_object_alive(parent):
            try:
                parent.removeEventFilter(self)
            except RuntimeError:
                pass
        self.dismiss()

    def _load_media(self, image_path: Path) -> Optional[tuple[int, int]]:
        """Load animated QMovie (for GIF/animated WebP) or static QPixmap."""
        path_str = str(image_path)

        if is_animated_extension(image_path):
            movie = QMovie(path_str)
            if movie.isValid():
                movie.setCacheMode(QMovie.CacheMode.CacheAll)
                movie.frameChanged.connect(self._on_movie_frame)
                movie.start()
                # Ensure frame 0 is decoded so we know native pixel dimensions immediately.
                pixmap = movie.currentPixmap()
                if pixmap.isNull():
                    movie.jumpToFrame(0)
                    pixmap = movie.currentPixmap()
                if not pixmap.isNull():
                    self._movie = movie
                    return pixmap.width(), pixmap.height()
            movie.stop()
            movie.deleteLater()

        pixmap = QPixmap(path_str)
        if pixmap.isNull():
            return None
        self._static_pixmap = pixmap
        return pixmap.width(), pixmap.height()

    def _on_movie_frame(self, _frame_number: int) -> None:
        if is_qt_object_alive(self) and self.isVisible():
            self.update()

    def _stop_timers(self) -> None:
        if self._hold_timer.isActive():
            self._hold_timer.stop()
        if self._fade_timer.isActive():
            self._fade_timer.stop()

    def _clear_media(self) -> None:
        if self._movie is not None:
            try:
                self._movie.frameChanged.disconnect(self._on_movie_frame)
            except (TypeError, RuntimeError):
                pass
            try:
                self._movie.stop()
                self._movie.deleteLater()
            except RuntimeError:
                pass
            self._movie = None
        self._static_pixmap = None

    def _begin_fade_out(self) -> None:
        if not is_qt_object_alive(self):
            return
        if self._config.fade_ms <= 0:
            self.dismiss()
            return
        self._fade_elapsed_ms = 0
        self._fade_timer.start()

    def _step_fade_out(self) -> None:
        if not is_qt_object_alive(self):
            return
        self._fade_elapsed_ms += _FADE_TICK_MS
        fade_ms = max(1, self._config.fade_ms)
        remaining = 1.0 - (self._fade_elapsed_ms / fade_ms)
        if remaining <= 0.0:
            self.dismiss()
            return
        self._opacity = remaining
        self.update()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or not is_qt_object_alive(parent):
            return
        x, y = compute_overlay_position(
            parent_width=parent.width(),
            parent_height=parent.height(),
            widget_width=self.width(),
            widget_height=self.height(),
            corner=self._config.corner,
            margin_x=self._config.margin_x,
            margin_y=self._config.margin_y,
        )
        self.move(x, y)

    def _current_pixmap(self) -> Optional[QPixmap]:
        if self._movie is not None:
            pix = self._movie.currentPixmap()
            if not pix.isNull():
                return pix
        if self._static_pixmap is not None and not self._static_pixmap.isNull():
            return self._static_pixmap
        return None

    def paintEvent(self, _event: object) -> None:
        pixmap = self._current_pixmap()
        if pixmap is None:
            return

        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.setOpacity(max(0.0, min(1.0, self._opacity)))

            rect = QRectF(0.5, 0.5, max(1.0, self.width() - 1.0), max(1.0, self.height() - 1.0))
            radius = float(min(self._config.border_radius_px, self.width() // 2, self.height() // 2))

            clip_path = QPainterPath()
            if radius > 0:
                clip_path.addRoundedRect(rect, radius, radius)
            else:
                clip_path.addRect(rect)

            painter.save()
            painter.setClipPath(clip_path)
            painter.drawPixmap(rect, pixmap, QRectF(pixmap.rect()))
            painter.restore()

            # Subtle border so light backgrounds stand out cleanly over both light & dark themes.
            pen = QPen(QColor(0, 0, 0, 38), 1.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if radius > 0:
                painter.drawRoundedRect(rect, radius, radius)
            else:
                painter.drawRect(rect)
        finally:
            painter.end()
