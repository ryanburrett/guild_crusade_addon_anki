"""Pure-QPainter Animation & Ambient Backdrop Widgets for Ancient Shrine & Supply Convoy Nodes.

All effects are pure QPainter (zero QGraphicsOpacityEffect / QGraphicsBlurEffect) for crisp
Windows Qt6 rendering, with strict timer cleanup on hide/close/stop and non-reentrant callbacks.
"""

from __future__ import annotations

import math
import random
from typing import Any, Callable, Optional

from aqt.qt import (
    QColor,
    QEvent,
    QLinearGradient,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QPointF,
    QRadialGradient,
    QRectF,
    Qt,
    QTimer,
    QWidget,
)

# Per-shrine ambient color moods (coherent with Guild Crusade's 5-tier painted palette)
SHRINE_MOOD_COLORS: dict[str, str] = {
    "wandering_smith": "#F6A84C",   # Forge Amber
    "obsidian_obelisk": "#C084FC",  # Arcane Violet
    "merchant_caravan": "#F6C85F",  # Lantern Gold
    "watchtower_cache": "#56D4E0",  # Signal Cyan
    "echoing_vault": "#56D4E0",     # Twilight Cyan
}


class _HoverTracker(QObject):
    """Lightweight event filter relaying enter/leave hover signals from any QWidget."""

    def __init__(
        self,
        target: QWidget,
        on_enter: Callable[[], None],
        on_leave: Callable[[], None],
    ) -> None:
        super().__init__(target)
        self._on_enter = on_enter
        self._on_leave = on_leave
        target.installEventFilter(self)

    def eventFilter(self, obj: Any, event: Any) -> bool:
        etype = event.type()
        if etype == QEvent.Type.Enter:
            self._on_enter()
        elif etype == QEvent.Type.Leave:
            self._on_leave()
        return super().eventFilter(obj, event)


def install_hover_tracker(
    target: QWidget,
    on_enter: Callable[[], None],
    on_leave: Callable[[], None],
) -> _HoverTracker:
    """Attach hover enter/leave callbacks to any card widget (QFrame or _ParticleAuraFrame)."""
    return _HoverTracker(target, on_enter, on_leave)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _lerp_color(c1: QColor, c2: QColor, t: float, alpha: int) -> QColor:
    tt = max(0.0, min(1.0, t))
    return QColor(
        int(round(_lerp(c1.red(), c2.red(), tt))),
        int(round(_lerp(c1.green(), c2.green(), tt))),
        int(round(_lerp(c1.blue(), c2.blue(), tt))),
        max(0, min(255, alpha)),
    )


# ============================================================================
# ANCIENT SHRINE ANIMATION SUITE
# ============================================================================


