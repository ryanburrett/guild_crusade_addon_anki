"""Non-blocking native Qt6 HUD overlays for Guild Crusade.

Zero DOM/HTML/CSS injection into Anki's card QWebEngineView:
- FlowBarOverlay: whisper-thin click-through edge bar showing zero-reset Flow inertia.
- TurnPillOverlay: compact non-focus-stealing corner pill showing turn progress & Banked Turns.
- CometEntranceOverlay: <=1% rare encounter corner crest (click-through, 1.5s fade).
"""

from __future__ import annotations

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
    QRectF,
    Qt,
    QTimer,
    QWidget,
)

from ..engine.economy import get_flow_tier
from ..engine.models import AddonConfig, CometEncounter

try:
    from aqt.qt import sip as _qt_sip  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    try:
        from PyQt6 import sip as _qt_sip  # type: ignore[no-redef]
    except ImportError:
        _qt_sip = None

_TICK_MS = 16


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
        self._amber_pulse: float = 0.0  # Warm ember glow on 'Again' (never a red error!)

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

            # Subtle dark track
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

            # Warm amber forging pulse when 'Again' yields Insight
            if self._amber_pulse > 0.01:
                pulse_col = QColor(242, 178, 76, int(155 * self._amber_pulse))
                painter.fillRect(QRectF(0, 0, max(fill_w, w * 0.18), h), pulse_col)
        finally:
            painter.end()


class TurnPillOverlay(QWidget):
    """Non-focus-stealing corner pill displaying turn progress & clickable 'Turn Ready' badge."""

    def __init__(self, parent: QWidget, on_click: Callable[[], None]) -> None:
        super().__init__(parent)
        self._on_click = on_click
        self._config = AddonConfig()
        self._cards_done: int = 0
        self._cards_target: int = 50
        self._banked_turns: int = 0
        self._flow_tier: str = "Stirring"
        self._flow_color: str = "#94A3B8"
        self._hovered: bool = False

        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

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
            event.accept()
            self._on_click()
            return
        super().mousePressEvent(event)

    def update_state(
        self,
        cards_done: int,
        cards_target: int,
        banked_turns: int,
        flow_value: float,
        config: AddonConfig,
    ) -> None:
        if not is_qt_object_alive(self) or not is_qt_object_alive(self.parent()):
            return
        self._config = config
        if not config.enabled:
            self.hide()
            return

        self._cards_done = max(0, cards_done)
        self._cards_target = max(1, cards_target)
        self._banked_turns = max(0, banked_turns)
        self._flow_tier, _, self._flow_color = get_flow_tier(flow_value)

        width = 166 if self._banked_turns > 0 else 128
        height = 34
        self.resize(width, height)
        self._reposition()
        if not self.isVisible():
            self.show()
        self.raise_()
        self.update()

    def dismiss(self) -> None:
        if is_qt_object_alive(self):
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
        c = self._config
        if c.hud_corner in ("bottom_right", "top_right"):
            x = parent.width() - self.width() - c.margin_x
        else:
            x = c.margin_x
        if c.hud_corner in ("bottom_right", "bottom_left"):
            y = parent.height() - self.height() - c.margin_y
        else:
            y = c.margin_y
        x = max(6, min(x, max(6, parent.width() - self.width() - 6)))
        y = max(10, min(y, max(10, parent.height() - self.height() - 10)))
        self.move(x, y)

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
            radius = rect.height() / 2.0
            path = QPainterPath()
            path.addRoundedRect(rect, radius, radius)

            ready = self._banked_turns > 0
            if ready:
                bg = QColor(42, 33, 18, 232 if self._hovered else 218)
                border = QColor(246, 200, 95, 240)
                text_col = QColor(255, 236, 179)
            else:
                bg = QColor(20, 24, 32, 205 if self._hovered else 170)
                border = QColor(self._flow_color)
                border.setAlpha(150 if self._hovered else 105)
                text_col = QColor(215, 224, 235)

            painter.fillPath(path, bg)

            # Subtle internal progress bar along bottom of pill
            frac = min(1.0, self._cards_done / max(1, self._cards_target))
            if frac > 0.01 and not ready:
                painter.save()
                painter.setClipPath(path)
                prog_col = QColor(self._flow_color)
                prog_col.setAlpha(55)
                painter.fillRect(QRectF(0, 0, self.width() * frac, self.height()), prog_col)
                painter.restore()

            painter.setPen(QPen(border, 1.3))
            painter.drawPath(path)

            font = QFont("Segoe UI", 9)
            font.setBold(ready)
            painter.setFont(font)
            painter.setPen(text_col)
            if ready:
                label = (
                    f"⚔ Turn Ready ({self._banked_turns})"
                    if self._banked_turns > 1
                    else "⚔ Turn Ready"
                )
            else:
                label = f"⚔ {self._cards_done}/{self._cards_target}"
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        finally:
            painter.end()


class CometEntranceOverlay(QWidget):
    """<= 1% rare encounter corner crest (click-through, subtle 1.5s fade)."""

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

        self.resize(310, 62)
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
        # Position cleanly at top-right so it never blocks card center or bottom HUD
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
            path.addRoundedRect(rect, 10.0, 10.0)

            accent = QColor(self._encounter.accent_hex)
            painter.fillPath(path, QColor(18, 20, 27, 232))

            # Left accent ribbon
            painter.save()
            painter.setClipPath(path)
            painter.fillRect(QRectF(1.0, 1.0, 5.0, rect.height()), accent)
            painter.restore()

            border = QColor(accent)
            border.setAlpha(185)
            painter.setPen(QPen(border, 1.25))
            painter.drawPath(path)

            icon = {
                "dread_nemesis": "☠",
                "timeworn_titan": "⏳",
                "ancient_relic": "✦",
            }.get(self._encounter.archetype, "✦")

            title_font = QFont("Segoe UI", 10)
            title_font.setBold(True)
            painter.setFont(title_font)
            painter.setPen(accent.lighter(125))
            painter.drawText(
                QRectF(16, 8, rect.width() - 24, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"{icon}  {self._encounter.title}",
            )

            sub_font = QFont("Segoe UI", 8)
            painter.setFont(sub_font)
            painter.setPen(QColor(210, 218, 228))
            painter.drawText(
                QRectF(16, 32, rect.width() - 24, 22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._encounter.subtitle,
            )
        finally:
            painter.end()
