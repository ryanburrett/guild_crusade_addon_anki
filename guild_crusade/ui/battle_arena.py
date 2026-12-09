"""Full-Stage High-Juice Qt6 QPainter Multi-Enemy Auto-Battle Arena & Live Action Log.

Features:
- Wide cinematic battlefield with Frontline/Backline 3-Hero formation vs. 1–5 Enemies
  (Solo Bosses, Boss + 2 Escorts, Twin Bosses, 3-Enemy Packs, and 5-Enemy Swarms)
- Class-matched animated projectiles, melee slashes, simultaneous multi-target AoE volleys/shards,
  arcing venom flasks, starfall beams, curved golden heal beams, shield domes & frost waves
- Synchronized impact timing: projectiles travel first, then drain HP bars & burst particles
- Compact scrollable color-coded Action Log with Round headers beneath the battle stage
- Post-battle MVP / Combat Stats summary strip + stay-open screen (manual 'Continue →' & '↻ Replay')
- Adaptive pacing with 1× / 2× / 4× speeds, Pause/Resume, and Skip >>
"""

from __future__ import annotations

import html
import math
import random
from typing import Any, Callable, Optional

from aqt.qt import (
    QColor,
    QFont,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPointF,
    QPushButton,
    QRadialGradient,
    QRectF,
    Qt,
    QTextEdit,
    QTimer,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ..engine.content import (
    ENEMY_ARCHETYPES,
    GUILD_CLASSES,
    RARITY_COLORS,
    build_relic_tooltip_html,
    build_rich_tooltip_html,
)
from .assets import load_pixmap
from .node_effects import DefeatBloodFillOverlay

_FRONTLINE_CLASSES = {"vanguard", "siegebreaker", "sentinel", "astral_warden"}
_MELEE_VFX = {"melee_slash", "shield_slam", "molten_smash", "starfall_slash"}


def _normalize_enemies(snapshot_list: Optional[list[dict[str, Any]]], fallback_enemy: Optional[dict[str, Any]]) -> list[dict[str, Any]]:
    if snapshot_list:
        return [dict(e) for e in snapshot_list]
    if fallback_enemy:
        e = dict(fallback_enemy)
        e.setdefault("enemy_id", "e_0")
        e.setdefault("alive", e.get("hp", 0) > 0)
        e.setdefault("row", "front")
        e.setdefault("portrait_category", "bosses" if e.get("is_boss") else "enemies")
        e.setdefault("portrait_key", e.get("biome_id", "ashen_steppe") if e.get("is_boss") else "raider")
        return [e]
    return []


class _BattleStageCanvas(QWidget):
    """60fps QPainter cinematic multi-enemy battle stage with synchronized multi-target VFX."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(720, 440)
        self.setMouseTracking(True)
        self._rng = random.Random(2026)

        self._biome_id: str = "ashen_steppe"
        self._heroes: list[dict[str, Any]] = []
        self._enemies: list[dict[str, Any]] = []
        self._pending_event: Optional[dict[str, Any]] = None
        self._impact_applied: bool = True

        self._active_actor: str = ""
        self._hit_target: str = ""
        self._hit_targets: list[str] = []
        self._active_target_popups: dict[str, str] = {}
        self._active_vfx: str = ""
        self._active_color: str = "#F6C85F"
        self._active_is_crit: bool = False
        self._active_kind: str = ""
        self._active_skill_name: str = ""
        self._active_skill_tier: str = ""
        self._active_is_awakened: bool = False
        self._anim_progress: float = 1.0
        self._impact_t: float = 0.42

        self._banner_text: str = "Battle Begins!"
        self._banner_color: str = "#F6C85F"
        self._shake_intensity: float = 0.0
        self._flash_alpha: float = 0.0
        self._flash_color: str = "#F6C85F"

        self._particles: list[dict[str, Any]] = []
        self._shockwaves: list[dict[str, Any]] = []
        self._popups: list[dict[str, Any]] = []
        self._skill_callouts: list[dict[str, Any]] = []
        self._hover_targets: list[tuple[QRectF, str]] = []

        # Frosted optical blur state for in-battle Loot Chest & Reward Card reveal
        self._frosted: bool = False
        self._frost_alpha: float = 0.0
        self._blur_cache: Optional[QPixmap] = None
        self._blur_cache_size: tuple[int, int] = (0, 0)

    def set_frosted(self, enabled: bool, immediate: bool = False) -> None:
        self._frosted = bool(enabled)
        self._blur_cache = None
        self._blur_cache_size = (0, 0)
        if not self._frosted:
            self._frost_alpha = 0.0
        elif immediate:
            self._frost_alpha = 1.0
        self.update()

    def set_snapshot(
        self,
        biome_id: str,
        heroes: list[dict[str, Any]],
        enemies: list[dict[str, Any]],
        banner_text: str = "",
        banner_color: str = "#F6C85F",
    ) -> None:
        self._biome_id = biome_id
        self._heroes = [dict(h) for h in heroes]
        self._enemies = [dict(e) for e in enemies]
        self._pending_event = None
        self._impact_applied = True
        self._banner_text = banner_text
        self._banner_color = banner_color
        self._active_actor = ""
        self._hit_target = ""
        self._hit_targets = []
        self._active_target_popups = {}
        self._active_vfx = ""
        self._active_skill_name = ""
        self._active_skill_tier = ""
        self._active_is_awakened = False
        self._anim_progress = 1.0
        self._shake_intensity = 0.0
        self._flash_alpha = 0.0
        self._particles.clear()
        self._shockwaves.clear()
        self._popups.clear()
        self._skill_callouts.clear()
        self._hover_targets.clear()
        self._frosted = False
        self._frost_alpha = 0.0
        self._blur_cache = None
        self._blur_cache_size = (0, 0)
        self.update()

    def set_end_banner(self, text: str, color: str) -> None:
        self._banner_text = text
        self._banner_color = color
        self.update()

    def trigger_event(self, ev: dict[str, Any], immediate: bool = False) -> None:
        # Finish any prior un-applied impact cleanly
        if self._pending_event is not None and not self._impact_applied:
            self._heroes = [dict(h) for h in self._pending_event["heroes"]]
            self._enemies = _normalize_enemies(
                self._pending_event.get("enemies"), self._pending_event.get("enemy")
            )
            self._impact_applied = True

        self._pending_event = ev
        self._active_actor = str(ev.get("actor", ""))
        self._hit_target = str(ev.get("target", ""))
        raw_targets = ev.get("targets")
        if raw_targets:
            self._hit_targets = [str(t) for t in raw_targets if t]
        elif self._hit_target:
            self._hit_targets = [self._hit_target]
        else:
            self._hit_targets = []
        self._active_target_popups = {
            str(k): str(v) for k, v in (ev.get("target_popups") or {}).items()
        }
        self._active_vfx = str(ev.get("vfx", "melee_slash"))
        self._active_color = str(ev.get("color", "#F6C85F"))
        self._active_is_crit = bool(ev.get("is_crit", False))
        self._active_kind = str(ev.get("kind", ""))
        self._active_skill_name = str(ev.get("skill_name", "") or "")
        self._active_skill_tier = str(ev.get("skill_tier", "") or "")
        self._active_is_awakened = bool(ev.get("is_awakened", False))
        self._banner_text = str(ev.get("label", ""))
        self._banner_color = self._active_color

        instant_vfx = self._active_vfx in ("venom_tick", "stun", "boss_shield") or self._active_kind == "enrage"
        self._impact_t = 0.08 if instant_vfx else 0.42

        if immediate:
            self._heroes = [dict(h) for h in ev["heroes"]]
            self._enemies = _normalize_enemies(ev.get("enemies"), ev.get("enemy"))
            self._impact_applied = True
            self._anim_progress = 1.0
            self.update()
            return

        self._heroes = [dict(h) for h in ev.get("pre_heroes", ev["heroes"])]
        self._enemies = _normalize_enemies(
            ev.get("pre_enemies", ev.get("enemies")),
            ev.get("pre_enemy", ev.get("enemy")),
        )
        self._impact_applied = False
        self._anim_progress = 0.0

        # Trigger Caster Surge + Floating Skill Crest Banner whenever an Ultimate / Boss / Enemy Skill fires!
        if self._active_skill_name:
            w_now, h_now = float(max(300, self.width())), float(max(240, self.height()))
            h_pos, e_pos = self._compute_positions(w_now, h_now)
            ax, ay = self._unit_center(self._active_actor, h_pos, e_pos, w_now, h_now)
            is_hero_cast = self._active_actor in h_pos
            tier = self._active_skill_tier or ("awakened" if self._active_is_awakened else ("hero" if is_hero_cast else "enemy"))
            if tier == "awakened":
                s_col = "#FF5A36"
            elif tier == "boss":
                s_col = "#FF5A67"
            elif tier == "hero":
                s_col = "#F6C85F"
            else:
                s_col = self._active_color
            self._skill_callouts.append(
                {
                    "actor": self._active_actor,
                    "x": ax,
                    "y": ay,
                    "skill_name": self._active_skill_name,
                    "tier": tier,
                    "color": s_col,
                    "is_hero": is_hero_cast,
                    "age": 0.0,
                }
            )
            self._shockwaves.append(
                {
                    "x": ax,
                    "y": ay,
                    "r": 22.0,
                    "max_r": 76.0 if tier in ("awakened", "boss") else 62.0,
                    "color": s_col,
                    "age": 0.0,
                }
            )
            self._spawn_particles(
                ax,
                ay,
                s_col,
                count=14 if tier in ("awakened", "boss") else 9,
                shape="spark",
                speed=3.4,
                upward=True,
            )

        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._frosted:
            QToolTip.hideText()
            return
        pos = event.position()
        for rect, tip_html in reversed(self._hover_targets):
            if rect.contains(pos):
                QToolTip.showText(event.globalPosition().toPoint(), tip_html, self)
                return
        QToolTip.hideText()

    def leaveEvent(self, event: object) -> None:
        QToolTip.hideText()
        super().leaveEvent(event)  # type: ignore[arg-type]

    def _compute_positions(
        self, w: float, h: float
    ) -> tuple[dict[str, tuple[float, float]], dict[str, tuple[float, float, float]]]:
        """Compute hero centers and enemy (cx, cy, portrait_size) for 1–5 enemies."""
        hero_pos: dict[str, tuple[float, float]] = {}
        top_margin = 56.0
        usable_h = max(180.0, h - 72.0)
        n_h = max(1, len(self._heroes))
        slot_h = usable_h / n_h
        for idx, hero in enumerate(self._heroes):
            cid = hero["class_id"]
            is_front = cid in _FRONTLINE_CLASSES
            cx = w * (0.21 if is_front else 0.11)
            cy = top_margin + idx * slot_h + slot_h * 0.48
            hero_pos[cid] = (cx, cy)

        # Right-Side 1–5 Enemy Formation
        enemy_pos: dict[str, tuple[float, float, float]] = {}
        n_e = len(self._enemies)
        if n_e == 1:
            e = self._enemies[0]
            sz = 160.0 if e.get("is_boss") else 130.0
            enemy_pos[e["enemy_id"]] = (w * 0.77, top_margin + usable_h * 0.46, sz)
        elif n_e == 2:
            for idx, e in enumerate(self._enemies):
                sz = 116.0 if e.get("is_boss") else 98.0
                cx = w * (0.72 if idx == 0 else 0.81)
                cy = top_margin + usable_h * (0.28 if idx == 0 else 0.68)
                enemy_pos[e["enemy_id"]] = (cx, cy, sz)
        elif n_e == 3:
            bosses = [e for e in self._enemies if e.get("is_boss")]
            if len(bosses) == 1:
                # Boss + 2 Escorts formation: 2 Escorts forward-left, towering Boss right-center
                b = bosses[0]
                escorts = [e for e in self._enemies if e["enemy_id"] != b["enemy_id"]]
                enemy_pos[b["enemy_id"]] = (w * 0.83, top_margin + usable_h * 0.46, 130.0)
                for idx, esc in enumerate(escorts):
                    enemy_pos[esc["enemy_id"]] = (w * 0.60, top_margin + usable_h * (0.28 if idx == 0 else 0.68), 78.0)
            else:
                # 3-Enemy Pack: front & back staggered
                front = [e for e in self._enemies if e.get("row") == "front"]
                back = [e for e in self._enemies if e.get("row") != "front"]
                if not front or not back:
                    for idx, e in enumerate(self._enemies):
                        cx = w * (0.64 if idx % 2 == 0 else 0.80)
                        cy = top_margin + usable_h * ((idx + 0.5) / 3.0)
                        enemy_pos[e["enemy_id"]] = (cx, cy, 76.0)
                else:
                    for idx, e in enumerate(front):
                        cy = top_margin + usable_h * ((idx + 0.5) / len(front))
                        enemy_pos[e["enemy_id"]] = (w * 0.61, cy, 76.0)
                    for idx, e in enumerate(back):
                        cy = top_margin + usable_h * ((idx + 0.5) / len(back))
                        enemy_pos[e["enemy_id"]] = (w * 0.82, cy, 74.0)
        else:
            # 4–5 Enemy Swarm: clean 2-column formation (Front column up to 3, Back column remaining)
            front = [e for e in self._enemies if e.get("row") == "front"]
            back = [e for e in self._enemies if e.get("row") != "front"]
            while len(front) > 3:
                back.insert(0, front.pop())
            while len(back) > 3:
                front.append(back.pop(0))
            if not back and len(front) > 2:
                back = front[2:]
                front = front[:2]
            if not front and len(back) > 2:
                front = back[:2]
                back = back[2:]

            f_sz = 64.0
            for idx, e in enumerate(front):
                cy = top_margin + usable_h * ((idx + 0.48) / max(1, len(front)))
                enemy_pos[e["enemy_id"]] = (w * 0.59, cy, f_sz)
            for idx, e in enumerate(back):
                cy = top_margin + usable_h * ((idx + 0.50) / max(1, len(back)))
                enemy_pos[e["enemy_id"]] = (w * 0.82, cy, f_sz)

        return hero_pos, enemy_pos

    def _unit_center(
        self,
        uid: str,
        hero_pos: dict[str, tuple[float, float]],
        enemy_pos: dict[str, tuple[float, float, float]],
        w: float,
        h: float,
    ) -> tuple[float, float]:
        if uid in hero_pos:
            return hero_pos[uid]
        if uid in enemy_pos:
            ex, ey, _ = enemy_pos[uid]
            return (ex, ey)
        if uid == "enemy" and enemy_pos:
            first = next(iter(enemy_pos.values()))
            return (first[0], first[1])
        return (w * 0.5, h * 0.5)

    def _apply_impact_now(self) -> None:
        if self._impact_applied or self._pending_event is None:
            return
        ev = self._pending_event
        self._heroes = [dict(h) for h in ev["heroes"]]
        self._enemies = _normalize_enemies(ev.get("enemies"), ev.get("enemy"))
        self._impact_applied = True

        w, h = float(max(300, self.width())), float(max(240, self.height()))
        hero_pos, enemy_pos = self._compute_positions(w, h)
        vfx = self._active_vfx
        is_big = self._active_is_crit or self._active_kind in ("boss_trait", "skill", "enrage")

        if self._active_kind == "enrage":
            self._shake_intensity = 7.5
            self._flash_alpha = 44.0
            self._flash_color = "#FF8A4C"
            self._popups.append(
                {
                    "x": w * 0.5,
                    "y": h * 0.45,
                    "text": str(ev.get("popup", "ENRAGE!")),
                    "color": "#FF8A4C",
                    "is_crit": True,
                    "age": 0.0,
                }
            )
            return

        targets = self._hit_targets or ([self._hit_target] if self._hit_target else [])
        multi_scale = 0.72 if len(targets) > 1 else 1.0

        for idx_t, tid in enumerate(targets):
            tx, ty = self._unit_center(tid, hero_pos, enemy_pos, w, h)
            popup_txt = self._active_target_popups.get(tid) or (str(ev.get("popup", "")) if idx_t == 0 else "")
            if popup_txt:
                self._popups.append(
                    {
                        "x": tx + self._rng.uniform(-10.0, 10.0),
                        "y": ty - 28.0,
                        "text": popup_txt,
                        "color": self._active_color,
                        "is_crit": self._active_is_crit or self._active_kind in ("skill", "boss_trait", "heal"),
                        "age": 0.0,
                    }
                )

            if self._active_kind == "dodge":
                self._spawn_particles(tx, ty, "#94A3B8", count=10, shape="spark", speed=3.5, upward=False)
                continue

            if vfx == "heal_beam":
                self._shockwaves.append({"x": tx, "y": ty, "r": 12.0, "max_r": 68.0 * multi_scale, "color": "#6BBF7A", "age": 0.0})
                self._spawn_particles(tx, ty, "#6BBF7A", count=max(8, int(16 * multi_scale)), shape="plus", speed=2.6, upward=True)
                self._spawn_particles(tx, ty, "#F6C85F", count=max(5, int(9 * multi_scale)), shape="spark", speed=2.2, upward=True)
                continue

            if vfx in ("shield_slam", "boss_shield"):
                if idx_t == 0:
                    ax, ay = self._unit_center(self._active_actor, hero_pos, enemy_pos, w, h)
                    self._shockwaves.append({"x": ax, "y": ay, "r": 14.0, "max_r": 68.0, "color": "#56D4E0", "age": 0.0})
                    self._spawn_particles(ax, ay, "#56D4E0", count=14, shape="shard", speed=2.8, upward=True)
                if vfx == "shield_slam":
                    self._shockwaves.append({"x": tx, "y": ty, "r": 12.0, "max_r": 76.0, "color": "#F6C85F", "age": 0.0})
                    self._spawn_particles(tx, ty, "#F6C85F", count=16, shape="spark", speed=5.5)
            elif vfx in ("venom_flask", "venom_tick", "enemy_hex"):
                self._shockwaves.append({"x": tx, "y": ty, "r": 10.0, "max_r": 68.0 * multi_scale, "color": "#C084FC", "age": 0.0})
                self._spawn_particles(tx, ty, "#A855F7", count=max(7, int(14 * multi_scale)), shape="droplet", speed=3.5, upward=True)
                self._spawn_particles(tx, ty, "#6BBF7A", count=max(5, int(10 * multi_scale)), shape="droplet", speed=3.0, upward=True)
            elif vfx in ("arcane_bolt", "arcane_shatter", "boss_chill"):
                col = "#7EC8E3" if vfx == "boss_chill" else "#56D4E0"
                self._shockwaves.append({"x": tx, "y": ty, "r": 12.0, "max_r": (80.0 if is_big else 58.0) * multi_scale, "color": col, "age": 0.0})
                self._spawn_particles(tx, ty, col, count=max(8, int((20 if is_big else 12) * multi_scale)), shape="shard", speed=5.4)
            elif vfx in ("starfall", "starfall_slash", "boss_nova"):
                col = "#C084FC" if vfx != "boss_nova" else "#B07CE8"
                self._shockwaves.append({"x": tx, "y": ty, "r": 16.0, "max_r": 105.0, "color": col, "age": 0.0})
                self._shockwaves.append({"x": tx, "y": ty, "r": 8.0, "max_r": 66.0, "color": "#F6C85F", "age": 0.0})
                self._spawn_particles(tx, ty, "#F6C85F", count=22, shape="spark", speed=6.5)
                self._spawn_particles(tx, ty, col, count=16, shape="shard", speed=5.0)
            elif vfx in ("molten_smash", "boss_cleave"):
                self._shockwaves.append({"x": tx, "y": ty, "r": 14.0, "max_r": 90.0 * multi_scale, "color": "#FF8A4C", "age": 0.0})
                self._spawn_particles(tx, ty, "#FF8A4C", count=max(9, int(20 * multi_scale)), shape="spark", speed=6.0)
                self._spawn_particles(tx, ty, "#F6C85F", count=max(6, int(12 * multi_scale)), shape="shard", speed=4.6)
            elif vfx == "enemy_cleanse":
                self._shockwaves.append({"x": tx, "y": ty, "r": 12.0, "max_r": 76.0, "color": "#56D4E0", "age": 0.0})
                self._spawn_particles(tx, ty, "#56D4E0", count=14, shape="plus", speed=2.8, upward=True)
                self._spawn_particles(tx, ty, "#6BBF7A", count=10, shape="spark", speed=2.4, upward=True)
            elif vfx == "boss_siphon":
                self._shockwaves.append({"x": tx, "y": ty, "r": 12.0, "max_r": 68.0, "color": "#56B6C2", "age": 0.0})
                self._spawn_particles(tx, ty, "#56B6C2", count=14, shape="plus", speed=2.8, upward=True)
            elif vfx in ("arrow", "arrow_volley", "enemy_arrow"):
                col = "#FF8A4C" if vfx == "enemy_arrow" else "#F6C85F"
                self._shockwaves.append({"x": tx, "y": ty, "r": 10.0, "max_r": (68.0 if is_big else 48.0) * multi_scale, "color": col, "age": 0.0})
                self._spawn_particles(tx, ty, col, count=max(7, int((16 if is_big else 10) * multi_scale)), shape="spark", speed=5.5)
            elif vfx in ("time_bolt", "time_warp"):
                self._shockwaves.append({"x": tx, "y": ty, "r": 12.0, "max_r": 78.0, "color": "#F6C85F", "age": 0.0})
                self._spawn_particles(tx, ty, "#56D4E0", count=14, shape="spark", speed=4.8)
            else:
                col = self._active_color
                self._shockwaves.append({"x": tx, "y": ty, "r": 10.0, "max_r": (76.0 if is_big else 52.0) * multi_scale, "color": col, "age": 0.0})
                self._spawn_particles(tx, ty, col, count=max(7, int((18 if is_big else 11) * multi_scale)), shape="spark", speed=5.2)

        if self._active_is_crit or self._active_kind == "boss_trait":
            self._shake_intensity = 9.5 if self._active_is_crit else 7.5
            self._flash_alpha = 46.0 if self._active_is_crit else 34.0
            self._flash_color = self._active_color
        elif self._active_kind == "skill":
            self._shake_intensity = 5.0
            self._flash_alpha = 24.0
            self._flash_color = self._active_color

    def _spawn_particles(
        self,
        x: float,
        y: float,
        color: str,
        count: int = 12,
        shape: str = "spark",
        speed: float = 4.5,
        upward: bool = False,
    ) -> None:
        for _ in range(count):
            angle = self._rng.uniform(-math.pi * 0.85, -math.pi * 0.15) if upward else self._rng.uniform(0.0, math.tau)
            spd = self._rng.uniform(speed * 0.45, speed * 1.25)
            self._particles.append(
                {
                    "x": x + self._rng.uniform(-10.0, 10.0),
                    "y": y + self._rng.uniform(-10.0, 10.0),
                    "vx": math.cos(angle) * spd,
                    "vy": math.sin(angle) * spd,
                    "gravity": -0.06 if upward else 0.14,
                    "size": self._rng.uniform(3.0, 6.2),
                    "color": color,
                    "shape": shape,
                    "age": 0.0,
                    "life": self._rng.uniform(0.55, 1.0),
                }
            )

    def tick_animation(self, dt_step: float) -> None:
        changed = False
        if self._anim_progress < 1.0:
            self._anim_progress = min(1.0, self._anim_progress + dt_step)
            if not self._impact_applied and self._anim_progress >= self._impact_t:
                self._apply_impact_now()
            changed = True

        if self._shake_intensity > 0.15:
            self._shake_intensity *= 0.84
            changed = True
        else:
            self._shake_intensity = 0.0

        if self._frosted and self._frost_alpha < 1.0:
            self._frost_alpha = min(1.0, self._frost_alpha + 0.075)
            changed = True

        if self._flash_alpha > 1.0:
            self._flash_alpha *= 0.86
            changed = True
        else:
            self._flash_alpha = 0.0

        if self._particles:
            rem_p = []
            for p in self._particles:
                p["x"] += p["vx"]
                p["y"] += p["vy"]
                p["vy"] += p["gravity"]
                p["vx"] *= 0.96
                p["age"] += dt_step * 1.15
                if p["age"] < p["life"]:
                    rem_p.append(p)
            self._particles = rem_p
            changed = True

        if self._shockwaves:
            rem_s = []
            for sw in self._shockwaves:
                sw["age"] += dt_step * 1.55
                if sw["age"] < 1.0:
                    rem_s.append(sw)
            self._shockwaves = rem_s
            changed = True

        if self._popups:
            rem_pop = []
            for pop in self._popups:
                pop["age"] += dt_step * 0.72
                if pop["age"] < 1.0:
                    rem_pop.append(pop)
            self._popups = rem_pop
            changed = True

        if self._skill_callouts:
            rem_sc = []
            for sc in self._skill_callouts:
                sc["age"] += dt_step * 0.62
                if sc["age"] < 1.0:
                    rem_sc.append(sc)
            self._skill_callouts = rem_sc
            changed = True

        if changed:
            self.update()

    def _draw_status_badge(
        self,
        painter: QPainter,
        x: float,
        y: float,
        symbol: str,
        accent_hex: str,
        tip_html: str,
        *,
        rounds: int = 0,
        stacks: int = 0,
    ) -> float:
        """Draw a sculpted Forged-Slate status token with glowing turn pips (duration) or ×N corner badge (stacks)."""
        is_stacked = stacks > 0
        has_rounds = rounds > 0 and not is_stacked
        bw = 26.0 if is_stacked else 22.0
        bh = 22.0
        rect = QRectF(x, y, bw, bh)
        p = QPainterPath()
        p.addRoundedRect(rect, 6.0, 6.0)
        painter.fillPath(p, QColor(13, 18, 30, 245))

        # Subtle upper metallic bevel sheen
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(x + 4.0, y + 1.5), QPointF(x + bw - 4.0, y + 1.5))

        acc_col = QColor(accent_hex)
        painter.setPen(QPen(acc_col, 1.35))
        painter.drawPath(p)

        if is_stacked:
            # Left-centered icon + top-right ×N stack micro-badge
            sf = QFont("Segoe UI", 9)
            sf.setBold(True)
            painter.setFont(sf)
            painter.setPen(acc_col)
            painter.drawText(QRectF(x + 1.0, y + 1.0, 15.0, bh - 2.0), Qt.AlignmentFlag.AlignCenter, symbol)

            pill_r = QRectF(x + bw - 14.0, y - 3.0, 16.0, 11.5)
            pp = QPainterPath()
            pp.addRoundedRect(pill_r, 4.0, 4.0)
            painter.fillPath(pp, QColor(18, 22, 34, 248))
            painter.setPen(QPen(acc_col, 1.0))
            painter.drawPath(pp)
            cf = QFont("Segoe UI", 7)
            cf.setBold(True)
            painter.setFont(cf)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(pill_r, Qt.AlignmentFlag.AlignCenter, f"×{stacks}")
        elif has_rounds:
            # Upper-centered icon + glowing duration turn pips along bottom bezel (no cramped "r" suffix!)
            sf = QFont("Segoe UI", 9)
            sf.setBold(True)
            painter.setFont(sf)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(QRectF(x, y + 0.5, bw, 15.0), Qt.AlignmentFlag.AlignCenter, symbol)

            if rounds <= 4:
                pip_r = 1.85
                pitch = 4.9 if rounds >= 4 else 5.4
                start_px = x + bw * 0.5 - ((rounds - 1) * pitch) * 0.5
                pip_y = y + bh - 3.6
                for i in range(rounds):
                    cx_p = start_px + i * pitch
                    painter.setPen(Qt.PenStyle.NoPen)
                    glow = QColor(acc_col)
                    glow.setAlpha(110)
                    painter.setBrush(glow)
                    painter.drawEllipse(QPointF(cx_p, pip_y), pip_r + 1.0, pip_r + 1.0)
                    painter.setBrush(acc_col)
                    painter.drawEllipse(QPointF(cx_p, pip_y), pip_r, pip_r)
                    painter.setBrush(QColor(255, 255, 255, 210))
                    painter.drawEllipse(QPointF(cx_p, pip_y), 0.75, 0.75)
            else:
                pill_r = QRectF(x + bw - 12.0, y + bh - 10.5, 13.5, 11.5)
                pp = QPainterPath()
                pp.addRoundedRect(pill_r, 4.5, 4.5)
                painter.fillPath(pp, QColor(18, 22, 34, 248))
                painter.setPen(QPen(acc_col, 1.0))
                painter.drawPath(pp)
                cf = QFont("Segoe UI", 7)
                cf.setBold(True)
                painter.setFont(cf)
                painter.setPen(QColor("#F8FAFC"))
                painter.drawText(pill_r, Qt.AlignmentFlag.AlignCenter, str(rounds))
        else:
            # Passive / permanent status (e.g., Enraged Fury): dead-center icon
            sf = QFont("Segoe UI", 10)
            sf.setBold(True)
            painter.setFont(sf)
            painter.setPen(acc_col)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, symbol)

        self._hover_targets.append((rect, tip_html))
        return x + bw + 4.5

    def _build_hero_hover_html(self, hero: dict[str, Any]) -> str:
        cid = str(hero.get("class_id", ""))
        cdef = GUILD_CLASSES.get(cid)
        hp = int(hero.get("hp", 0))
        mhp = max(1, int(hero.get("max_hp", 1)))
        sh = int(hero.get("shield", 0) or 0)
        bullets: list[tuple[str, str]] = [
            ("Vitality:", f"{hp}/{mhp} HP" + (f" (+{sh} Shield)" if sh > 0 else "")),
        ]
        if hero.get("atk") is not None:
            bullets.append(
                (
                    "Combat Stats:",
                    f"ATK {int(hero['atk'])} • DEF {int(hero.get('defense', 0))} • "
                    f"CRIT {int(round(float(hero.get('crit', 0.0)) * 100))}% • "
                    f"DODGE {int(round(float(hero.get('dodge', 0.0)) * 100))}%",
                )
            )
        sk_name = str(hero.get("skill_name") or (cdef.awakened_skill_name if (cdef and hero.get("awakened")) else (cdef.skill_name if cdef else "")))
        if sk_name:
            cd_left = hero.get("cooldown_left")
            if cd_left == 0:
                cd_txt = "Ready next turn!"
            elif cd_left is not None:
                n_cd = int(cd_left)
                cd_txt = f"CD: {n_cd} {'turn' if n_cd == 1 else 'turns'}"
            else:
                cd_txt = ""
            bullets.append(("Signature Skill:", f"{sk_name}" + (f" ({cd_txt})" if cd_txt else "")))
        if hero.get("taunting"):
            tr = int(hero.get("taunt_rounds", 1) or 1)
            bullets.append(("🛡 Taunting:", f"Draws enemy single-target attacks ({tr} {'turn' if tr == 1 else 'turns'} left)"))
        if hero.get("hexed"):
            hr = int(hero.get("hex_rounds", 1) or 1)
            bullets.append(("🔮 Bog Hex:", f"-20% healing received ({hr} {'turn' if hr == 1 else 'turns'} left)"))
        if int(hero.get("venom", 0) or 0) > 0:
            v = int(hero["venom"])
            vd = int(hero.get("venom_dmg", v * 5) or v * 5)
            bullets.append((f"☠ Bog Venom ×{v}:", f"Takes {vd} Poison damage at end of round"))
        if int(hero.get("burn", 0) or 0) > 0:
            b = int(hero["burn"])
            bd = int(hero.get("burn_dmg", b * 6) or b * 6)
            bullets.append((f"🔥 Cinder Burn ×{b}:", f"Takes {bd} Fire damage at end of round"))
        if hero.get("shattered"):
            sr = int(hero.get("shattered_rounds", 1) or 1)
            bullets.append(("💔 Shattered Armor:", f"-30% DEF ({sr} {'turn' if sr == 1 else 'turns'} left)"))
        if hero.get("weakened"):
            wr = int(hero.get("weakened_rounds", 1) or 1)
            bullets.append(("⬇ Weakened:", f"-20% Attack damage ({wr} {'turn' if wr == 1 else 'turns'} left)"))
        desc = (
            (cdef.awakened_skill_desc if hero.get("awakened") else cdef.skill_desc)
            if cdef is not None
            else ""
        )
        return build_rich_tooltip_html(
            str(hero.get("name", cid.title())),
            subtitle=f"{hero.get('role', 'Hero')}" + (" • 🔥 AWAKENED" if hero.get("awakened") else ""),
            bullets=bullets,
            description=desc,
            accent_hex="#FF5A36" if hero.get("awakened") else "#6BBF7A",
            width_px=275,
        )

    def _build_enemy_hover_html(self, enemy: dict[str, Any]) -> str:
        arch_id = str(enemy.get("archetype", ""))
        adef = ENEMY_ARCHETYPES.get(arch_id)
        hp = int(enemy.get("hp", 0))
        mhp = max(1, int(enemy.get("max_hp", 1)))
        sh = int(enemy.get("shield", 0) or 0)
        bullets: list[tuple[str, str]] = [
            ("Health:", f"{hp}/{mhp} HP" + (f" (+{sh} Shield)" if sh > 0 else "")),
        ]
        if enemy.get("atk") is not None or enemy.get("defense") is not None:
            atk_s = f"ATK {int(enemy['atk'])} • " if enemy.get("atk") is not None else ""
            bullets.append(("Combat Stats:", f"{atk_s}DEF {int(enemy.get('defense', 0))}"))
        if enemy.get("enraged"):
            bullets.append(("🔥 Avenging Fury:", "+20% Attack after Twin Boss partner fell"))
        if enemy.get("phase2"):
            bullets.append(("♛ Phase II:", "Enraged Boss phase triggered below 50% HP"))
        if enemy.get("frenzied"):
            fr = int(enemy.get("frenzy_rounds", 1) or 1)
            bullets.append(("⚡ Frenzied:", f"+20% Attack Power ({fr} {'turn' if fr == 1 else 'turns'} left)"))
        if enemy.get("guarding"):
            gr = int(enemy.get("guard_rounds", 1) or 1)
            bullets.append(("🛡 Guarding:", f"Intercepts Hero single-target attacks ({gr} {'turn' if gr == 1 else 'turns'} left)"))
        if enemy.get("marked"):
            mr = int(enemy.get("marked_rounds", 1) or 1)
            bullets.append(("🎯 Marked:", f"+25% damage taken & draws Squad focus ({mr} {'turn' if mr == 1 else 'turns'} left)"))
        if int(enemy.get("venom", 0) or 0) > 0:
            v = int(enemy["venom"])
            vd = int(enemy.get("venom_dmg", v * 6) or v * 6)
            bullets.append((f"☠ Blight Venom ×{v}:", f"Takes ~{vd} Poison damage per round"))
        if enemy.get("weakened"):
            wr = int(enemy.get("weakened_rounds", 1) or 1)
            bullets.append(("⬇ Weakened:", f"-35% Attack damage ({wr} {'turn' if wr == 1 else 'turns'} left)"))
        if enemy.get("stunned"):
            sr = int(enemy.get("stunned_rounds", 1) or 1)
            bullets.append(("💫 Stunned:", f"Skips next combat turn ({sr} {'turn' if sr == 1 else 'turns'} left)"))
        if enemy.get("is_boss"):
            desc = str(enemy.get("trait_name", "") or (adef.kit_desc if adef is not None else ""))
        else:
            desc = str((adef.kit_desc if adef is not None else "") or enemy.get("trait_name", ""))
        sub = "REGION BOSS" if enemy.get("is_boss") else f"{(adef.label if adef else arch_id.replace('_', ' ').title())} • {str(enemy.get('row', 'front')).title()} Row"
        return build_rich_tooltip_html(
            str(enemy.get("name", "Enemy")),
            subtitle=sub,
            bullets=bullets,
            description=desc,
            accent_hex="#F6C85F" if enemy.get("is_boss") else "#E06C75",
            width_px=275,
        )

    def _draw_projectile_or_vfx(
        self,
        painter: QPainter,
        start: tuple[float, float],
        end: tuple[float, float],
    ) -> None:
        if self._anim_progress >= self._impact_t + 0.18 or not self._active_vfx:
            return
        vfx = self._active_vfx
        if vfx in ("venom_tick", "stun", "boss_shield", "enemy_drum"):
            if vfx == "enemy_drum":
                u = min(1.0, self._anim_progress / max(0.05, self._impact_t))
                rad = 22.0 + u * 54.0
                alpha = int(215 * (1.0 - u))
                if alpha > 5:
                    painter.setPen(QPen(QColor(255, 90, 103, alpha), 3.6))
                    painter.setBrush(QColor(255, 90, 103, alpha // 5))
                    painter.drawEllipse(QPointF(sx, sy), rad, rad)
            return

        t = max(0.0, min(1.0, self._anim_progress / max(0.05, self._impact_t)))
        sx, sy = start
        ex, ey = end
        dx, dy = ex - sx, ey - sy
        angle = math.atan2(dy, dx)

        if vfx in ("starfall", "boss_nova"):
            col = QColor("#C084FC" if vfx == "starfall" else "#B07CE8")
            beam_top_y = 38.0
            cur_y = beam_top_y + (ey - beam_top_y) * min(1.0, t * 1.25)
            beam_w = 24.0 * (1.0 - max(0.0, self._anim_progress - self._impact_t) * 4.0)
            if beam_w > 1.0:
                col_outer = QColor(col)
                col_outer.setAlpha(130)
                painter.setPen(QPen(col_outer, beam_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(ex, beam_top_y), QPointF(ex, cur_y))
                painter.setPen(QPen(QColor(255, 248, 220, 225), max(3.0, beam_w * 0.35), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(ex, beam_top_y), QPointF(ex, cur_y))
            return

        if vfx == "heal_beam":
            mid_x = (sx + ex) * 0.5 - 32.0
            mid_y = (sy + ey) * 0.5 - 26.0
            path = QPainterPath(QPointF(sx, sy))
            path.quadTo(QPointF(mid_x, mid_y), QPointF(ex, ey))
            alpha = int(215 * (1.0 - max(0.0, (self._anim_progress - 0.35) * 2.2)))
            if alpha > 5:
                c_out = QColor(107, 191, 122, max(0, alpha // 2))
                painter.setPen(QPen(c_out, 10.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
                painter.setPen(QPen(QColor(246, 200, 95, max(0, alpha)), 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawPath(path)
                u = min(1.0, t)
                bx = (1 - u) ** 2 * sx + 2 * (1 - u) * u * mid_x + u ** 2 * ex
                by = (1 - u) ** 2 * sy + 2 * (1 - u) * u * mid_y + u ** 2 * ey
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(246, 255, 220, 235))
                painter.drawEllipse(QPointF(bx, by), 7.0, 7.0)
            return

        if vfx in _MELEE_VFX or vfx in ("enemy_strike", "boss_cleave"):
            if self._anim_progress >= self._impact_t - 0.14:
                slash_t = max(0.0, min(1.0, (self._anim_progress - (self._impact_t - 0.14)) / 0.32))
                alpha = int(240 * (1.0 - slash_t))
                if alpha > 5:
                    col = QColor(self._active_color)
                    col.setAlpha(alpha)
                    arc_r = 54.0 if vfx in ("molten_smash", "boss_cleave") else 40.0
                    painter.setPen(QPen(col, 6.8 if vfx in ("molten_smash", "boss_cleave") else 4.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    arc_rect = QRectF(ex - arc_r, ey - arc_r, arc_r * 2, arc_r * 2)
                    start_deg = int((-65 + slash_t * 35) * 16)
                    span_deg = int(125 * 16)
                    painter.drawArc(arc_rect, start_deg, span_deg)
                    core = QColor(255, 250, 230, alpha)
                    painter.setPen(QPen(core, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    painter.drawArc(arc_rect.adjusted(6, 6, -6, -6), start_deg + 80, span_deg - 160)
            return

        if self._anim_progress > self._impact_t + 0.04:
            return

        if vfx == "venom_flask":
            px = sx + dx * t
            py = sy + dy * t - math.sin(t * math.pi) * 86.0
            grad = QRadialGradient(QPointF(px, py), 15.0)
            grad.setColorAt(0.0, QColor(220, 255, 190, 240))
            grad.setColorAt(0.5, QColor(168, 85, 247, 210))
            grad.setColorAt(1.0, QColor(107, 191, 122, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(px, py), 15.0, 15.0)
            painter.setBrush(QColor("#A855F7"))
            painter.setPen(QPen(QColor("#6BBF7A"), 2.0))
            painter.drawEllipse(QPointF(px, py), 6.5, 6.5)
            for k in (1, 2, 3):
                bt = max(0.0, t - k * 0.07)
                bx = sx + dx * bt
                by = sy + dy * bt - math.sin(bt * math.pi) * 86.0
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(168, 85, 247, max(20, 180 - k * 50)))
                painter.drawEllipse(QPointF(bx, by), 4.2 - k * 0.7, 4.2 - k * 0.7)
            return

        if vfx in ("arrow", "arrow_volley", "enemy_arrow"):
            offsets = (-10.0, 0.0, 10.0) if (vfx == "arrow_volley" and len(self._hit_targets) <= 1) else (0.0,)
            tip_hex = "#FF8A4C" if vfx == "enemy_arrow" else "#F6C85F"
            for off_y in offsets:
                px = sx + dx * t
                py = sy + dy * t + off_y * (1.0 - t * 0.65)
                tail_x = px - math.cos(angle) * 30.0
                tail_y = py - math.sin(angle) * 30.0
                wake_c = QColor(tip_hex)
                wake_c.setAlpha(115)
                painter.setPen(QPen(wake_c, 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(tail_x - math.cos(angle) * 16, tail_y - math.sin(angle) * 16), QPointF(px, py))
                painter.setPen(QPen(QColor("#F8FAFC"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(tail_x, tail_y), QPointF(px, py))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(tip_hex))
                painter.drawEllipse(QPointF(px, py), 4.0, 4.0)
            return

        # Arcane Bolt / Lantern Bolt / Time Bolt / Boss Thorns / Enemy Hex / Boss Chill
        px = sx + dx * t
        py = sy + dy * t
        col_hex = {
            "arcane_bolt": "#56D4E0",
            "arcane_shatter": "#56D4E0",
            "lantern_bolt": "#F6C85F",
            "time_bolt": "#F6C85F",
            "time_warp": "#56D4E0",
            "boss_thorns": "#6BBF7A",
            "boss_siphon": "#56B6C2",
            "enemy_hex": "#C084FC",
            "enemy_cleanse": "#56D4E0",
            "boss_chill": "#7EC8E3",
        }.get(vfx, self._active_color)
        base_c = QColor(col_hex)

        tail_x = sx + dx * max(0.0, t - 0.24)
        tail_y = sy + dy * max(0.0, t - 0.24)
        trail_c = QColor(base_c)
        trail_c.setAlpha(135)
        painter.setPen(QPen(trail_c, 8.0 if vfx in ("arcane_shatter", "time_warp", "boss_chill") else 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(tail_x, tail_y), QPointF(px, py))

        rad = 16.0 if vfx in ("arcane_shatter", "time_warp", "boss_chill") else 12.0
        grad = QRadialGradient(QPointF(px, py), rad)
        grad.setColorAt(0.0, QColor(255, 255, 255, 245))
        grad.setColorAt(0.45, base_c)
        c_end = QColor(base_c)
        c_end.setAlpha(0)
        grad.setColorAt(1.0, c_end)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(px, py), rad, rad)

    def _paint_battle_scene(self, painter: QPainter, w: float, h: float) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(0, 0, w, h)

        if self._shake_intensity > 0.2 and not self._frosted:
            sx_off = self._rng.uniform(-self._shake_intensity, self._shake_intensity)
            sy_off = self._rng.uniform(-self._shake_intensity * 0.7, self._shake_intensity * 0.7)
            painter.translate(sx_off, sy_off)

        bg = load_pixmap("biomes", self._biome_id, max(200, int(w)), max(160, int(h)))
        if not bg.isNull():
            painter.drawPixmap(0, 0, bg)
            painter.fillRect(rect, QColor(9, 12, 19, 148))
        else:
            painter.fillRect(rect, QColor("#121722"))

        floor_grad = QRadialGradient(QPointF(w * 0.5, h * 0.85), w * 0.52)
        floor_grad.setColorAt(0.0, QColor(246, 200, 95, 24))
        floor_grad.setColorAt(1.0, QColor(8, 10, 16, 0))
        painter.fillRect(rect, floor_grad)

        # Top Action Banner (hidden once frosted so the floating Reward Overlay owns the top space cleanly)
        if not self._frosted:
            banner_rect = QRectF(14, 8, w - 28, 32)
            bp = QPainterPath()
            bp.addRoundedRect(banner_rect, 8.0, 8.0)
            painter.fillPath(bp, QColor(15, 19, 29, 234))
            painter.setPen(QPen(QColor(self._banner_color), 1.5))
            painter.drawPath(bp)
            bf = QFont("Segoe UI", 10)
            bf.setBold(True)
            painter.setFont(bf)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(banner_rect.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignCenter, self._banner_text)

            hero_pos, enemy_pos = self._compute_positions(w, h)
            is_melee = self._active_vfx in _MELEE_VFX
            lunge_mag = 46.0 if is_melee else 14.0
            lunge = math.sin(min(1.0, self._anim_progress / max(0.05, self._impact_t)) * math.pi) * lunge_mag if self._anim_progress < self._impact_t + 0.14 else 0.0
            post_hit_t = max(0.0, (self._anim_progress - self._impact_t) / max(0.05, 1.0 - self._impact_t))
            hit_shake = math.sin(post_hit_t * math.pi * 6.0) * (1.0 - post_hit_t) * 9.0 if (self._impact_applied and post_hit_t < 0.65) else 0.0
            hit_set = set(self._hit_targets)

            # Rebuild live hover hitboxes cleanly on every paint pass
            self._hover_targets.clear()

            # --- Left Formation: 3 Painted Heroes ---
            for hero in self._heroes:
                cid = hero["class_id"]
                if cid not in hero_pos:
                    continue
                bx, cy = hero_pos[cid]
                ox = lunge if self._active_actor == cid else (hit_shake if cid in hit_set else 0.0)
                cx = bx + ox
                size = 70.0
                px, py = cx - size / 2.0, cy - size / 2.0 - 6.0

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(5, 7, 12, 130))
                painter.drawEllipse(QPointF(cx, py + size + 3), 30.0, 7.0)

                # Caster Ultimate / Signature Skill Surge Ring!
                if (
                    hero["alive"]
                    and self._active_actor == cid
                    and self._active_skill_name
                    and self._anim_progress < 0.78
                ):
                    surge_u = min(1.0, self._anim_progress / 0.78)
                    surge_col = QColor("#FF5A36" if self._active_is_awakened else "#F6C85F")
                    surge_col.setAlpha(int(220 * (1.0 - surge_u * 0.65)))
                    painter.setPen(QPen(surge_col, 3.2))
                    painter.setBrush(QColor(surge_col.red(), surge_col.green(), surge_col.blue(), int(46 * (1.0 - surge_u))))
                    painter.drawEllipse(QPointF(cx, py + size / 2.0), size * (0.62 + 0.14 * surge_u), size * (0.62 + 0.14 * surge_u))

                if hero["alive"] and hero.get("shield", 0) > 0:
                    painter.setPen(QPen(QColor(86, 212, 224, 155), 2.4))
                    painter.setBrush(QColor(86, 212, 224, 24))
                    painter.drawEllipse(QPointF(cx, py + size / 2.0), size * 0.60, size * 0.60)

                # Per-Hero debuff portrait aura so you instantly see WHICH Hero is cursed/poisoned/burning
                if hero["alive"] and (
                    hero.get("hexed")
                    or int(hero.get("venom", 0) or 0) > 0
                    or int(hero.get("burn", 0) or 0) > 0
                    or hero.get("shattered")
                    or hero.get("weakened")
                ):
                    aura_hex = (
                        "#FF8A4C"
                        if int(hero.get("burn", 0) or 0) > 0
                        else (
                            "#C084FC"
                            if hero.get("hexed")
                            else ("#E5C07B" if hero.get("shattered") else ("#7EC8E3" if hero.get("weakened") else "#C9B063"))
                        )
                    )
                    deb_c = QColor(aura_hex)
                    deb_c.setAlpha(185)
                    painter.setPen(QPen(deb_c, 2.0, Qt.PenStyle.DashLine))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(QRectF(px - 3.0, py - 3.0, size + 6.0, size + 6.0), 12.0, 12.0)

                border_col = "#6BBF7A" if hero["alive"] else "#475569"
                if cid in hit_set and self._impact_applied and post_hit_t < 0.45:
                    border_col = "#6BBF7A" if self._active_kind == "heal" else "#FF5A67"
                elif self._active_actor == cid and self._anim_progress < 0.65:
                    border_col = "#FF5A36" if (self._active_skill_name and self._active_is_awakened) else "#F6C85F"

                pix = load_pixmap("heroes", cid, int(size), int(size), border_radius=10, border_hex=border_col)
                painter.drawPixmap(int(px), int(py), pix)
                if not hero["alive"]:
                    painter.fillRect(QRectF(px, py, size, size), QColor(10, 12, 18, 180))
                    ko_f = QFont("Segoe UI", 11)
                    ko_f.setBold(True)
                    painter.setFont(ko_f)
                    painter.setPen(QColor("#E06C75"))
                    painter.drawText(QRectF(px, py, size, size), Qt.AlignmentFlag.AlignCenter, "KO")

                bar_x = px + size + 8.0
                bar_w = max(92.0, min(124.0, w * 0.125))
                nf = QFont("Segoe UI", 9)
                nf.setBold(True)
                painter.setFont(nf)
                painter.setPen(QColor("#F8FAFC" if hero["alive"] else "#64748B"))
                painter.drawText(QRectF(bar_x, py + 2, bar_w + 10, 17), Qt.AlignmentFlag.AlignLeft, hero["name"].split()[-1])

                hp_rect = QRectF(bar_x, py + 21, bar_w, 15)
                painter.fillRect(hp_rect, QColor(12, 15, 22, 232))
                hp_frac = max(0.0, min(1.0, hero["hp"] / max(1, hero["max_hp"])))
                hp_col = "#6BBF7A" if hp_frac > 0.55 else ("#F6C85F" if hp_frac > 0.25 else "#E06C75")
                painter.fillRect(QRectF(bar_x, py + 21, bar_w * hp_frac, 15), QColor(hp_col))
                painter.setPen(QPen(QColor("#3A4661"), 1.0))
                painter.drawRect(hp_rect)

                hf = QFont("Segoe UI", 8)
                hf.setBold(True)
                painter.setFont(hf)
                painter.setPen(QColor("#F8FAFC"))
                sh_txt = f" +{hero['shield']}🛡" if hero.get("shield", 0) > 0 else ""
                painter.drawText(hp_rect, Qt.AlignmentFlag.AlignCenter, f"{hero['hp']}/{hero['max_hp']}{sh_txt}")

                # Register Hero unit hover hitbox BEFORE badges so badges have hover priority
                hero_card_rect = QRectF(px, py, size + 8.0 + bar_w, size)
                self._hover_targets.append((hero_card_rect, self._build_hero_hover_html(hero)))

                # Pinned Per-Hero Sculpted Status Badges (zero cross-column bleed!)
                badge_x = bar_x
                badge_y = py + 39.0
                has_hero_badge = False
                if hero["alive"] and hero.get("taunting"):
                    tr = int(hero.get("taunt_rounds", 1) or 1)
                    badge_x = self._draw_status_badge(
                        painter,
                        badge_x,
                        badge_y,
                        "🛡",
                        "#56D4E0",
                        build_rich_tooltip_html(
                            f"Taunting — {hero['name']}",
                            subtitle=f"{tr} {'TURN' if tr == 1 else 'TURNS'} REMAINING",
                            description="Forces enemy single-target attacks onto this Hero.",
                            accent_hex="#56D4E0",
                            width_px=240,
                        ),
                        rounds=tr,
                    )
                    has_hero_badge = True
                if hero["alive"] and hero.get("hexed"):
                    hr = int(hero.get("hex_rounds", 1) or 1)
                    badge_x = self._draw_status_badge(
                        painter,
                        badge_x,
                        badge_y,
                        "🔮",
                        "#C084FC",
                        build_rich_tooltip_html(
                            f"Bog Hex — {hero['name']}",
                            subtitle=f"{hr} {'TURN' if hr == 1 else 'TURNS'} REMAINING",
                            description="Cursed by Hex-Shaman: healing received by this Hero is reduced by -20%.",
                            accent_hex="#C084FC",
                            width_px=245,
                        ),
                        rounds=hr,
                    )
                    has_hero_badge = True
                if hero["alive"] and int(hero.get("venom", 0) or 0) > 0:
                    v_cnt = int(hero["venom"])
                    v_dmg = int(hero.get("venom_dmg", v_cnt * 5) or v_cnt * 5)
                    badge_x = self._draw_status_badge(
                        painter,
                        badge_x,
                        badge_y,
                        "☠",
                        "#C9B063",
                        build_rich_tooltip_html(
                            f"Bog Venom ×{v_cnt} — {hero['name']}",
                            subtitle=f"DEALS {v_dmg} DMG / ROUND",
                            description=f"Drains {v_dmg} HP from {hero['name']} at the end of each combat round (5 dmg per stack).",
                            accent_hex="#C9B063",
                            width_px=245,
                        ),
                        stacks=v_cnt,
                    )
                    has_hero_badge = True
                if hero["alive"] and int(hero.get("burn", 0) or 0) > 0:
                    b_cnt = int(hero["burn"])
                    b_dmg = int(hero.get("burn_dmg", b_cnt * 6) or b_cnt * 6)
                    badge_x = self._draw_status_badge(
                        painter,
                        badge_x,
                        badge_y,
                        "🔥",
                        "#FF8A4C",
                        build_rich_tooltip_html(
                            f"Cinder Burn ×{b_cnt} — {hero['name']}",
                            subtitle=f"DEALS {b_dmg} FIRE DMG / ROUND",
                            description=f"Sears {hero['name']} for {b_dmg} Fire damage at the end of each round (6 dmg per stack).",
                            accent_hex="#FF8A4C",
                            width_px=245,
                        ),
                        stacks=b_cnt,
                    )
                    has_hero_badge = True
                if hero["alive"] and hero.get("shattered"):
                    sr = int(hero.get("shattered_rounds", 1) or 1)
                    badge_x = self._draw_status_badge(
                        painter,
                        badge_x,
                        badge_y,
                        "💔",
                        "#E5C07B",
                        build_rich_tooltip_html(
                            f"Shattered Armor — {hero['name']}",
                            subtitle=f"-30% DEF • {sr} {'TURN' if sr == 1 else 'TURNS'} LEFT",
                            description="Armor cracked by siege blows: Hero Defense is reduced by 30%.",
                            accent_hex="#E5C07B",
                            width_px=240,
                        ),
                        rounds=sr,
                    )
                    has_hero_badge = True
                if hero["alive"] and hero.get("weakened"):
                    wr = int(hero.get("weakened_rounds", 1) or 1)
                    badge_x = self._draw_status_badge(
                        painter,
                        badge_x,
                        badge_y,
                        "⬇",
                        "#7EC8E3",
                        build_rich_tooltip_html(
                            f"Weakened — {hero['name']}",
                            subtitle=f"-20% ATK • {wr} {'TURN' if wr == 1 else 'TURNS'} LEFT",
                            description="Chilled by shadow or sand magic: Hero Attack damage is reduced by 20%.",
                            accent_hex="#7EC8E3",
                            width_px=240,
                        ),
                        rounds=wr,
                    )
                    has_hero_badge = True

                if not has_hero_badge:
                    rf = QFont("Segoe UI", 7)
                    painter.setFont(rf)
                    painter.setPen(QColor("#94A3B8"))
                    painter.drawText(QRectF(bar_x, py + 41, bar_w, 14), Qt.AlignmentFlag.AlignLeft, hero.get("role", ""))

            # --- Right Stage: 1–5 Enemies Formation ---
            n_enemies = len(self._enemies)
            for enemy in self._enemies:
                eid = enemy["enemy_id"]
                if eid not in enemy_pos:
                    continue
                ex, ey, e_size = enemy_pos[eid]
                is_alive = bool(enemy.get("alive", enemy.get("hp", 0) > 0))
                e_lunge = -38.0 * (lunge / max(1.0, lunge_mag)) if self._active_actor == eid else 0.0
                e_ox = e_lunge + (hit_shake if eid in hit_set else 0.0)
                ecx = ex + e_ox
                epx = ecx - e_size / 2.0
                epy = ey - e_size / 2.0 - (14.0 if n_enemies <= 2 else 11.0)

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(5, 7, 12, 140))
                painter.drawEllipse(QPointF(ecx, epy + e_size + 4), e_size * 0.44, 8.0 if n_enemies <= 2 else 6.0)

                # Enemy / Boss Skill Surge Ring
                if (
                    is_alive
                    and self._active_actor == eid
                    and self._active_skill_name
                    and self._anim_progress < 0.78
                ):
                    surge_u = min(1.0, self._anim_progress / 0.78)
                    sc_c = QColor("#FF5A67" if enemy.get("is_boss") else self._active_color)
                    sc_c.setAlpha(int(220 * (1.0 - surge_u * 0.65)))
                    painter.setPen(QPen(sc_c, 3.2))
                    painter.setBrush(QColor(sc_c.red(), sc_c.green(), sc_c.blue(), int(44 * (1.0 - surge_u))))
                    painter.drawEllipse(QPointF(ecx, epy + e_size / 2.0), e_size * (0.60 + 0.14 * surge_u), e_size * (0.60 + 0.14 * surge_u))

                if is_alive and enemy.get("enraged"):
                    painter.setPen(QPen(QColor(255, 90, 103, 215), 3.0))
                    painter.setBrush(QColor(255, 90, 103, 28))
                    painter.drawEllipse(QPointF(ecx, epy + e_size / 2.0), e_size * 0.62, e_size * 0.62)

                if is_alive and enemy.get("shield", 0) > 0:
                    ring_c = QColor(86, 212, 224, 195) if enemy.get("guarding") else QColor(148, 163, 184, 185)
                    painter.setPen(QPen(ring_c, 2.8))
                    painter.setBrush(QColor(148, 163, 184, 24))
                    painter.drawEllipse(QPointF(ecx, epy + e_size / 2.0), e_size * 0.58, e_size * 0.58)

                if is_alive and enemy.get("marked"):
                    painter.setPen(QPen(QColor("#F6C85F"), 2.0, Qt.PenStyle.DashLine))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawEllipse(QPointF(ecx, epy + e_size / 2.0), e_size * 0.55, e_size * 0.55)

                e_border = "#E06C75" if enemy.get("is_boss") else "#FF8A4C"
                if not is_alive:
                    e_border = "#475569"
                elif eid in hit_set and self._impact_applied and post_hit_t < 0.45:
                    e_border = "#F6C85F"
                elif self._active_actor == eid and self._anim_progress < 0.55:
                    e_border = "#FF5A67"

                e_cat = str(enemy.get("portrait_category", "bosses" if enemy.get("is_boss") else "enemies"))
                e_key = str(enemy.get("portrait_key", self._biome_id if enemy.get("is_boss") else "raider"))
                e_pix = load_pixmap(e_cat, e_key, int(e_size), int(e_size), border_radius=10 if n_enemies >= 3 else 14, border_hex=e_border)
                painter.drawPixmap(int(epx), int(epy), e_pix)

                if not is_alive:
                    painter.fillRect(QRectF(epx, epy, e_size, e_size), QColor(10, 12, 18, 185))
                    vf = QFont("Segoe UI", 12 if n_enemies == 1 else 9)
                    vf.setBold(True)
                    painter.setFont(vf)
                    painter.setPen(QColor("#F6C85F" if enemy.get("is_boss") else "#94A3B8"))
                    painter.drawText(QRectF(epx, epy, e_size, e_size), Qt.AlignmentFlag.AlignCenter, "VANQUISHED" if n_enemies == 1 else "KO")

                # Enemy Name + HP Bar
                name_font_sz = 10 if n_enemies <= 2 else 8
                ef = QFont("Segoe UI", name_font_sz)
                ef.setBold(True)
                painter.setFont(ef)
                painter.setPen(QColor("#F8FAFC" if is_alive else "#64748B"))
                lbl_w = 220.0 if n_enemies == 1 else (160.0 if n_enemies <= 3 else 132.0)
                painter.drawText(QRectF(ex - lbl_w / 2.0, epy + e_size + 4, lbl_w, 16), Qt.AlignmentFlag.AlignCenter, str(enemy.get("name", "Enemy")))

                eb_w = min(210.0, w * 0.25) if n_enemies == 1 else (136.0 if n_enemies <= 3 else 108.0)
                eb_h = 16.0 if n_enemies <= 2 else 13.0
                eb_rect = QRectF(ex - eb_w / 2.0, epy + e_size + 21, eb_w, eb_h)
                painter.fillRect(eb_rect, QColor(12, 15, 22, 236))
                e_hp = int(enemy.get("hp", 0))
                e_max = max(1, int(enemy.get("max_hp", 1)))
                painter.fillRect(QRectF(eb_rect.left(), eb_rect.top(), eb_w * max(0.0, min(1.0, e_hp / e_max)), eb_h), QColor("#E06C75"))
                painter.setPen(QPen(QColor("#7F3139"), 1.0))
                painter.drawRect(eb_rect)

                ehf = QFont("Segoe UI", 8 if n_enemies <= 2 else 7)
                ehf.setBold(True)
                painter.setFont(ehf)
                painter.setPen(QColor("#F8FAFC"))
                esh = f" +{enemy['shield']}🛡" if enemy.get("shield", 0) > 0 else ""
                painter.drawText(eb_rect, Qt.AlignmentFlag.AlignCenter, f"{e_hp}/{e_max}{esh}")

                # Register Enemy portrait + HP hover hitbox BEFORE status badges
                en_hover_rect = QRectF(
                    min(epx, eb_rect.left()),
                    epy,
                    max(e_size, eb_w),
                    (eb_rect.bottom() - epy),
                )
                self._hover_targets.append((en_hover_rect, self._build_enemy_hover_html(enemy)))

                # Pinned Sculpted Hoverable Status Badges centered directly beneath Enemy HP bar!
                if is_alive:
                    e_badges: list[tuple[str, str, str, int, int]] = []
                    if enemy.get("enraged"):
                        e_badges.append(
                            (
                                "🔥",
                                "#FF5A67",
                                build_rich_tooltip_html(
                                    f"Avenging Fury — {enemy['name']}",
                                    subtitle="+20% ATTACK POWER",
                                    description="Enraged after Twin Boss partner fell.",
                                    accent_hex="#FF5A67",
                                    width_px=235,
                                ),
                                0,
                                0,
                            )
                        )
                    if enemy.get("phase2"):
                        e_badges.append(
                            (
                                "♛",
                                "#F6C85F",
                                build_rich_tooltip_html(
                                    f"Phase II — {enemy['name']}",
                                    subtitle="ENRAGED BOSS PHASE",
                                    description="Triggered below 50% HP with surging Fury and emergency Shield.",
                                    accent_hex="#F6C85F",
                                    width_px=235,
                                ),
                                0,
                                0,
                            )
                        )
                    if enemy.get("frenzied"):
                        fr = int(enemy.get("frenzy_rounds", 1) or 1)
                        e_badges.append(
                            (
                                "⚡",
                                "#FF5A67",
                                build_rich_tooltip_html(
                                    f"Frenzied — {enemy['name']}",
                                    subtitle=f"+20% ATTACK • {fr} {'TURN' if fr == 1 else 'TURNS'} LEFT",
                                    description="Rallied by War-Drums or Boss Fury: deals +20% bonus Attack damage.",
                                    accent_hex="#FF5A67",
                                    width_px=240,
                                ),
                                fr,
                                0,
                            )
                        )
                    if enemy.get("guarding"):
                        gr = int(enemy.get("guard_rounds", 1) or 1)
                        e_badges.append(
                            (
                                "🛡",
                                "#56D4E0",
                                build_rich_tooltip_html(
                                    f"Guarding — {enemy['name']}",
                                    subtitle=f"{gr} {'TURN' if gr == 1 else 'TURNS'} REMAINING",
                                    description="Forces Hero single-target attacks onto this enemy.",
                                    accent_hex="#56D4E0",
                                    width_px=235,
                                ),
                                gr,
                                0,
                            )
                        )
                    if enemy.get("marked"):
                        mr = int(enemy.get("marked_rounds", 1) or 1)
                        e_badges.append(
                            (
                                "🎯",
                                "#F6C85F",
                                build_rich_tooltip_html(
                                    f"Marked — {enemy['name']}",
                                    subtitle=f"+25% DAMAGE TAKEN • {mr} {'TURN' if mr == 1 else 'TURNS'} LEFT",
                                    description="Takes +25% bonus damage from all hits and draws Hero focus fire.",
                                    accent_hex="#F6C85F",
                                    width_px=245,
                                ),
                                mr,
                                0,
                            )
                        )
                    if int(enemy.get("venom", 0) or 0) > 0:
                        ev_cnt = int(enemy["venom"])
                        ev_dmg = int(enemy.get("venom_dmg", ev_cnt * 6) or ev_cnt * 6)
                        e_badges.append(
                            (
                                "☠",
                                "#C084FC",
                                build_rich_tooltip_html(
                                    f"Blight Venom ×{ev_cnt} — {enemy['name']}",
                                    subtitle=f"~{ev_dmg} POISON DMG / ROUND",
                                    description="Stacking Alchemist poison dealing damage at the start of every enemy turn.",
                                    accent_hex="#C084FC",
                                    width_px=245,
                                ),
                                0,
                                ev_cnt,
                            )
                        )
                    if enemy.get("weakened"):
                        wr = int(enemy.get("weakened_rounds", 1) or 1)
                        e_badges.append(
                            (
                                "⬇",
                                "#7EC8E3",
                                build_rich_tooltip_html(
                                    f"Weakened — {enemy['name']}",
                                    subtitle=f"-35% ATTACK • {wr} {'TURN' if wr == 1 else 'TURNS'} LEFT",
                                    description="Enemy attack damage is reduced by 35%.",
                                    accent_hex="#7EC8E3",
                                    width_px=235,
                                ),
                                wr,
                                0,
                            )
                        )
                    if enemy.get("stunned"):
                        sr = int(enemy.get("stunned_rounds", 1) or 1)
                        e_badges.append(
                            (
                                "💫",
                                "#F6C85F",
                                build_rich_tooltip_html(
                                    f"Stunned — {enemy['name']}",
                                    subtitle=f"SKIPS TURN • {sr} {'TURN' if sr == 1 else 'TURNS'} LEFT",
                                    description="Incapacitated and will skip its next combat turn.",
                                    accent_hex="#F6C85F",
                                    width_px=235,
                                ),
                                sr,
                                0,
                            )
                        )
                    if e_badges:
                        total_bw = sum(
                            (26.0 if stks > 0 else 22.0) + 4.5
                            for _, _, _, _, stks in e_badges
                        ) - 4.5
                        cur_bx = ex - total_bw / 2.0
                        cur_by = eb_rect.bottom() + 4.0
                        for sym, acc, tip, rnds, stks in e_badges:
                            cur_bx = self._draw_status_badge(
                                painter, cur_bx, cur_by, sym, acc, tip, rounds=rnds, stacks=stks
                            )

            # --- Draw Active Simultaneous Projectiles / Beams / Slash Arcs ---
            if self._active_actor and self._hit_targets:
                start_pt = self._unit_center(self._active_actor, hero_pos, enemy_pos, w, h)
                for tid in self._hit_targets:
                    end_pt = self._unit_center(tid, hero_pos, enemy_pos, w, h)
                    self._draw_projectile_or_vfx(painter, start_pt, end_pt)

            # --- Draw Expanding Shockwave Rings ---
            for sw in self._shockwaves:
                u = sw["age"]
                r = sw["r"] + (sw["max_r"] - sw["r"]) * (1.0 - (1.0 - u) ** 2)
                alpha = int(215 * (1.0 - u))
                c = QColor(sw["color"])
                c.setAlpha(max(0, alpha))
                painter.setPen(QPen(c, max(1.5, 4.2 * (1.0 - u))))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(sw["x"], sw["y"]), r, r)

            # --- Draw Physics Particles ---
            for p in self._particles:
                life_frac = max(0.0, 1.0 - p["age"] / max(0.05, p["life"]))
                alpha = int(245 * life_frac)
                col = QColor(p["color"])
                col.setAlpha(alpha)
                sz = p["size"] * (0.45 + 0.55 * life_frac)
                px_p, py_p = p["x"], p["y"]
                shape = p["shape"]
                if shape == "plus":
                    painter.setPen(QPen(col, 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    painter.drawLine(QPointF(px_p - sz, py_p), QPointF(px_p + sz, py_p))
                    painter.drawLine(QPointF(px_p, py_p - sz), QPointF(px_p, py_p + sz))
                elif shape == "shard":
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(col)
                    poly = QPainterPath()
                    poly.moveTo(px_p, py_p - sz * 1.2)
                    poly.lineTo(px_p + sz * 0.7, py_p)
                    poly.lineTo(px_p, py_p + sz * 1.2)
                    poly.lineTo(px_p - sz * 0.7, py_p)
                    poly.closeSubpath()
                    painter.drawPath(poly)
                elif shape == "droplet":
                    painter.setPen(QPen(QColor(220, 255, 210, alpha // 2), 1.0))
                    painter.setBrush(col)
                    painter.drawEllipse(QPointF(px_p, py_p), sz, sz * 1.15)
                else:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(col)
                    painter.drawEllipse(QPointF(px_p, py_p), sz * 0.85, sz * 0.85)

            # --- Draw Animated Floating Callouts ---
            for pop in self._popups:
                age = pop["age"]
                float_y = pop["y"] - age * 48.0
                alpha = int(255 * max(0.0, 1.0 - age * age))
                scale_boost = 1.22 if (pop["is_crit"] and age < 0.25) else 1.0
                pt_sz = int((14 if pop["is_crit"] else 11) * scale_boost)
                pf = QFont("Segoe UI", pt_sz)
                pf.setBold(True)
                painter.setFont(pf)
                painter.setPen(QColor(6, 8, 12, alpha))
                painter.drawText(QRectF(pop["x"] - 108, float_y - 14, 216, 28), Qt.AlignmentFlag.AlignCenter, pop["text"])
                col = QColor(pop["color"])
                col.setAlpha(alpha)
                painter.setPen(col)
                painter.drawText(QRectF(pop["x"] - 110, float_y - 16, 220, 28), Qt.AlignmentFlag.AlignCenter, pop["text"])

            # --- Draw Floating Forged-Slate Signature Skill Crest Banners ---
            for sc in self._skill_callouts:
                age = sc["age"]
                fade_in = min(1.0, age / 0.16)
                fade_out = 1.0 if age < 0.68 else max(0.0, (1.0 - age) / 0.32)
                alpha_f = fade_in * fade_out
                if alpha_f <= 0.02:
                    continue
                tier = sc["tier"]
                s_name = sc["skill_name"].upper()
                if tier == "awakened":
                    prefix, text_hex, bg_hex = "🔥 AWAKENED • ", "#FFE8D6", "#2A1312"
                elif tier == "boss":
                    prefix, text_hex, bg_hex = "♛ ", "#FFD4D8", "#28131A"
                elif tier == "hero":
                    prefix, text_hex, bg_hex = "✦ ", "#FFF0B3", "#1A1F2E"
                else:
                    prefix, text_hex, bg_hex = "⚡ ", "#E2E8F0", "#171E2E"
                full_txt = f"{prefix}{s_name}"

                sf = QFont("Segoe UI", 10 if tier in ("awakened", "boss") else 9)
                sf.setBold(True)
                painter.setFont(sf)
                bw = max(136.0, min(260.0, len(full_txt) * 7.6 + 26.0))
                bh = 25.0
                rise = 16.0 * (1.0 - (1.0 - fade_in) ** 2) + age * 14.0
                cx_b = sc["x"] + (42.0 if sc["is_hero"] else -24.0)
                bx = max(16.0, min(w - bw - 16.0, cx_b - bw / 2.0))
                by = max(50.0, min(h - bh - 34.0, sc["y"] - 62.0 - rise))
                brect = QRectF(bx, by, bw, bh)

                painter.save()
                painter.setOpacity(alpha_f)
                bp = QPainterPath()
                bp.addRoundedRect(brect, 7.0, 7.0)
                bg_c = QColor(bg_hex)
                bg_c.setAlpha(238)
                painter.fillPath(bp, bg_c)
                acc_c = QColor(sc["color"])
                painter.setPen(QPen(acc_c, 1.8 if tier in ("awakened", "boss") else 1.4))
                painter.drawPath(bp)
                painter.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
                painter.drawRoundedRect(brect.adjusted(2.0, 2.0, -2.0, -2.0), 5.0, 5.0)
                painter.setPen(QColor(text_hex))
                painter.drawText(brect, Qt.AlignmentFlag.AlignCenter, full_txt)
                painter.restore()

            if self._flash_alpha > 2.0:
                fc = QColor(self._flash_color)
                fc.setAlpha(int(min(70.0, self._flash_alpha)))
                painter.setPen(QPen(fc, 8.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect.adjusted(4, 4, -4, -4), 10.0, 10.0)

            painter.setPen(QPen(QColor("#3A4661"), 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 10.0, 10.0)

    def paintEvent(self, _event: object) -> None:
        iw, ih = max(1, self.width()), max(1, self.height())
        w, h = float(iw), float(ih)
        painter = QPainter(self)
        try:
            self._paint_battle_scene(painter, w, h)
            if self._frosted and self._frost_alpha > 0.01:
                if self._blur_cache is None or self._blur_cache_size != (iw, ih):
                    raw = QPixmap(iw, ih)
                    raw.fill(QColor("#10141D"))
                    rp = QPainter(raw)
                    try:
                        self._paint_battle_scene(rp, w, h)
                    finally:
                        rp.end()
                    small = raw.scaled(
                        max(24, iw // 9),
                        max(16, ih // 9),
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self._blur_cache = small.scaled(
                        iw,
                        ih,
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self._blur_cache_size = (iw, ih)

                painter.save()
                painter.setOpacity(min(1.0, self._frost_alpha))
                painter.drawPixmap(0, 0, self._blur_cache)
                painter.fillRect(QRectF(0.0, 0.0, w, h), QColor(11, 16, 26, int(162 * min(1.0, self._frost_alpha))))
                painter.setPen(QPen(QColor("#3A4661"), 1.6))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(QRectF(1.0, 1.0, w - 2.0, h - 2.0), 10.0, 10.0)
                painter.restore()
        finally:
            painter.end()


class _LootChestOverlayWidget(QWidget):
    """Pure QPainter ~860ms animated Victory Loot Chest opening over the frosted battlefield."""

    def __init__(
        self,
        is_boss: bool,
        on_opened: Callable[[], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._is_boss = bool(is_boss)
        self._on_opened = on_opened
        self._elapsed_ms = 0
        self._duration_ms = 860
        self._done = False
        rng = random.Random(202608 if is_boss else 202601)
        palette = (
            ("#F6C85F", "#C084FC", "#FFE8A3", "#56D4E0")
            if is_boss
            else ("#F6C85F", "#56D4E0", "#6BBF7A", "#FFE8A3")
        )
        self._sparks: list[dict[str, float | str]] = [
            {
                "ang": rng.uniform(-math.pi * 0.92, -math.pi * 0.08),
                "spd": rng.uniform(75.0, 210.0),
                "sz": rng.uniform(2.5, 5.5),
                "col": rng.choice(palette),
            }
            for _ in range(34 if is_boss else 24)
        ]
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def skip_now(self) -> None:
        if self._done:
            return
        self._done = True
        self.stop()
        self.hide()
        self._on_opened()

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.skip_now()
            event.accept()
            return
        super().mousePressEvent(event)

    def _tick(self) -> None:
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._duration_ms:
            self.skip_now()
            return
        self.update()

    def paintEvent(self, _event: object) -> None:
        w, h = float(self.width()), float(self.height())
        if w < 40 or h < 40:
            return
        t = min(1.0, self._elapsed_ms / float(self._duration_ms))
        cx, cy = w * 0.5, h * 0.52

        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            # Fade out gracefully in final 18% so cards pop cleanly in place
            overall_op = 1.0 if t < 0.78 else max(0.0, 1.0 - (t - 0.78) / 0.22)
            painter.setOpacity(overall_op)

            # Expanding golden light rays when lid bursts open (t >= 0.36)
            if t >= 0.36:
                rt = min(1.0, (t - 0.36) / 0.52)
                glow_r = 70.0 + rt * 175.0
                grad = QRadialGradient(QPointF(cx, cy - 12.0), glow_r)
                c0 = QColor("#F6C85F" if not self._is_boss else "#FFE8A3")
                c0.setAlpha(int((1.0 - rt * 0.55) * 195))
                c1 = QColor("#C084FC" if self._is_boss else "#56D4E0")
                c1.setAlpha(int((1.0 - rt * 0.7) * 95))
                grad.setColorAt(0.0, c0)
                grad.setColorAt(0.5, c1)
                grad.setColorAt(1.0, QColor(0, 0, 0, 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(grad)
                painter.drawEllipse(QPointF(cx, cy - 12.0), glow_r, glow_r * 0.75)

                # Radial rays fanning upward from open chest
                for i in range(7):
                    ang = -math.pi * 0.86 + i * (math.pi * 0.72 / 6.0)
                    ray_len = 80.0 + rt * 135.0
                    rx = cx + math.cos(ang) * ray_len
                    ry = (cy - 16.0) + math.sin(ang) * ray_len
                    rc = QColor("#FFE8A3")
                    rc.setAlpha(int((1.0 - rt * 0.65) * 130))
                    painter.setPen(QPen(rc, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    painter.drawLine(QPointF(cx, cy - 16.0), QPointF(rx, ry))

            # Chest tremble before opening (t < 0.38)
            jx = math.sin(t * 95.0) * 4.5 if t < 0.38 else 0.0
            jy = abs(math.cos(t * 70.0)) * -3.0 if t < 0.38 else 0.0
            scale = 0.86 + 0.14 * min(1.0, t / 0.18)
            if t >= 0.36:
                scale += 0.08 * math.sin(min(1.0, (t - 0.36) / 0.25) * math.pi)

            bw, bh = 112.0 * scale, 64.0 * scale
            bx = cx - bw * 0.5 + jx
            by = cy - bh * 0.32 + jy

            # Chest base (dark painted iron-wood with gold trim)
            base_rect = QRectF(bx, by, bw, bh)
            base_grad = QLinearGradient(base_rect.topLeft(), base_rect.bottomLeft())
            base_grad.setColorAt(0.0, QColor("#2A2238" if self._is_boss else "#232B3D"))
            base_grad.setColorAt(1.0, QColor("#141824"))
            painter.setBrush(base_grad)
            trim_col = QColor("#F6C85F")
            painter.setPen(QPen(trim_col, 2.4))
            painter.drawRoundedRect(base_rect, 9.0, 9.0)

            # Vertical gold iron bands
            painter.setPen(QPen(QColor("#E5B94C"), 2.0))
            painter.drawLine(QPointF(bx + bw * 0.24, by + 2.0), QPointF(bx + bw * 0.24, by + bh - 2.0))
            painter.drawLine(QPointF(bx + bw * 0.76, by + 2.0), QPointF(bx + bw * 0.76, by + bh - 2.0))

            # Center clasp emblem
            clasp = QRectF(cx - 10.0 + jx, by - 4.0, 20.0, 20.0)
            painter.setBrush(QColor("#F6C85F"))
            painter.setPen(QPen(QColor("#3D2E14"), 1.6))
            painter.drawRoundedRect(clasp, 4.0, 4.0)

            # Chest Lid (lifts & tilts open smoothly at t >= 0.36)
            open_p = 0.0 if t < 0.36 else min(1.0, (t - 0.36) / 0.24)
            lid_h = 28.0 * scale
            lid_lift = open_p * 30.0
            lid_rect = QRectF(bx - 3.0, by - lid_h + 6.0 - lid_lift, bw + 6.0, lid_h)
            lid_grad = QLinearGradient(lid_rect.topLeft(), lid_rect.bottomLeft())
            lid_grad.setColorAt(0.0, QColor("#3B2B52" if self._is_boss else "#2E3A52"))
            lid_grad.setColorAt(1.0, QColor("#1D2333"))
            painter.setBrush(lid_grad)
            painter.setPen(QPen(trim_col, 2.4))
            painter.drawRoundedRect(lid_rect, 10.0, 10.0)

            # Bright inner treasure glow bar once lid opens
            if open_p > 0.05:
                inner_glow = QColor("#FFE8A3")
                inner_glow.setAlpha(int(open_p * 230))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(inner_glow)
                painter.drawRoundedRect(QRectF(bx + 8.0, by - 5.0, bw - 16.0, 10.0), 5.0, 5.0)

                # Bursting reward sparks
                st = min(1.0, (t - 0.36) / 0.56)
                for sp in self._sparks:
                    ang = float(sp["ang"])
                    dist = float(sp["spd"]) * (1.0 - (1.0 - st) ** 2.2)
                    sx = cx + math.cos(ang) * dist
                    sy = (cy - 12.0) + math.sin(ang) * dist + (st * st) * 28.0
                    sc = QColor(str(sp["col"]))
                    sc.setAlpha(int((1.0 - st) * 245))
                    painter.setBrush(sc)
                    rad = float(sp["sz"]) * (1.0 - 0.4 * st)
                    painter.drawEllipse(QPointF(sx, sy), rad, rad)

            # Caption below chest
            f = painter.font()
            f.setBold(True)
            f.setPointSize(11)
            painter.setFont(f)
            painter.setPen(QColor("#FFE8A3"))
            painter.drawText(
                QRectF(20.0, by + bh + 16.0, w - 40.0, 26.0),
                Qt.AlignmentFlag.AlignCenter,
                "♛ OPENING BOSS TROPHY CHEST…" if self._is_boss else "✦ OPENING BATTLE SPOILS CHEST…",
            )
        finally:
            painter.end()


class _BattleStageHost(QWidget):
    """Stacks the full-bleed _BattleStageCanvas underneath optional Loot Chest & Reward Card overlays."""

    def __init__(self, canvas: _BattleStageCanvas, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(720, 440)
        self._canvas = canvas
        self._canvas.setParent(self)
        self._overlays: list[QWidget] = []

    def add_overlay(self, widget: QWidget) -> None:
        widget.setParent(self)
        widget.setGeometry(self.rect())
        self._overlays.append(widget)
        widget.raise_()

    def remove_overlay(self, widget: Optional[QWidget]) -> None:
        if widget is None:
            return
        if widget in self._overlays:
            self._overlays.remove(widget)
        if hasattr(widget, "stop") and callable(getattr(widget, "stop")):
            try:
                widget.stop()
            except Exception:
                pass
        for child in widget.findChildren(QWidget):
            if hasattr(child, "stop") and callable(getattr(child, "stop")):
                try:
                    child.stop()
                except Exception:
                    pass
        widget.hide()
        widget.deleteLater()

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        r = self.rect()
        self._canvas.setGeometry(r)
        for ov in list(self._overlays):
            ov.setGeometry(r)


class BattleArenaWidget(QWidget):
    """Full-Stage animated Multi-Enemy Auto-Battle player with In-Battle Frosted Loot Chest Rewards & Live Action Log."""

    def __init__(
        self,
        replay: dict[str, Any],
        on_finished: Callable[[], None],
        parent: Optional[QWidget] = None,
        initial_speed: float = 1.0,
        on_speed_changed: Optional[Callable[[float], None]] = None,
        reward_widget_factory: Optional[Callable[[], QWidget]] = None,
        defeat_widget_factory: Optional[Callable[[], QWidget]] = None,
        start_at_rewards: bool = False,
        on_battle_watched: Optional[Callable[[], None]] = None,
        is_boss_chest: bool = False,
    ) -> None:
        super().__init__(parent)
        self._replay = replay
        self._events: list[dict[str, Any]] = list(replay.get("events", []))
        self._on_finished = on_finished
        self._on_speed_changed = on_speed_changed
        self._reward_widget_factory = reward_widget_factory
        self._defeat_widget_factory = defeat_widget_factory
        self._on_battle_watched = on_battle_watched
        self._is_boss_chest = bool(is_boss_chest)
        self._chest_overlay: Optional[_LootChestOverlayWidget] = None
        self._blood_overlay: Optional[DefeatBloodFillOverlay] = None
        self._reward_overlay: Optional[QWidget] = None
        self._chest_delay_timer: Optional[QTimer] = None
        self._index: int = 0
        self._speed: float = initial_speed if initial_speed in (1.0, 2.0, 4.0) else 1.0
        self._paused: bool = False
        self._finished: bool = False
        self._beat_ms: int = 860
        self._last_logged_round: int = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # Sleek 1-Row Active Battle Buffs Bar (Tonics + Region Blessings + Hoverable Equipped Relics)
        lay.addWidget(self._build_active_buffs_bar(replay))

        init_enemies = _normalize_enemies(replay.get("initial_enemies"), replay.get("initial_enemy"))
        self._init_enemies = init_enemies
        enc_lbl = replay.get("encounter_label") or replay.get("trait_name", "")
        self._start_banner = f"⚔ Clash vs. {replay.get('enemy_name', 'Foes')}  •  {enc_lbl}"

        self._canvas = _BattleStageCanvas()
        self._canvas.set_snapshot(
            biome_id=str(replay.get("biome_id", "ashen_steppe")),
            heroes=list(replay.get("initial_heroes", [])),
            enemies=init_enemies,
            banner_text=self._start_banner,
        )
        self._stage_host = _BattleStageHost(self._canvas, self)
        lay.addWidget(self._stage_host, 5)

        # Compact Post-Battle MVP / Stats Strip (revealed when battle ends!)
        self._mvp_frame = QFrame()
        self._mvp_frame.setStyleSheet(
            "background-color: #161D2B; border: 1px solid #3A4661; border-radius: 6px; padding: 3px 8px;"
        )
        mvp_lay = QHBoxLayout(self._mvp_frame)
        mvp_lay.setContentsMargins(6, 3, 6, 3)
        self._mvp_lbl = QLabel("")
        self._mvp_lbl.setWordWrap(True)
        self._mvp_lbl.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 700;")
        mvp_lay.addWidget(self._mvp_lbl)
        self._mvp_frame.setVisible(False)
        lay.addWidget(self._mvp_frame)

        # Playback Controls Row
        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        self._progress_lbl = QLabel("Live Auto-Battle • Watch your squad clash!")
        self._progress_lbl.setStyleSheet("color: #CBD5E1; font-size: 12px; font-weight: 700;")
        ctrl.addWidget(self._progress_lbl, 1)

        self._btn_1x = QPushButton("1×")
        self._btn_1x.setFixedWidth(44)
        self._btn_1x.setToolTip(build_rich_tooltip_html("Normal Speed (1×)", subtitle="HOTKEY: 1", description="Play battle animations at standard pace.", accent_hex="#56D4E0", width_px=220))
        self._btn_1x.clicked.connect(lambda _c=False: self._set_speed(1.0, persist=True))
        ctrl.addWidget(self._btn_1x)

        self._btn_2x = QPushButton("2×")
        self._btn_2x.setFixedWidth(44)
        self._btn_2x.setToolTip(build_rich_tooltip_html("Fast Speed (2×)", subtitle="HOTKEY: 2", description="Play battle animations at double speed.", accent_hex="#56D4E0", width_px=220))
        self._btn_2x.clicked.connect(lambda _c=False: self._set_speed(2.0, persist=True))
        ctrl.addWidget(self._btn_2x)

        self._btn_4x = QPushButton("4×")
        self._btn_4x.setFixedWidth(44)
        self._btn_4x.setToolTip(build_rich_tooltip_html("Turbo Speed (4×)", subtitle="HOTKEY: 4", description="Play battle animations at quadruple speed.", accent_hex="#56D4E0", width_px=220))
        self._btn_4x.clicked.connect(lambda _c=False: self._set_speed(4.0, persist=True))
        ctrl.addWidget(self._btn_4x)

        self._btn_pause = QPushButton("⏸ Pause")
        self._btn_pause.setFixedWidth(84)
        self._btn_pause.setToolTip(build_rich_tooltip_html("Pause / Resume", subtitle="HOTKEY: SPACE", description="Freeze or resume live combat playback.", accent_hex="#F6C85F", width_px=220))
        self._btn_pause.clicked.connect(self._toggle_pause)
        ctrl.addWidget(self._btn_pause)

        self._btn_skip = QPushButton("Skip >>")
        self._btn_skip.setToolTip(build_rich_tooltip_html("Skip to Results", subtitle="HOTKEY: S", description="Fast-forward to battle end and reveal the full Action Log.", accent_hex="#F6C85F", width_px=235))
        self._btn_skip.clicked.connect(self.skip_to_end)
        ctrl.addWidget(self._btn_skip)

        self._btn_replay = QPushButton("↻ Replay")
        self._btn_replay.setToolTip(build_rich_tooltip_html("Replay Battle", subtitle="HOTKEY: R", description="Watch this encounter from Round 1 again.", accent_hex="#56D4E0", width_px=220))
        self._btn_replay.clicked.connect(self._restart_replay)
        self._btn_replay.setVisible(False)
        ctrl.addWidget(self._btn_replay)

        self._btn_continue = QPushButton("Continue →")
        self._btn_continue.setObjectName("primaryBtn")
        self._btn_continue.setToolTip(build_rich_tooltip_html("Continue", subtitle="HOTKEY: ENTER", description="Close the arena and proceed to your rewards.", accent_hex="#6BBF7A", width_px=220))
        self._btn_continue.clicked.connect(self._on_continue_clicked)
        self._btn_continue.setVisible(False)
        ctrl.addWidget(self._btn_continue)

        lay.addLayout(ctrl)

        # Compact Bottom Scrollable Color-Coded Action Log
        self._log_box = QTextEdit(self)
        self._log_box.setReadOnly(True)
        self._log_box.setFixedHeight(144)
        self._log_box.setStyleSheet(
            "QTextEdit { background-color: #0D121B; color: #CBD5E1; border: 1px solid #2C374F; "
            "border-radius: 7px; padding: 5px 8px; font-family: 'Segoe UI', sans-serif; font-size: 11px; }"
        )
        lay.addWidget(self._log_box)

        self._beat_timer = QTimer(self)
        self._beat_timer.timeout.connect(self._step_next_event)

        self._frame_timer = QTimer(self)
        self._frame_timer.setInterval(18)
        self._frame_timer.timeout.connect(self._tick_frame)

        self._set_speed(self._speed, persist=False)
        self._log_opening_header()
        won_replay = bool(self._replay.get("victory", False))
        can_jump_inline = (
            start_at_rewards
            and (
                (won_replay and self._reward_widget_factory is not None)
                or ((not won_replay) and self._defeat_widget_factory is not None)
            )
        )
        if can_jump_inline:
            # Reopened Campfire after already watching this fight: jump straight to inline Reward/Defeat overlay + full Log!
            for ev in self._events:
                self._log_event(ev)
            self._index = len(self._events)
            if self._events:
                self._canvas.trigger_event(self._events[-1], immediate=True)
            self._complete(immediate_rewards=True)
            return
        self._frame_timer.start()
        if self._events:
            QTimer.singleShot(380, self._step_next_event)
        else:
            QTimer.singleShot(300, self._complete)

    def _build_active_buffs_bar(self, replay: dict[str, Any]) -> QFrame:
        """Build a sleek 1-row bar above the Battle Canvas showing Active Tonics, Blessings & Relics."""
        rarity_cols = RARITY_COLORS

        def _pill(text: str, fg: str, bg: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setStyleSheet(
                f"color: {fg}; background: {bg}; border: 1px solid {fg}; "
                "border-radius: 5px; padding: 2px 6px; font-size: 10px; font-weight: 700;"
            )
            return lbl

        def _tip(title: str, sub: str, body: str) -> str:
            return (
                "<div style='width:265px; color:#E2E8F0; font-size:11px; line-height:1.35;'>"
                f"<div style='font-weight:800; color:#F6C85F;'>{html.escape(title)}</div>"
                f"<div style='color:#94A3B8; font-size:10px; margin-bottom:4px;'>{html.escape(sub)}</div>"
                f"<div>{html.escape(body)}</div>"
                "</div>"
            )

        bar = QFrame()
        bar.setStyleSheet(
            "QFrame { background-color: #141A26; border: 1px solid #2A354D; border-radius: 7px; }"
        )
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(9, 4, 9, 4)
        bl.setSpacing(6)

        tonics = list(replay.get("active_tonics_info") or [])
        blessings = list(replay.get("active_blessings_info") or [])
        relics = list(replay.get("equipped_relics_info") or [])

        if tonics:
            for t in tonics:
                t_name = str(t.get("name", "Tonic"))
                t_tags = [str(x) for x in t.get("tags", []) if str(x) != "1 Fight"]
                t_eff = " • ".join(t_tags[:2])
                t_col = rarity_cols.get(str(t.get("rarity", "common")), "#56D4E0")
                p = _pill(f"⚗ {t_name}: {t_eff}" if t_eff else f"⚗ {t_name}", t_col, "#102833")
                p.setToolTip(
                    build_rich_tooltip_html(
                        t_name,
                        subtitle=f"{str(t.get('rarity', 'common')).title()} War Tonic • CONSUMED THIS BATTLE",
                        bullets=[(x, "") for x in t_tags],
                        description=str(t.get("description", "")),
                        accent_hex=t_col,
                    )
                )
                bl.addWidget(p)

        if blessings:
            for b in blessings:
                b_name = str(b.get("name", "Blessing"))
                b_tags = [str(x) for x in b.get("tags", []) if str(x) != "Until Boss Falls"]
                b_eff = " • ".join(b_tags[:2])
                b_col = rarity_cols.get(str(b.get("rarity", "common")), "#6BBF7A")
                p = _pill(f"✦ {b_name}: {b_eff}" if b_eff else f"✦ {b_name}", b_col, "#10291D")
                p.setToolTip(
                    build_rich_tooltip_html(
                        b_name,
                        subtitle=f"{str(b.get('rarity', 'common')).title()} Region Blessing • ACTIVE THIS REGION",
                        bullets=[(x, "") for x in b_tags],
                        description=str(b.get("description", "")),
                        accent_hex=b_col,
                    )
                )
                bl.addWidget(p)

        if not tonics and not blessings:
            none_lbl = QLabel("⚗ No Active Tonics or Region Blessings")
            none_lbl.setStyleSheet("color: #64748B; font-size: 10.5px; font-weight: 600; border: none;")
            bl.addWidget(none_lbl)

        bl.addStretch(1)

        if relics:
            rlbl = QLabel(f"Relics ({len(relics)}):")
            rlbl.setStyleSheet("color: #94A3B8; font-size: 10px; font-weight: 800; border: none;")
            bl.addWidget(rlbl)
            for r in relics:
                rid = str(r.get("relic_id", ""))
                r_col = rarity_cols.get(str(r.get("rarity", "common")), "#CBD5E1")
                ic = QLabel()
                ic.setStyleSheet("border: none;")
                ic.setPixmap(load_pixmap("relics", rid, 24, 24, border_radius=5, border_hex=r_col))
                tier = int(r.get("tier", 0))
                pol = int(r.get("temp_polish", 0))
                ic.setToolTip(
                    build_relic_tooltip_html(
                        rid,
                        tier,
                        temp_polish=pol,
                        is_equipped=True,
                        compact_footer=True,
                    )
                )
                bl.addWidget(ic)

        return bar

    def _log_opening_header(self) -> None:
        self._log_box.clear()
        self._last_logged_round = 0
        foes_str = ", ".join(e.get("name", "Foe") for e in self._init_enemies)
        self._append_log_html(
            f"<span style='color:#F6C85F; font-weight:700;'>⚔ Battle Start:</span> "
            f"<span style='color:#E2E8F0;'>{html.escape(foes_str)}</span>"
        )
        tonics = list(self._replay.get("active_tonics_info") or [])
        blessings = list(self._replay.get("active_blessings_info") or [])
        if tonics:
            t_str = ", ".join(
                f"{t['name']} ({' / '.join(x for x in t.get('tags', []) if x != '1 Fight')})"
                for t in tonics
            )
            self._append_log_html(
                f"<span style='color:#56D4E0; font-weight:700;'>⚗ Active Tonics:</span> "
                f"<span style='color:#CBD5E1;'>{html.escape(t_str)}</span>"
            )
        if blessings:
            b_str = ", ".join(
                f"{b['name']} ({' / '.join(x for x in b.get('tags', []) if x != 'Until Boss Falls')})"
                for b in blessings
            )
            self._append_log_html(
                f"<span style='color:#6BBF7A; font-weight:700;'>✦ Region Blessings:</span> "
                f"<span style='color:#CBD5E1;'>{html.escape(b_str)}</span>"
            )

    def _append_log_html(self, fragment: str) -> None:
        self._log_box.append(fragment)
        sb = self._log_box.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    def _log_event(self, ev: dict[str, Any]) -> None:
        rnd = int(ev.get("round", 0))
        if rnd > 0 and rnd != self._last_logged_round:
            self._last_logged_round = rnd
            self._append_log_html(
                f"<span style='color:#64748B; font-weight:700;'>── Round {rnd} ──</span>"
            )
        kind = str(ev.get("kind", ""))
        col = str(ev.get("color", "#CBD5E1"))
        icon = {
            "attack": "⚔",
            "skill": "★",
            "heal": "♥",
            "dodge": "💨",
            "dot": "☠",
            "stun": "⚡",
            "thorns": "✿",
            "boss_trait": "♛",
            "enemy_attack": "🗡",
            "enemy_skill": "◈",
            "enrage": "🔥",
            "ko_shield": "🛡",
        }.get(kind, "•")
        bold = " font-weight:700;" if (ev.get("is_crit") or kind in ("skill", "boss_trait", "heal", "enrage")) else ""
        label_esc = html.escape(str(ev.get("label", "")))
        self._append_log_html(f"<span style='color:{col};{bold}'>{icon} {label_esc}</span>")

    def _set_speed(self, mult: float, persist: bool = False) -> None:
        self._speed = mult
        if persist and self._on_speed_changed is not None:
            self._on_speed_changed(mult)
        n = max(1, len(self._events))
        # Adaptive pacing: snappier ~600ms/action in large 5-enemy swarms, weighty ~920ms in smaller clashes
        if n >= 32:
            base_ms = 610
        elif n >= 20:
            base_ms = 760
        else:
            base_ms = 940
        self._beat_ms = max(150, int(base_ms / self._speed))
        self._beat_timer.setInterval(self._beat_ms)

        for b, val in ((self._btn_1x, 1.0), (self._btn_2x, 2.0), (self._btn_4x, 4.0)):
            b.setObjectName("primaryBtn" if abs(mult - val) < 0.01 else "")
            b.style().unpolish(b)
            b.style().polish(b)

    def handle_key_press(self, key: int) -> bool:
        """Keyboard shortcuts for snappy Campfire battles (Space/1/2/4/S/R/Enter)."""
        if key == Qt.Key.Key_1:
            self._set_speed(1.0, persist=True)
            return True
        if key == Qt.Key.Key_2:
            self._set_speed(2.0, persist=True)
            return True
        if key in (Qt.Key.Key_3, Qt.Key.Key_4):
            self._set_speed(4.0, persist=True)
            return True
        if key == Qt.Key.Key_Space and not self._finished:
            self._toggle_pause()
            return True
        if key == Qt.Key.Key_S and not self._finished:
            self.skip_to_end()
            return True
        if key == Qt.Key.Key_R and self._finished:
            self._restart_replay()
            return True
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._finished:
            if self._chest_overlay is not None and not self._chest_overlay._done:
                self._chest_overlay.skip_now()
                return True
            if self._reward_overlay is not None and hasattr(self._reward_overlay, "skip_active_animation"):
                if self._reward_overlay.skip_active_animation():
                    return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._finished and self._btn_continue.isVisible():
            self._on_continue_clicked()
            return True
        return False

    def _toggle_pause(self) -> None:
        if self._finished:
            return
        self._paused = not self._paused
        if self._paused:
            self._beat_timer.stop()
            self._btn_pause.setText("▶ Resume")
            self._progress_lbl.setText(f"⏸ Paused • Action {self._index} / {len(self._events)}")
        else:
            self._btn_pause.setText("⏸ Pause")
            if self._index < len(self._events):
                self._beat_timer.start()

    def _tick_frame(self) -> None:
        if self._paused:
            return
        dt_step = 18.0 / max(140.0, float(self._beat_ms) * 0.92)
        self._canvas.tick_animation(dt_step)

    def _step_next_event(self) -> None:
        if self._finished or self._paused:
            return
        if self._index >= len(self._events):
            self._complete()
            return
        ev = self._events[self._index]
        self._index += 1
        self._canvas.trigger_event(ev, immediate=False)
        self._log_event(ev)
        rnd = int(ev.get("round", 1))
        self._progress_lbl.setText(f"Round {rnd}  •  Action {self._index} / {len(self._events)}")
        if not self._beat_timer.isActive():
            self._beat_timer.start()

    def skip_to_end(self) -> None:
        if self._finished:
            return
        self._paused = False
        # Populate every remaining event into the scrollable Action Log so nothing is missed!
        while self._index < len(self._events):
            ev = self._events[self._index]
            self._index += 1
            self._log_event(ev)
        if self._events:
            self._canvas.trigger_event(self._events[-1], immediate=True)
        self._complete()

    def _build_mvp_text(self) -> str:
        summary = self._replay.get("combat_summary") or []
        if not summary:
            return ""
        parts: list[str] = []
        for s in summary:
            bits = [f"{int(s.get('damage_dealt', 0))} DMG"]
            if s.get("kills", 0) > 0:
                bits.append(f"{int(s['kills'])} KO")
            if s.get("healing_done", 0) > 0:
                bits.append(f"{int(s['healing_done'])} Heal")
            if s.get("damage_mitigated", 0) > 0:
                bits.append(f"{int(s['damage_mitigated'])} Blocked")
            ko_mark = " (KO)" if not s.get("alive", True) else ""
            parts.append(f"{s.get('short_name', s.get('name', 'Hero'))}{ko_mark}: {' · '.join(bits)}")
        return "📊 Battle Stats  —  " + "   |   ".join(parts)

    def _clear_reward_overlays(self) -> None:
        if self._chest_delay_timer is not None:
            self._chest_delay_timer.stop()
            self._chest_delay_timer = None
        if self._chest_overlay is not None:
            self._stage_host.remove_overlay(self._chest_overlay)
            self._chest_overlay = None
        if self._blood_overlay is not None:
            try:
                self._blood_overlay.stop()
                self._blood_overlay.hide()
                self._blood_overlay.deleteLater()
            except RuntimeError:
                pass
            self._blood_overlay = None
        if self._reward_overlay is not None:
            self._stage_host.remove_overlay(self._reward_overlay)
            self._reward_overlay = None

    def _begin_chest_reveal(self) -> None:
        self._chest_delay_timer = None
        if not self._finished or self._reward_widget_factory is None:
            return
        self._canvas.set_frosted(True, immediate=False)
        if not self._frame_timer.isActive():
            self._frame_timer.start()
        self._chest_overlay = _LootChestOverlayWidget(
            is_boss=self._is_boss_chest,
            on_opened=self._show_reward_cards,
        )
        self._stage_host.add_overlay(self._chest_overlay)
        self._chest_overlay.show()

    def _show_reward_cards(self) -> None:
        if self._chest_overlay is not None:
            self._stage_host.remove_overlay(self._chest_overlay)
            self._chest_overlay = None
        if self._reward_widget_factory is None or not self._finished:
            return
        self._canvas.set_frosted(True, immediate=True)
        self._reward_overlay = self._reward_widget_factory()
        self._stage_host.add_overlay(self._reward_overlay)
        self._reward_overlay.show()

    def _begin_defeat_blood_fill(self) -> None:
        self._chest_delay_timer = None
        if not self._finished or self._defeat_widget_factory is None:
            return
        slain_by = str(self._replay.get("enemy_name", ""))
        self._blood_overlay = DefeatBloodFillOverlay(
            self._stage_host,
            slain_by=slain_by,
            on_finished=self._show_defeat_summary,
        )

    def _show_defeat_summary(self) -> None:
        self._blood_overlay = None
        if self._defeat_widget_factory is None or not self._finished:
            return
        self._reward_overlay = self._defeat_widget_factory()
        self._stage_host.add_overlay(self._reward_overlay)
        self._reward_overlay.show()

    def _complete(self, immediate_rewards: bool = False) -> None:
        if self._finished:
            return
        self._finished = True
        self._paused = False
        self._beat_timer.stop()

        won = bool(self._replay.get("victory", False))
        rounds_n = int(self._replay.get("rounds", 0))
        has_inline_rewards = won and (self._reward_widget_factory is not None)
        has_inline_defeat = (not won) and (self._defeat_widget_factory is not None)
        has_inline_overlay = has_inline_rewards or has_inline_defeat
        if won:
            end_banner = (
                f"★ VICTORY in {rounds_n} Round(s)!"
                if has_inline_rewards
                else f"★ VICTORY in {rounds_n} Round(s)! — Review the Action Log or click Continue →"
            )
            self._canvas.set_end_banner(end_banner, "#6BBF7A")
            self._progress_lbl.setText(
                "★ VICTORY! Choose a reward above — or click ↻ Replay to rewatch."
                if has_inline_rewards
                else "★ VICTORY! Click Continue → to claim spoils."
            )
            self._append_log_html(
                f"<span style='color:#6BBF7A; font-weight:800;'>★ VICTORY after {rounds_n} round(s)!</span>"
            )
        else:
            end_banner = (
                f"☠ SLAIN (Round {rounds_n})"
                if has_inline_defeat
                else f"☠ SQUAD FALLEN (Round {rounds_n}) — Review the Action Log or click Continue →"
            )
            self._canvas.set_end_banner(end_banner, "#FF5A67")
            self._progress_lbl.setText(
                "☠ SLAIN — Review summary above or click ↻ Replay to rewatch."
                if has_inline_defeat
                else "☠ SQUAD FALLEN — Click Continue → to view Post-Defeat Summary."
            )
            self._append_log_html(
                f"<span style='color:#FF5A67; font-weight:800;'>☠ SQUAD FALLEN on Round {rounds_n}.</span>"
            )

        mvp_txt = self._build_mvp_text()
        if mvp_txt:
            self._mvp_lbl.setText(mvp_txt)
            self._mvp_frame.setVisible(True)

        self._btn_pause.setVisible(False)
        self._btn_skip.setVisible(False)
        self._btn_replay.setVisible(True)
        self._btn_continue.setVisible(not has_inline_overlay)

        if self._on_battle_watched is not None:
            self._on_battle_watched()

        if has_inline_rewards:
            if immediate_rewards:
                self._show_reward_cards()
            else:
                self._chest_delay_timer = QTimer(self)
                self._chest_delay_timer.setSingleShot(True)
                self._chest_delay_timer.timeout.connect(self._begin_chest_reveal)
                self._chest_delay_timer.start(480)
        elif has_inline_defeat:
            if immediate_rewards:
                self._show_defeat_summary()
            else:
                self._chest_delay_timer = QTimer(self)
                self._chest_delay_timer.setSingleShot(True)
                self._chest_delay_timer.timeout.connect(self._begin_defeat_blood_fill)
                self._chest_delay_timer.start(180)

    def _restart_replay(self) -> None:
        self._beat_timer.stop()
        self._clear_reward_overlays()
        self._finished = False
        self._paused = False
        self._index = 0
        self._mvp_frame.setVisible(False)
        self._btn_pause.setText("⏸ Pause")
        self._btn_pause.setVisible(True)
        self._btn_skip.setVisible(True)
        self._btn_replay.setVisible(False)
        self._btn_continue.setVisible(False)
        self._canvas.set_snapshot(
            biome_id=str(self._replay.get("biome_id", "ashen_steppe")),
            heroes=list(self._replay.get("initial_heroes", [])),
            enemies=self._init_enemies,
            banner_text=self._start_banner,
        )
        self._log_opening_header()
        if not self._frame_timer.isActive():
            self._frame_timer.start()
        if self._events:
            QTimer.singleShot(320, self._step_next_event)
        else:
            QTimer.singleShot(250, self._complete)

    def _on_continue_clicked(self) -> None:
        self.stop_timers()
        self._on_finished()

    def stop_timers(self) -> None:
        self._beat_timer.stop()
        self._frame_timer.stop()
        self._clear_reward_overlays()