class ShrineEntranceOverlay(QWidget):
    """~800ms skippable arcane rune-seal ignition overlay that expands to reveal Shrine cards."""

    def __init__(
        self,
        parent: QWidget,
        accent_hex: str,
        on_finished: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._accent = QColor(accent_hex)
        self._on_finished = on_finished
        self._elapsed_ms = 0
        self._duration_ms = 800
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent.rect())

        rng = random.Random(hash((accent_hex, 719)) & 0xFFFFFFFF)
        self._motes: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "dist": rng.uniform(95.0, 230.0),
                "sz": rng.uniform(2.0, 4.4),
                "spd": rng.uniform(0.75, 1.35),
            }
            for _ in range(28)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.show()
        self.raise_()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def is_active(self) -> bool:
        return not self._done

    def skip_now(self) -> None:
        if self._done:
            return
        self._done = True
        self.stop()
        self.hide()
        cb = self._on_finished
        self._on_finished = None
        if cb is not None:
            cb()
        self.deleteLater()

    def mousePressEvent(self, event: Any) -> None:
        self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        t = max(0.0, min(1.0, self._elapsed_ms / float(self._duration_ms)))
        cx = w * 0.5
        cy = h * 0.50

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Dark mystic veil that parts smoothly after ignition (t > 0.45)
        veil_alpha = int(208 * (1.0 - max(0.0, (t - 0.42) / 0.58) ** 1.3))
        if veil_alpha > 2:
            painter.fillRect(QRectF(0.0, 0.0, w, h), QColor(10, 14, 24, veil_alpha))

        # Phase 1 (0..0.46): Seal charges & rotates; Phase 2 (0.46..1.0): Seal expands into shockwave
        charge = min(1.0, t / 0.46)
        burst = max(0.0, (t - 0.46) / 0.54)
        burst_ease = 1.0 - ((1.0 - burst) ** 3)
        fade_out = max(0.0, 1.0 - burst * 1.15)

        # Radial ignition halo
        halo_r = 75.0 + 65.0 * charge + 220.0 * burst_ease
        halo = QRadialGradient(QPointF(cx, cy), halo_r)
        c_core = QColor(self._accent)
        c_core.setAlpha(int(120 * (0.35 + 0.65 * charge) * fade_out))
        c_edge = QColor(self._accent)
        c_edge.setAlpha(0)
        halo.setColorAt(0.0, c_core)
        halo.setColorAt(1.0, c_edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # Concentric rotating arcane rune rings
        if fade_out > 0.02:
            ring_r = (34.0 + 54.0 * (1.0 - (1.0 - charge) ** 2)) + 150.0 * burst_ease
            pen_col = QColor(self._accent)
            pen_col.setAlpha(int(235 * fade_out))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(pen_col, 2.4))
            painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

            inner_r = ring_r * 0.72
            pen_in = QColor(248, 250, 252, int(190 * fade_out))
            painter.setPen(QPen(pen_in, 1.4, Qt.PenStyle.DashLine))
            painter.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

            # Rotating 6-point hexagram & 12 rune ticks
            rot = t * 1.9
            painter.setPen(QPen(pen_col, 1.6))
            for k in range(12):
                a = rot + k * (math.tau / 12.0)
                p1 = QPointF(cx + math.cos(a) * (ring_r - 8.0), cy + math.sin(a) * (ring_r - 8.0))
                p2 = QPointF(cx + math.cos(a) * (ring_r + 6.0), cy + math.sin(a) * (ring_r + 6.0))
                painter.drawLine(p1, p2)

            for tri_off in (0.0, math.pi):
                path = QPainterPath()
                for v in range(3):
                    a = -rot * 1.2 + tri_off + v * (math.tau / 3.0)
                    pt = QPointF(cx + math.cos(a) * inner_r, cy + math.sin(a) * inner_r)
                    if v == 0:
                        path.moveTo(pt)
                    else:
                        path.lineTo(pt)
                path.closeSubpath()
                c_tri = QColor(self._accent)
                c_tri.setAlpha(int(150 * fade_out))
                painter.setPen(QPen(c_tri, 1.35))
                painter.drawPath(path)

        # Converging motes (charge) -> exploding outward sparks (burst)
        painter.setPen(Qt.PenStyle.NoPen)
        for m in self._motes:
            if burst <= 0.0:
                d = m["dist"] * (1.0 - 0.78 * charge)
                ang = m["ang"] + charge * 0.9 * m["spd"]
                alpha = int(220 * charge)
            else:
                d = m["dist"] * 0.22 + m["dist"] * 1.45 * burst_ease * m["spd"]
                ang = m["ang"] + 0.9 * m["spd"]
                alpha = int(240 * max(0.0, 1.0 - burst))
            if alpha <= 2:
                continue
            mc = QColor(self._accent)
            mc.setAlpha(alpha)
            painter.setBrush(mc)
            px = cx + math.cos(ang) * d
            py = cy + math.sin(ang) * d
            sz = m["sz"] * (1.0 - 0.35 * burst)
            painter.drawEllipse(QPointF(px, py), sz, sz)

        # Expanding crisp shockwave ring on burst
        if burst > 0.0:
            sw_r = 75.0 + burst_ease * max(w, h) * 0.56
            sw_a = int(210 * ((1.0 - burst) ** 1.4))
            if sw_a > 2:
                sw_c = QColor(self._accent)
                sw_c.setAlpha(sw_a)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(sw_c, max(1.0, 3.8 * (1.0 - burst))))
                painter.drawEllipse(QPointF(cx, cy), sw_r, sw_r)

        painter.end()


