"""Bottom-to-top Slay-the-Spire-style Expedition Map with curved organic cartographer trails."""

from __future__ import annotations

import hashlib
import html as _html
import math
from typing import Callable, Optional

from aqt.qt import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPointF,
    QRectF,
    Qt,
    QToolTip,
    QWidget,
)

from ..engine.content import get_biome_for_region
from ..engine.models import MapNode, RegionMap
from ..engine.world import REGION_COLUMNS, REGION_ROWS, get_reachable_nodes
from .assets import load_pixmap

NODE_META: dict[str, tuple[str, str, str]] = {
    "start": ("node_start", "#94A3B8", "Expedition Trailhead"),
    "outpost": ("node_outpost", "#E5C07B", "Outpost Shop — Buy Relics or Campfire Rest"),
    "skirmish": ("node_skirmish", "#E06C75", "Frontier Skirmish — Live Auto-Battle + Relic Draft"),
    "shrine": ("node_shrine", "#B07CE8", "Ancient Shrine — 2-Choice Dilemma (Ultra-Rare Heirloom chance)"),
    "convoy": ("node_convoy", "#56B6C2", "Supply Convoy — Choose Resource or Healing Provisions Crate"),
    "boss": ("node_boss", "#F6C85F", "Region Citadel Boss — Live Showdown Battle"),
}


def _jitter_offset(node_id: str) -> tuple[float, float]:
    """Deterministic organic cartographer jitter so paths feel hand-drawn instead of rigid."""
    digest = hashlib.sha256(node_id.encode("utf-8")).digest()
    jx = ((digest[0] / 255.0) - 0.5) * 26.0
    jy = ((digest[1] / 255.0) - 0.5) * 14.0
    return jx, jy


def _qualitative_skulls(continent_num: int, region_index: int) -> str:
    tier = min(5, max(1, continent_num + (1 if region_index >= 3 else 0)))
    return "☠" * tier


