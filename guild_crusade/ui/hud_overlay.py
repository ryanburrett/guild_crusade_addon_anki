"""Non-blocking native Qt6 HUD overlays for Guild Crusade.

Zero DOM/HTML/CSS injection into Anki's card QWebEngineView:
- FlowBarOverlay: whisper-thin 5px click-through edge bar showing zero-reset Flow inertia.
- TurnReadyBoxOverlay: HIDDEN while banked_turns == 0; appears with softly pulsing amber
  borders when a turn is due. Left-click opens Campfire; left-click-drag moves it anywhere
  and remembers its normalized position across resizes and restarts.
- CometEntranceOverlay: <=1% rare encounter corner crest with painted emblem (click-through).
"""

from __future__ import annotations

import math
from typing import Callable, Optional

from aqt.qt import (
    QColor,
    QEvent,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPoint,
    QRectF,
    Qt,
    QTimer,
    QWidget,
)

from ..engine.content import build_rich_tooltip_html
from ..engine.economy import get_flow_tier
from ..engine.models import AddonConfig, CometEncounter
from .assets import load_pixmap

try:
    from aqt.qt import sip as _qt_sip  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    try:
        from PyQt6 import sip as _qt_sip  # type: ignore[no-redef]
    except ImportError:
        _qt_sip = None

_TICK_MS = 16
_DRAG_THRESHOLD_PX = 6


def is_qt_object_alive(obj: Optional[object]) -> bool:
    if obj is None:
        return False
    if _qt_sip is not None:
        try:
            return not _qt_sip.isdeleted(obj)
        except TypeError:
            return True
    return True