class ShrineResolveOverlay(QWidget):
    """~550ms outcome-aware Shrine ritual burst on choice click (heal / sacrifice / boss_ward / crate)."""

    def __init__(
        self,
        parent: QWidget,
        chosen_rect: QRectF,
        unchosen_rects: list[QRectF],
        effect_kind: str,
        accent_hex: str,
        on_finished: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._chosen_rect = QRectF(chosen_rect)
        self._unchosen_rects = [QRectF(r) for r in unchosen_rects]
        self._effect_kind = effect_kind
        self._on_finished = on_finished
        self._elapsed_ms = 0
        self._duration_ms = 550
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent.rect())

        palette_map = {
            "heal": ("#6BBF7A", "#A7F3D0"),
            "sacrifice": ("#E06C75", "#FF8A93"),
            "boss_ward": ("#56D4E0", "#C084FC"),
            "crate": ("#F6C85F", "#C084FC"),
            "blessing": (accent_hex, "#F8FAFC"),
        }
        p1, p2 = palette_map.get(effect_kind, (accent_hex, "#F8FAFC"))
        self._primary = QColor(p1)
        self._secondary = QColor(p2)

        rng = random.Random(hash((effect_kind, accent_hex, int(chosen_rect.x()))) & 0xFFFFFFFF)
        self._sparks: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "spd": rng.uniform(55.0, 195.0),
                "ox": rng.uniform(-chosen_rect.width() * 0.35, chosen_rect.width() * 0.35),
                "oy": rng.uniform(-chosen_rect.height() * 0.35, chosen_rect.height() * 0.35),
                "sz": rng.uniform(2.2, 5.0),
                "alt": 1.0 if idx % 3 == 0 else 0.0,
            }
            for idx in range(34)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.show()
        self.raise_()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def is_active(self) -> bool:
        return not self._done

    def skip_now(self) -> None:
        if self._done:
            return
        self._done = True
        self.stop()
        self.hide()
        cb = self._on_finished
        self._on_finished = None
        if cb is not None:
            cb()
        self.deleteLater()

    def mousePressEvent(self, event: Any) -> None:
        self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        t = max(0.0, min(1.0, self._elapsed_ms / float(self._duration_ms)))
        ease = 1.0 - ((1.0 - t) ** 3)
        fade = max(0.0, 1.0 - max(0.0, (t - 0.35) / 0.65))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Dim / dissolve unchosen card(s) smoothly
        dim_a = int(185 * min(1.0, t * 2.2))
        painter.setPen(Qt.PenStyle.NoPen)
        for ur in self._unchosen_rects:
            painter.setBrush(QColor(11, 15, 24, dim_a))
            painter.drawRoundedRect(ur.adjusted(-2.0, -2.0, 2.0, 2.0), 12.0, 12.0)

        # 2. Chosen card radiant aura pulse
        c = self._chosen_rect.center()
        glow_r = max(self._chosen_rect.width(), self._chosen_rect.height()) * (0.55 + 0.50 * ease)
        grad = QRadialGradient(c, glow_r)
        g_core = QColor(self._primary)
        g_core.setAlpha(int(125 * fade))
        g_edge = QColor(self._primary)
        g_edge.setAlpha(0)
        grad.setColorAt(0.0, g_core)
        grad.setColorAt(1.0, g_edge)
        painter.setBrush(grad)
        painter.drawEllipse(c, glow_r, glow_r)

        # Crisp luminous frame flash on the chosen card
        frame_c = QColor(self._primary)
        frame_c.setAlpha(int(245 * fade))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(frame_c, 3.2))
        painter.drawRoundedRect(self._chosen_rect, 12.0, 12.0)

        # 3. Tailored shockwave ring(s)
        ring_r = 28.0 + ease * 210.0
        ring_c = QColor(self._secondary if self._effect_kind == "boss_ward" else self._primary)
        ring_c.setAlpha(int(220 * (1.0 - t)))
        painter.setPen(QPen(ring_c, max(1.2, 3.6 * (1.0 - t))))
        painter.drawEllipse(c, ring_r, ring_r)
        if self._effect_kind in ("boss_ward", "crate", "sacrifice"):
            r2 = 16.0 + ease * 135.0
            c2 = QColor(self._primary)
            c2.setAlpha(int(180 * (1.0 - t)))
            painter.setPen(QPen(c2, 2.0, Qt.PenStyle.DashLine))
            painter.drawEllipse(c, r2, r2)

        # 4. Outcome particles (rising heal motes vs radial burst vs crimson pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        for sp in self._sparks:
            col = QColor(self._secondary if sp["alt"] > 0.5 else self._primary)
            col.setAlpha(int(235 * (1.0 - t)))
            painter.setBrush(col)
            if self._effect_kind == "heal":
                px = c.x() + sp["ox"]
                py = c.y() + sp["oy"] - ease * (60.0 + sp["spd"] * 0.55)
            elif self._effect_kind == "sacrifice":
                # Subtle inward pull then sharp burst out
                k = (-0.25 * (1.0 - t) + 1.15 * ease)
                px = c.x() + math.cos(sp["ang"]) * sp["spd"] * k
                py = c.y() + math.sin(sp["ang"]) * sp["spd"] * k
            else:
                px = c.x() + math.cos(sp["ang"]) * sp["spd"] * ease
                py = c.y() + math.sin(sp["ang"]) * sp["spd"] * ease
            sz = sp["sz"] * (1.0 - 0.4 * t)
            painter.drawEllipse(QPointF(px, py), sz, sz)

        painter.end()


