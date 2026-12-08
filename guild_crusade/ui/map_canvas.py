"""Custom QPainter interactive branching Region Map canvas for Guild Crusade."""

from __future__ import annotations

import math
from typing import Callable, Optional

from aqt.qt import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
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

NODE_META: dict[str, tuple[str, str, str]] = {
    "start": ("★", "#94A3B8", "Expedition Trailhead"),
    "outpost": ("⛺", "#E5C07B", "Outpost Shop — Buy Expedition Relics"),
    "skirmish": ("⚔", "#E06C75", "Frontier Skirmish — Loot + Relic Draft"),
    "shrine": ("✦", "#B07CE8", "Ancient Shrine — 2-Choice Narrative Event"),
    "convoy": ("◈", "#56B6C2", "Supply Convoy — Choose Resource Crate"),
    "boss": ("♛", "#F6C85F", "Region Citadel Boss — Persistent-HP Siege"),
}


class RegionMapCanvas(QWidget):
    """Interactive 10-column branching atlas rendered natively with QPainter."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_node_clicked: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._region: Optional[RegionMap] = None
        self._continent_num: int = 1
        self._reachable_ids: set[str] = set()
        self._can_spend_turn: bool = False
        self._hovered_id: Optional[str] = None
        self._on_node_clicked = on_node_clicked
        self._node_centers: dict[str, QPointF] = {}

        self.setMinimumSize(520, 260)
        self.setMouseTracking(True)

    def set_region(
        self,
        region: RegionMap,
        continent_num: int,
        can_spend_turn: bool,
    ) -> None:
        self._region = region
        self._continent_num = continent_num
        self._can_spend_turn = can_spend_turn
        self._reachable_ids = {n.node_id for n in get_reachable_nodes(region)}
        self._recompute_layout()
        self.update()

    def resizeEvent(self, event: object) -> None:
        self._recompute_layout()
        super().resizeEvent(event)  # type: ignore[arg-type]

    def _recompute_layout(self) -> None:
        self._node_centers.clear()
        if self._region is None:
            return
        pad_x = 40.0
        pad_y = 44.0
        usable_w = max(120.0, self.width() - 2.0 * pad_x)
        usable_h = max(100.0, self.height() - 2.0 * pad_y)
        step_x = usable_w / max(1, REGION_COLUMNS - 1)
        step_y = usable_h / max(1, REGION_ROWS - 1)

        for nid, node in self._region.nodes.items():
            cx = pad_x + node.col * step_x
            cy = pad_y + node.row * step_y
            self._node_centers[nid] = QPointF(cx, cy)

    def _hit_test(self, pos: QPointF) -> Optional[str]:
        best_id: Optional[str] = None
        best_dist = 22.0
        for nid, center in self._node_centers.items():
            dist = math.hypot(pos.x() - center.x(), pos.y() - center.y())
            if dist <= best_dist:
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
            _, _, kind_desc = NODE_META.get(node.kind, ("•", "#CBD5E1", node.kind))
            extra = ""
            if node.kind == "boss":
                extra = f"\nHP: {node.boss_hp}/{node.boss_max_hp}"
            elif hit in self._reachable_ids:
                extra = "\nClick to march here (uses 1 Banked Turn)" if self._can_spend_turn else "\nBank a turn (review cards) to march here"
            QToolTip.showText(event.globalPosition().toPoint(), f"{node.title}\n{kind_desc}{extra}", self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._on_node_clicked is not None:
            hit = self._hit_test(event.position())
            if hit is not None and hit in self._reachable_ids and self._can_spend_turn:
                self._on_node_clicked(hit)
                event.accept()
                return
        super().mousePressEvent(event)

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = QRectF(0.0, 0.0, self.width(), self.height())

            biome = get_biome_for_region(
                self._continent_num,
                self._region.region_index if self._region else 0,
            )
            painter.fillRect(rect, QColor(biome.bg_tint_hex))

            # Subtle atlas grid lines
            grid_pen = QPen(QColor(255, 255, 255, 14), 1.0)
            painter.setPen(grid_pen)
            for x in range(40, self.width(), 56):
                painter.drawLine(x, 0, x, self.height())
            for y in range(36, self.height(), 56):
                painter.drawLine(0, y, self.width(), y)

            if self._region is None:
                return

            # 1. Draw route edges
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
                    is_active_frontier = (nid == current_id and target_id in self._reachable_ids)
                    is_cleared_path = node.cleared and (target_node is not None and target_node.cleared)

                    if is_active_frontier:
                        pen = QPen(QColor("#F6C85F"), 2.4, Qt.PenStyle.DashLine)
                    elif is_cleared_path:
                        pen = QPen(QColor(biome.accent_hex), 2.2)
                    else:
                        pen = QPen(QColor(148, 163, 184, 65), 1.4)
                    painter.setPen(pen)
                    painter.drawLine(src, dst)

            # 2. Draw nodes
            for nid, node in self._region.nodes.items():
                center = self._node_centers.get(nid)
                if center is None:
                    continue
                self._draw_node(painter, node, center, nid == current_id)
        finally:
            painter.end()

    def _draw_node(self, painter: QPainter, node: MapNode, center: QPointF, is_current: bool) -> None:
        icon, color_hex, _ = NODE_META.get(node.kind, ("•", "#CBD5E1", ""))
        is_reachable = node.node_id in self._reachable_ids
        is_hovered = node.node_id == self._hovered_id
        radius = 18.0 if node.kind == "boss" else 14.0

        # Outer halo for reachable frontier nodes
        if is_reachable:
            halo_col = QColor("#F6C85F") if self._can_spend_turn else QColor(246, 200, 95, 90)
            if is_hovered and self._can_spend_turn:
                halo_col = QColor("#FFE89E")
            halo_r = radius + (6.0 if is_hovered else 4.0)
            painter.setPen(QPen(halo_col, 2.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, halo_r, halo_r)

        # Node fill & border
        base_col = QColor(color_hex)
        if node.cleared:
            fill = QColor(34, 46, 38)
            border = QColor("#6BBF7A")
        elif is_current:
            fill = QColor(44, 38, 22)
            border = QColor("#F6C85F")
        elif is_reachable:
            fill = QColor(30, 34, 46)
            border = base_col
        else:
            fill = QColor(20, 23, 30, 210)
            border = QColor(120, 132, 150, 110)

        painter.setBrush(fill)
        painter.setPen(QPen(border, 2.0 if (is_current or is_reachable) else 1.2))
        painter.drawEllipse(center, radius, radius)

        # Glyph
        font = QFont("Segoe UI Symbol", 11 if node.kind == "boss" else 9)
        font.setBold(True)
        painter.setFont(font)
        text_col = QColor("#6BBF7A") if node.cleared else (base_col if (is_reachable or is_current) else QColor(150, 160, 175, 160))
        painter.setPen(text_col)
        box = QRectF(center.x() - radius, center.y() - radius, radius * 2.0, radius * 2.0)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, "✓" if (node.cleared and not is_current) else icon)

        # Boss HP bar beneath boss node
        if node.kind == "boss" and node.boss_max_hp > 0 and not node.cleared:
            bw = 46.0
            bh = 5.0
            bx = center.x() - bw / 2.0
            by = center.y() + radius + 5.0
            painter.fillRect(QRectF(bx, by, bw, bh), QColor(20, 20, 24, 210))
            hp_frac = max(0.0, min(1.0, node.boss_hp / node.boss_max_hp))
            painter.fillRect(QRectF(bx, by, bw * hp_frac, bh), QColor("#E06C75"))
