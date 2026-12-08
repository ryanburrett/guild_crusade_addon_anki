"""Pure-QPainter Animation & Scenic Backdrop Widgets for Ancient Shrine & Supply Convoy Nodes.

All effects are pure QPainter (no Qt graphics-effect layers) for crisp Windows Qt6 rendering,
with strict timer cleanup on hide/close/stop, automatic full-stage resize sync, and
crash-safe deferred callbacks.
"""

from __future__ import annotations

import math
import random
from typing import Any, Callable, Optional

from aqt.qt import (
    QColor,
    QEvent,
    QFrame,
    QLinearGradient,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPointF,
    QRadialGradient,
    QRectF,
    Qt,
    QTimer,
    QWidget,
)

from .assets import load_pixmap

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
    """Attach hover enter/leave callbacks to any card widget (QFrame / RarePrismaticCard / _ParticleAuraFrame)."""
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


def _draw_diamond(painter: QPainter, cx: float, cy: float, r: float) -> None:
    p = QPainterPath()
    p.moveTo(cx, cy - r)
    p.lineTo(cx + r * 0.78, cy)
    p.lineTo(cx, cy + r)
    p.lineTo(cx - r * 0.78, cy)
    p.closeSubpath()
    painter.drawPath(p)


class RarePrismaticCard(QFrame):
    """Custom Cyan (#56D4E0) <-> Royal Purple (#C084FC) card for Mystery Rare+ Relic Boxes.

    Visually bridges Rare and Mythic tiers with a subtle animated gradient border and
    drifting dual-tone diamond sparkles while keeping card content effortlessly readable.
    """

    def __init__(self, active: bool = True, radius: int = 12, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._active = bool(active)
        self._radius = float(radius)
        self._phase = 0.0

        rng = random.Random(hash((id(self), 7331)) & 0xFFFFFFFF)
        self._motes: list[dict[str, float]] = [
            {
                "u": rng.uniform(0.0, 1.0),
                "spd": rng.uniform(0.0014, 0.0032),
                "sz": rng.uniform(2.2, 4.0),
                "ph": rng.uniform(0.0, math.tau),
                "is_purple": 1.0 if idx % 2 == 0 else 0.0,
            }
            for idx in range(12)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(38)
        self._timer.timeout.connect(self._tick)
        if self._active:
            self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.045) % (math.tau * 100.0)
        for m in self._motes:
            m["u"] = (m["u"] + m["spd"]) % 1.0
            m["ph"] += 0.11
        self.update()

    def _edge_pt(self, u: float, w: float, h: float, inset: float = 5.0) -> QPointF:
        perim = 2.0 * (w + h)
        d = (u % 1.0) * perim
        if d < w:
            return QPointF(inset + (d / max(1.0, w)) * (w - 2.0 * inset), inset)
        d -= w
        if d < h:
            return QPointF(w - inset, inset + (d / max(1.0, h)) * (h - 2.0 * inset))
        d -= h
        if d < w:
            return QPointF(w - inset - (d / max(1.0, w)) * (w - 2.0 * inset), h - inset)
        d -= w
        return QPointF(inset, h - inset - (d / max(1.0, h)) * (h - 2.0 * inset))

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        w = float(self.width())
        h = float(self.height())
        if w < 24 or h < 24:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Diagonal Cyan <-> Royal Purple inner sheen & gradient border (translucent glass so backdrop breathes!)
        shift = 0.5 + 0.5 * math.sin(self._phase * 0.65)
        bg_grad = QLinearGradient(0.0, 0.0, w, h)
        bg_grad.setColorAt(0.0, QColor(18, 30, 48, 206))
        bg_grad.setColorAt(0.50, QColor(22, 24, 44, 206))
        bg_grad.setColorAt(1.0, QColor(32, 19, 50, 206))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_grad)
        painter.drawRoundedRect(QRectF(1.0, 1.0, w - 2.0, h - 2.0), self._radius, self._radius)

        if self._active:
            border_grad = QLinearGradient(w * (0.15 * shift), 0.0, w * (1.0 - 0.15 * shift), h)
            border_grad.setColorAt(0.0, QColor("#56D4E0"))
            border_grad.setColorAt(0.50, QColor("#8B9CF6"))
            border_grad.setColorAt(1.0, QColor("#C084FC"))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(border_grad, 2.0))
            painter.drawRoundedRect(QRectF(1.2, 1.2, w - 2.4, h - 2.4), self._radius, self._radius)

            # Soft outer prismatic halo
            halo_grad = QLinearGradient(0.0, 0.0, w, h)
            halo_grad.setColorAt(0.0, QColor(86, 212, 224, int(34 + 22 * shift)))
            halo_grad.setColorAt(1.0, QColor(192, 132, 252, int(34 + 22 * (1.0 - shift))))
            painter.setPen(QPen(halo_grad, 4.5))
            painter.drawRoundedRect(QRectF(3.0, 3.0, w - 6.0, h - 6.0), max(4.0, self._radius - 2.0), max(4.0, self._radius - 2.0))

            # Dual-tone Cyan & Purple diamond sparkles gliding along frame border
            painter.setPen(Qt.PenStyle.NoPen)
            for m in self._motes:
                pt = self._edge_pt(m["u"], w, h, inset=5.5)
                tw = 0.40 + 0.60 * math.sin(m["ph"])
                a = int(75 + 145 * tw)
                col = QColor(192, 132, 252, a) if m["is_purple"] > 0.5 else QColor(86, 212, 224, a)
                painter.setBrush(QColor(col.red(), col.green(), col.blue(), a // 3))
                painter.drawEllipse(pt, m["sz"] * 1.65, m["sz"] * 1.65)
                painter.setBrush(col)
                _draw_diamond(painter, pt.x(), pt.y(), m["sz"])
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#2A3346"), 1.5))
            painter.drawRoundedRect(QRectF(1.0, 1.0, w - 2.0, h - 2.0), self._radius, self._radius)

        painter.end()


# ============================================================================
# ANCIENT SHRINE ANIMATION SUITE
# ============================================================================


class ShrineEntranceOverlay(QWidget):
    """~800ms centered, skippable arcane rune-seal ignition overlay expanding into Shrine cards."""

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
        parent.installEventFilter(self)
        self._sync_to_parent()

        rng = random.Random(hash((accent_hex, 719)) & 0xFFFFFFFF)
        self._motes: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "dist": rng.uniform(95.0, 235.0),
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

    def _sync_to_parent(self) -> None:
        p = self.parentWidget()
        if p is not None and p.width() > 0 and p.height() > 0:
            if self.geometry() != p.rect():
                self.setGeometry(p.rect())

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if obj is self.parentWidget() and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if not self._done:
                self._sync_to_parent()
                self.raise_()
        return super().eventFilter(obj, event)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        self._sync_to_parent()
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
        self.deleteLater()
        if cb is not None:
            QTimer.singleShot(0, cb)

    def mousePressEvent(self, event: Any) -> None:
        self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._sync_to_parent()
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        self._sync_to_parent()
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        t = max(0.0, min(1.0, self._elapsed_ms / float(self._duration_ms)))
        cx = w * 0.5
        cy = h * 0.50

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Dark mystic veil that parts smoothly after ignition (t > 0.42)
        veil_alpha = int(208 * (1.0 - max(0.0, (t - 0.42) / 0.58) ** 1.3))
        if veil_alpha > 2:
            painter.fillRect(QRectF(0.0, 0.0, w, h), QColor(10, 14, 24, veil_alpha))

        charge = min(1.0, t / 0.46)
        burst = max(0.0, (t - 0.46) / 0.54)
        burst_ease = 1.0 - ((1.0 - burst) ** 3)
        fade_out = max(0.0, 1.0 - burst * 1.15)

        halo_r = 78.0 + 65.0 * charge + 230.0 * burst_ease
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

        if fade_out > 0.02:
            ring_r = (36.0 + 56.0 * (1.0 - (1.0 - charge) ** 2)) + 160.0 * burst_ease
            pen_col = QColor(self._accent)
            pen_col.setAlpha(int(235 * fade_out))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(pen_col, 2.4))
            painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

            inner_r = ring_r * 0.72
            pen_in = QColor(248, 250, 252, int(190 * fade_out))
            painter.setPen(QPen(pen_in, 1.4, Qt.PenStyle.DashLine))
            painter.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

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
    """~550-600ms outcome-aware Shrine ritual burst (rare_box prismatic / heal / boss_ward / blessing)."""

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
        self._duration_ms = 600 if effect_kind == "rare_box" else 550
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent.rect())

        palette_map = {
            "rare_box": ("#56D4E0", "#C084FC"),   # Custom Rare <-> Mythic prismatic surge
            "heal": ("#6BBF7A", "#A7F3D0"),
            "boss_ward": ("#56D4E0", "#C084FC"),
            "blessing": (accent_hex, "#F8FAFC"),
        }
        p1, p2 = palette_map.get(effect_kind, (accent_hex, "#F8FAFC"))
        self._primary = QColor(p1)
        self._secondary = QColor(p2)

        rng = random.Random(hash((effect_kind, accent_hex, int(chosen_rect.x()))) & 0xFFFFFFFF)
        spark_cnt = 44 if effect_kind == "rare_box" else 34
        self._sparks: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "spd": rng.uniform(58.0, 210.0),
                "ox": rng.uniform(-chosen_rect.width() * 0.35, chosen_rect.width() * 0.35),
                "oy": rng.uniform(-chosen_rect.height() * 0.35, chosen_rect.height() * 0.35),
                "sz": rng.uniform(2.4, 5.4),
                "alt": 1.0 if idx % 2 == 0 else 0.0,
            }
            for idx in range(spark_cnt)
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
        self.deleteLater()
        if cb is not None:
            QTimer.singleShot(0, cb)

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

        # 1. Dim unchosen card(s) smoothly
        dim_a = int(185 * min(1.0, t * 2.2))
        painter.setPen(Qt.PenStyle.NoPen)
        for ur in self._unchosen_rects:
            painter.setBrush(QColor(11, 15, 24, dim_a))
            painter.drawRoundedRect(ur.adjusted(-2.0, -2.0, 2.0, 2.0), 12.0, 12.0)

        c = self._chosen_rect.center()
        # 2. Chosen card radiant aura pulse
        glow_r = max(self._chosen_rect.width(), self._chosen_rect.height()) * (0.55 + 0.55 * ease)
        grad = QRadialGradient(c, glow_r)
        if self._effect_kind == "rare_box":
            grad.setColorAt(0.0, QColor(86, 212, 224, int(135 * fade)))
            grad.setColorAt(0.50, QColor(192, 132, 252, int(105 * fade)))
            grad.setColorAt(1.0, QColor(192, 132, 252, 0))
        else:
            g_core = QColor(self._primary)
            g_core.setAlpha(int(125 * fade))
            g_edge = QColor(self._primary)
            g_edge.setAlpha(0)
            grad.setColorAt(0.0, g_core)
            grad.setColorAt(1.0, g_edge)
        painter.setBrush(grad)
        painter.drawEllipse(c, glow_r, glow_r)

        # Luminous frame flash on chosen card
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._effect_kind == "rare_box":
            f_grad = QLinearGradient(self._chosen_rect.topLeft(), self._chosen_rect.bottomRight())
            f_grad.setColorAt(0.0, QColor(86, 212, 224, int(250 * fade)))
            f_grad.setColorAt(1.0, QColor(192, 132, 252, int(250 * fade)))
            painter.setPen(QPen(f_grad, 3.6))
        else:
            frame_c = QColor(self._primary)
            frame_c.setAlpha(int(245 * fade))
            painter.setPen(QPen(frame_c, 3.2))
        painter.drawRoundedRect(self._chosen_rect, 12.0, 12.0)

        # 3. Tailored shockwave ring(s) & prismatic diamond prism on rare_box
        ring_r = 28.0 + ease * 225.0
        ring_c = QColor(self._secondary if self._effect_kind in ("boss_ward", "rare_box") else self._primary)
        ring_c.setAlpha(int(225 * (1.0 - t)))
        painter.setPen(QPen(ring_c, max(1.2, 3.8 * (1.0 - t))))
        painter.drawEllipse(c, ring_r, ring_r)

        if self._effect_kind == "rare_box":
            # Dual counter-rotating Cyan + Royal Purple arcane diamonds expanding from center
            for dir_sign, col_base, r_scale in ((1.0, self._primary, 1.0), (-1.0, self._secondary, 0.76)):
                dr = (26.0 + 150.0 * ease) * r_scale
                ang0 = dir_sign * t * 1.4
                dpath = QPainterPath()
                for k in range(4):
                    a = ang0 + k * (math.tau / 4.0)
                    pt = QPointF(c.x() + math.cos(a) * dr, c.y() + math.sin(a) * dr)
                    if k == 0:
                        dpath.moveTo(pt)
                    else:
                        dpath.lineTo(pt)
                dpath.closeSubpath()
                dc = QColor(col_base)
                dc.setAlpha(int(230 * (1.0 - t)))
                painter.setPen(QPen(dc, 2.4))
                painter.drawPath(dpath)
        elif self._effect_kind == "boss_ward":
            r2 = 16.0 + ease * 135.0
            c2 = QColor(self._primary)
            c2.setAlpha(int(180 * (1.0 - t)))
            painter.setPen(QPen(c2, 2.0, Qt.PenStyle.DashLine))
            painter.drawEllipse(c, r2, r2)

        # 4. Outcome particles (diamond prismatic motes for rare_box, rising heal motes, or radial burst)
        painter.setPen(Qt.PenStyle.NoPen)
        for sp in self._sparks:
            col = QColor(self._secondary if sp["alt"] > 0.5 else self._primary)
            col.setAlpha(int(240 * (1.0 - t)))
            painter.setBrush(col)
            if self._effect_kind == "heal":
                px = c.x() + sp["ox"]
                py = c.y() + sp["oy"] - ease * (60.0 + sp["spd"] * 0.55)
            else:
                px = c.x() + math.cos(sp["ang"]) * sp["spd"] * ease
                py = c.y() + math.sin(sp["ang"]) * sp["spd"] * ease
            sz = sp["sz"] * (1.0 - 0.38 * t)
            if self._effect_kind == "rare_box":
                _draw_diamond(painter, px, py, sz * 1.25)
            else:
                painter.drawEllipse(QPointF(px, py), sz, sz)

        painter.end()