class RegionMapCanvas(QWidget):
    """Scrollable bottom-to-top vertical Region Map painted over a Biome backdrop."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_node_clicked: Optional[Callable[[str], None]] = None,
        on_blocked_click: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._region: Optional[RegionMap] = None
        self._continent_num: int = 1
        self._reachable_ids: set[str] = set()
        self._can_spend_turn: bool = False
        self._has_pending_choice: bool = False
        self._hovered_id: Optional[str] = None
        self._on_node_clicked = on_node_clicked
        self._on_blocked_click = on_blocked_click
        self._node_centers: dict[str, QPointF] = {}

        # Tall vertical canvas designed to live inside a QScrollArea (auto-centered on party!)
        self.setMinimumSize(460, 860)
        self.setMouseTracking(True)

    def set_region(
        self,
        region: RegionMap,
        continent_num: int,
        can_spend_turn: bool,
        has_pending_choice: bool = False,
    ) -> None:
        self._region = region
        self._continent_num = continent_num
        self._can_spend_turn = can_spend_turn
        self._has_pending_choice = has_pending_choice
        self._reachable_ids = {n.node_id for n in get_reachable_nodes(region)}
        self._recompute_layout()
        self.update()

    def get_current_focus_y(self) -> int:
        """Return the vertical pixel coordinate of the party's active frontier for auto-scrolling."""
        if self._region is None:
            return self.height()
        cur = self._node_centers.get(self._region.current_node_id)
        if cur is None:
            return self.height()
        # Bias slightly upward so upcoming choices above the party are nicely framed
        return max(0, int(cur.y() - 75))

    def resizeEvent(self, event: object) -> None:
        self._recompute_layout()
        super().resizeEvent(event)  # type: ignore[arg-type]

    def _recompute_layout(self) -> None:
        self._node_centers.clear()
        if self._region is None:
            return
        pad_x = 74.0
        pad_top = 68.0
        pad_bottom = 64.0
        usable_w = max(140.0, self.width() - 2.0 * pad_x)
        usable_h = max(300.0, self.height() - pad_top - pad_bottom)
        step_x = usable_w / max(1, REGION_ROWS - 1)
        step_y = usable_h / max(1, REGION_COLUMNS - 1)

        for nid, node in self._region.nodes.items():
            # Bottom-to-top: col 0 (Start) is at bottom, col 9 (Boss) is at top!
            base_x = pad_x + node.row * step_x
            base_y = (self.height() - pad_bottom) - node.col * step_y
            if node.kind in ("start", "boss"):
                cx = self.width() / 2.0
                cy = base_y
            else:
                jx, jy = _jitter_offset(f"{self._region.region_index}:{nid}")
                cx = max(52.0, min(self.width() - 52.0, base_x + jx))
                cy = base_y + jy
            self._node_centers[nid] = QPointF(cx, cy)

    def _hit_test(self, pos: QPointF) -> Optional[str]:
        best_id: Optional[str] = None
        best_dist = 32.0
        for nid, center in self._node_centers.items():
            radius_lim = 34.0 if (self._region and self._region.nodes[nid].kind == "boss") else 24.0
            dist = math.hypot(pos.x() - center.x(), pos.y() - center.y())
            if dist <= radius_lim and dist < best_dist:
                best_dist = dist
                best_id = nid
        return best_id

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        hit = self._hit_test(pos)
        if hit != self._hovered_id:
            self._hovered_id = hit
            if hit is not None and hit in self._reachable_ids and self._can_spend_turn:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()

        if hit is not None and self._region is not None and hit in self._region.nodes:
            node = self._region.nodes[hit]
            _, _, kind_desc = NODE_META.get(node.kind, ("node_start", "#CBD5E1", node.kind))
            extra = ""
            if node.kind == "boss":
                biome = get_biome_for_region(self._continent_num, self._region.region_index)
                skulls = _qualitative_skulls(self._continent_num, self._region.region_index)
                fmt_lbl = {
                    "solo": "Solo Titan",
                    "escorts": "Boss + 2 Escorts",
                    "twins": "Twin Bosses",
                }.get(self._region.boss_encounter_type, "Solo Titan")
                extra = f"\nEncounter Format: {fmt_lbl}\nTrait: {biome.boss_trait_name} — {biome.boss_trait_desc}\nThreat Tier: {skulls}"
            elif node.kind == "skirmish":
                enc_hint = {
                    "swarm": "5-Enemy Swarm (AoE shines here!)",
                    "pack": "3-Enemy Pack (Mixed frontline & backline)",
                    "duo": "2 Elite Foes (High individual HP/DEF)",
                }.get(node.encounter_style, "Frontier Skirmish")
                extra = f"\nEncounter: {enc_hint}"
                if hit in self._reachable_ids:
                    extra += (
                        "\nClick to march here (uses 1 Banked Turn)"
                        if self._can_spend_turn
                        else (
                            "\nFinish your pending choice on the right panel first →"
                            if self._has_pending_choice
                            else "\nBank a Turn through Anki reviews to march here"
                        )
                    )
            elif hit in self._reachable_ids:
                extra = (
                    "\nClick to march here (uses 1 Banked Turn)"
                    if self._can_spend_turn
                    else (
                        "\nFinish your pending choice on the right panel first →"
                        if self._has_pending_choice
                        else "\nBank a Turn through Anki reviews to march here"
                    )
                )
            tip_body = _html.escape(f"{kind_desc}{extra}").replace("\n", "<br>")
            tip_html = (
                "<div style='width:270px; color:#E2E8F0; font-size:11px; line-height:1.35;'>"
                f"<b style='color:#F6C85F;'>{_html.escape(node.title)}</b><br>{tip_body}</div>"
            )
            QToolTip.showText(event.globalPosition().toPoint(), tip_html, self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit_test(event.position())
            if self._has_pending_choice and self._on_blocked_click is not None:
                self._on_blocked_click()
                event.accept()
                return
            if self._on_node_clicked is not None and hit is not None and hit in self._reachable_ids and self._can_spend_turn:
                self._on_node_clicked(hit)
                event.accept()
                return
        super().mousePressEvent(event)

    def _build_curved_trail(self, src: QPointF, dst: QPointF, edge_key: str) -> QPainterPath:
        """Build an organic curved Bézier cartographer trail between two vertical map nodes."""
        path = QPainterPath(src)
        dy = dst.y() - src.y()
        dx = dst.x() - src.x()
        digest = hashlib.sha256(edge_key.encode("utf-8")).digest()
        bend = ((digest[0] / 255.0) - 0.5) * 34.0
        c1 = QPointF(src.x() + dx * 0.22 + bend, src.y() + dy * 0.36)
        c2 = QPointF(dst.x() - dx * 0.22 - bend * 0.65, src.y() + dy * 0.66)
        path.cubicTo(c1, c2, dst)
        return path

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            rect = QRectF(0.0, 0.0, self.width(), self.height())

            biome = get_biome_for_region(
                self._continent_num,
                self._region.region_index if self._region else 0,
            )

            # 1. Painted biome backdrop (tiled/scaled smoothly with dark cartographer vignette)
            bg_pix = load_pixmap("biomes", biome.biome_id, max(100, self.width()), max(100, self.height()))
            if not bg_pix.isNull():
                painter.drawPixmap(0, 0, bg_pix)
                painter.fillRect(rect, QColor(12, 15, 22, 118))
            else:
                painter.fillRect(rect, QColor(biome.bg_tint_hex))

            # Subtle antique cartographer latitude lines & double gilded border
            lat_pen = QPen(QColor(229, 185, 76, 22), 1.0, Qt.PenStyle.DotLine)
            painter.setPen(lat_pen)
            for y in range(110, self.height() - 60, 86):
                painter.drawLine(14, y, self.width() - 14, y)

            painter.setPen(QPen(QColor(229, 185, 76, 65), 1.5))
            painter.drawRect(rect.adjusted(2.0, 2.0, -2.0, -2.0))

            if self._region is None:
                return

            # 2. Draw curved illustrated cartographer trails (roadbed shadow + stitched trail + amber glow)
            current_id = self._region.current_node_id
            for nid, node in self._region.nodes.items():
                src = self._node_centers.get(nid)
                if src is None:
                    continue
                for target_id in node.next_ids:
                    dst = self._node_centers.get(target_id)
                    if dst is None:
                        continue
                    target_node = self._region.nodes.get(target_id)
                    trail = self._build_curved_trail(src, dst, f"{nid}->{target_id}")
                    is_active_frontier = nid == current_id and target_id in self._reachable_ids
                    is_cleared_path = node.cleared and (target_node is not None and target_node.cleared)

                    # Dark inked roadbed shadow underneath every trail
                    shadow_pen = QPen(QColor(8, 10, 16, 175), 6.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                    painter.setPen(shadow_pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(trail)

                    if is_active_frontier and not self._has_pending_choice:
                        # Warm glowing amber torch-path!
                        glow_pen = QPen(QColor(246, 200, 95, 75), 10.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                        painter.setPen(glow_pen)
                        painter.drawPath(trail)
                        dash_pen = QPen(QColor("#FFE69B"), 2.8)
                        dash_pen.setDashPattern([6.0, 5.0])
                        dash_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                        painter.setPen(dash_pen)
                        painter.drawPath(trail)
                    elif is_cleared_path:
                        done_pen = QPen(QColor(biome.accent_hex), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                        painter.setPen(done_pen)
                        painter.drawPath(trail)
                    else:
                        # Hand-drawn stitched stone/footprint cartographer dashes
                        stone_pen = QPen(QColor(190, 202, 220, 105), 2.2)
                        stone_pen.setDashPattern([4.0, 6.0])
                        stone_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                        painter.setPen(stone_pen)
                        painter.drawPath(trail)

                    # Subtle midpoint stepping-stone diamond along active/unexplored trails
                    mid = trail.pointAtPercent(0.5)
                    dot_col = QColor("#FFE69B") if is_active_frontier else QColor(175, 188, 206, 95)
                    painter.setBrush(dot_col)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawEllipse(mid, 2.8 if is_active_frontier else 1.8, 2.8 if is_active_frontier else 1.8)

            # 3. Draw painted node medallions
            for nid, node in self._region.nodes.items():
                center = self._node_centers.get(nid)
                if center is None:
                    continue
                self._draw_node(painter, node, center, nid == current_id)

            # 4. Dim map slightly when a right-panel choice is pending so the choice spotlight dominates attention
            if self._has_pending_choice:
                painter.fillRect(rect, QColor(8, 11, 18, 92))
        finally:
            painter.end()

    def _draw_node(self, painter: QPainter, node: MapNode, center: QPointF, is_current: bool) -> None:
        emblem_name, color_hex, _ = NODE_META.get(node.kind, ("node_start", "#CBD5E1", ""))
        is_reachable = node.node_id in self._reachable_ids
        is_hovered = node.node_id == self._hovered_id
        radius = 30.0 if node.kind == "boss" else 18.0

        # Glowing amber halo for reachable frontier nodes (suppressed while choice is pending!)
        if is_reachable and not self._has_pending_choice:
            halo_col = QColor("#F6C85F") if self._can_spend_turn else QColor(246, 200, 95, 95)
            if is_hovered and self._can_spend_turn:
                halo_col = QColor("#FFF0B3")
            halo_r = radius + (7.0 if is_hovered else 4.5)
            painter.setPen(QPen(halo_col, 2.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, halo_r, halo_r)

        circ_rect = QRectF(center.x() - radius, center.y() - radius, radius * 2.0, radius * 2.0)
        clip = QPainterPath()
        clip.addEllipse(circ_rect)

        painter.save()
        painter.setClipPath(clip)
        if node.kind == "boss" and self._region is not None:
            pix = load_pixmap("bosses", self._region.biome_id, int(radius * 2), int(radius * 2))
        else:
            pix = load_pixmap("emblems", emblem_name, int(radius * 2), int(radius * 2))
        painter.drawPixmap(int(circ_rect.x()), int(circ_rect.y()), pix)

        if not is_reachable and not is_current and not node.cleared and node.kind != "boss":
            painter.fillRect(circ_rect, QColor(12, 15, 22, 115))
        elif node.cleared and not is_current:
            painter.fillRect(circ_rect, QColor(20, 48, 30, 125))
        painter.restore()

        if is_current:
            rim = QColor("#FFE082")
            rim_w = 3.0
        elif node.cleared:
            rim = QColor("#6BBF7A")
            rim_w = 2.0
        elif is_reachable or node.kind == "boss":
            rim = QColor(color_hex)
            rim_w = 2.5
        else:
            rim = QColor(148, 163, 184, 125)
            rim_w = 1.5
        painter.setPen(QPen(rim, rim_w))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)

        if node.cleared and not is_current:
            f = QFont("Segoe UI", 11)
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(QColor("#A7F3D0"))
            painter.drawText(circ_rect, Qt.AlignmentFlag.AlignCenter, "✓")

        # Current party position indicator badge
        if is_current:
            tag_rect = QRectF(center.x() - 28, center.y() + radius + 4, 56, 15)
            tp = QPainterPath()
            tp.addRoundedRect(tag_rect, 4.0, 4.0)
            painter.fillPath(tp, QColor(44, 34, 16, 235))
            painter.setPen(QPen(QColor("#F6C85F"), 1.0))
            painter.drawPath(tp)
            cf = QFont("Segoe UI", 7)
            cf.setBold(True)
            painter.setFont(cf)
            painter.setPen(QColor("#FFE8A3"))
            painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, "YOU")

        # Micro-label pill ONLY under currently reachable non-boss frontier nodes
        if is_reachable and node.kind != "boss":
            if node.kind == "skirmish" and node.encounter_style:
                short_kind = {
                    "swarm": "Swarm ×5",
                    "pack": "Pack ×3",
                    "duo": "Duo ×2",
                }.get(node.encounter_style, "Skirmish")
            else:
                short_kind = {
                    "outpost": "Outpost",
                    "skirmish": "Skirmish",
                    "shrine": "Shrine",
                    "convoy": "Convoy",
                }.get(node.kind, node.kind.title())
            pill_w = 68.0 if len(short_kind) > 7 else 60.0
            pill_rect = QRectF(center.x() - pill_w / 2.0, center.y() + radius + 5, pill_w, 16)
            pp = QPainterPath()
            pp.addRoundedRect(pill_rect, 4.0, 4.0)
            painter.fillPath(pp, QColor(14, 17, 25, 228))
            painter.setPen(QPen(QColor(color_hex), 1.1))
            painter.drawPath(pp)
            lf = QFont("Segoe UI", 7)
            lf.setBold(True)
            painter.setFont(lf)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, short_kind)

        # Boss summit banner: qualitative skull tier ONLY (zero outcome/HP spoilers!)
        if node.kind == "boss" and not node.cleared and self._region is not None:
            skulls = _qualitative_skulls(self._continent_num, self._region.region_index)
            label = f"{skulls}  {self._region.boss_name}"
            pill_rect = QRectF(center.x() - 92, center.y() + radius + 6, 184, 18)
            pp = QPainterPath()
            pp.addRoundedRect(pill_rect, 5.0, 5.0)
            painter.fillPath(pp, QColor(24, 18, 16, 235))
            painter.setPen(QPen(QColor("#F6C85F"), 1.2))
            painter.drawPath(pp)
            tf = QFont("Segoe UI", 8)
            tf.setBold(True)
            painter.setFont(tf)
            painter.setPen(QColor("#FFE8A3"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, label)
