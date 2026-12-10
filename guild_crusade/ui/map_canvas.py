"""Tilt-Shift Tabletop Diorama Expedition Map with winding trails & 3-Hero Miniature Formation."""

from __future__ import annotations

import hashlib
import math
from typing import Callable, Optional

from aqt.qt import (
    QColor,
    QElapsedTimer,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPointF,
    QRadialGradient,
    QRectF,
    Qt,
    QTimer,
    QToolTip,
    QWidget,
)

from ..engine.content import GUILD_CLASSES, build_rich_tooltip_html, get_biome_for_region
from ..engine.models import MapNode, RegionMap
from ..engine.world import REGION_COLUMNS, REGION_ROWS, get_reachable_nodes
from .assets import load_pixmap

NODE_META: dict[str, tuple[str, str, str]] = {
    "start": ("node_start", "#94A3B8", "Expedition Trailhead"),
    "outpost": ("node_outpost", "#E7C87B", "Frontier Outpost — Up to 3 purchases & 38% Squad HP Campfire Rest"),
    "skirmish": ("skirmish_pack", "#E06C75", "Frontier Skirmish — Live Auto-Battle + Battlefield Spoils"),
    "shrine": ("node_shrine", "#C084FC", "Ancient Shrine — 2 variable choices (rare Relic Crate or Heirloom chance)"),
    "convoy": ("node_convoy", "#56D4E0", "Supply Convoy — 1 guaranteed Healing/Siege crate + 2 variable crates"),
    "cavern": ("node_cavern", "#56D4E0", "Forgotten Cavern — Safe crystal excavation or Deep Chasm ambush for 2× Rare+ Relics"),
    "ruins": ("node_ruins", "#E5C07B", "Abandoned Town — Scavenge Ruined Armory, Apothecary, or Mayor's Vault (chase loot)"),
    "elite": ("node_elite", "#FF5A67", "Cursed Arena — Tough Champion Trial for 1.55× spoils, 2× Rare+ Relics & high Pity"),
    "boss": ("node_boss", "#F6C85F", "Region Citadel Boss — Live Showdown Battle"),
}

SKIRMISH_NODE_META: dict[str, tuple[str, str, str, str, str]] = {
    # style -> (emblem_id, accent_hex, short_label, corner_pip, tooltip_desc)
    "pack": (
        "skirmish_pack",
        "#E06C75",
        "Pack ×3",
        "×3",
        "3-Enemy Pack — Mixed frontline & backline raiders",
    ),
    "swarm": (
        "skirmish_swarm",
        "#FF8A4C",
        "Swarm ×5",
        "×5",
        "5-Enemy Swarm — Bonus spoils & AoE value",
    ),
    "duo": (
        "skirmish_duo",
        "#F6C85F",
        "Duo ×2",
        "×2",
        "Elite Duo — 2 heavy foes with bonus spoils & Relic odds",
    ),
}

SHRINE_NODE_META: dict[str, tuple[str, str, str, str, str]] = {
    # shrine_event_id -> (emblem_id, accent_hex, short_label, corner_pip, affinity_summary)
    "sunken_archive": (
        "shrine_sunken_archive",
        "#56D4E0",
        "Archive",
        "✦",
        "Higher odds of Insight/Economy & Skill Burst (variable rewards)",
    ),
    "wandering_smith": (
        "shrine_wandering_smith",
        "#6BBF7A",
        "Siege-Smith",
        "♥",
        "Higher odds of Healing, Boss Ward & ATK/Crit (variable rewards)",
    ),
    "obsidian_obelisk": (
        "shrine_obsidian_obelisk",
        "#C084FC",
        "Obelisk",
        "★",
        "Higher odds of Rare Relics, Skill Burst & Loot (variable rewards)",
    ),
    "merchant_caravan": (
        "shrine_merchant_caravan",
        "#F6C85F",
        "Relic Cart",
        "◈",
        "Higher odds of Healing, Rare Relics & Coin (variable rewards)",
    ),
    "watchtower_cache": (
        "shrine_watchtower_cache",
        "#E7C87B",
        "Watchtower",
        "⚔",
        "Higher odds of Boss Ward & Shield/Defense (variable rewards)",
    ),
    "echoing_vault": (
        "shrine_echoing_vault",
        "#D4A853",
        "Vault",
        "♥",
        "Higher odds of Healing, Boss Ward & Shield (variable rewards)",
    ),
}


def _clamp01(v: float) -> float:
    return 0.0 if v <= 0.0 else (1.0 if v >= 1.0 else v)


def _ease_in_out_cubic(t: float) -> float:
    t = _clamp01(t)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def _winding_jitter(seed_key: str) -> tuple[float, float]:
    """Deterministic wide cartographer jitter for organic tabletop board paths."""
    digest = hashlib.sha256(seed_key.encode("utf-8")).digest()
    jx = ((digest[0] / 255.0) - 0.5) * 64.0
    jy = ((digest[1] / 255.0) - 0.5) * 28.0
    return jx, jy


def _qualitative_skulls(continent_num: int, region_index: int) -> str:
    tier = min(5, max(1, continent_num + (1 if region_index >= 3 else 0)))
    return "☠" * tier


def _resolve_node_visuals(node: MapNode) -> tuple[str, str, str, str, str]:
    """Return (emblem_name, accent_hex, short_label, corner_pip, extra_detail) for any MapNode."""
    if node.kind == "skirmish":
        style = node.encounter_style if node.encounter_style in SKIRMISH_NODE_META else "pack"
        return SKIRMISH_NODE_META[style]
    if node.kind == "shrine":
        seid = getattr(node, "shrine_event_id", "") or ""
        if seid in SHRINE_NODE_META:
            return SHRINE_NODE_META[seid]
        return ("node_shrine", "#C084FC", "Shrine", "✦", "Ancient Shrine — 2-Choice Dilemma")
    emblem, accent, desc = NODE_META.get(node.kind, ("node_start", "#CBD5E1", node.kind))
    short = {
        "outpost": "Outpost",
        "convoy": "Convoy",
        "cavern": "Cavern",
        "ruins": "Ruins",
        "elite": "Arena",
        "start": "Trailhead",
        "boss": "Boss",
    }.get(node.kind, node.kind.title())
    pip = {"outpost": "⛺", "convoy": "📦", "cavern": "◈", "ruins": "🏛", "elite": "⚔"}.get(node.kind, "")
    return (emblem, accent, short, pip, desc)