class ShrineStageBackdrop(QWidget):
    """Full-stage living Arcane Shrine canvas: painted sanctuary art, rotating rune seal, embers & hover resonance."""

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
        self._target_focus = 0.0
        self._cur_focus = 0.0
        self._phase = 0.0
        self._entrance: Optional[ShrineEntranceOverlay] = None
        self._resolve: Optional[ShrineResolveOverlay] = None
        self._bg_cache_size: tuple[int, int] = (0, 0)
        self._bg_pixmap: Optional[QPixmap] = None

        rng = random.Random(hash((event_id, 4219)) & 0xFFFFFFFF)
        self._embers: list[dict[str, float]] = [
            {
                "x": rng.uniform(0.02, 0.98),
                "y": rng.uniform(0.02, 0.98),
                "vy": rng.uniform(0.0022, 0.0058),
                "sway": rng.uniform(0.005, 0.018),
                "ph": rng.uniform(0.0, math.tau),
                "sz": rng.uniform(1.8, 4.4),
                "diamond": 1.0 if idx % 3 == 0 else 0.0,
            }
            for idx in range(56)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _get_scene_pixmap(self, w: int, h: int) -> Optional[QPixmap]:
        if w < 32 or h < 32:
            return None
        if self._bg_pixmap is None or self._bg_cache_size != (w, h):
            pm = load_pixmap("scenes", "ancient_shrine", w, h)
            self._bg_pixmap = pm if not pm.isNull() else None
            self._bg_cache_size = (w, h)
        return self._bg_pixmap

    def set_hover_focus(self, side: int, accent_hex: Optional[str] = None) -> None:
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
            try:
                self._entrance.stop()
            except RuntimeError:
                pass
            self._entrance = None
        if self._resolve is not None:
            try:
                self._resolve.stop()
            except RuntimeError:
                pass
            self._resolve = None

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if self._entrance is not None and self._entrance.is_active():
            self._entrance.setGeometry(self.rect())
            self._entrance.raise_()

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._entrance is not None and self._entrance.is_active():
            self._entrance.setGeometry(self.rect())
            self._entrance.raise_()
        if self._resolve is not None and self._resolve.is_active():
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
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # 1. Painted Ancient Shrine Sanctuary backdrop + light vignette so arches & altar stay vivid
        painter.fillRect(QRectF(0.0, 0.0, w, h), QColor("#111724"))
        scene_pm = self._get_scene_pixmap(int(w), int(h))
        if scene_pm is not None:
            painter.drawPixmap(0, 0, scene_pm)
            painter.fillRect(QRectF(0.0, 0.0, w, h), QColor(10, 14, 24, 72))

        # Subtle radial mood glow shifting toward hovered card
        cx = w * (0.50 + 0.14 * self._cur_focus)
        cy = h * 0.48
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.4)
        bg_r = max(w, h) * 0.56
        bg_grad = QRadialGradient(QPointF(cx, cy), bg_r)
        c_in = QColor(self._cur_col)
        c_in.setAlpha(int(58 + 24 * pulse + 22 * abs(self._cur_focus)))
        c_out = QColor(self._cur_col)
        c_out.setAlpha(0)
        bg_grad.setColorAt(0.0, c_in)
        bg_grad.setColorAt(0.55, QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), 18))
        bg_grad.setColorAt(1.0, c_out)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_grad)
        painter.drawRect(QRectF(0.0, 0.0, w, h))

        # 2. Prominent luminous spinning concentric arcane rune seal visible in the open shrine sanctuary!
        ring_cx = w * 0.50 + 18.0 * self._cur_focus
        ring_cy = h * 0.48
        outer_r = min(w, h) * 0.28
        mid_r = outer_r * 0.78
        inner_r = outer_r * 0.52
        alpha_base = int(92 + 34 * pulse + 28 * abs(self._cur_focus))
        rune_col = QColor(self._cur_col)
        rune_col.setAlpha(min(220, alpha_base))

        # Soft glow ring behind main rune circle
        glow_pen = QColor(self._cur_col)
        glow_pen.setAlpha(min(110, alpha_base // 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(glow_pen, 6.0))
        painter.drawEllipse(QPointF(ring_cx, ring_cy), outer_r, outer_r)

        painter.setPen(QPen(rune_col, 2.0))
        painter.drawEllipse(QPointF(ring_cx, ring_cy), outer_r, outer_r)

        rune_dash = QColor(self._cur_col)
        rune_dash.setAlpha(min(185, max(36, alpha_base - 14)))
        painter.setPen(QPen(rune_dash, 1.5, Qt.PenStyle.DashLine))
        painter.drawEllipse(QPointF(ring_cx, ring_cy), mid_r, mid_r)
        painter.setPen(QPen(rune_col, 1.3))
        painter.drawEllipse(QPointF(ring_cx, ring_cy), inner_r, inner_r)

        rot = self._phase * 0.42
        for k in range(16):
            a = rot + k * (math.tau / 16.0)
            tick_in = outer_r - (11.0 if k % 2 == 0 else 6.0)
            p1 = QPointF(ring_cx + math.cos(a) * tick_in, ring_cy + math.sin(a) * tick_in)
            p2 = QPointF(ring_cx + math.cos(a) * (outer_r + 6.0), ring_cy + math.sin(a) * (outer_r + 6.0))
            painter.setPen(QPen(rune_col, 1.8 if k % 2 == 0 else 1.2))
            painter.drawLine(p1, p2)

        for tri_off in (0.0, math.pi):
            path = QPainterPath()
            for v in range(3):
                a = -rot * 0.85 + tri_off + v * (math.tau / 3.0)
                pt = QPointF(ring_cx + math.cos(a) * mid_r, ring_cy + math.sin(a) * mid_r)
                if v == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            path.closeSubpath()
            painter.setPen(QPen(rune_dash, 1.5))
            painter.drawPath(path)

        # Center pulsing diamond sigil
        core_c = QColor(248, 250, 252, int(90 + 60 * pulse))
        painter.setBrush(core_c)
        painter.setPen(QPen(rune_col, 1.4))
        _draw_diamond(painter, ring_cx, ring_cy, 12.0 + 3.0 * pulse)

        # 3. Rich drifting ambient shrine embers & arcane diamond motes
        painter.setPen(Qt.PenStyle.NoPen)
        for em in self._embers:
            ex = (em["x"] + math.sin(em["ph"]) * em["sway"]) * w
            ey = em["y"] * h
            twinkle = 0.40 + 0.60 * math.sin(em["ph"] * 1.7)
            ea = int(80 + 135 * twinkle)
            ec = QColor(self._cur_col)
            ec.setAlpha(ea)
            painter.setBrush(QColor(ec.red(), ec.green(), ec.blue(), ea // 3))
            painter.drawEllipse(QPointF(ex, ey), em["sz"] * 2.2, em["sz"] * 2.2)
            painter.setBrush(ec)
            if em.get("diamond", 0.0) > 0.5:
                _draw_diamond(painter, ex, ey, em["sz"] * 1.15)
            else:
                painter.drawEllipse(QPointF(ex, ey), em["sz"] * 0.9, em["sz"] * 0.9)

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
        parent_card.installEventFilter(self)
        self._sync_to_parent()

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

    def _sync_to_parent(self) -> None:
        p = self.parentWidget()
        if p is not None and p.width() > 0 and p.height() > 0:
            if self.geometry() != p.rect():
                self.setGeometry(p.rect())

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
        self.deleteLater()
        if cb is not None:
            QTimer.singleShot(0, cb)

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if obj is self.parentWidget() and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if not self._done:
                self._sync_to_parent()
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
        self._sync_to_parent()
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._delay_ms + self._drop_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        self._sync_to_parent()
        w = float(self.width())
        h = float(self.height())
        if w < 10 or h < 10:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._elapsed_ms < self._delay_ms:
            painter.setBrush(QColor(20, 27, 41, 220))
            painter.setPen(QPen(QColor("#2A354D"), 1.2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), 12.0, 12.0)
            painter.end()
            return

        t = max(0.0, min(1.0, (self._elapsed_ms - self._delay_ms) / float(self._drop_ms)))
        wipe = min(1.0, t / 0.55)
        wipe_ease = 1.0 - ((1.0 - wipe) ** 3)
        cover_y = h * wipe_ease
        if cover_y < h - 1.0:
            painter.setBrush(QColor(18, 24, 38, int(235 * (1.0 - wipe * 0.5))))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(0.0, cover_y, w, h - cover_y), 10.0, 10.0)

        if t >= 0.42:
            dt = (t - 0.42) / 0.58
            d_ease = 1.0 - ((1.0 - dt) ** 2)
            edge_a = int(235 * (1.0 - dt))
            ec = QColor("#F6C85F" if self._is_contraband else self._accent)
            ec.setAlpha(edge_a)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ec, 3.0 if self._is_contraband else 2.2))
            painter.drawRoundedRect(QRectF(1.5, 1.5, w - 3.0, h - 3.0), 12.0, 12.0)

            if self._is_contraband:
                flare_r = max(w, h) * (0.25 + 0.55 * d_ease)
                fg = QRadialGradient(QPointF(w * 0.5, h * 0.42), flare_r)
                fg.setColorAt(0.0, QColor(86, 212, 224, int(125 * (1.0 - dt))))
                fg.setColorAt(0.55, QColor(192, 132, 252, int(95 * (1.0 - dt))))
                fg.setColorAt(1.0, QColor(192, 132, 252, 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fg)
                painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), 12.0, 12.0)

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
    """~480-580ms wax-seal / iron-latch unseal burst when claiming a Supply Convoy crate."""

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
        self._duration_ms = 580 if effect_kind == "contraband" else 480
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent.rect())

        palette_map = {
            "treasury": ("#F6C85F", "#C084FC"),
            "insight": ("#56D4E0", "#F6C85F"),
            "provisions": ("#6BBF7A", "#F6A84C"),
            "contraband": ("#56D4E0", "#C084FC"),
        }
        p1, p2 = palette_map.get(effect_kind, (accent_hex, "#F8FAFC"))
        self._primary = QColor(p1)
        self._secondary = QColor(p2)

        rng = random.Random(hash((effect_kind, int(chosen_rect.x()), 997)) & 0xFFFFFFFF)
        self._sparks: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "spd": rng.uniform(55.0, 195.0),
                "sz": rng.uniform(2.2, 5.0),
                "alt": 1.0 if idx % 2 == 0 else 0.0,
            }
            for idx in range(38 if effect_kind == "contraband" else 30)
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
        self.deleteLater()
        if cb is not None:
            QTimer.singleShot(0, cb)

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

        dim_a = int(175 * min(1.0, t * 2.4))
        painter.setPen(Qt.PenStyle.NoPen)
        for ur in self._unchosen_rects:
            painter.setBrush(QColor(11, 15, 24, dim_a))
            painter.drawRoundedRect(ur.adjusted(-2.0, -2.0, 2.0, 2.0), 12.0, 12.0)

        c = self._chosen_rect.center()
        halo_r = max(self._chosen_rect.width(), self._chosen_rect.height()) * (0.45 + 0.48 * ease)
        grad = QRadialGradient(c, halo_r)
        g_in = QColor(self._primary)
        g_in.setAlpha(int(125 * fade))
        g_out = QColor(self._primary)
        g_out.setAlpha(0)
        grad.setColorAt(0.0, g_in)
        grad.setColorAt(1.0, g_out)
        painter.setBrush(grad)
        painter.drawEllipse(c, halo_r, halo_r)

        fc = QColor(self._primary)
        fc.setAlpha(int(240 * fade))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(fc, 3.0))
        painter.drawRoundedRect(self._chosen_rect, 12.0, 12.0)

        ring_r = 24.0 + ease * 185.0
        rc = QColor(self._secondary if self._effect_kind == "contraband" else self._primary)
        rc.setAlpha(int(215 * (1.0 - t)))
        painter.setPen(QPen(rc, max(1.2, 3.4 * (1.0 - t))))
        painter.drawEllipse(c, ring_r, ring_r)

        painter.setPen(Qt.PenStyle.NoPen)
        for sp in self._sparks:
            sc = QColor(self._secondary if sp["alt"] > 0.5 else self._primary)
            sc.setAlpha(int(235 * (1.0 - t)))
            painter.setBrush(sc)
            px = c.x() + math.cos(sp["ang"]) * sp["spd"] * ease
            py = c.y() + math.sin(sp["ang"]) * sp["spd"] * ease
            sz = sp["sz"] * (1.0 - 0.35 * t)
            if self._effect_kind == "contraband":
                _draw_diamond(painter, px, py, sz * 1.2)
            else:
                painter.drawEllipse(QPointF(px, py), sz, sz)

        painter.end()