class ShrineStageBackdrop(QWidget):
    """Full-stage living Arcane Shrine canvas: rotating rune seal, drifting embers & card hover resonance."""

    def __init__(
        self,
        event_id: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._base_hex = SHRINE_MOOD_COLORS.get(event_id, "#56D4E0")
        self._base_col = QColor(self._base_hex)
        self._target_col = QColor(self._base_hex)
        self._cur_col = QColor(self._base_hex)
        self._target_focus = 0.0  # -1.0 left, 0.0 center, +1.0 right
        self._cur_focus = 0.0
        self._phase = 0.0
        self._entrance: Optional[ShrineEntranceOverlay] = None
        self._resolve: Optional[ShrineResolveOverlay] = None

        rng = random.Random(hash((event_id, 4219)) & 0xFFFFFFFF)
        self._embers: list[dict[str, float]] = [
            {
                "x": rng.uniform(0.04, 0.96),
                "y": rng.uniform(0.05, 0.98),
                "vy": rng.uniform(0.0020, 0.0048),
                "sway": rng.uniform(0.004, 0.014),
                "ph": rng.uniform(0.0, math.tau),
                "sz": rng.uniform(1.6, 3.6),
            }
            for _ in range(26)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_hover_focus(self, side: int, accent_hex: Optional[str] = None) -> None:
        """Shift the rune seal's focus glow gently toward the hovered dilemma card (-1 left, 0 none, +1 right)."""
        self._target_focus = float(max(-1, min(1, side)))
        self._target_col = QColor(accent_hex) if accent_hex else QColor(self._base_col)

    def start_entrance(self, on_finished: Optional[Callable[[], None]] = None) -> None:
        if self._entrance is not None:
            self._entrance.stop()
            self._entrance.deleteLater()
        self._entrance = ShrineEntranceOverlay(self, self._base_hex, on_finished=on_finished)

    def start_resolve(
        self,
        chosen_widget: QWidget,
        unchosen_widgets: list[QWidget],
        effect_kind: str,
        accent_hex: str,
        on_finished: Callable[[], None],
    ) -> None:
        if self._resolve is not None and self._resolve.is_active():
            return
        if self._entrance is not None and self._entrance.is_active():
            self._entrance.skip_now()
        c_tl = chosen_widget.mapTo(self, chosen_widget.rect().topLeft())
        c_rect = QRectF(float(c_tl.x()), float(c_tl.y()), float(chosen_widget.width()), float(chosen_widget.height()))
        u_rects: list[QRectF] = []
        for uw in unchosen_widgets:
            u_tl = uw.mapTo(self, uw.rect().topLeft())
            u_rects.append(QRectF(float(u_tl.x()), float(u_tl.y()), float(uw.width()), float(uw.height())))
        self._resolve = ShrineResolveOverlay(
            self,
            chosen_rect=c_rect,
            unchosen_rects=u_rects,
            effect_kind=effect_kind,
            accent_hex=accent_hex,
            on_finished=on_finished,
        )

    def skip_active_animation(self) -> bool:
        if self._resolve is not None and self._resolve.is_active():
            self._resolve.skip_now()
            return True
        if self._entrance is not None and self._entrance.is_active():
            self._entrance.skip_now()
            return True
        return False

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        if self._entrance is not None:
            self._entrance.stop()
        if self._resolve is not None:
            self._resolve.stop()

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._entrance is not None and self._entrance.isVisible():
            self._entrance.setGeometry(self.rect())
            self._entrance.raise_()
        if self._resolve is not None and self._resolve.isVisible():
            self._resolve.setGeometry(self.rect())
            self._resolve.raise_()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.022) % (math.tau * 200.0)
        self._cur_focus += (self._target_focus - self._cur_focus) * 0.14
        self._cur_col = _lerp_color(self._cur_col, self._target_col, 0.14, 255)
        for em in self._embers:
            em["y"] -= em["vy"]
            em["ph"] += 0.045
            if em["y"] < -0.04:
                em["y"] = 1.04
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Deep dark shrine backdrop with subtle ambient radial glow shifting toward hovered card
        painter.fillRect(QRectF(0.0, 0.0, w, h), QColor("#111724"))
        cx = w * (0.50 + 0.14 * self._cur_focus)
        cy = h * 0.48
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.4)

        bg_r = max(w, h) * 0.58
        bg_grad = QRadialGradient(QPointF(cx, cy), bg_r)
        c_in = QColor(self._cur_col)
        c_in.setAlpha(int(36 + 14 * pulse + 16 * abs(self._cur_focus)))
        c_out = QColor(self._cur_col)
        c_out.setAlpha(0)
        bg_grad.setColorAt(0.0, c_in)
        bg_grad.setColorAt(0.62, QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), 10))
        bg_grad.setColorAt(1.0, c_out)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_grad)
        painter.drawRect(QRectF(0.0, 0.0, w, h))

        # 2. Slow-breathing concentric arcane rune circle etched behind the dilemma cards
        ring_cx = w * 0.50 + 18.0 * self._cur_focus
        ring_cy = h * 0.50
        outer_r = min(w, h) * 0.36
        inner_r = outer_r * 0.72
        alpha_base = int(28 + 14 * pulse + 16 * abs(self._cur_focus))
        rune_col = QColor(self._cur_col)
        rune_col.setAlpha(alpha_base)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rune_col, 1.5))
        painter.drawEllipse(QPointF(ring_cx, ring_cy), outer_r, outer_r)

        rune_dash = QColor(self._cur_col)
        rune_dash.setAlpha(max(12, alpha_base - 8))
        painter.setPen(QPen(rune_dash, 1.2, Qt.PenStyle.DashLine))
        painter.drawEllipse(QPointF(ring_cx, ring_cy), inner_r, inner_r)

        rot = self._phase * 0.25
        for k in range(12):
            a = rot + k * (math.tau / 12.0)
            p1 = QPointF(ring_cx + math.cos(a) * (outer_r - 7.0), ring_cy + math.sin(a) * (outer_r - 7.0))
            p2 = QPointF(ring_cx + math.cos(a) * (outer_r + 5.0), ring_cy + math.sin(a) * (outer_r + 5.0))
            painter.setPen(QPen(rune_col, 1.4))
            painter.drawLine(p1, p2)

        # Counter-rotating inner mystic hexagram
        for tri_off in (0.0, math.pi):
            path = QPainterPath()
            for v in range(3):
                a = -rot * 0.75 + tri_off + v * (math.tau / 3.0)
                pt = QPointF(ring_cx + math.cos(a) * inner_r, ring_cy + math.sin(a) * inner_r)
                if v == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            path.closeSubpath()
            painter.setPen(QPen(rune_dash, 1.1))
            painter.drawPath(path)

        # 3. Gently drifting ambient shrine embers / motes
        painter.setPen(Qt.PenStyle.NoPen)
        for em in self._embers:
            ex = (em["x"] + math.sin(em["ph"]) * em["sway"]) * w
            ey = em["y"] * h
            twinkle = 0.45 + 0.55 * math.sin(em["ph"] * 1.7)
            ea = int((42 + 68 * twinkle))
            ec = QColor(self._cur_col)
            ec.setAlpha(ea)
            painter.setBrush(QColor(ec.red(), ec.green(), ec.blue(), ea // 3))
            painter.drawEllipse(QPointF(ex, ey), em["sz"] * 2.0, em["sz"] * 2.0)
            painter.setBrush(ec)
            painter.drawEllipse(QPointF(ex, ey), em["sz"] * 0.85, em["sz"] * 0.85)

        painter.end()


# ============================================================================
# SUPPLY CONVOY ANIMATION SUITE
# ============================================================================


class ConvoyCrateDropCover(QWidget):
    """Heavy crate drop-in overlay on each Convoy card with thud dust puffs & Contraband flare."""

    def __init__(
        self,
        parent_card: QWidget,
        delay_ms: int,
        accent_hex: str,
        is_contraband: bool = False,
        on_skip_all: Optional[Callable[[], None]] = None,
        on_done: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent_card)
        self._delay_ms = max(0, int(delay_ms))
        self._drop_ms = 360 if is_contraband else 280
        self._accent = QColor(accent_hex)
        self._is_contraband = bool(is_contraband)
        self._on_skip_all = on_skip_all
        self._on_done = on_done
        self._elapsed_ms = 0
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent_card.rect())
        parent_card.installEventFilter(self)

        rng = random.Random(hash((accent_hex, delay_ms, is_contraband)) & 0xFFFFFFFF)
        self._dust: list[dict[str, float]] = [
            {
                "dir": -1.0 if idx % 2 == 0 else 1.0,
                "vx": rng.uniform(22.0, 95.0),
                "vy": rng.uniform(-34.0, -6.0),
                "sz": rng.uniform(3.0, 7.2),
            }
            for idx in range(16 if is_contraband else 10)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.show()
        self.raise_()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def is_active(self) -> bool:
        return not self._done

    def skip_now(self) -> None:
        if self._done:
            return
        self._done = True
        self.stop()
        self.hide()
        cb = self._on_done
        self._on_done = None
        if cb is not None:
            cb()
        self.deleteLater()

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parentWidget().rect())  # type: ignore[union-attr]
            self.raise_()
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event: Any) -> None:
        if self._on_skip_all is not None:
            self._on_skip_all()
        else:
            self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._delay_ms + self._drop_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w = float(self.width())
        h = float(self.height())
        if w < 10 or h < 10:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._elapsed_ms < self._delay_ms:
            # Waiting for sequential drop beat: dark sealed silhouette
            painter.setBrush(QColor("#141B29"))
            painter.setPen(QPen(QColor("#2A354D"), 1.2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), 12.0, 12.0)
            painter.end()
            return

        t = max(0.0, min(1.0, (self._elapsed_ms - self._delay_ms) / float(self._drop_ms)))
        # Crisp downward reveal wipe (heavy crate slamming down into slot)
        wipe = min(1.0, t / 0.55)
        wipe_ease = 1.0 - ((1.0 - wipe) ** 3)
        cover_y = h * wipe_ease
        if cover_y < h - 1.0:
            painter.setBrush(QColor(18, 24, 38, int(235 * (1.0 - wipe * 0.5))))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(0.0, cover_y, w, h - cover_y), 10.0, 10.0)

        # Thud impact dust puff + edge gleam (t >= 0.45)
        if t >= 0.42:
            dt = (t - 0.42) / 0.58
            d_ease = 1.0 - ((1.0 - dt) ** 2)
            # Edge impact flash
            edge_a = int(235 * (1.0 - dt))
            ec = QColor("#F6C85F" if self._is_contraband else self._accent)
            ec.setAlpha(edge_a)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ec, 3.0 if self._is_contraband else 2.2))
            painter.drawRoundedRect(QRectF(1.5, 1.5, w - 3.0, h - 3.0), 12.0, 12.0)

            # Contraband special golden/violet flare sweep
            if self._is_contraband:
                flare_r = max(w, h) * (0.25 + 0.55 * d_ease)
                fg = QRadialGradient(QPointF(w * 0.5, h * 0.42), flare_r)
                fg.setColorAt(0.0, QColor(246, 200, 95, int(130 * (1.0 - dt))))
                fg.setColorAt(0.55, QColor(192, 132, 252, int(85 * (1.0 - dt))))
                fg.setColorAt(1.0, QColor(192, 132, 252, 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fg)
                painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), 12.0, 12.0)

            # Bottom thud dust puffs
            painter.setPen(Qt.PenStyle.NoPen)
            for dp in self._dust:
                da = int(175 * (1.0 - dt))
                if da <= 2:
                    continue
                dcol = QColor(246, 200, 95, da) if self._is_contraband else QColor(203, 213, 225, da)
                painter.setBrush(dcol)
                px = w * 0.5 + dp["dir"] * (w * 0.12 + dp["vx"] * d_ease)
                py = h - 8.0 + dp["vy"] * d_ease
                sz = dp["sz"] * (1.0 - 0.35 * dt)
                painter.drawEllipse(QPointF(px, py), sz, sz)

        painter.end()