class FlowBarOverlay(QWidget):
    """Click-through 5px ambient edge bar visualizing zero-reset Flow State."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._config = AddonConfig()
        self._target_flow: float = 0.0
        self._display_flow: float = 0.0
        self._amber_pulse: float = 0.0

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(_TICK_MS)
        self._anim_timer.timeout.connect(self._tick)

        parent.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            if self.isVisible():
                self._reposition()
        return super().eventFilter(watched, event)

    def update_flow(self, flow_value: float, config: AddonConfig, pulse_amber: bool = False) -> None:
        if not is_qt_object_alive(self) or not is_qt_object_alive(self.parent()):
            return
        self._config = config
        if not config.enabled or not config.show_flow_bar:
            self.hide()
            return

        self._target_flow = max(0.0, min(100.0, float(flow_value)))
        if pulse_amber:
            self._amber_pulse = 1.0

        self._reposition()
        if not self.isVisible():
            self.show()
        self.raise_()
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def dismiss(self) -> None:
        if not is_qt_object_alive(self):
            return
        if self._anim_timer.isActive():
            self._anim_timer.stop()
        self.hide()

    def cleanup(self) -> None:
        if not is_qt_object_alive(self):
            return
        parent = self.parent()
        if is_qt_object_alive(parent):
            try:
                parent.removeEventFilter(self)
            except RuntimeError:
                pass
        self.dismiss()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or not is_qt_object_alive(parent):
            return
        bar_h = 5
        w = max(100, parent.width())
        y = 0 if self._config.flow_bar_edge == "top" else max(0, parent.height() - bar_h)
        self.setGeometry(0, y, w, bar_h)

    def _tick(self) -> None:
        if not is_qt_object_alive(self):
            return
        diff = self._target_flow - self._display_flow
        if abs(diff) > 0.15:
            self._display_flow += diff * 0.18
        else:
            self._display_flow = self._target_flow

        if self._amber_pulse > 0.0:
            self._amber_pulse = max(0.0, self._amber_pulse - 0.04)

        self.update()
        if abs(self._target_flow - self._display_flow) <= 0.15 and self._amber_pulse <= 0.0:
            self._anim_timer.stop()

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            w = float(self.width())
            h = float(self.height())

            painter.fillRect(QRectF(0, 0, w, h), QColor(15, 20, 28, 70))

            fill_w = w * (max(0.0, min(100.0, self._display_flow)) / 100.0)
            if fill_w > 0.5:
                _, _, color_hex = get_flow_tier(self._display_flow)
                base_col = QColor(color_hex)
                grad = QLinearGradient(0, 0, fill_w, 0)
                c_left = QColor(base_col)
                c_left.setAlpha(170)
                c_right = QColor(base_col.lighter(120))
                c_right.setAlpha(235)
                grad.setColorAt(0.0, c_left)
                grad.setColorAt(1.0, c_right)
                painter.fillRect(QRectF(0, 0, fill_w, h), grad)

            if self._amber_pulse > 0.01:
                pulse_col = QColor(242, 178, 76, int(155 * self._amber_pulse))
                painter.fillRect(QRectF(0, 0, max(fill_w, w * 0.18), h), pulse_col)
        finally:
            painter.end()


class TurnReadyBoxOverlay(QWidget):
    """Draggable amber-pulsing Turn Ready box.

    - Completely HIDDEN while banked_turns == 0 (no card counter clutter during reviews!).
    - Appears with softly pulsing amber borders once a turn is due.
    - Left-click opens Campfire; left-click-drag (>6px) repositions and persists relative coords.
    """

    def __init__(
        self,
        parent: QWidget,
        on_click: Callable[[], None],
        on_moved: Optional[Callable[[float, float], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._on_click = on_click
        self._on_moved = on_moved
        self._config = AddonConfig()
        self._banked_turns: int = 0
        self._hovered: bool = False
        self._pulse_phase: float = 0.0

        # Drag state
        self._pressing: bool = False
        self._dragging: bool = False
        self._press_global: QPoint = QPoint()
        self._origin_pos: QPoint = QPoint()

        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QToolTip { background-color: #121826; color: #E2E8F0; border: 1px solid #33425E; "
            "border-radius: 7px; padding: 7px 9px; font-family: 'Segoe UI', sans-serif; }"
        )
        self.setToolTip(
            build_rich_tooltip_html(
                "Expedition Turn Ready",
                subtitle="GUILD CRUSADE",
                footer="Click to open Campfire • Drag to reposition",
                accent_hex="#F6C85F",
                width_px=250,
            )
        )

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(33)  # ~30fps smooth ambient amber border pulse
        self._pulse_timer.timeout.connect(self._tick_pulse)

        parent.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            if self.isVisible():
                self._reposition()
        return super().eventFilter(watched, event)

    def enterEvent(self, event: object) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)  # type: ignore[arg-type]

    def leaveEvent(self, event: object) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)  # type: ignore[arg-type]

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressing = True
            self._dragging = False
            self._press_global = event.globalPosition().toPoint()
            self._origin_pos = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pressing:
            delta = event.globalPosition().toPoint() - self._press_global
            if not self._dragging and (abs(delta.x()) >= _DRAG_THRESHOLD_PX or abs(delta.y()) >= _DRAG_THRESHOLD_PX):
                self._dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._dragging:
                parent = self.parentWidget()
                if parent is not None and is_qt_object_alive(parent):
                    nx = self._origin_pos.x() + delta.x()
                    ny = self._origin_pos.y() + delta.y()
                    max_x = max(8, parent.width() - self.width() - 8)
                    max_y = max(10, parent.height() - self.height() - 10)
                    self.move(max(8, min(nx, max_x)), max(10, min(ny, max_y)))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pressing:
            was_dragging = self._dragging
            self._pressing = False
            self._dragging = False
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            event.accept()

            if was_dragging:
                parent = self.parentWidget()
                if parent is not None and is_qt_object_alive(parent) and self._on_moved is not None:
                    avail_w = max(1, parent.width() - self.width())
                    avail_h = max(1, parent.height() - self.height())
                    rel_x = max(0.0, min(1.0, self.x() / avail_w))
                    rel_y = max(0.0, min(1.0, self.y() / avail_h))
                    self._on_moved(round(rel_x, 4), round(rel_y, 4))
            else:
                self._on_click()
            return
        super().mouseReleaseEvent(event)

    def update_state(
        self,
        cards_done: int,
        cards_target: int,
        banked_turns: int,
        flow_value: float,
        config: AddonConfig,
        tooltip_detail: str = "",
    ) -> None:
        if not is_qt_object_alive(self) or not is_qt_object_alive(self.parent()):
            return
        self._config = config
        self._banked_turns = max(0, banked_turns)
        detail_lines = [ln.strip() for ln in tooltip_detail.splitlines() if ln.strip()]
        self.setToolTip(
            build_rich_tooltip_html(
                f"⚔ {self._banked_turns} Expedition Turn(s) Ready",
                subtitle="GUILD CRUSADE",
                bullets=[(ln, "") for ln in detail_lines],
                footer="Click to open Campfire • Drag anywhere to reposition",
                accent_hex="#F6C85F",
                width_px=265,
            )
        )

        # Stay completely hidden when no turn is ready (zero counter clutter!)
        if not config.enabled or self._banked_turns <= 0:
            if self._pulse_timer.isActive():
                self._pulse_timer.stop()
            self.hide()
            return

        width = 186 if self._banked_turns > 1 else 166
        height = 44
        self.resize(width, height)
        if not self._dragging:
            self._reposition()
        if not self.isVisible():
            self.show()
        self.raise_()
        if not self._pulse_timer.isActive():
            self._pulse_timer.start()
        self.update()

    def dismiss(self) -> None:
        if is_qt_object_alive(self):
            if self._pulse_timer.isActive():
                self._pulse_timer.stop()
            self.hide()

    def cleanup(self) -> None:
        if not is_qt_object_alive(self):
            return
        parent = self.parent()
        if is_qt_object_alive(parent):
            try:
                parent.removeEventFilter(self)
            except RuntimeError:
                pass
        self.dismiss()

    def _tick_pulse(self) -> None:
        if not is_qt_object_alive(self) or not self.isVisible():
            self._pulse_timer.stop()
            return
        self._pulse_phase = (self._pulse_phase + 0.085) % (2.0 * math.pi)
        self.update()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or not is_qt_object_alive(parent):
            return
        c = self._config
        avail_w = max(1, parent.width() - self.width())
        avail_h = max(1, parent.height() - self.height())

        if c.turn_box_rel_x is not None and c.turn_box_rel_y is not None:
            x = round(c.turn_box_rel_x * avail_w)
            y = round(c.turn_box_rel_y * avail_h)
        else:
            if c.hud_corner in ("bottom_right", "top_right"):
                x = parent.width() - self.width() - c.margin_x
            else:
                x = c.margin_x
            if c.hud_corner in ("bottom_right", "bottom_left"):
                y = parent.height() - self.height() - c.margin_y
            else:
                y = c.margin_y

        x = max(8, min(x, max(8, parent.width() - self.width() - 8)))
        y = max(10, min(y, max(10, parent.height() - self.height() - 10)))
        self.move(x, y)

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pulse = 0.5 + 0.5 * math.sin(self._pulse_phase)  # 0.0 .. 1.0 smooth breathing glow

            # Outer pulsing amber aura
            outer = QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0)
            aura_path = QPainterPath()
            aura_path.addRoundedRect(outer, 11.0, 11.0)
            aura_col = QColor(246, 184, 72, int(45 + 95 * pulse))
            painter.setPen(QPen(aura_col, 4.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(aura_path)

            # Dark obsidian-slate body
            inner = QRectF(4.0, 4.0, self.width() - 8.0, self.height() - 8.0)
            body_path = QPainterPath()
            body_path.addRoundedRect(inner, 9.0, 9.0)
            bg = QColor(32, 26, 17, 240 if self._hovered else 226)
            painter.fillPath(body_path, bg)

            # Crisp pulsing amber border
            r = int(212 + 43 * pulse)
            g = int(148 + 64 * pulse)
            b = int(42 + 65 * pulse)
            border_col = QColor(r, g, b, 245)
            painter.setPen(QPen(border_col, 2.0))
            painter.drawPath(body_path)

            # Small painted campfire emblem on left
            emblem = load_pixmap("emblems", "node_start", 24, 24, border_radius=5)
            painter.drawPixmap(11, 10, emblem)

            font = QFont("Segoe UI", 9)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor(255, 238, 186))
            label = (
                f"Turn Ready  (×{self._banked_turns})"
                if self._banked_turns > 1
                else "Turn Ready"
            )
            text_rect = QRectF(40.0, 4.0, self.width() - 48.0, self.height() - 8.0)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
        finally:
            painter.end()


# Backward-compatible alias
TurnPillOverlay = TurnReadyBoxOverlay


class CometEntranceOverlay(QWidget):
    """<= 1% rare encounter corner crest with painted emblem (click-through, subtle fade)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._config = AddonConfig()
        self._encounter: Optional[CometEncounter] = None
        self._opacity: float = 0.0
        self._fade_elapsed_ms: int = 0
        self._fade_ms: int = 340

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._begin_fade)

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(_TICK_MS)
        self._fade_timer.timeout.connect(self._step_fade)

        parent.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            if self.isVisible():
                self._reposition()
        return super().eventFilter(watched, event)

    def show_encounter(self, encounter: CometEncounter, config: AddonConfig) -> None:
        if not is_qt_object_alive(self) or not is_qt_object_alive(self.parent()):
            return
        self._stop_timers()
        self._config = config
        self._encounter = encounter
        self._opacity = 1.0
        self._fade_elapsed_ms = 0

        self.resize(336, 72)
        self._reposition()
        self.show()
        self.raise_()
        self.update()

        hold = max(400, config.comet_duration_ms - self._fade_ms)
        self._hold_timer.start(hold)

    def dismiss(self) -> None:
        if not is_qt_object_alive(self):
            return
        self._stop_timers()
        self._encounter = None
        self.hide()

    def cleanup(self) -> None:
        if not is_qt_object_alive(self):
            return
        parent = self.parent()
        if is_qt_object_alive(parent):
            try:
                parent.removeEventFilter(self)
            except RuntimeError:
                pass
        self.dismiss()

    def _stop_timers(self) -> None:
        if self._hold_timer.isActive():
            self._hold_timer.stop()
        if self._fade_timer.isActive():
            self._fade_timer.stop()

    def _begin_fade(self) -> None:
        if is_qt_object_alive(self):
            self._fade_elapsed_ms = 0
            self._fade_timer.start()

    def _step_fade(self) -> None:
        if not is_qt_object_alive(self):
            return
        self._fade_elapsed_ms += _TICK_MS
        rem = 1.0 - (self._fade_elapsed_ms / max(1, self._fade_ms))
        if rem <= 0.0:
            self.dismiss()
            return
        self._opacity = rem
        self.update()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or not is_qt_object_alive(parent):
            return
        x = max(12, parent.width() - self.width() - 22)
        y = 18
        self.move(x, y)

    def paintEvent(self, _event: object) -> None:
        if self._encounter is None:
            return
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setOpacity(max(0.0, min(1.0, self._opacity)))

            rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
            path = QPainterPath()
            path.addRoundedRect(rect, 11.0, 11.0)

            accent = QColor(self._encounter.accent_hex)
            painter.fillPath(path, QColor(17, 19, 27, 238))

            border = QColor(accent)
            border.setAlpha(205)
            painter.setPen(QPen(border, 1.5))
            painter.drawPath(path)

            # Painted Comet Crest icon
            crest_name = f"comet_{self._encounter.archetype}"
            crest = load_pixmap("emblems", crest_name, 50, 50, border_radius=8, border_hex=self._encounter.accent_hex)
            painter.drawPixmap(11, 11, crest)

            title_font = QFont("Segoe UI", 10)
            title_font.setBold(True)
            painter.setFont(title_font)
            painter.setPen(accent.lighter(125))
            painter.drawText(
                QRectF(70, 10, rect.width() - 80, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._encounter.title,
            )

            sub_font = QFont("Segoe UI", 8)
            painter.setFont(sub_font)
            painter.setPen(QColor(210, 218, 228))
            painter.drawText(
                QRectF(70, 36, rect.width() - 80, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._encounter.subtitle,
            )
        finally:
            painter.end()