class ConvoyStageBackdrop(QWidget):
    """Painted Frontier Caravan backdrop with swaying brass lantern glow, warm dust motes & crate spotlight."""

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
        self._bg_cache_size: tuple[int, int] = (0, 0)
        self._bg_pixmap: Optional[QPixmap] = None

        rng = random.Random(hash((has_contraband, 8821)) & 0xFFFFFFFF)
        self._motes: list[dict[str, float]] = [
            {
                "x": rng.uniform(0.02, 0.98),
                "y": rng.uniform(0.03, 0.97),
                "vx": rng.uniform(0.0006, 0.0022) * (1.0 if idx % 2 == 0 else -1.0),
                "vy": rng.uniform(-0.0028, -0.0008),
                "ph": rng.uniform(0.0, math.tau),
                "sz": rng.uniform(1.8, 4.0),
                "warm": 1.0 if idx % 3 != 0 else 0.0,
            }
            for idx in range(52)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _get_scene_pixmap(self, w: int, h: int) -> Optional[QPixmap]:
        if w < 32 or h < 32:
            return None
        if self._bg_pixmap is None or self._bg_cache_size != (w, h):
            pm = load_pixmap("scenes", "convoy_caravan", w, h)
            self._bg_pixmap = pm if not pm.isNull() else None
            self._bg_cache_size = (w, h)
        return self._bg_pixmap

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
            except RuntimeError:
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
            except RuntimeError:
                pass
        self._drop_covers.clear()
        if self._resolve is not None:
            try:
                self._resolve.stop()
            except RuntimeError:
                pass
            self._resolve = None

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._resolve is not None and self._resolve.is_active():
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
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # 1. Full-bleed painted Frontier Caravan scene + twilight readability vignette
        sky = QLinearGradient(0.0, 0.0, 0.0, h)
        sky.setColorAt(0.0, QColor("#121928"))
        sky.setColorAt(1.0, QColor("#1A1F2B"))
        painter.fillRect(QRectF(0.0, 0.0, w, h), sky)

        scene_pm = self._get_scene_pixmap(int(w), int(h))
        if scene_pm is not None:
            painter.drawPixmap(0, 0, scene_pm)
            # Gentle twilight vignette — keeps wagons, lanterns & mountain pass vivid while framing cards
            veil = QLinearGradient(0.0, 0.0, 0.0, h)
            veil.setColorAt(0.0, QColor(12, 16, 26, 56))
            veil.setColorAt(0.45, QColor(14, 18, 28, 68))
            veil.setColorAt(1.0, QColor(14, 18, 28, 108))
            painter.fillRect(QRectF(0.0, 0.0, w, h), veil)

        # 2. Warm breathing caravan lantern halos on left & right wagons + hovering crate spotlight
        sway = math.sin(self._phase * 0.9) * 0.04
        spot_x = w * (0.50 + 0.24 * self._cur_focus + sway)
        spot_y = h * 0.28
        spot_r = max(w, h) * 0.52
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.5)

        for lx, ly in ((w * 0.13, h * 0.56), (w * 0.82, h * 0.56), (w * 0.55, h * 0.42)):
            lr = min(w, h) * 0.22
            lg = QRadialGradient(QPointF(lx, ly), lr)
            lg.setColorAt(0.0, QColor(246, 185, 76, int(52 + 24 * pulse)))
            lg.setColorAt(1.0, QColor(246, 185, 76, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(lg)
            painter.drawEllipse(QPointF(lx, ly), lr, lr)

        beam = QRadialGradient(QPointF(spot_x, spot_y), spot_r)
        c_core = QColor(self._cur_col)
        c_core.setAlpha(int(48 + 16 * pulse + 20 * abs(self._cur_focus)))
        c_edge = QColor(self._cur_col)
        c_edge.setAlpha(0)
        beam.setColorAt(0.0, c_core)
        beam.setColorAt(0.55, QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), 16))
        beam.setColorAt(1.0, c_edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(beam)
        painter.drawRect(QRectF(0.0, 0.0, w, h))

        # 3. Abundant drifting warm caravan campfire sparks & lantern dust motes
        painter.setPen(Qt.PenStyle.NoPen)
        for m in self._motes:
            mx = m["x"] * w
            my = m["y"] * h
            twinkle = 0.40 + 0.60 * math.sin(m["ph"] * 1.5)
            ma = int(76 + 130 * twinkle)
            mc = QColor(246, 200, 95, ma) if m.get("warm", 1.0) > 0.5 else QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), ma)
            painter.setBrush(QColor(mc.red(), mc.green(), mc.blue(), ma // 3))
            painter.drawEllipse(QPointF(mx, my), m["sz"] * 2.1, m["sz"] * 2.1)
            painter.setBrush(mc)
            painter.drawEllipse(QPointF(mx, my), m["sz"] * 0.9, m["sz"] * 0.9)

        painter.end()


# ============================================================================
# OUTPOST BAZAAR ANIMATION SUITE
# ============================================================================


class OutpostActionBurstOverlay(QWidget):
    """~380ms snappy payoff overlay for Outpost Buy (coin/rarity glint), Rest (heal wave), & Reroll (shimmer)."""

    def __init__(
        self,
        parent: QWidget,
        mode: str,
        target_rect: QRectF,
        accent_hex: str,
        on_finished: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._mode = mode  # "buy" | "rest" | "reroll"
        self._target_rect = QRectF(target_rect)
        self._primary = QColor("#6BBF7A" if mode == "rest" else accent_hex)
        self._gold = QColor("#F6C85F")
        self._on_finished = on_finished
        self._elapsed_ms = 0
        self._duration_ms = 380
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        parent.installEventFilter(self)
        self._sync_to_parent()

        rng = random.Random(hash((mode, accent_hex, int(target_rect.x()), int(target_rect.y()))) & 0xFFFFFFFF)
        self._sparks: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "spd": rng.uniform(45.0, 155.0),
                "u": rng.uniform(0.05, 0.95),
                "vy": rng.uniform(-75.0, -25.0),
                "sz": rng.uniform(2.2, 4.8),
                "gold": 1.0 if idx % 2 == 0 else 0.0,
            }
            for idx in range(28)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.show()
        self.raise_()

    def _sync_to_parent(self) -> None:
        p = self.parentWidget()
        if p is not None and p.width() > 0 and p.height() > 0:
            if self.geometry() != p.rect():
                self.setGeometry(p.rect())

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if obj is self.parentWidget() and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if not self._done:
                self._sync_to_parent()
                self.raise_()
        return super().eventFilter(obj, event)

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
        self.deleteLater()
        if cb is not None:
            QTimer.singleShot(0, cb)

    def mousePressEvent(self, event: Any) -> None:
        self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._sync_to_parent()
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        self._sync_to_parent()
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        t = max(0.0, min(1.0, self._elapsed_ms / float(self._duration_ms)))
        ease = 1.0 - ((1.0 - t) ** 3)
        fade = max(0.0, 1.0 - max(0.0, (t - 0.25) / 0.75))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._mode == "buy":
            c = self._target_rect.center()
            halo_r = max(self._target_rect.width(), self._target_rect.height()) * (0.42 + 0.45 * ease)
            grad = QRadialGradient(c, halo_r)
            c0 = QColor(self._primary)
            c0.setAlpha(int(115 * fade))
            c1 = QColor(self._primary)
            c1.setAlpha(0)
            grad.setColorAt(0.0, c0)
            grad.setColorAt(1.0, c1)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(c, halo_r, halo_r)

            fc = QColor(self._gold)
            fc.setAlpha(int(240 * fade))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(fc, 3.0))
            painter.drawRoundedRect(self._target_rect, 11.0, 11.0)

            ring_r = 22.0 + ease * 150.0
            rc = QColor(self._primary)
            rc.setAlpha(int(215 * (1.0 - t)))
            painter.setPen(QPen(rc, max(1.2, 3.0 * (1.0 - t))))
            painter.drawEllipse(c, ring_r, ring_r)

            painter.setPen(Qt.PenStyle.NoPen)
            for sp in self._sparks:
                sc = QColor(self._gold if sp["gold"] > 0.5 else self._primary)
                sc.setAlpha(int(240 * (1.0 - t)))
                painter.setBrush(sc)
                px = c.x() + math.cos(sp["ang"]) * sp["spd"] * ease
                py = c.y() + math.sin(sp["ang"]) * sp["spd"] * ease
                _draw_diamond(painter, px, py, sp["sz"] * (1.0 - 0.35 * t))

        elif self._mode == "rest":
            # Warm emerald/amber healing wave sweeping cleanly across the 3-Hero HP strip
            r = self._target_rect
            sweep_x = r.left() + r.width() * ease
            wave_w = max(85.0, r.width() * 0.28)
            wg = QLinearGradient(sweep_x - wave_w, r.top(), sweep_x + wave_w * 0.45, r.top())
            wg.setColorAt(0.0, QColor(107, 191, 122, 0))
            wg.setColorAt(0.55, QColor(107, 191, 122, int(145 * fade)))
            wg.setColorAt(0.85, QColor(246, 200, 95, int(115 * fade)))
            wg.setColorAt(1.0, QColor(246, 200, 95, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(wg)
            painter.drawRoundedRect(r.adjusted(-2.0, -2.0, 2.0, 2.0), 9.0, 9.0)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(107, 191, 122, int(235 * fade)), 2.4))
            painter.drawRoundedRect(r, 9.0, 9.0)

            painter.setPen(Qt.PenStyle.NoPen)
            for sp in self._sparks:
                sc = QColor(246, 200, 95, int(225 * (1.0 - t))) if sp["gold"] > 0.5 else QColor(107, 191, 122, int(235 * (1.0 - t)))
                painter.setBrush(sc)
                px = r.left() + sp["u"] * r.width()
                py = r.center().y() + sp["vy"] * ease
                sz = sp["sz"] * (1.0 - 0.35 * t)
                painter.drawEllipse(QPointF(px, py), sz, sz)

        else:  # "reroll" lantern sweep across shelf
            band_x = -w * 0.25 + (w * 1.50) * ease
            bw = w * 0.22
            sg = QLinearGradient(band_x - bw, 0.0, band_x + bw, 0.0)
            sg.setColorAt(0.0, QColor(246, 200, 95, 0))
            sg.setColorAt(0.5, QColor(246, 200, 95, int(110 * fade)))
            sg.setColorAt(1.0, QColor(86, 212, 224, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(sg)
            painter.drawRect(QRectF(0.0, h * 0.16, w, h * 0.68))

            for sp in self._sparks:
                sc = QColor(246, 200, 95, int(215 * (1.0 - t))) if sp["gold"] > 0.5 else QColor(86, 212, 224, int(215 * (1.0 - t)))
                painter.setBrush(sc)
                px = band_x + (sp["u"] - 0.5) * bw * 1.1
                py = h * (0.25 + 0.50 * sp["u"]) + sp["vy"] * 0.35 * ease
                _draw_diamond(painter, px, py, sp["sz"] * (1.0 - 0.3 * t))

        painter.end()


class OutpostStageBackdrop(QWidget):
    """Painted Frontier Outpost Bazaar backdrop with crackling campfire hearth glow, fire sparks & hover spotlight."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._base_col = QColor("#F6A84C")
        self._target_col = QColor(self._base_col)
        self._cur_col = QColor(self._base_col)
        self._target_focus = 0.0
        self._cur_focus = 0.0
        self._phase = 0.0
        self._burst: Optional[OutpostActionBurstOverlay] = None
        self._bg_cache_size: tuple[int, int] = (0, 0)
        self._bg_pixmap: Optional[QPixmap] = None

        rng = random.Random(6143)
        self._sparks: list[dict[str, float]] = [
            {
                "x": rng.uniform(0.03, 0.97),
                "y": rng.uniform(0.03, 0.97),
                "vx": rng.uniform(-0.0014, 0.0014),
                "vy": rng.uniform(-0.0038, -0.0012),
                "sway": rng.uniform(0.004, 0.015),
                "ph": rng.uniform(0.0, math.tau),
                "sz": rng.uniform(1.7, 3.8),
                "ember": 1.0 if idx % 3 != 0 else 0.0,
            }
            for idx in range(48)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _get_scene_pixmap(self, w: int, h: int) -> Optional[QPixmap]:
        if w < 32 or h < 32:
            return None
        if self._bg_pixmap is None or self._bg_cache_size != (w, h):
            pm = load_pixmap("scenes", "outpost_bazaar", w, h)
            self._bg_pixmap = pm if not pm.isNull() else None
            self._bg_cache_size = (w, h)
        return self._bg_pixmap

    def set_hover_focus(self, norm_x: float, accent_hex: Optional[str] = None) -> None:
        self._target_focus = max(-1.0, min(1.0, float(norm_x)))
        self._target_col = QColor(accent_hex) if accent_hex else QColor(self._base_col)

    def _map_rect(self, widget: Optional[QWidget]) -> QRectF:
        if widget is None:
            return QRectF(0.0, 0.0, float(self.width()), float(self.height()))
        tl = widget.mapTo(self, widget.rect().topLeft())
        return QRectF(float(tl.x()), float(tl.y()), float(widget.width()), float(widget.height()))

    def trigger_purchase(self, card_widget: QWidget, accent_hex: str, on_finished: Callable[[], None]) -> None:
        if self._burst is not None and self._burst.is_active():
            self._burst.skip_now()
        self._burst = OutpostActionBurstOverlay(
            self, "buy", self._map_rect(card_widget), accent_hex, on_finished
        )

    def trigger_rest(self, loadout_widget: QWidget, on_finished: Callable[[], None]) -> None:
        if self._burst is not None and self._burst.is_active():
            self._burst.skip_now()
        self._burst = OutpostActionBurstOverlay(
            self, "rest", self._map_rect(loadout_widget), "#6BBF7A", on_finished
        )

    def trigger_reroll(self, on_finished: Callable[[], None]) -> None:
        if self._burst is not None and self._burst.is_active():
            self._burst.skip_now()
        self._burst = OutpostActionBurstOverlay(
            self, "reroll", QRectF(0.0, 0.0, float(self.width()), float(self.height())), "#F6C85F", on_finished
        )

    def skip_active_animation(self) -> bool:
        if self._burst is not None and self._burst.is_active():
            self._burst.skip_now()
            return True
        return False

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        if self._burst is not None:
            try:
                self._burst.stop()
            except RuntimeError:
                pass
            self._burst = None

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._burst is not None and self._burst.is_active():
            self._burst.setGeometry(self.rect())
            self._burst.raise_()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.028) % (math.tau * 200.0)
        self._cur_focus += (self._target_focus - self._cur_focus) * 0.14
        self._cur_col = _lerp_color(self._cur_col, self._target_col, 0.14, 255)
        for sp in self._sparks:
            sp["x"] = (sp["x"] + sp["vx"]) % 1.0
            sp["y"] += sp["vy"]
            sp["ph"] += 0.055
            if sp["y"] < -0.04:
                sp["y"] = 1.04
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        sky = QLinearGradient(0.0, 0.0, 0.0, h)
        sky.setColorAt(0.0, QColor("#121826"))
        sky.setColorAt(1.0, QColor("#1A1E2A"))
        painter.fillRect(QRectF(0.0, 0.0, w, h), sky)

        scene_pm = self._get_scene_pixmap(int(w), int(h))
        if scene_pm is not None:
            painter.drawPixmap(0, 0, scene_pm)
            veil = QLinearGradient(0.0, 0.0, 0.0, h)
            veil.setColorAt(0.0, QColor(12, 16, 26, 58))
            veil.setColorAt(0.45, QColor(14, 18, 28, 74))
            veil.setColorAt(1.0, QColor(14, 18, 28, 118))
            painter.fillRect(QRectF(0.0, 0.0, w, h), veil)

        # Warm flickering hearth campfire glow (aligned to painted campfire at 0.50, 0.50) + 4 hanging stall lanterns
        flicker = 0.5 + 0.35 * math.sin(self._phase * 2.3) + 0.15 * math.sin(self._phase * 5.1)
        hearth_r = min(w, h) * 0.32
        hg = QRadialGradient(QPointF(w * 0.50, h * 0.49), hearth_r)
        hg.setColorAt(0.0, QColor(246, 168, 76, int(68 + 30 * flicker)))
        hg.setColorAt(0.55, QColor(246, 140, 56, int(26 + 14 * flicker)))
        hg.setColorAt(1.0, QColor(246, 140, 56, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(hg)
        painter.drawEllipse(QPointF(w * 0.50, h * 0.49), hearth_r, hearth_r)

        for lx, ly, lscale in (
            (w * 0.07, h * 0.44, 0.18),
            (w * 0.29, h * 0.44, 0.13),
            (w * 0.71, h * 0.44, 0.13),
            (w * 0.93, h * 0.44, 0.18),
        ):
            lr = min(w, h) * lscale
            lg = QRadialGradient(QPointF(lx, ly), lr)
            lg.setColorAt(0.0, QColor(246, 200, 95, int(52 + 22 * flicker)))
            lg.setColorAt(1.0, QColor(246, 200, 95, 0))
            painter.setBrush(lg)
            painter.drawEllipse(QPointF(lx, ly), lr, lr)

        # Hover spotlight gliding cleanly toward hovered offering's rarity accent
        spot_x = w * (0.50 + 0.26 * self._cur_focus)
        spot_y = h * 0.54
        spot_r = max(w, h) * 0.44
        sg = QRadialGradient(QPointF(spot_x, spot_y), spot_r)
        c_in = QColor(self._cur_col)
        c_in.setAlpha(int(36 + 26 * abs(self._cur_focus)))
        c_out = QColor(self._cur_col)
        c_out.setAlpha(0)
        sg.setColorAt(0.0, c_in)
        sg.setColorAt(1.0, c_out)
        painter.setBrush(sg)
        painter.drawRect(QRectF(0.0, 0.0, w, h))

        # Rising campfire embers & bazaar lantern sparks
        for sp in self._sparks:
            sx = (sp["x"] + math.sin(sp["ph"]) * sp["sway"]) * w
            sy = sp["y"] * h
            tw = 0.40 + 0.60 * math.sin(sp["ph"] * 1.6)
            sa = int(78 + 135 * tw)
            sc = QColor(246, 185, 86, sa) if sp["ember"] > 0.5 else QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), sa)
            painter.setBrush(QColor(sc.red(), sc.green(), sc.blue(), sa // 3))
            painter.drawEllipse(QPointF(sx, sy), sp["sz"] * 2.0, sp["sz"] * 2.0)
            painter.setBrush(sc)
            painter.drawEllipse(QPointF(sx, sy), sp["sz"] * 0.85, sp["sz"] * 0.85)

        painter.end()


# ============================================================================
# IN-BATTLE SKIRMISH & BOSS TROPHY REWARD EFFECTS
# ============================================================================


class BattleRewardClaimOverlay(QWidget):
    """~450ms rarity-colored claim payoff burst over the frosted Battle Arena before returning to Map."""

    def __init__(
        self,
        parent: QWidget,
        chosen_rect: QRectF,
        unchosen_rects: list[QRectF],
        accent_hex: str,
        is_boss: bool,
        on_finished: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._chosen_rect = QRectF(chosen_rect)
        self._unchosen_rects = [QRectF(r) for r in unchosen_rects]
        self._primary = QColor(accent_hex)
        self._gold = QColor("#F6C85F")
        self._is_boss = bool(is_boss)
        self._on_finished = on_finished
        self._elapsed_ms = 0
        self._duration_ms = 480 if is_boss else 420
        self._done = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        parent.installEventFilter(self)
        self._sync_to_parent()

        rng = random.Random(hash((accent_hex, is_boss, int(chosen_rect.x()))) & 0xFFFFFFFF)
        self._sparks: list[dict[str, float]] = [
            {
                "ang": rng.uniform(0.0, math.tau),
                "spd": rng.uniform(55.0, 195.0 if is_boss else 160.0),
                "sz": rng.uniform(2.4, 5.2),
                "gold": 1.0 if (is_boss and idx % 2 == 0) else (1.0 if idx % 3 == 0 else 0.0),
            }
            for idx in range(38 if is_boss else 28)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.show()
        self.raise_()

    def _sync_to_parent(self) -> None:
        p = self.parentWidget()
        if p is not None and p.width() > 0 and p.height() > 0:
            if self.geometry() != p.rect():
                self.setGeometry(p.rect())

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if obj is self.parentWidget() and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if not self._done:
                self._sync_to_parent()
                self.raise_()
        return super().eventFilter(obj, event)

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
        self.deleteLater()
        if cb is not None:
            QTimer.singleShot(0, cb)

    def mousePressEvent(self, event: Any) -> None:
        self.skip_now()
        event.accept()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        if self._done:
            return
        self._sync_to_parent()
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        self._sync_to_parent()
        t = max(0.0, min(1.0, self._elapsed_ms / float(self._duration_ms)))
        ease = 1.0 - ((1.0 - t) ** 3)
        fade = max(0.0, 1.0 - max(0.0, (t - 0.28) / 0.72))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        dim_a = int(165 * min(1.0, t * 2.4))
        painter.setPen(Qt.PenStyle.NoPen)
        for ur in self._unchosen_rects:
            painter.setBrush(QColor(11, 15, 24, dim_a))
            painter.drawRoundedRect(ur.adjusted(-2.0, -2.0, 2.0, 2.0), 11.0, 11.0)

        c = self._chosen_rect.center()
        halo_r = max(self._chosen_rect.width(), self._chosen_rect.height()) * (0.48 + 0.50 * ease)
        grad = QRadialGradient(c, halo_r)
        c0 = QColor(self._primary)
        c0.setAlpha(int(130 * fade))
        c1 = QColor(self._primary)
        c1.setAlpha(0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(1.0, c1)
        painter.setBrush(grad)
        painter.drawEllipse(c, halo_r, halo_r)

        fc = QColor(self._gold if self._is_boss else self._primary)
        fc.setAlpha(int(245 * fade))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(fc, 3.2))
        painter.drawRoundedRect(self._chosen_rect, 11.0, 11.0)

        ring_r = 24.0 + ease * (205.0 if self._is_boss else 165.0)
        rc = QColor(self._primary)
        rc.setAlpha(int(220 * (1.0 - t)))
        painter.setPen(QPen(rc, max(1.2, 3.4 * (1.0 - t))))
        painter.drawEllipse(c, ring_r, ring_r)

        if self._is_boss:
            r2 = 16.0 + ease * 135.0
            gc = QColor(self._gold)
            gc.setAlpha(int(200 * (1.0 - t)))
            painter.setPen(QPen(gc, 2.0, Qt.PenStyle.DashLine))
            painter.drawEllipse(c, r2, r2)

        painter.setPen(Qt.PenStyle.NoPen)
        for sp in self._sparks:
            sc = QColor(self._gold if sp["gold"] > 0.5 else self._primary)
            sc.setAlpha(int(240 * (1.0 - t)))
            painter.setBrush(sc)
            px = c.x() + math.cos(sp["ang"]) * sp["spd"] * ease
            py = c.y() + math.sin(sp["ang"]) * sp["spd"] * ease
            sz = sp["sz"] * (1.0 - 0.35 * t)
            if self._is_boss:
                _draw_diamond(painter, px, py, sz * 1.2)
            else:
                painter.drawEllipse(QPointF(px, py), sz, sz)

        painter.end()


class BattleRewardBackdrop(QWidget):
    """Translucent living victory atmosphere layered over the frosted Battle Arena canvas.

    Skirmish mode: calm floating victory embers + hover spotlight.
    Boss Trophy mode: rotating golden victory rays + gilded trophy embers + rarity hover glow.
    """

    def __init__(self, is_boss: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._is_boss = bool(is_boss)
        self._base_col = QColor("#F6C85F" if is_boss else "#56D4E0")
        self._target_col = QColor(self._base_col)
        self._cur_col = QColor(self._base_col)
        self._target_focus = 0.0
        self._cur_focus = 0.0
        self._phase = 0.0
        self._claim: Optional[BattleRewardClaimOverlay] = None

        rng = random.Random(9137 if is_boss else 3511)
        mote_cnt = 46 if is_boss else 32
        self._motes: list[dict[str, float]] = [
            {
                "x": rng.uniform(0.02, 0.98),
                "y": rng.uniform(0.04, 0.98),
                "vy": rng.uniform(-0.0042, -0.0014),
                "sway": rng.uniform(0.004, 0.015),
                "ph": rng.uniform(0.0, math.tau),
                "sz": rng.uniform(1.8, 4.2 if is_boss else 3.4),
                "diamond": 1.0 if (is_boss and idx % 2 == 0) else (1.0 if idx % 4 == 0 else 0.0),
                "gold": 1.0 if (is_boss and idx % 3 != 0) else 0.0,
            }
            for idx in range(mote_cnt)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_hover_focus(self, norm_x: float, accent_hex: Optional[str] = None) -> None:
        self._target_focus = max(-1.0, min(1.0, float(norm_x)))
        self._target_col = QColor(accent_hex) if accent_hex else QColor(self._base_col)

    def start_claim(
        self,
        chosen_widget: QWidget,
        unchosen_widgets: list[QWidget],
        accent_hex: str,
        on_finished: Callable[[], None],
    ) -> None:
        if self._claim is not None and self._claim.is_active():
            return
        c_tl = chosen_widget.mapTo(self, chosen_widget.rect().topLeft())
        c_rect = QRectF(float(c_tl.x()), float(c_tl.y()), float(chosen_widget.width()), float(chosen_widget.height()))
        u_rects: list[QRectF] = []
        for uw in unchosen_widgets:
            u_tl = uw.mapTo(self, uw.rect().topLeft())
            u_rects.append(QRectF(float(u_tl.x()), float(u_tl.y()), float(uw.width()), float(uw.height())))
        self._claim = BattleRewardClaimOverlay(
            self,
            chosen_rect=c_rect,
            unchosen_rects=u_rects,
            accent_hex=accent_hex,
            is_boss=self._is_boss,
            on_finished=on_finished,
        )

    def skip_active_animation(self) -> bool:
        if self._claim is not None and self._claim.is_active():
            self._claim.skip_now()
            return True
        return False

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        if self._claim is not None:
            try:
                self._claim.stop()
            except RuntimeError:
                pass
            self._claim = None

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._claim is not None and self._claim.is_active():
            self._claim.setGeometry(self.rect())
            self._claim.raise_()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.024) % (math.tau * 200.0)
        self._cur_focus += (self._target_focus - self._cur_focus) * 0.14
        self._cur_col = _lerp_color(self._cur_col, self._target_col, 0.14, 255)
        for m in self._motes:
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
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.4)

        # 1. Boss Trophy elevated golden victory rays radiating softly behind the 3 trophy cards!
        if self._is_boss:
            rcx = w * 0.50 + 20.0 * self._cur_focus
            rcy = h * 0.52
            ray_len = max(w, h) * 0.62
            painter.setPen(Qt.PenStyle.NoPen)
            for k in range(10):
                ang = self._phase * 0.16 + k * (math.tau / 10.0)
                span = 0.11
                poly = QPainterPath()
                poly.moveTo(rcx, rcy)
                poly.lineTo(rcx + math.cos(ang - span) * ray_len, rcy + math.sin(ang - span) * ray_len)
                poly.lineTo(rcx + math.cos(ang + span) * ray_len, rcy + math.sin(ang + span) * ray_len)
                poly.closeSubpath()
                rg = QRadialGradient(QPointF(rcx, rcy), ray_len)
                rg.setColorAt(0.0, QColor(246, 200, 95, int(34 + 14 * pulse)))
                rg.setColorAt(0.55, QColor(246, 200, 95, 10))
                rg.setColorAt(1.0, QColor(246, 200, 95, 0))
                painter.setBrush(rg)
                painter.drawPath(poly)

        # 2. Live hover spotlight over the frosted battlefield canvas
        spot_x = w * (0.50 + 0.25 * self._cur_focus)
        spot_y = h * 0.54
        spot_r = max(w, h) * 0.45
        sg = QRadialGradient(QPointF(spot_x, spot_y), spot_r)
        c_in = QColor(self._cur_col)
        c_in.setAlpha(int((48 if self._is_boss else 34) + 26 * abs(self._cur_focus) + 10 * pulse))
        c_out = QColor(self._cur_col)
        c_out.setAlpha(0)
        sg.setColorAt(0.0, c_in)
        sg.setColorAt(1.0, c_out)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(sg)
        painter.drawRect(QRectF(0.0, 0.0, w, h))

        # 3. Drifting victory embers / boss trophy diamond sparks
        for m in self._motes:
            mx = (m["x"] + math.sin(m["ph"]) * m["sway"]) * w
            my = m["y"] * h
            tw = 0.40 + 0.60 * math.sin(m["ph"] * 1.6)
            ma = int((76 if self._is_boss else 58) + 125 * tw)
            mc = QColor(246, 200, 95, ma) if m["gold"] > 0.5 else QColor(self._cur_col.red(), self._cur_col.green(), self._cur_col.blue(), ma)
            painter.setBrush(QColor(mc.red(), mc.green(), mc.blue(), ma // 3))
            painter.drawEllipse(QPointF(mx, my), m["sz"] * 2.0, m["sz"] * 2.0)
            painter.setBrush(mc)
            if m["diamond"] > 0.5:
                _draw_diamond(painter, mx, my, m["sz"] * 1.15)
            else:
                painter.drawEllipse(QPointF(mx, my), m["sz"] * 0.85, m["sz"] * 0.85)

        painter.end()