class RegionMapCanvas(QWidget):
    """Scrollable Tilt-Shift Tabletop Diorama Region Map with winding trails & animated 3-Hero Miniature."""

    MARCH_MS: int = 650
    ARRIVE_MS: int = 350

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_node_clicked: Optional[Callable[[str], None]] = None,
        on_blocked_click: Optional[Callable[[], None]] = None,
        on_camera_follow: Optional[Callable[[int], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._region: Optional[RegionMap] = None
        self._continent_num: int = 1
        self._party_ids: list[str] = ["vanguard", "archivist", "cartographer"]
        self._reachable_ids: set[str] = set()
        self._can_spend_turn: bool = False
        self._has_pending_choice: bool = False
        self._hovered_id: Optional[str] = None
        self._on_node_clicked = on_node_clicked
        self._on_blocked_click = on_blocked_click
        self._on_camera_follow = on_camera_follow
        self._node_centers: dict[str, QPointF] = {}

        # Dynamic Viewport Tilt-Shift focal window (synced from parent QScrollArea)
        self._viewport_top_y: int = 0
        self._viewport_h: int = 560

        # Cached sharp + soft-focus tilt-shift biome backdrop pixmaps
        self._bg_cache_key: Optional[tuple[str, int, int]] = None
        self._bg_sharp: Optional[QPixmap] = None
        self._bg_soft: Optional[QPixmap] = None

        # Ambient breathing clock + Active Tabletop Hop March & Arrival Transition
        self._phase_tick: float = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(40)
        self._ambient_timer.timeout.connect(self._on_ambient_tick)

        self._anim_phase: str = "idle"  # "idle" | "march" | "arrive"
        self._anim_src_id: str = ""
        self._anim_dst_id: str = ""
        self._anim_trail: Optional[QPainterPath] = None
        self._anim_elapsed = QElapsedTimer()
        self._anim_pos: Optional[QPointF] = None
        self._anim_hop_lift: float = 0.0
        self._anim_progress: float = 0.0
        self._anim_arrive_p: float = 0.0
        self._anim_dust_puffs: list[tuple[QPointF, float]] = []  # (pos, spawn_ms)
        self._anim_last_step_idx: int = 0
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._on_anim_tick)

        self.setMinimumSize(490, 1120)
        self.setMouseTracking(True)

    @property
    def is_marching(self) -> bool:
        return self._anim_phase != "idle"

    def stop_animations(self) -> None:
        self._ambient_timer.stop()
        self._anim_timer.stop()
        self._anim_phase = "idle"
        self._anim_pos = None
        self._anim_hop_lift = 0.0
        self._anim_dust_puffs.clear()

    def showEvent(self, event: object) -> None:
        super().showEvent(event)  # type: ignore[arg-type]
        if not self._ambient_timer.isActive():
            self._ambient_timer.start()

    def hideEvent(self, event: object) -> None:
        self._ambient_timer.stop()
        super().hideEvent(event)  # type: ignore[arg-type]

    def set_viewport_window(self, top_y: int, view_h: int) -> None:
        """Sync visible scroll window so Dynamic Viewport Tilt-Shift tracks the player's gaze."""
        new_top = max(0, int(top_y))
        new_h = max(180, int(view_h))
        if new_top != self._viewport_top_y or new_h != self._viewport_h:
            self._viewport_top_y = new_top
            self._viewport_h = new_h
            self.update()

    def set_region(
        self,
        region: RegionMap,
        continent_num: int,
        can_spend_turn: bool,
        has_pending_choice: bool = False,
        party_ids: Optional[list[str]] = None,
    ) -> None:
        self._region = region
        self._continent_num = continent_num
        self._can_spend_turn = can_spend_turn
        self._has_pending_choice = has_pending_choice
        if party_ids:
            self._party_ids = [cid for cid in party_ids[:3] if cid in GUILD_CLASSES] or ["vanguard"]
        self._reachable_ids = {n.node_id for n in get_reachable_nodes(region)}
        # Reset any interrupted animation cleanly on full state refresh
        if self._anim_phase != "idle":
            self._anim_timer.stop()
            self._anim_phase = "idle"
            self._anim_pos = None
            self._anim_hop_lift = 0.0
            self._anim_dust_puffs.clear()
        self._recompute_layout()
        if self.isVisible() and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        self.update()

    def get_current_focus_y(self) -> int:
        """Return vertical pixel coordinate of the party's active frontier for auto-scrolling."""
        if self._region is None:
            return self.height()
        cur = self._node_centers.get(self._region.current_node_id)
        if cur is None:
            return self.height()
        return max(0, int(cur.y() - 95))

    def resizeEvent(self, event: object) -> None:
        self._bg_cache_key = None
        self._recompute_layout()
        super().resizeEvent(event)  # type: ignore[arg-type]

    def _on_ambient_tick(self) -> None:
        self._phase_tick += 0.09
        if self._anim_phase == "idle":
            self.update()

    def _focal_factor(self, y: float) -> float:
        """Return 1.0 inside the central tilt-shift focal band, tapering smoothly to 0.0 at top/bottom."""
        vh = max(200.0, float(self._viewport_h))
        rel = (y - float(self._viewport_top_y)) / vh
        # Crisp focal band spans 22% .. 78% of the visible viewport height
        if 0.22 <= rel <= 0.78:
            return 1.0
        if rel < 0.22:
            return _clamp01((rel + 0.08) / 0.30)
        return _clamp01((1.08 - rel) / 0.30)

    def _node_scale_at(self, y: float) -> float:
        """Subtle miniature diorama perspective compression outside the focal band."""
        focal = self._focal_factor(y)
        return 0.86 + 0.14 * focal

    def _recompute_layout(self) -> None:
        self._node_centers.clear()
        if self._region is None:
            return
        w = float(max(360, self.width()))
        h = float(max(700, self.height()))
        pad_x = 78.0
        pad_top = 86.0
        pad_bottom = 86.0
        usable_w = max(180.0, w - 2.0 * pad_x)
        usable_h = max(400.0, h - pad_top - pad_bottom)
        step_x = usable_w / max(1, REGION_ROWS - 1)
        step_y = usable_h / max(1, REGION_COLUMNS - 1)

        # Region-level gentle S-river drift so the whole board meanders like a real overland map
        reg_digest = hashlib.sha256(
            f"{self._continent_num}:{self._region.region_index}:{self._region.boss_name}".encode("utf-8")
        ).digest()
        drift_phase = (reg_digest[0] / 255.0) * math.tau

        # First compute raw positions per column so we can enforce collision-free horizontal spacing
        by_col: dict[int, list[tuple[int, str, float, float]]] = {}
        for nid, node in self._region.nodes.items():
            base_y = (h - pad_bottom) - node.col * step_y
            if node.kind in ("start", "boss"):
                cx = w / 2.0
                cy = base_y
                self._node_centers[nid] = QPointF(cx, cy)
            else:
                sway = math.sin(node.col * 0.82 + drift_phase) * 26.0
                jx, jy = _winding_jitter(f"{self._continent_num}:{self._region.region_index}:{nid}")
                base_x = pad_x + node.row * step_x + sway + jx
                cx = max(62.0, min(w - 62.0, base_x))
                cy = max(pad_top + 48.0, min(h - pad_bottom - 48.0, base_y + jy))
                by_col.setdefault(node.col, []).append((node.row, nid, cx, cy))

        # Enforce minimum horizontal separation between sibling nodes in the same row
        min_gap = 92.0
        for _col, entries in by_col.items():
            entries.sort(key=lambda item: item[0])
            xs = [e[2] for e in entries]
            for i in range(1, len(xs)):
                if xs[i] - xs[i - 1] < min_gap:
                    xs[i] = min(w - 58.0, xs[i - 1] + min_gap)
            for i in range(len(xs) - 2, -1, -1):
                if xs[i + 1] - xs[i] < min_gap:
                    xs[i] = max(58.0, xs[i + 1] - min_gap)
            for idx, (_row, nid, _old_x, cy) in enumerate(entries):
                self._node_centers[nid] = QPointF(xs[idx], cy)

    def _hit_test(self, pos: QPointF) -> Optional[str]:
        best_id: Optional[str] = None
        best_dist = 46.0
        for nid, center in self._node_centers.items():
            if self._region is None or nid not in self._region.nodes:
                continue
            node = self._region.nodes[nid]
            sc = self._node_scale_at(center.y())
            radius_lim = (44.0 if node.kind == "boss" else 31.0) * sc
            # Account for slight upward medallion lift above plinth
            dist = math.hypot(pos.x() - center.x(), pos.y() - (center.y() - 5.0 * sc))
            if dist <= radius_lim and dist < best_dist:
                best_dist = dist
                best_id = nid
        return best_id

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._anim_phase != "idle":
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            QToolTip.hideText()
            return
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
            _emblem, node_accent, _short, _pip, extra_detail = _resolve_node_visuals(node)
            _, _, kind_desc = NODE_META.get(node.kind, ("node_start", "#CBD5E1", node.kind))
            bullets: list[tuple[str, str]] = []
            footer = ""
            if node.kind == "boss":
                biome = get_biome_for_region(self._continent_num, self._region.region_index)
                skulls = _qualitative_skulls(self._continent_num, self._region.region_index)
                fmt_lbl = {
                    "solo": "Solo Titan",
                    "escorts": "Boss + 2 Escorts",
                    "twins": "Twin Bosses",
                }.get(self._region.boss_encounter_type, "Solo Titan")
                bullets.append(("Format:", fmt_lbl))
                bullets.append(("Boss Trait:", f"{biome.boss_trait_name} — {biome.boss_trait_desc}"))
                bullets.append(("Threat Tier:", skulls))
            elif node.kind == "skirmish":
                bullets.append(("Encounter:", extra_detail))
            elif node.kind == "shrine":
                bullets.append(("Shrine Affinity:", extra_detail))
            if hit in self._reachable_ids:
                footer = (
                    "Click to march here (uses 1 Banked Turn)."
                    if self._can_spend_turn
                    else (
                        "Finish your pending choice first to unlock the Map."
                        if self._has_pending_choice
                        else "Bank a Turn through Anki reviews to march here."
                    )
                )
            tip_html = build_rich_tooltip_html(
                node.title,
                subtitle=f"{node.kind.upper()} NODE",
                bullets=bullets,
                description=kind_desc,
                footer=footer,
                accent_hex=node_accent,
                width_px=285,
            )
            QToolTip.showText(event.globalPosition().toPoint(), tip_html, self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            # Click-to-skip active tabletop march / arrival impact immediately
            if self._anim_phase != "idle":
                self._finish_march_now()
                event.accept()
                return
            hit = self._hit_test(event.position())
            if self._has_pending_choice and self._on_blocked_click is not None:
                self._on_blocked_click()
                event.accept()
                return
            if self._on_node_clicked is not None and hit is not None and hit in self._reachable_ids and self._can_spend_turn:
                self._start_march_to(hit)
                event.accept()
                return
        super().mousePressEvent(event)

    def _start_march_to(self, target_id: str) -> None:
        if self._region is None:
            return
        src_id = self._region.current_node_id
        src_pt = self._node_centers.get(src_id)
        dst_pt = self._node_centers.get(target_id)
        if src_pt is None or dst_pt is None:
            if self._on_node_clicked is not None:
                self._on_node_clicked(target_id)
            return
        QToolTip.hideText()
        self._hovered_id = None
        self._anim_src_id = src_id
        self._anim_dst_id = target_id
        self._anim_trail = self._build_winding_trail(src_pt, dst_pt, f"{src_id}->{target_id}")
        self._anim_phase = "march"
        self._anim_pos = QPointF(src_pt)
        self._anim_hop_lift = 0.0
        self._anim_progress = 0.0
        self._anim_arrive_p = 0.0
        self._anim_dust_puffs = [(QPointF(src_pt), 0.0)]
        self._anim_last_step_idx = 0
        self._anim_elapsed.start()
        self._anim_timer.start()
        self.update()

    def _on_anim_tick(self) -> None:
        if self._anim_phase == "idle" or self._anim_trail is None:
            self._anim_timer.stop()
            return
        t_ms = float(self._anim_elapsed.elapsed())
        if t_ms < float(self.MARCH_MS):
            self._anim_phase = "march"
            raw_p = _clamp01(t_ms / float(self.MARCH_MS))
            p = _ease_in_out_cubic(raw_p)
            self._anim_progress = p
            pt = self._anim_trail.pointAtPercent(p)
            self._anim_pos = pt
            # 3 crisp tabletop piece-lift hops along the winding curve
            step_float = raw_p * 3.0
            self._anim_hop_lift = abs(math.sin(step_float * math.pi)) * 22.0
            step_idx = int(step_float)
            if step_idx > self._anim_last_step_idx and step_idx <= 2:
                self._anim_last_step_idx = step_idx
                self._anim_dust_puffs.append((QPointF(pt), t_ms))
            if self._on_camera_follow is not None:
                self._on_camera_follow(max(0, int(pt.y() - 95)))
            self.update()
            return

        arrive_ms = t_ms - float(self.MARCH_MS)
        if arrive_ms < float(self.ARRIVE_MS):
            if self._anim_phase != "arrive":
                self._anim_phase = "arrive"
                dst_pt = self._node_centers.get(self._anim_dst_id)
                if dst_pt is not None:
                    self._anim_pos = QPointF(dst_pt)
                    self._anim_dust_puffs.append((QPointF(dst_pt), t_ms))
            self._anim_progress = 1.0
            self._anim_arrive_p = _clamp01(arrive_ms / float(self.ARRIVE_MS))
            # Crisp settle bounce when planting onto target plinth
            self._anim_hop_lift = math.sin(self._anim_arrive_p * math.pi) * 4.0 * (1.0 - self._anim_arrive_p)
            self.update()
            return

        self._finish_march_now()

    def _finish_march_now(self) -> None:
        self._anim_timer.stop()
        target_id = self._anim_dst_id
        self._anim_phase = "idle"
        self._anim_pos = None
        self._anim_hop_lift = 0.0
        self._anim_progress = 0.0
        self._anim_arrive_p = 0.0
        self._anim_dust_puffs.clear()
        self.update()
        cb = self._on_node_clicked
        if cb is not None and target_id:
            QTimer.singleShot(0, lambda tid=target_id, fn=cb: fn(tid))

    def _build_winding_trail(self, src: QPointF, dst: QPointF, edge_key: str) -> QPainterPath:
        """Build a two-curve organic S-bend cartographer trail between two tabletop map nodes."""
        path = QPainterPath(src)
        dx = dst.x() - src.x()
        dy = dst.y() - src.y()
        digest = hashlib.sha256(edge_key.encode("utf-8")).digest()
        bend1 = ((digest[0] / 255.0) - 0.5) * 68.0
        bend2 = -bend1 * (0.65 + (digest[1] / 255.0) * 0.45)
        mid_shift = ((digest[2] / 255.0) - 0.5) * 34.0
        mid = QPointF((src.x() + dst.x()) * 0.5 + mid_shift, (src.y() + dst.y()) * 0.5)

        c1 = QPointF(src.x() + dx * 0.16 + bend1, src.y() + dy * 0.24)
        c2 = QPointF(mid.x() - dx * 0.12 + bend1 * 0.45, src.y() + dy * 0.42)
        path.cubicTo(c1, c2, mid)

        c3 = QPointF(mid.x() + dx * 0.12 + bend2 * 0.45, src.y() + dy * 0.58)
        c4 = QPointF(dst.x() - dx * 0.16 + bend2, src.y() + dy * 0.78)
        path.cubicTo(c3, c4, dst)
        return path

    def _ensure_backdrop_cache(self, biome_id: str) -> None:
        w = max(100, self.width())
        h = max(100, self.height())
        key = (biome_id, w, h)
        if self._bg_cache_key == key and self._bg_sharp is not None and self._bg_soft is not None:
            return
        sharp = load_pixmap("biomes", biome_id, w, h)
        if sharp.isNull():
            self._bg_sharp = None
            self._bg_soft = None
            self._bg_cache_key = key
            return
        # Pure-QPainter tilt-shift optical blur via downscale->upscale smooth pass (100% Qt6 safe)
        small_w = max(16, w // 9)
        small_h = max(16, h // 9)
        soft = sharp.scaled(
            small_w,
            small_h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ).scaled(
            w,
            h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._bg_sharp = sharp
        self._bg_soft = soft
        self._bg_cache_key = key

    def _draw_tilt_shift_backdrop(self, painter: QPainter, rect: QRectF, biome_id: str, fallback_hex: str) -> None:
        self._ensure_backdrop_cache(biome_id)
        if self._bg_sharp is not None:
            painter.drawPixmap(0, 0, self._bg_sharp)
            painter.fillRect(rect, QColor(11, 15, 24, 112))
        else:
            painter.fillRect(rect, QColor(fallback_hex))

        # Subtle tabletop wood/parchment contour lines across the board
        lat_pen = QPen(QColor(212, 168, 83, 20), 1.0, Qt.PenStyle.DotLine)
        painter.setPen(lat_pen)
        for y in range(110, self.height() - 60, 108):
            painter.drawLine(18, y, self.width() - 18, y)

        # Warm diorama studio focal spotlight across the active viewport band
        vh = max(200.0, float(self._viewport_h))
        vy = float(self._viewport_top_y)
        focal_cy = vy + vh * 0.50
        spot = QRadialGradient(self.width() * 0.5, focal_cy, max(self.width(), vh) * 0.55)
        spot.setColorAt(0.0, QColor(231, 200, 123, 26))
        spot.setColorAt(0.60, QColor(231, 200, 123, 8))
        spot.setColorAt(1.0, QColor(8, 11, 18, 52))
        painter.fillRect(rect, spot)

    def _draw_tilt_shift_dof_overlay(self, painter: QPainter) -> None:
        """Paint pure-QPainter soft-focus tilt-shift depth-of-field bands at top & bottom of viewport."""
        w = float(self.width())
        vh = max(200.0, float(self._viewport_h))
        vy = float(self._viewport_top_y)
        band_h = vh * 0.23

        # Top & bottom blurred biome strips with stepped opacity for optical tilt-shift depth-of-field
        if self._bg_soft is not None:
            steps = 6
            for band_idx, is_top in enumerate((True, False)):
                for s in range(steps):
                    frac = (s + 1) / float(steps)  # 0..1 toward outer edge
                    slice_h = band_h / float(steps)
                    if is_top:
                        sy = vy + (steps - 1 - s) * slice_h
                    else:
                        sy = vy + vh - band_h + s * slice_h
                    if sy + slice_h < 0 or sy > self.height():
                        continue
                    painter.save()
                    painter.setOpacity(0.14 + 0.54 * (frac * frac))
                    src_r = QRectF(0.0, sy, w, slice_h)
                    painter.drawPixmap(src_r, self._bg_soft, src_r)
                    painter.restore()

        # Soft dark-slate atmospheric vignette at top and bottom of visible viewport
        top_grad = QLinearGradient(0.0, vy, 0.0, vy + band_h)
        top_grad.setColorAt(0.0, QColor(9, 13, 21, 178))
        top_grad.setColorAt(0.55, QColor(11, 15, 24, 72))
        top_grad.setColorAt(1.0, QColor(11, 15, 24, 0))
        painter.fillRect(QRectF(0.0, vy, w, band_h), top_grad)

        bot_y0 = vy + vh - band_h
        bot_grad = QLinearGradient(0.0, bot_y0, 0.0, vy + vh)
        bot_grad.setColorAt(0.0, QColor(11, 15, 24, 0))
        bot_grad.setColorAt(0.45, QColor(11, 15, 24, 72))
        bot_grad.setColorAt(1.0, QColor(9, 13, 21, 182))
        painter.fillRect(QRectF(0.0, bot_y0, w, band_h), bot_grad)

        # Crisp double Forged-Brass tabletop board frame
        rect = QRectF(0.0, 0.0, self.width(), self.height())
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(212, 168, 83, 72), 1.6))
        painter.drawRect(rect.adjusted(2.0, 2.0, -2.0, -2.0))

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

            # 1. Painted biome tabletop surface + diorama focal spotlight
            self._draw_tilt_shift_backdrop(painter, rect, biome.biome_id, biome.bg_tint_hex)

            if self._region is None:
                return

            # 2. Winding recessed cobblestone tabletop paths
            current_id = self._region.current_node_id
            pulse = 0.5 + 0.5 * math.sin(self._phase_tick * 1.6)
            for nid, node in self._region.nodes.items():
                src = self._node_centers.get(nid)
                if src is None:
                    continue
                for target_id in node.next_ids:
                    dst = self._node_centers.get(target_id)
                    if dst is None:
                        continue
                    target_node = self._region.nodes.get(target_id)
                    trail = self._build_winding_trail(src, dst, f"{nid}->{target_id}")
                    is_active_frontier = nid == current_id and target_id in self._reachable_ids
                    is_marching_edge = (
                        self._anim_phase != "idle"
                        and nid == self._anim_src_id
                        and target_id == self._anim_dst_id
                    )
                    is_cleared_path = node.cleared and (target_node is not None and target_node.cleared)

                    # Recessed dark roadbed trench shadow
                    trench_pen = QPen(QColor(7, 10, 16, 195), 11.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                    painter.setPen(trench_pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(trail)

                    # Cobblestone/dirt roadbed fill
                    bed_col = QColor(56, 46, 28, 200) if (is_active_frontier or is_marching_edge) else QColor(34, 42, 58, 175)
                    bed_pen = QPen(bed_col, 6.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                    painter.setPen(bed_pen)
                    painter.drawPath(trail)

                    if is_marching_edge or (is_active_frontier and not self._has_pending_choice):
                        glow_alpha = int(70 + 48 * pulse) if not is_marching_edge else 145
                        glow_pen = QPen(QColor(231, 200, 123, glow_alpha), 13.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                        painter.setPen(glow_pen)
                        painter.drawPath(trail)
                        dash_pen = QPen(QColor("#FFE8A3"), 2.8)
                        dash_pen.setDashPattern([5.5, 5.5])
                        dash_pen.setDashOffset(-self._phase_tick * 2.2)
                        dash_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                        painter.setPen(dash_pen)
                        painter.drawPath(trail)
                    elif is_cleared_path:
                        done_pen = QPen(QColor("#6BBF7A"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                        painter.setPen(done_pen)
                        painter.drawPath(trail)
                    else:
                        stone_pen = QPen(QColor(175, 190, 212, 110), 2.2)
                        stone_pen.setDashPattern([3.5, 6.5])
                        stone_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                        painter.setPen(stone_pen)
                        painter.drawPath(trail)

                    # Tabletop trail stepping stones / milestones along the winding curve
                    for frac in (0.32, 0.68):
                        mp = trail.pointAtPercent(frac)
                        if is_active_frontier or is_marching_edge:
                            painter.setBrush(QColor("#F6C85F"))
                            painter.setPen(QPen(QColor("#241C0E"), 1.0))
                            painter.drawEllipse(mp, 3.2, 2.3)
                        else:
                            painter.setBrush(QColor(152, 168, 192, 115))
                            painter.setPen(Qt.PenStyle.NoPen)
                            painter.drawEllipse(mp, 2.2, 1.6)

            # Active march glowing golden footprints along the traversed portion of the curve
            if self._anim_phase != "idle" and self._anim_trail is not None and self._anim_progress > 0.04:
                step_cnt = max(2, int(self._anim_progress * 10))
                for i in range(1, step_cnt):
                    fp_t = (i / 10.0)
                    if fp_t < self._anim_progress:
                        fp = self._anim_trail.pointAtPercent(fp_t)
                        age = self._anim_progress - fp_t
                        alpha = int(max(30, min(220, (1.0 - age) * 230)))
                        painter.setBrush(QColor(246, 200, 95, alpha))
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.drawEllipse(fp, 3.4, 2.2)

            # Dust puffs from tabletop piece landings
            if self._anim_dust_puffs:
                now_ms = float(self._anim_elapsed.elapsed())
                for puff_pt, spawn_ms in self._anim_dust_puffs:
                    age_p = _clamp01((now_ms - spawn_ms) / 360.0)
                    if age_p >= 1.0:
                        continue
                    r_x = 12.0 + 26.0 * age_p
                    r_y = r_x * 0.62
                    a_ring = int((1.0 - age_p) * 165)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(QPen(QColor(231, 200, 123, a_ring), 2.0 * (1.0 - age_p * 0.5)))
                    painter.drawEllipse(puff_pt, r_x, r_y)

            # 3. Draw nodes back-to-front (top Y to bottom Y) for authentic tabletop 2.5D overlap!
            ordered_nodes = sorted(
                self._region.nodes.values(),
                key=lambda n: self._node_centers.get(n.node_id, QPointF(0.0, 0.0)).y(),
            )
            party_pos = (
                self._anim_pos
                if (self._anim_phase != "idle" and self._anim_pos is not None)
                else self._node_centers.get(current_id)
            )
            party_drawn = False

            for node in ordered_nodes:
                center = self._node_centers.get(node.node_id)
                if center is None:
                    continue
                # Insert 3-Hero Miniature Formation at proper 2.5D depth order
                if not party_drawn and party_pos is not None and center.y() > party_pos.y() + 6.0:
                    self._draw_party_miniature(painter, party_pos)
                    party_drawn = True
                self._draw_node(painter, node, center, node.node_id == current_id, pulse)

            if not party_drawn and party_pos is not None:
                self._draw_party_miniature(painter, party_pos)

            # 4. Arrival Impact shockwave & vignette engagement burst before opening encounter
            if self._anim_phase == "arrive" and self._anim_dst_id in self._node_centers:
                dst_pt = self._node_centers[self._anim_dst_id]
                dst_node = self._region.nodes.get(self._anim_dst_id)
                _, accent_hex, _, _, _ = _resolve_node_visuals(dst_node) if dst_node else ("", "#F6C85F", "", "", "")
                ap = self._anim_arrive_p
                acc = QColor(accent_hex)
                for ring_i, delay in enumerate((0.0, 0.22)):
                    rp = _clamp01((ap - delay) / max(0.1, 1.0 - delay))
                    if rp <= 0.0:
                        continue
                    rx = 22.0 + 78.0 * rp
                    ry = rx * 0.68
                    ring_c = QColor(acc if ring_i == 0 else QColor("#FFE8A3"))
                    ring_c.setAlpha(int((1.0 - rp) * 215))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(QPen(ring_c, 3.4 * (1.0 - rp * 0.55)))
                    painter.drawEllipse(dst_pt, rx, ry)
                # Subtle radial focus pull toward landed node
                pull = QRadialGradient(dst_pt, max(self.width(), self._viewport_h) * 0.65)
                pull.setColorAt(0.0, QColor(acc.red(), acc.green(), acc.blue(), int(46 * (1.0 - ap))))
                pull.setColorAt(0.45, QColor(10, 14, 22, int(25 * ap)))
                pull.setColorAt(1.0, QColor(6, 9, 15, int(130 * ap)))
                painter.fillRect(rect, pull)

            # 5. Dynamic Viewport Tilt-Shift Depth-of-Field top & bottom bands
            self._draw_tilt_shift_dof_overlay(painter)

            # 6. Dim map slightly when a right-panel choice is pending
            if self._has_pending_choice:
                painter.fillRect(rect, QColor(8, 11, 18, 92))
        finally:
            painter.end()

    def _draw_node(
        self,
        painter: QPainter,
        node: MapNode,
        center: QPointF,
        is_current: bool,
        pulse: float,
    ) -> None:
        emblem_name, color_hex, short_label, corner_pip, _extra = _resolve_node_visuals(node)
        is_reachable = node.node_id in self._reachable_ids
        is_hovered = node.node_id == self._hovered_id and self._anim_phase == "idle"
        is_landing = self._anim_phase == "arrive" and node.node_id == self._anim_dst_id

        sc = self._node_scale_at(center.y())
        base_radius = (40.0 if node.kind == "boss" else 26.0) * sc
        if is_landing:
            flare = math.sin(self._anim_arrive_p * math.pi) * 0.16
            base_radius *= 1.0 + flare

        hover_lift = (4.5 if is_hovered and is_reachable else (2.5 if is_hovered else 0.0)) * sc
        plinth_rx = base_radius * 1.12
        plinth_ry = plinth_rx * 0.64
        plinth_wall = (8.0 if node.kind == "boss" else 6.0) * sc
        plinth_center = QPointF(center.x(), center.y() + 6.0 * sc)

        # 1. Cast angled tabletop drop shadow on the board plane
        sh_rx = plinth_rx * (1.16 if is_hovered else 1.08)
        sh_ry = plinth_ry * (1.16 if is_hovered else 1.08)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(5, 8, 14, 155 if is_hovered else 175))
        painter.drawEllipse(
            QPointF(plinth_center.x() + 5.0 * sc, plinth_center.y() + plinth_wall + 4.0 * sc),
            sh_rx,
            sh_ry,
        )

        # 2. Glowing warm-brass tabletop halo ring around reachable frontier plinths
        if is_reachable and not self._has_pending_choice and self._anim_phase == "idle":
            halo_alpha = int((155 + 85 * pulse) if self._can_spend_turn else 90)
            halo_col = QColor("#FFF0B3" if (is_hovered and self._can_spend_turn) else "#F6C85F")
            halo_col.setAlpha(halo_alpha)
            extra_r = (8.0 if is_hovered else (4.5 + 2.5 * pulse)) * sc
            painter.setPen(QPen(halo_col, 2.8 if is_hovered else 2.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(plinth_center, plinth_rx + extra_r, plinth_ry + extra_r * 0.64)

        # 3. Sculpted 3D Bevelled Elliptical Plinth Base (cylinder wall + top face)
        wall_col = QColor("#4A3A1E") if (node.kind == "boss" or is_current) else (
            QColor("#1E3D2E") if node.cleared else QColor("#20293B")
        )
        top_col = QColor("#2B2316") if (node.kind == "boss" or is_current) else QColor("#182030")
        rim_col = (
            QColor("#FFE082")
            if is_current
            else (
                QColor("#6BBF7A")
                if node.cleared
                else (QColor(color_hex) if (is_reachable or node.kind == "boss" or is_hovered) else QColor("#475569"))
            )
        )

        # Lower cylinder side wall
        painter.setBrush(wall_col)
        painter.setPen(QPen(QColor(10, 14, 22, 210), 1.2))
        painter.drawEllipse(
            QPointF(plinth_center.x(), plinth_center.y() + plinth_wall),
            plinth_rx,
            plinth_ry,
        )
        painter.fillRect(
            QRectF(plinth_center.x() - plinth_rx, plinth_center.y(), plinth_rx * 2.0, plinth_wall),
            wall_col,
        )
        # Upper bevelled plinth surface
        painter.setBrush(top_col)
        painter.setPen(QPen(rim_col, 2.0 if (is_reachable or is_current or node.kind == "boss") else 1.3))
        painter.drawEllipse(plinth_center, plinth_rx, plinth_ry)

        # 4. Standing Upright Painted Medallion (lifted above plinth so it reads as a 3D piece!)
        med_center = QPointF(center.x(), center.y() - (7.0 * sc + hover_lift))
        circ_rect = QRectF(
            med_center.x() - base_radius,
            med_center.y() - base_radius,
            base_radius * 2.0,
            base_radius * 2.0,
        )
        clip = QPainterPath()
        clip.addEllipse(circ_rect)

        painter.save()
        painter.setClipPath(clip)
        px_sz = max(24, int(round(base_radius * 2.0)))
        if node.kind == "boss" and self._region is not None:
            pix = load_pixmap("bosses", self._region.biome_id, px_sz, px_sz)
        else:
            pix = load_pixmap("emblems", emblem_name, px_sz, px_sz)
        painter.drawPixmap(int(round(circ_rect.x())), int(round(circ_rect.y())), pix)

        if not is_reachable and not is_current and not node.cleared and node.kind != "boss":
            painter.fillRect(circ_rect, QColor(11, 15, 24, 92))
        elif node.cleared and not is_current:
            painter.fillRect(circ_rect, QColor(18, 44, 28, 128))
        painter.restore()

        # Sculpted double metallic rim on upright medallion
        rim_w = 3.2 if (is_current or is_landing) else (2.6 if (is_reachable or node.kind == "boss" or is_hovered) else 1.7)
        painter.setPen(QPen(rim_col, rim_w))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(med_center, base_radius, base_radius)
        # Inner subtle warm-brass specular arc
        painter.setPen(QPen(QColor(255, 240, 195, 65 if (is_reachable or node.kind == "boss") else 32), 1.1))
        painter.drawEllipse(med_center, base_radius - 2.0, base_radius - 2.0)

        # Cleared seal checkmark
        if node.cleared and not is_current:
            cf = QFont("Segoe UI", max(8, int(round(12 * sc))))
            cf.setBold(True)
            painter.setFont(cf)
            painter.setPen(QColor("#A7F3D0"))
            painter.drawText(circ_rect, Qt.AlignmentFlag.AlignCenter, "✓")

        # 5. Always-visible crisp sub-type corner pip on Skirmish (×3 / ×5 / ×2) & Shrine nodes
        if not node.cleared and corner_pip and node.kind in ("skirmish", "shrine"):
            pip_w = (22.0 if len(corner_pip) >= 2 else 18.0) * sc
            pip_h = 16.0 * sc
            pip_rect = QRectF(
                med_center.x() + base_radius * 0.44,
                med_center.y() - base_radius * 0.96,
                pip_w,
                pip_h,
            )
            pp = QPainterPath()
            pp.addRoundedRect(pip_rect, 5.0 * sc, 5.0 * sc)
            painter.fillPath(pp, QColor(14, 18, 28, 238))
            painter.setPen(QPen(QColor(color_hex), 1.2))
            painter.drawPath(pp)
            pf = QFont("Segoe UI", max(6, int(round(7 * sc))))
            pf.setBold(True)
            painter.setFont(pf)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(pip_rect, Qt.AlignmentFlag.AlignCenter, corner_pip)

        # 6. Crisp Nameplate Pill below plinth for reachable frontier OR hovered non-boss nodes
        if (is_reachable or is_hovered) and node.kind != "boss" and not is_current:
            pill_w = max(64.0, (len(short_label) * 6.4 + 18.0)) * sc
            pill_h = 17.0 * sc
            pill_rect = QRectF(
                plinth_center.x() - pill_w / 2.0,
                plinth_center.y() + plinth_ry + plinth_wall + 2.0 * sc,
                pill_w,
                pill_h,
            )
            np = QPainterPath()
            np.addRoundedRect(pill_rect, 5.0 * sc, 5.0 * sc)
            painter.fillPath(np, QColor(14, 18, 28, 238))
            painter.setPen(QPen(QColor(color_hex), 1.2))
            painter.drawPath(np)
            lf = QFont("Segoe UI", max(6, int(round(7 * sc))))
            lf.setBold(True)
            painter.setFont(lf)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, short_label)

        # 7. Boss summit banner: qualitative skull tier ONLY (zero outcome/HP spoilers!)
        if node.kind == "boss" and not node.cleared and self._region is not None:
            skulls = _qualitative_skulls(self._continent_num, self._region.region_index)
            label = f"{skulls}  {self._region.boss_name}"
            pill_w = 196.0 * sc
            pill_h = 20.0 * sc
            pill_rect = QRectF(
                plinth_center.x() - pill_w / 2.0,
                plinth_center.y() + plinth_ry + plinth_wall + 3.0 * sc,
                pill_w,
                pill_h,
            )
            bp = QPainterPath()
            bp.addRoundedRect(pill_rect, 6.0 * sc, 6.0 * sc)
            painter.fillPath(bp, QColor(24, 18, 14, 242))
            painter.setPen(QPen(QColor("#F6C85F"), 1.3))
            painter.drawPath(bp)
            tf = QFont("Segoe UI", max(7, int(round(8 * sc))))
            tf.setBold(True)
            painter.setFont(tf)
            painter.setPen(QColor("#FFE8A3"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, label)

    def _draw_party_miniature(self, painter: QPainter, anchor: QPointF) -> None:
        """Render the 3-Hero Miniature Formation as sculpted tabletop standees on a shared brass base."""
        sc = self._node_scale_at(anchor.y())
        idle_bob = math.sin(self._phase_tick * 1.9) * 1.6 * sc if self._anim_phase == "idle" else 0.0
        lift = self._anim_hop_lift * sc
        lift_ratio = _clamp01(self._anim_hop_lift / 22.0)

        # Base anchors slightly below node center so the node plinth peek-through looks natural
        ground_pt = QPointF(anchor.x(), anchor.y() + 10.0 * sc)
        base_pt = QPointF(ground_pt.x(), ground_pt.y() - lift)

        base_rx = 34.0 * sc
        base_ry = 18.0 * sc
        wall_h = 7.5 * sc

        # 1. Dynamic Cast Shadow on the board (shrinks & softens as the tabletop piece hops!)
        sh_scale = 1.0 - 0.24 * lift_ratio
        sh_alpha = int(195 - 90 * lift_ratio)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(4, 6, 12, sh_alpha))
        painter.drawEllipse(
            QPointF(ground_pt.x() + 4.0 * sc, ground_pt.y() + wall_h + 3.0 * sc),
            base_rx * 1.15 * sh_scale,
            base_ry * 1.15 * sh_scale,
        )

        # Warm ambient lantern glow beneath the player's squad base
        aura = QRadialGradient(base_pt, base_rx * 1.65)
        aura.setColorAt(0.0, QColor(246, 200, 95, 82))
        aura.setColorAt(0.65, QColor(212, 168, 83, 28))
        aura.setColorAt(1.0, QColor(212, 168, 83, 0))
        painter.fillRect(
            QRectF(base_pt.x() - base_rx * 1.7, base_pt.y() - base_rx * 1.2, base_rx * 3.4, base_rx * 2.4),
            aura,
        )

        # 2. Shared 3D Bevelled Forged-Brass Squad Pedestal Base
        wall_grad = QLinearGradient(base_pt.x() - base_rx, base_pt.y(), base_pt.x() + base_rx, base_pt.y())
        wall_grad.setColorAt(0.0, QColor("#5C431C"))
        wall_grad.setColorAt(0.35, QColor("#C89B45"))
        wall_grad.setColorAt(0.65, QColor("#8D682B"))
        wall_grad.setColorAt(1.0, QColor("#4A3515"))

        painter.setBrush(wall_grad)
        painter.setPen(QPen(QColor("#241908"), 1.3))
        painter.drawEllipse(QPointF(base_pt.x(), base_pt.y() + wall_h), base_rx, base_ry)
        painter.fillRect(QRectF(base_pt.x() - base_rx, base_pt.y(), base_rx * 2.0, wall_h), wall_grad)

        # Dark velvet felt top of the brass base
        top_grad = QRadialGradient(QPointF(base_pt.x() - 6.0 * sc, base_pt.y() - 4.0 * sc), base_rx)
        top_grad.setColorAt(0.0, QColor("#293349"))
        top_grad.setColorAt(1.0, QColor("#121824"))
        painter.setBrush(top_grad)
        painter.setPen(QPen(QColor("#FFE69B"), 2.2))
        painter.drawEllipse(base_pt, base_rx, base_ry)

        # 3. 3-Hero Miniature Standees arranged in a tight triangular V-formation
        # Back-left companion, Back-right companion, Front-center Lead Hero (drawn last so it overlaps cleanly!)
        party = self._party_ids[:3] or ["vanguard"]
        if len(party) == 1:
            slots = [(party[0], 0.0, -3.0, 34.0, 40.0, True, 0.0)]
        elif len(party) == 2:
            slots = [
                (party[1], -15.0, -9.0, 26.0, 31.0, False, 0.9),
                (party[0], 11.0, -2.0, 32.0, 38.0, True, 0.0),
            ]
        else:
            slots = [
                (party[1], -17.0, -10.0, 26.0, 31.0, False, 1.1),
                (party[2], 17.0, -10.0, 26.0, 31.0, False, 2.2),
                (party[0], 0.0, -1.0, 32.0, 38.0, True, 0.0),
            ]

        for cid, ox, oy, sw, sh, is_lead, phase_off in slots:
            extra_bob = (
                math.sin(self._phase_tick * 2.1 + phase_off) * 1.1 * sc
                if self._anim_phase == "idle"
                else math.sin(self._anim_progress * 9.0 * math.pi + phase_off) * 2.2 * sc
            )
            w_s = sw * sc
            h_s = sh * sc
            foot_x = base_pt.x() + ox * sc
            foot_y = base_pt.y() + oy * sc - idle_bob - extra_bob

            # Miniature Gothic-Arch Sculpted Standee Silhouette
            rect_s = QRectF(foot_x - w_s / 2.0, foot_y - h_s, w_s, h_s)
            arch_r = w_s * 0.48
            standee = QPainterPath()
            standee.moveTo(rect_s.left() + 2.0, rect_s.bottom())
            standee.lineTo(rect_s.left(), rect_s.top() + arch_r)
            standee.arcTo(QRectF(rect_s.left(), rect_s.top(), w_s, arch_r * 2.0), 180.0, -180.0)
            standee.lineTo(rect_s.right() - 2.0, rect_s.bottom())
            standee.closeSubpath()

            # Small dark shadow behind each standee on the felt deck
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(6, 9, 15, 165))
            painter.drawEllipse(QPointF(foot_x + 2.0 * sc, foot_y + 1.0 * sc), w_s * 0.44, 4.5 * sc)

            # Paint Hero portrait clipped cleanly inside the sculpted standee
            painter.save()
            painter.setClipPath(standee)
            hero_pix = load_pixmap("heroes", cid, max(20, int(round(w_s))), max(24, int(round(h_s))))
            painter.drawPixmap(int(round(rect_s.x())), int(round(rect_s.y())), hero_pix)
            # Subtle bottom vignette anchor so standee melts smoothly into brass foot clip
            foot_fade = QLinearGradient(0.0, rect_s.bottom() - h_s * 0.28, 0.0, rect_s.bottom())
            foot_fade.setColorAt(0.0, QColor(14, 18, 28, 0))
            foot_fade.setColorAt(1.0, QColor(14, 18, 28, 170))
            painter.fillRect(rect_s, foot_fade)
            painter.restore()

            # Sculpted Brass Bevel Frame around each miniature standee
            frame_col = QColor("#FFE8A3") if is_lead else QColor("#C9A255")
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#1A1307"), 3.2 if is_lead else 2.4))
            painter.drawPath(standee)
            painter.setPen(QPen(frame_col, 1.9 if is_lead else 1.4))
            painter.drawPath(standee)

            # Tiny brass clamp base anchoring the standee into the squad plinth
            clamp_rect = QRectF(foot_x - w_s * 0.40, foot_y - 3.5 * sc, w_s * 0.80, 5.0 * sc)
            cp = QPainterPath()
            cp.addRoundedRect(clamp_rect, 2.0 * sc, 2.0 * sc)
            painter.fillPath(cp, QColor("#D4A853") if is_lead else QColor("#8D6E33"))

            # Lead Hero Golden Crown Beacon Pip at apex of center standee
            if is_lead:
                crown_y = rect_s.top() - 5.0 * sc
                tri = QPainterPath()
                tri.moveTo(foot_x, crown_y - 5.0 * sc)
                tri.lineTo(foot_x + 4.5 * sc, crown_y + 1.5 * sc)
                tri.lineTo(foot_x - 4.5 * sc, crown_y + 1.5 * sc)
                tri.closeSubpath()
                painter.fillPath(tri, QColor("#FFE8A3"))
                painter.setPen(QPen(QColor("#3A2A0E"), 1.0))
                painter.drawPath(tri)