class ConvoyResolveOverlay(QWidget):
    """~480ms wax-seal / iron-latch unseal burst when claiming a Supply Convoy crate."""

    def __init__(
        self,
        parent: QWidget,
        chosen_rect: QRectF,
        unchosen_rects: list[QRectF],
        effect_kind: str,
        accent_hex: str,
        on_finished: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._chosen_rect = QRectF(chosen_rect)
        self._unchosen_rects = [QRectF(r) for r in unchosen_rects]
        self._effect_kind = effect_kind
        self._on_finished = on_finished
        self._elapsed_ms = 0
        self._duration_ms = 480
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent.rect())

        palette_map = {
            "treasury": ("#F6C85F", "#C084FC"),
            "insight": ("#56D4E0", "#F6C85F"),
            "provisions": ("#6BBF7A", "#F6A84C"),
            "contraband": ("#F6C85F", "#C084FC"),
        }
        p1, p2 = palette_map.get(effect_kind, (accent_hex, "#F8FAFC"))
        self._primary = QColor(p1)
        self._secondary = QColor(p2)

        rng = random.Random(hash((effect_kind, int(chosen_rect.x()), 997)) & 0xFFFFFFFF)
        self._sparks: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "spd": rng.uniform(55.0, 185.0),
                "sz": rng.uniform(2.2, 4.8),
                "alt": 1.0 if idx % 3 == 0 else 0.0,
            }
            for idx in range(30)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.show()
        self.raise_()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def is_active(self) -> bool:
        return not self._done

    def skip_now(self) -> None:
        if self._done:
            return
        self._done = True
        self.stop()
        self.hide()
        cb = self._on_finished
        self._on_finished = None
        if cb is not None:
            cb()
        self.deleteLater()

    def mousePressEvent(self, event: Any) -> None:
        self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        t = max(0.0, min(1.0, self._elapsed_ms / float(self._duration_ms)))
        ease = 1.0 - ((1.0 - t) ** 3)
        fade = max(0.0, 1.0 - max(0.0, (t - 0.30) / 0.70))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Dim unchosen crates
        dim_a = int(175 * min(1.0, t * 2.4))
        painter.setPen(Qt.PenStyle.NoPen)
        for ur in self._unchosen_rects:
            painter.setBrush(QColor(11, 15, 24, dim_a))
            painter.drawRoundedRect(ur.adjusted(-2.0, -2.0, 2.0, 2.0), 12.0, 12.0)

        c = self._chosen_rect.center()
        # Unseal flash halo
        halo_r = max(self._chosen_rect.width(), self._chosen_rect.height()) * (0.45 + 0.45 * ease)
        grad = QRadialGradient(c, halo_r)
        g_in = QColor(self._primary)
        g_in.setAlpha(int(120 * fade))
        g_out = QColor(self._primary)
        g_out.setAlpha(0)
        grad.setColorAt(0.0, g_in)
        grad.setColorAt(1.0, g_out)
        painter.setBrush(grad)
        painter.drawEllipse(c, halo_r, halo_r)

        # Crisp border highlight + cracked wax-seal octagon ring
        fc = QColor(self._primary)
        fc.setAlpha(int(240 * fade))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(fc, 3.0))
        painter.drawRoundedRect(self._chosen_rect, 12.0, 12.0)

        ring_r = 24.0 + ease * 175.0
        rc = QColor(self._secondary if self._effect_kind == "contraband" else self._primary)
        rc.setAlpha(int(215 * (1.0 - t)))
        painter.setPen(QPen(rc, max(1.2, 3.2 * (1.0 - t))))
        painter.drawEllipse(c, ring_r, ring_r)

        # Unseal sparks
        painter.setPen(Qt.PenStyle.NoPen)
        for sp in self._sparks:
            sc = QColor(self._secondary if sp["alt"] > 0.5 else self._primary)
            sc.setAlpha(int(235 * (1.0 - t)))
            painter.setBrush(sc)
            px = c.x() + math.cos(sp["ang"]) * sp["spd"] * ease
            py = c.y() + math.sin(sp["ang"]) * sp["spd"] * ease
            sz = sp["sz"] * (1.0 - 0.35 * t)
            painter.drawEllipse(QPointF(px, py), sz, sz)

        painter.end()


class ConvoyStageBackdrop(QWidget):
    """Frontier dusk caravan lantern backdrop with sweeping light cone, dust motes & crate hover spotlight."""

    def __init__(
        self,
        has_contraband: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._has_contraband = bool(has_contraband)
        self._base_col = QColor("#C084FC" if has_contraband else "#F6C85F")
        self._target_col = QColor(self._base_col)
        self._cur_col = QColor(self._base_col)
        self._target_focus = 0.0
        self._cur_focus = 0.0
        self._phase = 0.0
        self._drop_covers: list[ConvoyCrateDropCover] = []
        self._resolve: Optional[ConvoyResolveOverlay] = None

        rng = random.Random(hash((has_contraband, 8821)) & 0xFFFFFFFF)
        self._motes: list[dict[str, float]] = [
            {
                "x": rng.uniform(0.03, 0.97),
                "y": rng.uniform(0.05, 0.95),
                "vx": rng.uniform(0.0005, 0.0018) * (1.0 if idx % 2 == 0 else -1.0),
                "vy": rng.uniform(-0.0016, -0.0004),
                "ph": rng.uniform(0.0, math.tau),
                "sz": rng.uniform(1.5, 3.2),
            }
            for idx in range(24)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_hover_focus(self, norm_x: float, accent_hex: Optional[str] = None) -> None:
        self._target_focus = max(-1.0, min(1.0, float(norm_x)))
        self._target_col = QColor(accent_hex) if accent_hex else QColor(self._base_col)

    def register_drop_cover(self, cover: ConvoyCrateDropCover) -> None:
        self._drop_covers.append(cover)

    def skip_all_drops(self) -> bool:
        had_active = False
        for cov in list(self._drop_covers):
            try:
                if cov.is_active():
                    had_active = True
                    cov.skip_now()
            except Exception:
                pass
        self._drop_covers.clear()
        return had_active

    def start_resolve(
        self,
        chosen_widget: QWidget,
        unchosen_widgets: list[QWidget],
        effect_kind: str,
        accent_hex: str,
        on_finished: Callable[[], None],
    ) -> None:
        if self._resolve is not None and self._resolve.is_active():
            return
        self.skip_all_drops()
        c_tl = chosen_widget.mapTo(self, chosen_widget.rect().topLeft())
        c_rect = QRectF(float(c_tl.x()), float(c_tl.y()), float(chosen_widget.width()), float(chosen_widget.height()))
        u_rects: list[QRectF] = []
        for uw in unchosen_widgets:
            u_tl = uw.mapTo(self, uw.rect().topLeft())
            u_rects.append(QRectF(float(u_tl.x()), float(u_tl.y()), float(uw.width()), float(uw.height())))
        self._resolve = ConvoyResolveOverlay(
            self,
            chosen_rect=c_rect,
            unchosen_rects=u_rects,
            effect_kind=effect_kind,
            accent_hex=accent_hex,
            on_finished=on_finished,
        )

    def skip_active_animation(self) -> bool:
        if self._resolve is not None and self._resolve.is_active():
            self._resolve.skip_now()
            return True
        return self.skip_all_drops()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        for cov in list(self._drop_covers):
            try:
                cov.stop()
            except Exception:
                pass
        if self._resolve is not None:
            self._resolve.stop()

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._resolve is not None and self._resolve.isVisible():
            self._resolve.setGeometry(self.rect())
            self._resolve.raise_()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.024) % (math.tau * 200.0)
        self._cur_focus += (self._target_focus - self._cur_focus) * 0.14
        self._cur_col = _lerp_color(self._cur_col, self._target_col, 0.14, 255)
        for m in self._motes:
            m["x"] = (m["x"] + m["vx"]) % 1.0
            m["y"] += m["vy"]
            m["ph"] += 0.05
            if m["y"] < -0.04:
                m["y"] = 1.04
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Warm frontier dusk sky-to-campfloor vertical gradient
        sky = QLinearGradient(0.0, 0.0, 0.0, h)
        sky.setColorAt(0.0, QColor("#121928"))
        sky.setColorAt(0.65, QColor("#141B29"))
        sky.setColorAt(1.0, QColor("#1A1F2B"))
        painter.fillRect(QRectF(0.0, 0.0, w, h), sky)

        # 2. Gentle swaying caravan lantern spotlight following hovered crate
        sway = math.sin(self._phase * 0.9) * 0.04
        spot_x = w * (0.50 + 0.24 * self._cur_focus + sway)
        spot_y = h * 0.22
        spot_r = max(w, h) * 0.56
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.5)

        beam = QRadialGradient(QPointF(spot_x, spot_y), spot_r)
        c_core = QColor(self._cur_col)
        c_core.setAlpha(int(34 + 12 * pulse + 16 * abs(self._cur_focus)))
        c_edge = QColor(self._cur_col)
        c_edge.setAlpha(0)
        beam.setColorAt(0.0, c_core)
        beam.setColorAt(0.55, QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), 10))
        beam.setColorAt(1.0, c_edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(beam)
        painter.drawRect(QRectF(0.0, 0.0, w, h))

        # Subtle painted horizon ground band + lantern glow accents
        floor_y = h * 0.84
        painter.setPen(QPen(QColor(246, 200, 95, 22), 1.0))
        painter.drawLine(QPointF(24.0, floor_y), QPointF(w - 24.0, floor_y))

        # 3. Drifting warm caravan dust motes
        painter.setPen(Qt.PenStyle.NoPen)
        for m in self._motes:
            mx = m["x"] * w
            my = m["y"] * h
            twinkle = 0.45 + 0.55 * math.sin(m["ph"] * 1.5)
            ma = int(34 + 56 * twinkle)
            mc = QColor(self._cur_col)
            mc.setAlpha(ma)
            painter.setBrush(QColor(mc.red(), mc.green(), mc.blue(), ma // 3))
            painter.drawEllipse(QPointF(mx, my), m["sz"] * 1.8, m["sz"] * 1.8)
            painter.setBrush(mc)
            painter.drawEllipse(QPointF(mx, my), m["sz"] * 0.8, m["sz"] * 0.8)

        painter.end()
