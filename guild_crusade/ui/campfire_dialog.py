"""Illustrated Dark Painted Fantasy Atlas Campfire Modal for Guild Crusade (v2).

Features:
- Bottom-to-top scrollable Slay-the-Spire Expedition Map with curved trails
- Large Zero-Spoiler Boss Showcase Card (Portrait + Boss Trait + Skull Tier)
- Embedded Live Animated Auto-Battle Arena (1x / 2x / Skip) for Skirmishes & Bosses
- Individual Hero HP bars in header + Ultra-Rare Permanent Mythic Heirloom reveals
- De-cluttered Citadel & Guild tab (3 sub-views + Dynamic Right-Side Selection Inspector)
- Isolated Sandbox Debug Tab when debug_mode is enabled
"""

from __future__ import annotations

import datetime
import html as _html
import math
import random
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Optional

from aqt.qt import (
    QApplication,
    QCheckBox,
    QColor,
    QDialog,
    QDrag,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLinearGradient,
    QMimeData,
    QPainter,
    QPainterPath,
    QPen,
    QPoint,
    QPointF,
    QProgressBar,
    QPushButton,
    QRadialGradient,
    QRectF,
    QScrollArea,
    QSpinBox,
    Qt,
    QTabWidget,
    QTimer,
    QVBoxLayout,
    QWidget,
)

from ..engine.content import (
    CITADEL_DISTRICTS,
    CITADEL_EXCHANGE_RATE,
    GREAT_WONDERS,
    GUILD_CLASSES,
    HERO_MAX_RANK,
    MAX_ACTIVE_REGION_BLESSINGS,
    MAX_ACTIVE_TONICS,
    MAX_EXPEDITION_RELICS,
    MAX_OUTPOST_PURCHASES,
    MAX_RELIC_FORGE_TIER,
    MAX_WHEEL_BANISHES,
    RARITY_COLORS,
    REGION_BLESSINGS,
    RELIC_DISMANTLE_INSIGHT,
    RELIC_DISMANTLE_SALVAGE,
    RELICS,
    WAR_TONICS,
    WHEEL_BANISH_REFUND_INSIGHT,
    WHEEL_BANISH_REFUND_SALVAGE,
    aggregate_party_and_citadel_mods,
    build_relic_tooltip_html,
    build_rich_tooltip_html,
    compute_hero_combat_stats,
    compute_party_combat_rating,
    district_upgrade_cost,
    effect_convert_payout,
    eternal_spire_cost,
    format_relic_live_tags,
    get_biome_by_id,
    get_relic_stat_breakdown,
    hero_promotion_cost,
    relic_dismantle_payout,
    relic_temper_cost,
    summarize_expedition_relic_buffs,
)
from ..engine.economy import get_flow_tier
from ..engine.models import AddonConfig, CampaignState, CollectionCalibration, ResourceBundle
from ..engine.storage import CrusadeStorage
from ..engine.world import (
    adjust_cards_per_turn,
    ascend_eternal_spire,
    build_weighted_crate_reel_strip,
    contribute_to_wonder,
    debug_advance_stage,
    debug_fill_tonics_and_blessings,
    debug_grant_sample_relics,
    debug_launch_test_battle,
    debug_launch_poi_preview,
    debug_launch_ultimates_debuffs_showcase,
    debug_preview_continent_complete,
    debug_preview_convoy,
    debug_preview_outpost,
    debug_preview_outpost_showcase,
    debug_preview_rich_battle_rewards,
    debug_preview_rich_haul_convoy,
    debug_preview_rich_haul_shrine,
    debug_preview_shrine,
    debug_trigger_relic_crate,
    debug_trigger_relic_swap,
    enter_map_node,
    exchange_citadel_resources,
    grant_ultra_rare_heirloom,
    promote_guild_class,
    reorder_party_member,
    resolve_node_choice,
    swap_party_member,
    sync_hero_hp_map,
    temper_relic,
    toggle_party_member,
    unlock_guild_class,
    upgrade_district,
)
from .assets import load_pixmap
from .battle_arena import BattleArenaWidget
from .map_canvas import RegionMapCanvas
from .views.poi_views import build_poi_fullscreen_widget
from .node_effects import (
    SHRINE_MOOD_COLORS,
    BattleRewardBackdrop,
    BloodFillSummaryCard,
    ContinentCeremonyBackdrop,
    ConvoyCrateDropCover,
    ConvoyStageBackdrop,
    DefeatStageBackdrop,
    OutpostStageBackdrop,
    RarePrismaticCard,
    RelicShatterTile,
    ShrineStageBackdrop,
    install_hover_tracker,
)

DIALOG_QSS = """
QDialog#GuildCrusadeCampfire {
    background-color: #0E121B;
    color: #E2E8F0;
    font-family: "Segoe UI", sans-serif;
}
QToolTip {
    background-color: #111724;
    color: #E2E8F0;
    border: 1px solid #4A5B7A;
    border-radius: 7px;
    padding: 7px 9px;
    font-family: "Segoe UI", sans-serif;
}
QLabel {
    color: #E2E8F0;
}
QTabWidget::pane {
    border: 1px solid #2A354D;
    background-color: #131926;
    border-radius: 9px;
}
QTabBar::tab {
    background-color: #161D2C;
    color: #94A3B8;
    padding: 8px 18px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    border: 1px solid transparent;
    margin-right: 4px;
    font-weight: 700;
}
QTabBar::tab:hover {
    background-color: #1E273A;
    color: #E2E8F0;
}
QTabBar::tab:selected {
    background-color: #1F283B;
    color: #E7C87B;
    border-top: 1px solid #4A5B7A;
    border-left: 1px solid #4A5B7A;
    border-right: 1px solid #4A5B7A;
    border-bottom: 2px solid #D4A853;
}
QFrame.cardBox {
    background-color: #161D2B;
    border: 1px solid #2C3850;
    border-radius: 10px;
}
QFrame.gameCard {
    background-color: #192132;
    border: 1px solid #33425E;
    border-radius: 9px;
}
QFrame.gameCardSelected {
    background-color: #23201A;
    border: 1.8px solid #D4A853;
    border-radius: 9px;
}
QFrame.gameCardGold {
    background-color: #211D15;
    border: 1.5px solid #B89342;
    border-radius: 9px;
}
QFrame.gameCardMythic {
    background-color: #211630;
    border: 1.8px solid #C084FC;
    border-radius: 9px;
}
QFrame.gameCardUltraMythic {
    background-color: #291414;
    border: 1.8px solid #FF5A36;
    border-radius: 10px;
}
QFrame.gameCardDanger {
    background-color: #26161B;
    border: 1.5px solid #B54752;
    border-radius: 9px;
}
QPushButton {
    background-color: #1F283B;
    color: #E2E8F0;
    border: 1px solid #3A4B6B;
    border-radius: 6px;
    padding: 6px 11px;
    font-weight: 700;
}
QPushButton:hover {
    background-color: #2A3650;
    border-color: #6B7FA3;
}
QPushButton:disabled {
    background-color: #141924;
    color: #5C6B82;
    border-color: #222B3C;
}
QPushButton#shopBuyBtn {
    background-color: #1D273B;
    color: #F8FAFC;
    border: 1px solid #4A5B7A;
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 800;
}
QPushButton#shopBuyBtn:hover {
    background-color: #273652;
    border-color: #D4A853;
}
QPushButton#shopBuyBtn:disabled {
    background-color: #141923;
    color: #5C6B82;
    border-color: #222A3A;
}
QPushButton#primaryBtn {
    background-color: #362A14;
    color: #F7E1A0;
    border: 1.4px solid #D4A853;
    border-radius: 7px;
}
QPushButton#primaryBtn:hover {
    background-color: #4A391B;
    border-color: #F6C85F;
}
QPushButton#subTabActive {
    background-color: #342915;
    color: #F7E1A0;
    border: 1.4px solid #D4A853;
    padding: 7px 14px;
}
QSpinBox {
    background-color: #121723;
    color: #F8FAFC;
    border: 1px solid #3A4B6B;
    border-radius: 5px;
    padding: 2px 6px;
}
QProgressBar {
    background-color: #0E131D;
    border: 1px solid #2A354D;
    border-radius: 4px;
    text-align: center;
    color: #F8FAFC;
    font-size: 9px;
    font-weight: 700;
    height: 14px;
}
QProgressBar::chunk {
    background-color: #D4A853;
    border-radius: 3px;
}
QProgressBar#hpBar::chunk {
    background-color: #D65764;
    border-radius: 3px;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
"""

def _stop_descendant_timers(widget: QWidget) -> None:
    """Recursively stop animation QTimers on widgets before layout teardown."""
    if isinstance(widget, BattleArenaWidget):
        widget.stop_timers()
    elif hasattr(widget, "stop") and callable(getattr(widget, "stop")):
        try:
            widget.stop()
        except Exception:
            pass
    for child in widget.findChildren(QWidget):
        if isinstance(child, BattleArenaWidget):
            child.stop_timers()
        elif hasattr(child, "stop") and callable(getattr(child, "stop")):
            try:
                child.stop()
            except Exception:
                pass


def _clear_layout(layout: Any) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            _stop_descendant_timers(widget)
            widget.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


def _format_ts(ts: float) -> str:
    if ts <= 0:
        return "—"
    try:
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception:
        return "—"


def _format_ts_verbose(ts: float) -> str:
    if ts <= 0:
        return "—"
    try:
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "—"


def _humanize_tonic_name(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if s in WAR_TONICS:
        return WAR_TONICS[s].name
    return s.replace("_", " ").title() if "_" in s else s


def _humanize_blessing_name(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if s in REGION_BLESSINGS:
        return REGION_BLESSINGS[s].name
    return s.replace("_", " ").title() if "_" in s else s


def _extract_battle_scorecard(replay: dict[str, Any]) -> dict[str, Any]:
    """Extract an accurate per-hero combat scorecard & enemy roster from a battle_replay payload."""
    if not isinstance(replay, dict) or not replay:
        return {}
    init_heroes = [h for h in (replay.get("initial_heroes") or []) if isinstance(h, dict)]
    init_enemies = [e for e in (replay.get("initial_enemies") or []) if isinstance(e, dict)]
    final_hp_map = replay.get("final_hero_hp") if isinstance(replay.get("final_hero_hp"), dict) else {}
    events = [ev for ev in (replay.get("events") or []) if isinstance(ev, dict)]

    hero_ids = {str(h.get("class_id", "")) for h in init_heroes}
    hero_stats: dict[str, dict[str, Any]] = {}
    for h in init_heroes:
        cid = str(h.get("class_id", ""))
        start_hp = int(h.get("hp", 0) or 0)
        end_hp = int(final_hp_map.get(cid, start_hp) or 0)
        hero_stats[cid] = {
            "name": str(h.get("name", cid.title())),
            "start_hp": start_hp,
            "end_hp": end_hp,
            "max_hp": int(h.get("max_hp", max(1, start_hp)) or 1),
            "damage": 0,
            "crits": 0,
            "skills": 0,
            "healing": 0,
        }

    total_dmg_dealt = 0
    total_dmg_taken = 0
    for ev in events:
        ek = str(ev.get("kind", "") or "")
        actor = str(ev.get("actor", "") or "")
        target = str(ev.get("target", "") or "")
        val = int(round(float(ev.get("value", 0) or 0)))
        if actor in hero_stats:
            if ek in ("attack", "skill", "dot", "thorns") and val > 0 and target not in hero_ids:
                hero_stats[actor]["damage"] += val
                total_dmg_dealt += val
            if ek == "skill":
                hero_stats[actor]["skills"] += 1
            if ev.get("is_crit") and val > 0 and target not in hero_ids:
                hero_stats[actor]["crits"] += 1
            if ek == "heal" and val > 0:
                hero_stats[actor]["healing"] += val
        elif target in hero_ids and val > 0 and ek in ("enemy_attack", "enemy_skill", "boss_trait", "thorns", "dot"):
            total_dmg_taken += val

    enemy_total_hp = sum(int(e.get("max_hp", e.get("hp", 0)) or 0) for e in init_enemies)
    # Group exact enemy unit names (e.g. "2× Raider, 1× Brute") so players see exactly who they fought
    roster_counts: dict[str, int] = {}
    for e in init_enemies:
        ename = str(e.get("name", "") or "").strip()
        if ename:
            roster_counts[ename] = roster_counts.get(ename, 0) + 1
    enemy_roster = [f"{cnt}× {nm}" if cnt > 1 else nm for nm, cnt in roster_counts.items()]

    tonics = [str(t.get("name", "")) for t in (replay.get("active_tonics_info") or []) if isinstance(t, dict) and t.get("name")]
    blessings = [str(b.get("name", "")) for b in (replay.get("active_blessings_info") or []) if isinstance(b, dict) and b.get("name")]
    relic_cnt = len(replay.get("equipped_relics_info") or [])

    return {
        "enemy_name": str(replay.get("enemy_name", "") or ""),
        "encounter_label": str(replay.get("encounter_label", "") or ""),
        "enemy_roster": enemy_roster,
        "enemy_count": len(init_enemies),
        "enemy_total_hp": enemy_total_hp,
        "enemy_hp_remaining": int(replay.get("enemy_hp_remaining", 0) or 0),
        "rounds": int(replay.get("rounds", 0) or 0),
        "is_boss": bool(replay.get("is_boss", False)),
        "victory": bool(replay.get("victory", False)),
        "trait_name": str(replay.get("trait_name", "") or ""),
        "heroes": list(hero_stats.values()),
        "total_damage_dealt": total_dmg_dealt,
        "total_damage_taken": total_dmg_taken,
        "tonics_used": tonics,
        "blessings_active": blessings,
        "relic_count": relic_cnt,
    }


def _build_chronicle_event_details(
    offer: dict[str, Any],
    action_id: str,
    msg: str,
    state: CampaignState,
) -> tuple[str, dict[str, Any]]:
    """Build (display_summary, structured_details) with high-signal, non-redundant Chronicle context."""
    ev_kind = str(offer.get("kind", ""))
    details: dict[str, Any] = {}
    summary = str(msg or "").strip()

    if ev_kind in ("skirmish", "boss_victory"):
        replay = offer.get("battle_replay") if isinstance(offer.get("battle_replay"), dict) else {}
        sc = _extract_battle_scorecard(replay)
        if sc:
            details["scorecard"] = sc
            ename = sc.get("enemy_name") or str(offer.get("boss_name", "") or "")
            if ename:
                pfx = f"Boss Slain: {ename}" if ev_kind == "boss_victory" else f"Victory vs. {ename}"
                if ename.lower() not in summary.lower():
                    summary = f"{pfx} — {summary}" if summary else pfx
        raw_base_loot = offer.get("base_loot")
        if isinstance(raw_base_loot, dict):
            base_loot = {k: int(round(float(v))) for k, v in raw_base_loot.items() if float(v or 0) > 0}
            if base_loot:
                details["base_loot"] = base_loot
                if offer.get("base_loot_rich_haul"):
                    details["rich_loot_pct"] = int(offer.get("base_loot_variance_pct", 0) or 0)
        bt_id = str(offer.get("bonus_tonic_id", "") or "")
        if bt_id and offer.get("bonus_tonic_claimed") and bt_id in WAR_TONICS:
            details["bonus_tonic"] = WAR_TONICS[bt_id].name
        heirloom = offer.get("heirloom_found")
        if isinstance(heirloom, dict) and heirloom.get("title"):
            details["heirloom"] = str(heirloom["title"])
        if action_id.startswith("draft:"):
            parts = action_id.split(":")
            rid = parts[1] if len(parts) > 1 else ""
            if rid in RELICS:
                if action_id.endswith(":dismantle"):
                    details["choice_label"] = f"Dismantled Relic: {RELICS[rid].name} ({RELICS[rid].rarity.title()})"
                else:
                    details["choice_label"] = f"Relic: {RELICS[rid].name} ({RELICS[rid].rarity.title()})"
        elif action_id.startswith("spoils:"):
            sid = action_id.split(":", 1)[1]
            for sp in offer.get("spoils_choices") or []:
                if isinstance(sp, dict) and str(sp.get("spoils_id", "")) == sid:
                    details["choice_label"] = str(sp.get("label", sid))
                    sp_rew = {k: int(round(float(v))) for k, v in (sp.get("reward") or {}).items() if float(v or 0) > 0}
                    if sp_rew:
                        details["spoil_reward"] = sp_rew
                        if sp.get("is_rich_haul"):
                            details["spoil_rich_pct"] = int(sp.get("variance_pct", 0) or 0)
                    if int(sp.get("heal_pct", 0) or 0) > 0:
                        details["spoil_heal_pct"] = int(sp["heal_pct"])
                    break

    elif ev_kind == "region_defeat":
        replay = offer.get("battle_replay") if isinstance(offer.get("battle_replay"), dict) else {}
        sc = _extract_battle_scorecard(replay)
        if sc:
            details["scorecard"] = sc
        slayer = str((sc or {}).get("enemy_name", "") or "").strip()
        reg_num = int(offer.get("region_number", 0) or 0)
        if slayer:
            summary = f"You have been slain by {slayer} and returned to the Citadel"
        else:
            summary = "You have been slain and returned to the Citadel"
        if reg_num > 0:
            details["region_number"] = reg_num
        details["lessons_insight"] = int(offer.get("lessons_insight", 0) or 0)
        details["lessons_salvage"] = int(offer.get("lessons_salvage", 0) or 0)
        payouts = offer.get("dismantled_payouts") if isinstance(offer.get("dismantled_payouts"), dict) else {}
        kept = [
            {"name": RELICS[r].name, "rarity": RELICS[r].rarity}
            for r in (offer.get("kept_relics") or [])
            if str(r) in RELICS
        ]
        lost = []
        for r in offer.get("dismantled_relics") or []:
            rs = str(r)
            if rs in RELICS:
                pay = payouts.get(rs)
                item_lost: dict[str, Any] = {"name": RELICS[rs].name, "rarity": RELICS[rs].rarity}
                if isinstance(pay, (list, tuple)) and len(pay) >= 2:
                    item_lost["insight"] = int(pay[0])
                    item_lost["salvage"] = int(pay[1])
                lost.append(item_lost)
        if kept:
            details["kept_relics"] = kept
        if lost:
            details["dismantled_relics"] = lost
        c_tonics = [_humanize_tonic_name(str(x)) for x in (offer.get("cleared_tonics") or []) if str(x).strip()]
        c_bless = [_humanize_blessing_name(str(x)) for x in (offer.get("cleared_blessings") or []) if str(x).strip()]
        if c_tonics:
            details["cleared_tonics"] = c_tonics
        if c_bless:
            details["cleared_blessings"] = c_bless
        raw_ktp = offer.get("kept_temp_polish")
        if isinstance(raw_ktp, dict):
            kept_pol = {RELICS[k].name: int(v) for k, v in raw_ktp.items() if str(k) in RELICS and int(v or 0) > 0}
            if kept_pol:
                details["kept_temp_polish"] = kept_pol
        if int(offer.get("kept_banishes", 0) or 0) > 0:
            details["kept_banishes"] = int(offer["kept_banishes"])

    elif ev_kind in ("shrine", "convoy"):
        base_act = action_id.split(":", 1)[0]
        raw_opts = offer.get("choices") if ev_kind == "shrine" else offer.get("crates")
        id_key = "choice_id" if ev_kind == "shrine" else "crate_id"
        chosen: Optional[dict[str, Any]] = None
        passed_up: list[dict[str, Any]] = []
        for item in raw_opts or []:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get(id_key, ""))
            rew = {k: int(round(float(v))) for k, v in (item.get("reward") or {}).items() if float(v or 0) > 0}
            is_rich = bool(item.get("is_rich_haul", False)) and bool(rew)
            entry_info = {
                "label": str(item.get("label", "")),
                "rarity": str(item.get("rarity", "") or ""),
                "tags": [str(t) for t in (item.get("stat_tags") or []) if t][:4],
                "rich_haul_pct": int(item.get("variance_pct", 0) or 0) if is_rich else 0,
                "is_contraband": bool(item.get("is_contraband", False)),
            }
            if item_id == base_act and chosen is None:
                chosen = dict(entry_info)
                if rew:
                    chosen["reward"] = rew
                raw_cost = item.get("cost") if isinstance(item.get("cost"), dict) else {}
                cost_clean = {k: int(round(float(v))) for k, v in raw_cost.items() if float(v or 0) > 0}
                if cost_clean:
                    chosen["cost"] = cost_clean
                hp_d = int(item.get("hp_delta", item.get("heal_pct", 0)) or 0)
                if hp_d > 0:
                    chosen["heal_pct"] = hp_d
            else:
                passed_up.append(entry_info)
        if chosen is not None:
            details["chosen"] = chosen
            if chosen.get("rich_haul_pct", 0) > 0:
                details["rich_haul_pct"] = int(chosen["rich_haul_pct"])
        if passed_up:
            details["passed_up"] = passed_up

    elif ev_kind in ("relic_crate", "relic_swap"):
        origin = offer.get("origin_context") if isinstance(offer.get("origin_context"), dict) else {}
        if origin:
            details["origin_title"] = str(origin.get("origin_title", "") or "")
            if origin.get("passed_up"):
                details["passed_up"] = origin["passed_up"]
        src = str(offer.get("source_title", "") or "")
        if src:
            details["source_title"] = src
        rid = str(offer.get("winner_relic_id") or offer.get("incoming_relic_id") or "")
        if rid in RELICS:
            details["relic_name"] = RELICS[rid].name
            details["relic_rarity"] = RELICS[rid].rarity
            details["relic_desc"] = RELICS[rid].description
        wh = offer.get("winner_heirloom")
        if isinstance(wh, dict) and wh.get("title"):
            details["heirloom"] = str(wh["title"])
        if action_id.startswith("replace:"):
            old_id = action_id.split(":", 1)[1]
            if old_id in RELICS:
                details["replaced_relic"] = RELICS[old_id].name
        elif action_id == "dismantle_incoming":
            details["outcome"] = "Dismantled into Insight & Salvage"

    elif ev_kind == "outpost":
        visit_items = [x for x in (offer.get("visit_items") or []) if isinstance(x, dict)]
        purchases = int(offer.get("purchases_used", 0) or 0)
        rested = bool(offer.get("rested", False))
        rerolls = int(offer.get("reroll_count", 0) or 0)
        if visit_items:
            total_gold = sum(int(x.get("cost_gold", 0) or 0) for x in visit_items)
            parts: list[str] = []
            if purchases > 0:
                parts.append(f"{purchases} purchase" + ("s" if purchases != 1 else ""))
            if rested:
                parts.append("Rested")
            if rerolls > 0:
                parts.append(f"{rerolls} reroll" + ("s" if rerolls != 1 else ""))
            gold_sfx = f" • -{total_gold:,} Gold" if total_gold > 0 else ""
            summary = f"Outpost Visit ({', '.join(parts)}{gold_sfx})" if parts else "Outpost Visit"
            details["visit_items"] = visit_items
            details["total_gold_spent"] = total_gold

    elif ev_kind == "continent_complete":
        details["prev_continent_name"] = str(offer.get("prev_continent_name", ""))
        details["monument_name"] = str(offer.get("monument_name", ""))
        details["monument_passive"] = str(offer.get("monument_passive", ""))
        details["boss_name"] = str(offer.get("boss_name", ""))
        replay = offer.get("battle_replay") if isinstance(offer.get("battle_replay"), dict) else {}
        sc = _extract_battle_scorecard(replay)
        if sc:
            details["scorecard"] = sc
        bloot = offer.get("boss_loot")
        if isinstance(bloot, dict):
            details["boss_loot"] = {k: int(round(float(v))) for k, v in bloot.items() if float(v or 0) > 0}
        details["cards_reviewed"] = int(offer.get("cards_reviewed", 0) or 0)
        details["overdue_cleared"] = int(offer.get("overdue_cleared", 0) or 0)
        details["turns_taken"] = int(offer.get("turns_taken", 0) or 0)
        details["resets_in_continent"] = int(offer.get("resets_in_continent", 0) or 0)
        if offer.get("prev_scale") is not None and offer.get("next_scale") is not None:
            details["scale_change"] = f"{offer['prev_scale']}× → {offer['next_scale']}×"
        if offer.get("next_continent_name"):
            details["next_continent_name"] = str(offer["next_continent_name"])
        if offer.get("eval_note"):
            details["eval_note"] = str(offer["eval_note"])
        carried = str(offer.get("wheel_result_relic_id") or "")
        if not carried and state.continent and state.continent.expedition_relics:
            carried = str(state.continent.expedition_relics[0])
        if carried in RELICS:
            details["carried_relic"] = f"{RELICS[carried].name} ({RELICS[carried].rarity.title()})"
        if offer.get("base_loot_rich_haul"):
            details["rich_loot_pct"] = int(offer.get("base_loot_variance_pct", 0) or 0)

    return summary, details


def _has_chronicle_details(entry: dict[str, Any]) -> bool:
    """Only return True when a turn_history row has genuine structured extra context worth expanding."""
    det = entry.get("details")
    if not isinstance(det, dict) or not det:
        return False
    return any(
        bool(det.get(k))
        for k in (
            "scorecard",
            "chosen",
            "passed_up",
            "visit_items",
            "kept_relics",
            "dismantled_relics",
            "cleared_tonics",
            "cleared_blessings",
            "monument_name",
            "relic_name",
            "heirloom",
            "choice_label",
            "bonus_tonic",
            "lessons_insight",
            "lessons_salvage",
        )
    )


def _make_pill(text: str, color_hex: str, bg_hex: str = "#141821") -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color: {color_hex}; background: {bg_hex}; border: 1px solid {color_hex}; "
        f"border-radius: 5px; padding: 2px 6px; font-size: 10px; font-weight: 700;"
    )
    return lbl


def _make_stat_chip(text: str, accent: str = "neutral") -> QLabel:
    """Calm Forged-Slate / Warm-Brass chip for non-rarity stats, levels, and modifiers."""
    if accent == "brass":
        fg, bg, bdr = "#E7C87B", "#262014", "#8A6D35"
    elif accent == "danger":
        fg, bg, bdr = "#FCA5A5", "#2B161C", "#8C3A45"
    elif accent == "emerald":
        fg, bg, bdr = "#A7F3D0", "#11261C", "#2E6A4E"
    else:
        fg, bg, bdr = "#E2E8F0", "#111622", "#2F3C54"
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color: {fg}; background: {bg}; border: 1px solid {bdr}; "
        "border-radius: 5px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
    )
    return lbl


_RESOURCE_UI_META: dict[str, tuple[str, str, str]] = {
    "gold": ("🪙", "Gold", "#F6C85F"),
    "grit": ("🔥", "Grit", "#E06C75"),
    "insight": ("✦", "Insight", "#56D4E0"),
    "salvage": ("◈", "Salvage", "#C084FC"),
}


def _max_citadel_exchange_gain(available: float, rate: float = CITADEL_EXCHANGE_RATE) -> int:
    """Return the largest valid Arcane Exchange gain (>= 10) affordable from `available`, or 0."""
    avail = max(0.0, float(available))
    if rate <= 0.0:
        return 0
    gain = int((avail + 1.0) // rate) + 1
    while gain >= 10 and int(round(gain * rate)) > avail + 1e-6:
        gain -= 1
    return gain if gain >= 10 else 0


def _build_material_cost_panel(
    resources: ResourceBundle,
    cost_dict: dict[str, Any],
    *,
    title: str = "REQUIRED MATERIALS",
    columns: int = 2,
    primary_key: Optional[str] = None,
) -> tuple[QFrame, bool]:
    """Build a Forged-Slate material requirement card with canonical icons and Have/Need clarity."""
    items: list[tuple[str, int]] = []
    for rk, raw_val in cost_dict.items():
        req = int(round(float(raw_val or 0)))
        if req > 0:
            items.append((rk, req))

    short_count = 0
    for rk, req in items:
        if float(getattr(resources, rk, 0.0)) + 1e-6 < req:
            short_count += 1
    can_pay = short_count == 0

    panel = QFrame()
    panel.setStyleSheet(
        "QFrame { background-color: #131A27; border: 1px solid #2A364F; border-radius: 9px; }"
    )
    pl = QVBoxLayout(panel)
    pl.setContentsMargins(10, 8, 10, 9)
    pl.setSpacing(7)

    hdr_row = QHBoxLayout()
    hdr_row.setSpacing(6)
    hdr_lbl = QLabel(title)
    hdr_lbl.setStyleSheet(
        "font-size: 10px; font-weight: 800; color: #94A3B8; letter-spacing: 0.7px; "
        "border: none; background: transparent;"
    )
    hdr_row.addWidget(hdr_lbl)
    hdr_row.addStretch(1)
    if can_pay:
        hdr_row.addWidget(_make_stat_chip("✓ Ready", "emerald"))
    else:
        hdr_row.addWidget(_make_stat_chip(f"Short on {short_count}", "danger"))
    pl.addLayout(hdr_row)

    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(6)
    col_count = max(1, min(columns, len(items))) if items else 1

    for idx, (rk, req) in enumerate(items):
        icon, rname, rcol = _RESOURCE_UI_META.get(rk, ("•", rk.title(), "#CBD5E1"))
        have_val = float(getattr(resources, rk, 0.0))
        have_int = int(have_val)
        ok_r = have_val + 1e-6 >= req
        shortfall = max(0, req - have_int)
        role_sfx = ""
        if primary_key and len(items) > 1:
            role_sfx = " · Primary" if rk == primary_key else " · Sub"

        cell = QFrame()
        if ok_r:
            cell.setStyleSheet(
                "QFrame { background-color: #182233; border: 1px solid #2E3E5A; border-radius: 7px; }"
            )
        else:
            cell.setStyleSheet(
                "QFrame { background-color: #24161C; border: 1px solid #7C3340; border-radius: 7px; }"
            )
        cell.setToolTip(
            f"{icon} {rname}{role_sfx}: Need {req:,} • You have {have_int:,}"
            + (" (Ready)" if ok_r else f" (Need {shortfall:,} more)")
        )
        cl = QVBoxLayout(cell)
        cl.setContentsMargins(9, 6, 9, 6)
        cl.setSpacing(2)

        top_r = QHBoxLayout()
        top_r.setSpacing(4)
        name_lbl = QLabel(f"{icon} {rname}")
        name_lbl.setStyleSheet(
            f"font-size: 10.5px; font-weight: 700; color: {rcol}; border: none; background: transparent;"
        )
        top_r.addWidget(name_lbl)
        if role_sfx:
            tag_lbl = QLabel("PRI" if rk == primary_key else "SUB")
            tag_lbl.setStyleSheet(
                "font-size: 8.5px; font-weight: 800; color: #7C8CA6; letter-spacing: 0.4px; "
                "border: none; background: transparent;"
            )
            top_r.addWidget(tag_lbl)
        top_r.addStretch(1)
        req_lbl = QLabel(f"{req:,}")
        req_lbl.setStyleSheet(
            f"font-size: 12px; font-weight: 800; color: {'#F8FAFC' if ok_r else '#FCA5A5'}; "
            "border: none; background: transparent;"
        )
        top_r.addWidget(req_lbl)
        cl.addLayout(top_r)

        bot_r = QHBoxLayout()
        bot_r.setSpacing(4)
        have_lbl = QLabel(f"Have {have_int:,}")
        have_lbl.setStyleSheet(
            f"font-size: 9.5px; font-weight: 600; color: {'#94A3B8' if ok_r else '#CBD5E1'}; "
            "border: none; background: transparent;"
        )
        bot_r.addWidget(have_lbl)
        bot_r.addStretch(1)
        if ok_r:
            st_lbl = QLabel("✓")
            st_lbl.setStyleSheet(
                "font-size: 10px; font-weight: 800; color: #6BBF7A; border: none; background: transparent;"
            )
        else:
            st_lbl = QLabel(f"-{shortfall:,}")
            st_lbl.setStyleSheet(
                "font-size: 9.5px; font-weight: 800; color: #E06C75; border: none; background: transparent;"
            )
        bot_r.addWidget(st_lbl)
        cl.addLayout(bot_r)

        grid.addWidget(cell, idx // col_count, idx % col_count)

    pl.addLayout(grid)
    return panel, can_pay


def _reward_resource_names(reward_dict: Optional[dict[str, Any]]) -> list[str]:
    if not isinstance(reward_dict, dict):
        return []
    labels = {"gold": "Gold", "grit": "Grit", "insight": "Insight", "salvage": "Salvage"}
    return [labels.get(k, str(k).title()) for k, v in reward_dict.items() if float(v or 0) > 0]


def _build_rich_haul_pill_tooltip(
    variance_pct: Optional[int],
    *,
    is_battle_loot: bool = False,
    has_fixed_non_resource: bool = False,
    reward_names: Optional[list[str]] = None,
) -> str:
    """Dedicated warm-brass tooltip explaining what ✦ Rich Haul / ✦ Rich Loot rolled on this card."""
    pct_val = int(variance_pct) if isinstance(variance_pct, (int, float)) and int(variance_pct) >= 6 else None
    res_target = ", ".join(reward_names) if reward_names else ("Gold, Grit, Insight & Salvage" if is_battle_loot else "resource yields")
    title = "✦ Rich Loot" if is_battle_loot else "✦ Rich Haul"
    sub = (
        f"HIGH-ROLL BONUS  •  +{pct_val}% RESOURCES"
        if pct_val is not None
        else "HIGH-ROLL BONUS  •  +6% TO +10% RESOURCES"
    )
    bullets: list[tuple[str, str]] = [
        (
            f"+{pct_val}% Bonus Roll" if pct_val is not None else "+6% to +10% Bonus",
            f"already factored into {res_target}",
        ),
        ("±10% Natural Variance", "fixed resource payouts roll from -10% to +10% each visit"),
        ("Top-Roll Mark", "rolls of +6% to +10% earn the ✦ Rich Haul badge"),
    ]
    if has_fixed_non_resource:
        bullets.append(("Non-Resource Effects Fixed", "Squad HP % heals & Boss Ward % stay exact"))
    return build_rich_tooltip_html(
        title,
        subtitle=sub,
        bullets=bullets,
        description="A high-roll fixed reward — not a tiered item rarity, just a generous haul above baseline.",
        accent_hex="#E7C87B",
        width_px=285,
    )


def _rich_haul_card_callout(
    variance_pct: Optional[int],
    *,
    has_fixed_non_resource: bool = False,
    reward_names: Optional[list[str]] = None,
) -> tuple[str, str]:
    """Single crisp bullet injected into a Rich Haul card's main hover tooltip."""
    pct_val = int(variance_pct) if isinstance(variance_pct, (int, float)) and int(variance_pct) >= 6 else None
    res_target = ", ".join(reward_names) if reward_names else "resource yields"
    lead = f"✦ Rich Haul (+{pct_val}%)" if pct_val is not None else "✦ Rich Haul (+6% to +10%)"
    detail = f"rolled above base on {res_target} (fixed payouts vary ±10%"
    detail += "; HP/Boss % stay fixed)" if has_fixed_non_resource else ")"
    return (lead, detail)


def _wrap_tooltip_html(text: str, width_px: int = 270) -> str:
    """Wrap plain text in compact rich HTML so Qt6 QToolTip word-wraps cleanly instead of stretching wide."""
    escaped = _html.escape(text).replace("\n", "<br>")
    return f"<div style='width:{width_px}px; color:#E2E8F0; font-size:11px; line-height:1.35;'>{escaped}</div>"


def _build_relic_tooltip_html(
    relic_id: str,
    tier: int = 0,
    *,
    temp_polish: int = 0,
    is_equipped: bool = False,
    is_new_bp: bool = False,
    compact_footer: bool = False,
) -> str:
    """Delegate to the shared Relic Forge rich HTML tooltip so every screen matches 100%."""
    return build_relic_tooltip_html(
        relic_id,
        tier,
        temp_polish=temp_polish,
        is_equipped=is_equipped,
        is_new_bp=is_new_bp,
        compact_footer=compact_footer,
    )


def _make_resource_chip(
    emblem_key: str, label_text: str, color_hex: str, tooltip: str
) -> tuple[QFrame, QLabel]:
    frame = QFrame()
    frame.setStyleSheet("background: #121620; border: 1px solid #2A3346; border-radius: 7px;")
    frame.setToolTip(
        build_rich_tooltip_html(
            label_text,
            subtitle="EXPEDITION & CITADEL RESOURCE",
            description=tooltip,
            accent_hex=color_hex,
            width_px=255,
        )
    )
    lay = QHBoxLayout(frame)
    lay.setContentsMargins(6, 3, 9, 3)
    lay.setSpacing(6)
    ic = QLabel()
    ic.setPixmap(load_pixmap("emblems", emblem_key, 24, 24, border_radius=5))
    text_col = QVBoxLayout()
    text_col.setSpacing(0)
    name_lbl = QLabel(label_text)
    name_lbl.setStyleSheet("font-size: 9px; font-weight: 700; color: #94A3B8;")
    val = QLabel("0")
    val.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {color_hex};")
    text_col.addWidget(name_lbl)
    text_col.addWidget(val)
    lay.addWidget(ic)
    lay.addLayout(text_col)
    return frame, val


class _ClickableCard(QFrame):
    """QFrame that invokes on_click when left-clicked to drive the Citadel Dynamic Inspector."""

    def __init__(self, on_click: Callable[[], None], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_click()
            event.accept()
            return
        super().mousePressEvent(event)


class _ParticleAuraFrame(QFrame):
    """QFrame with pure-QPainter animated particle aura for Mythic (purple) & Ultra-Mythic (fiery red-orange)."""

    def __init__(
        self,
        tier: str = "mythic",
        active: bool = True,
        radius: int = 10,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._tier = tier  # "mythic" | "ultra_mythic"
        self._radius = int(radius)
        self._active = bool(active) and tier in ("mythic", "ultra_mythic")
        self._phase: float = 0.0
        rng = random.Random(hash((tier, id(self))) & 0xFFFFFFFF)
        count = 24 if tier == "ultra_mythic" else 14
        self._particles: list[list[float]] = [
            [
                rng.uniform(0.04, 0.96),  # x_frac
                rng.uniform(0.05, 0.98),  # y_frac
                rng.uniform(0.004, 0.011) if tier == "ultra_mythic" else rng.uniform(0.0025, 0.006),  # vy
                rng.uniform(1.6, 3.6) if tier == "ultra_mythic" else rng.uniform(1.4, 2.8),  # size
                rng.uniform(0.0, math.tau),  # sway phase
                float(i % 3),  # palette idx
            ]
            for i in range(count)
        ]
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        if self._active:
            self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def hideEvent(self, event: Any) -> None:
        self.stop()
        super().hideEvent(event)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if self._active and not self._timer.isActive():
            self._timer.start()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def _tick(self) -> None:
        self._phase += 0.09
        for p in self._particles:
            p[1] -= p[2]
            if p[1] < 0.03:
                p[1] = 0.98
                p[0] = (p[0] + 0.37) % 0.92 + 0.04
        self.update()

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        if not self._active:
            return
        w = float(self.width())
        h = float(self.height())
        if w < 16 or h < 16:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(1.0, 1.0, w - 2.0, h - 2.0), float(self._radius), float(self._radius))
        painter.setClipPath(clip)

        pulse = 0.5 + 0.5 * math.sin(self._phase)
        is_ultra = self._tier == "ultra_mythic"

        # Soft atmospheric interior radial glow
        g_center = QPointF(w * 0.5, h * (0.28 if is_ultra else 0.22))
        grad = QRadialGradient(g_center, max(w, h) * (0.72 if is_ultra else 0.60))
        if is_ultra:
            c0 = QColor("#FF5A36")
            c0.setAlpha(int(42 + 28 * pulse))
            c1 = QColor("#FF2E4C")
            c1.setAlpha(int(20 + 14 * pulse))
            grad.setColorAt(0.0, c0)
            grad.setColorAt(0.55, c1)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        else:
            c0 = QColor("#C084FC")
            c0.setAlpha(int(28 + 22 * pulse))
            c1 = QColor("#7C3AED")
            c1.setAlpha(int(12 + 10 * pulse))
            grad.setColorAt(0.0, c0)
            grad.setColorAt(0.55, c1)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0.0, 0.0, w, h), grad)

        # Rising arcane motes (Mythic) or fiery embers (Ultra-Mythic)
        palette = (
            ("#FF2E4C", "#FF5A36", "#FFB347")
            if is_ultra
            else ("#C084FC", "#E9D5FF", "#818CF8")
        )
        painter.setPen(Qt.PenStyle.NoPen)
        for x_f, y_f, _vy, sz, ph, pidx in self._particles:
            sway = math.sin(self._phase * 1.4 + ph) * (6.0 if is_ultra else 4.5)
            px = x_f * w + sway
            py = y_f * h
            edge_fade = min(1.0, y_f * 3.5) * min(1.0, (1.0 - y_f) * 3.5)
            alpha = int(max(0.0, min(230.0, edge_fade * (185.0 if is_ultra else 155.0))))
            if alpha <= 4:
                continue
            col = QColor(palette[int(pidx) % len(palette)])
            col.setAlpha(alpha)
            painter.setBrush(col)
            if is_ultra:
                painter.drawEllipse(QPointF(px, py), sz, sz * 1.25)
            else:
                # 4-point arcane diamond sparkle for Mythic
                d = QPainterPath()
                d.moveTo(px, py - sz * 1.35)
                d.lineTo(px + sz * 0.85, py)
                d.lineTo(px, py + sz * 1.35)
                d.lineTo(px - sz * 0.85, py)
                d.closeSubpath()
                painter.drawPath(d)

        # Outer pulsing shimmer border
        painter.setClipping(False)
        bcol = QColor("#FF5A36" if is_ultra else "#C084FC")
        bcol.setAlpha(int(165 + 85 * pulse))
        painter.setPen(QPen(bcol, 2.2 if is_ultra else 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(1.2, 1.2, w - 2.4, h - 2.4), float(self._radius), float(self._radius))
        painter.end()


class _CardDealCover(QWidget):
    """Pure-QPainter staggered card-draw flip/reveal cover placed over each Outpost card on open/reroll."""

    def __init__(
        self,
        parent_card: QWidget,
        delay_ms: int,
        rarity_hex: str,
        on_skip_all: Callable[[], None],
    ) -> None:
        super().__init__(parent_card)
        self._delay_ms = max(0, int(delay_ms))
        self._duration_ms = 420
        self._elapsed_ms = 0
        self._rarity_col = QColor(rarity_hex)
        self._on_skip_all = on_skip_all
        self._finished = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setGeometry(parent_card.rect())
        self.raise_()
        self.show()

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def stop(self) -> None:
        self._finished = True
        if self._timer.isActive():
            self._timer.stop()

    def skip_now(self) -> None:
        if self._finished:
            return
        self.stop()
        self.hide()
        self.deleteLater()

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_skip_all()
            event.accept()
            return
        super().mousePressEvent(event)

    def _tick(self) -> None:
        p = self.parentWidget()
        if p is not None and self.geometry() != p.rect():
            self.setGeometry(p.rect())
        self._elapsed_ms += 20
        if self._elapsed_ms >= self._delay_ms + self._duration_ms:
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
            t = 0.0
        else:
            t = min(1.0, (self._elapsed_ms - self._delay_ms) / float(self._duration_ms))

        # Phase 1 (0..0.52): Card back flips inward horizontally; Phase 2 (0.52..1.0): Rarity glint sweeps open
        if t < 0.55:
            p1 = t / 0.55
            scale_x = max(0.06, 1.0 - (p1 ** 1.6))
            slide_y = (1.0 - p1) * 14.0
            card_w = w * scale_x
            cx = w * 0.5
            rect = QRectF(cx - card_w * 0.5, slide_y, card_w, h - slide_y)

            bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
            bg.setColorAt(0.0, QColor("#182132"))
            bg.setColorAt(1.0, QColor("#0F1521"))
            painter.setBrush(bg)
            painter.setPen(QPen(QColor("#3A4B6B"), 1.8))
            painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 11.0, 11.0)

            inner = rect.adjusted(10.0, 10.0, -10.0, -10.0)
            if inner.width() > 24.0:
                painter.setPen(QPen(QColor("#E5B94C"), 1.0, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(inner, 7.0, 7.0)
                f = painter.font()
                f.setBold(True)
                f.setPointSize(11)
                painter.setFont(f)
                painter.setPen(QColor("#E5B94C"))
                painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, "◈\nOUTPOST\nOFFERING")
        else:
            p2 = (t - 0.55) / 0.45
            fade = max(0.0, 1.0 - p2)
            # Crisp rarity flash frame fading smoothly to reveal the real card underneath
            rc = QColor(self._rarity_col)
            rc.setAlpha(int(fade * 195))
            painter.setPen(QPen(rc, 2.5))
            fill = QColor(self._rarity_col)
            fill.setAlpha(int(fade * 55))
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(1.5, 1.5, w - 3.0, h - 3.0), 11.0, 11.0)

            # Diagonal sheen sweep across the card
            sweep_x = -w * 0.3 + (w * 1.6) * p2
            sheen = QColor("#FFFFFF")
            sheen.setAlpha(int(fade * 95))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(sheen)
            band = QPainterPath()
            band.moveTo(sweep_x, 0.0)
            band.lineTo(sweep_x + 36.0, 0.0)
            band.lineTo(sweep_x - 24.0, h)
            band.lineTo(sweep_x - 60.0, h)
            band.closeSubpath()
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(1.0, 1.0, w - 2.0, h - 2.0), 11.0, 11.0)
            painter.setClipPath(clip)
            painter.drawPath(band)
        painter.end()


_HERO_MIME_TYPE = "application/x-guild-crusade-hero"


class _DraggableHeroCard(QFrame):
    """Clickable + Draggable Hero card supporting Reserve <-> Active auto-swap and Active <-> Active reorder."""

    def __init__(
        self,
        class_id: str,
        on_click: Callable[[], None],
        on_drop_hero: Optional[Callable[[str, str], None]] = None,
        draggable: bool = True,
        drag_pixmap: Optional[Any] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._class_id = class_id
        self._on_click = on_click
        self._on_drop_hero = on_drop_hero
        self._draggable = bool(draggable)
        self._drag_pixmap = drag_pixmap
        self._press_pos: Optional[QPoint] = None
        self._did_drag: bool = False
        self._drop_hover: bool = False
        self.setCursor(Qt.CursorShape.OpenHandCursor if draggable else Qt.CursorShape.PointingHandCursor)
        if on_drop_hero is not None:
            self.setAcceptDrops(True)

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self._did_drag = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if (
            self._draggable
            and self._press_pos is not None
            and (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            cur_pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            if (cur_pos - self._press_pos).manhattanLength() >= QApplication.startDragDistance():
                self._did_drag = True
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData(_HERO_MIME_TYPE, self._class_id.encode("utf-8"))
                drag.setMimeData(mime)
                if self._drag_pixmap is not None and not self._drag_pixmap.isNull():
                    drag.setPixmap(self._drag_pixmap)
                    drag.setHotSpot(QPoint(self._drag_pixmap.width() // 2, self._drag_pixmap.height() // 2))
                drag.exec(Qt.DropAction.MoveAction)
                self._press_pos = None
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            was_drag = self._did_drag
            self._press_pos = None
            self._did_drag = False
            if not was_drag:
                self._on_click()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: Any) -> None:
        mime = event.mimeData()
        if self._on_drop_hero is not None and mime is not None and mime.hasFormat(_HERO_MIME_TYPE):
            src = bytes(mime.data(_HERO_MIME_TYPE)).decode("utf-8", errors="ignore")
            if src and src != self._class_id:
                self._drop_hover = True
                self.update()
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event: Any) -> None:
        if self._drop_hover:
            self._drop_hover = False
            self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: Any) -> None:
        self._drop_hover = False
        self.update()
        mime = event.mimeData()
        if self._on_drop_hero is not None and mime is not None and mime.hasFormat(_HERO_MIME_TYPE):
            src = bytes(mime.data(_HERO_MIME_TYPE)).decode("utf-8", errors="ignore")
            if src and src != self._class_id:
                event.acceptProposedAction()
                self._on_drop_hero(src, self._class_id)
                return
        event.ignore()

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        if self._drop_hover:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            fill = QColor("#56D4E0")
            fill.setAlpha(28)
            painter.setBrush(fill)
            painter.setPen(QPen(QColor("#56D4E0"), 2.4, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0), 9.0, 9.0)
            painter.end()


class _RelicCrateReelWidget(QWidget):
    """Horizontal QPainter odds-weighted spinning roulette reel for Shrine & Convoy Sealed Crates."""

    def __init__(
        self,
        pool_ids: list[str],
        winner_relic_id: str,
        on_finished: Callable[[], None],
        rarity_weights: Optional[dict[str, float]] = None,
        winner_heirloom: Optional[dict[str, str]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedHeight(140)
        self._winner_rid = winner_relic_id
        self._winner_heirloom = dict(winner_heirloom) if isinstance(winner_heirloom, dict) else None
        self._rarity_weights = dict(rarity_weights) if rarity_weights else None
        self._on_finished = on_finished
        self._tile_w = 104
        self._tile_gap = 10
        self._stride = self._tile_w + self._tile_gap
        self._winner_idx = 31
        self._elapsed_ms = 0
        self._duration_ms = 3000
        self._skip_unlock_ms = 900
        self._done = False
        self._needle_kick = 0.0
        self._last_slot = -1

        self._strip: list[dict[str, Any]] = build_weighted_crate_reel_strip(
            pool_ids=pool_ids,
            winner_relic_id=winner_relic_id,
            rarity_weights=self._rarity_weights,
            winner_heirloom=self._winner_heirloom,
            length=40,
            winner_idx=self._winner_idx,
        )

        self._pixmaps: dict[str, Any] = {}
        for tile in self._strip:
            if tile.get("kind") == "ultra_mythic":
                cid = str(tile.get("class_id", "vanguard"))
                key = f"hero:{cid}"
                if key not in self._pixmaps:
                    self._pixmaps[key] = load_pixmap(
                        "heroes", cid, 56, 56, border_radius=8, border_hex="#FF5A36"
                    )
            else:
                rid = str(tile.get("relic_id", ""))
                if rid in RELICS and rid not in self._pixmaps:
                    self._pixmaps[rid] = load_pixmap(
                        "relics",
                        rid,
                        56,
                        56,
                        border_radius=8,
                        border_hex=RARITY_COLORS.get(RELICS[rid].rarity, "#CBD5E1"),
                    )

        rng = random.Random(hash((winner_relic_id, str(self._winner_heirloom), len(self._strip))) & 0xFFFFFFFF)
        # Small subtle landing jitter inside the winning tile (+/- 14px) for organic casino feel
        self._landing_jitter = rng.uniform(-14.0, 14.0)
        self._scroll_px = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def stop(self) -> None:
        self._done = True
        if self._timer.isActive():
            self._timer.stop()

    def skip_now(self) -> None:
        if self._done:
            return
        self._elapsed_ms = self._duration_ms
        self._scroll_px = float(self._winner_idx * self._stride)
        self._done = True
        self.stop()
        self.update()
        self._on_finished()

    def mousePressEvent(self, event: Any) -> None:
        if self._elapsed_ms >= self._skip_unlock_ms and not self._done:
            self.skip_now()
            event.accept()
            return
        super().mousePressEvent(event)

    def _tick(self) -> None:
        self._elapsed_ms += 20
        t = min(1.0, self._elapsed_ms / float(self._duration_ms))
        ease = 1.0 - ((1.0 - t) ** 4.2)
        target_px = float(self._winner_idx * self._stride) + self._landing_jitter * (1.0 - max(0.0, (t - 0.85) / 0.15))
        self._scroll_px = target_px * ease

        cur_slot = int(round(self._scroll_px / float(self._stride)))
        if cur_slot != self._last_slot:
            self._last_slot = cur_slot
            self._needle_kick = 1.0
        else:
            self._needle_kick = max(0.0, self._needle_kick - 0.14)

        if t >= 1.0:
            self._scroll_px = float(self._winner_idx * self._stride)
            self._needle_kick = 0.0
            self.update()
            if not self._done:
                self._done = True
                self.stop()
                QTimer.singleShot(80, self._on_finished)
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w = float(self.width())
        h = float(self.height())
        if w < 20 or h < 20:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Dark recessed reel track
        track = QRectF(2.0, 12.0, w - 4.0, h - 24.0)
        painter.setBrush(QColor("#0D121C"))
        painter.setPen(QPen(QColor("#2A354D"), 1.5))
        painter.drawRoundedRect(track, 10.0, 10.0)

        clip = QPainterPath()
        clip.addRoundedRect(track.adjusted(2.0, 2.0, -2.0, -2.0), 8.0, 8.0)
        painter.setClipPath(clip)

        cx = w * 0.5
        tile_h = track.height() - 16.0
        ty = track.top() + 8.0

        for idx, tile in enumerate(self._strip):
            tile_cx = cx + (idx * self._stride) - self._scroll_px
            if tile_cx + self._tile_w * 0.6 < 0 or tile_cx - self._tile_w * 0.6 > w:
                continue
            rarity = str(tile.get("rarity", "common"))
            rcol = QColor(RARITY_COLORS.get(rarity, "#CBD5E1"))
            is_center = abs(tile_cx - cx) <= self._tile_w * 0.45
            rect = QRectF(tile_cx - self._tile_w * 0.5, ty, float(self._tile_w), tile_h)

            if rarity == "ultra_mythic":
                bg = QColor("#2C1214")
            elif rarity == "mythic":
                bg = QColor("#221732")
            else:
                bg = QColor("#161E2E")
            painter.setBrush(bg)
            pen_w = 2.4 if (is_center and self._done) else (1.9 if rarity in ("mythic", "ultra_mythic") else 1.35)
            painter.setPen(QPen(rcol, pen_w))
            painter.drawRoundedRect(rect, 8.0, 8.0)

            if tile.get("kind") == "ultra_mythic":
                pix = self._pixmaps.get(f"hero:{tile.get('class_id', 'vanguard')}")
                rar_label = "ULTRA-MYTHIC"
            else:
                pix = self._pixmaps.get(str(tile.get("relic_id", "")))
                rar_label = rarity.upper()

            if pix is not None and not pix.isNull():
                px = tile_cx - pix.width() * 0.5
                py = rect.top() + 8.0
                painter.drawPixmap(QPointF(px, py), pix)

            f = painter.font()
            f.setBold(True)
            f.setPointSize(8)
            painter.setFont(f)
            painter.setPen(rcol)
            raw_nm = str(tile.get("name", "Relic"))
            short_nm = raw_nm if len(raw_nm) <= 15 else raw_nm[:14] + "…"
            painter.drawText(
                QRectF(rect.left() + 3.0, rect.bottom() - 28.0, rect.width() - 6.0, 24.0),
                Qt.AlignmentFlag.AlignCenter,
                f"{short_nm}\n{rar_label}",
            )

        # Left & right vignette shadows
        for is_left in (True, False):
            vg = QLinearGradient(0.0 if is_left else w, 0.0, 90.0 if is_left else w - 90.0, 0.0)
            vg.setColorAt(0.0, QColor(13, 18, 28, 225))
            vg.setColorAt(1.0, QColor(13, 18, 28, 0))
            painter.fillRect(QRectF(0.0 if is_left else w - 90.0, track.top(), 90.0, track.height()), vg)

        painter.setClipping(False)

        # Center golden pointer needle (top + bottom triangles)
        kick_y = self._needle_kick * 3.0
        painter.setPen(QPen(QColor("#F6C85F"), 1.5))
        painter.setBrush(QColor("#F6C85F"))
        top_tri = QPainterPath()
        top_tri.moveTo(cx - 8.0, 2.0 + kick_y)
        top_tri.lineTo(cx + 8.0, 2.0 + kick_y)
        top_tri.lineTo(cx, 15.0 + kick_y)
        top_tri.closeSubpath()
        painter.drawPath(top_tri)

        bot_tri = QPainterPath()
        bot_tri.moveTo(cx - 8.0, h - 2.0 - kick_y)
        bot_tri.lineTo(cx + 8.0, h - 2.0 - kick_y)
        bot_tri.lineTo(cx, h - 15.0 - kick_y)
        bot_tri.closeSubpath()
        painter.drawPath(bot_tri)
        painter.end()


class RelicCrateSpinDialog(QDialog):
    """Spinning Sealed Relic Crate reveal modal with dynamic odds-weighted reel & 5-tier reveal."""

    def __init__(
        self,
        parent: Optional[QWidget],
        state: CampaignState,
        pool_ids: list[str],
        winner_relic_id: str,
        source_title: str = "Sealed Relic Crate",
        needs_swap: bool = False,
        rarity_weights: Optional[dict[str, float]] = None,
        winner_heirloom: Optional[dict[str, str]] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle(f"{source_title} — Opening Sealed Crate")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.resize(690, 430)
        self.setStyleSheet(DIALOG_QSS)

        self._state = state
        self._pool_ids = list(pool_ids)
        self._winner_rid = winner_relic_id
        self._winner_heirloom = dict(winner_heirloom) if isinstance(winner_heirloom, dict) else None
        self._rarity_weights = dict(rarity_weights) if rarity_weights else None
        self._source_title = source_title
        self._needs_swap = bool(needs_swap)
        self._revealed = False
        self._reel: Optional[_RelicCrateReelWidget] = None

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 16)
        self._root.setSpacing(12)

        hdr = QLabel(f"◈ {source_title.upper()}")
        hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr.setStyleSheet("font-size: 15px; font-weight: 800; color: #F6C85F; letter-spacing: 0.7px;")
        self._root.addWidget(hdr)

        # Color-coded Rarity Odds Pill Row (celebrating Rare / Mythic / Ultra-Mythic rates instead of muted grey!)
        if self._rarity_weights:
            odds_row = QHBoxLayout()
            odds_row.setSpacing(6)
            odds_row.addStretch(1)
            tier_meta = {
                "common": ("COMMON", RARITY_COLORS["common"], "#151B28"),
                "uncommon": ("UNCOMMON", RARITY_COLORS["uncommon"], "#13241D"),
                "rare": ("RARE", RARITY_COLORS["rare"], "#132532"),
                "mythic": ("MYTHIC", RARITY_COLORS["mythic"], "#241634"),
                "ultra_mythic": ("ULTRA-MYTHIC", RARITY_COLORS["ultra_mythic"], "#331416"),
            }
            for tk in ("common", "uncommon", "rare", "mythic", "ultra_mythic"):
                wv = float(self._rarity_weights.get(tk, 0.0))
                if wv > 0.0:
                    t_lbl, t_col, t_bg = tier_meta[tk]
                    pct_s = f"{int(wv)}%" if abs(wv - round(wv)) < 1e-6 else f"{wv:g}%"
                    odds_row.addWidget(_make_pill(f"{pct_s} {t_lbl}", t_col, t_bg))
            odds_row.addStretch(1)
            self._root.addLayout(odds_row)

        sub = QLabel(
            "Spinning odds-weighted Relic reel…  (Click reel after 1s to skip)"
            if self._rarity_weights
            else f"Unsealing from {len(self._pool_ids)} available Relics…  (Click reel after 1s to skip)"
        )
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        sub.setStyleSheet("font-size: 11px; color: #CBD5E1;")
        self._sub_lbl = sub
        self._root.addWidget(sub)

        self._reel = _RelicCrateReelWidget(
            pool_ids=self._pool_ids,
            winner_relic_id=self._winner_rid,
            on_finished=self._on_spin_revealed,
            rarity_weights=self._rarity_weights,
            winner_heirloom=self._winner_heirloom,
            parent=self,
        )
        self._root.addWidget(self._reel)

        self._reveal_box = QVBoxLayout()
        self._reveal_box.setSpacing(8)
        self._root.addLayout(self._reveal_box, 1)

        self._cta_btn = QPushButton("Spinning Crate…")
        self._cta_btn.setMinimumHeight(38)
        self._cta_btn.setEnabled(False)
        self._cta_btn.clicked.connect(self.accept)
        self._root.addWidget(self._cta_btn)

    def _on_spin_revealed(self) -> None:
        if self._revealed:
            return
        self._revealed = True
        _clear_layout(self._reveal_box)

        if self._winner_heirloom is not None:
            h = self._winner_heirloom
            self._sub_lbl.setText(f"🔥 0.01% ULTRA-MYTHIC WORLD DISCOVERY: {h.get('title', 'Mythic Heirloom')}!")
            self._sub_lbl.setStyleSheet("font-size: 12.5px; font-weight: 900; color: #FF5A36;")

            card = _ParticleAuraFrame("ultra_mythic", active=True, radius=10)
            card.setStyleSheet("QFrame { background-color: #241114; border: 2px solid #FF5A36; border-radius: 10px; }")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(12)

            ic = QLabel()
            ic.setStyleSheet("border: none; background: transparent;")
            ic.setPixmap(load_pixmap("heroes", str(h.get("class_id", "vanguard")), 68, 68, border_radius=10, border_hex="#FF5A36"))
            cl.addWidget(ic)

            mid = QVBoxLayout()
            mid.setSpacing(4)
            top = QHBoxLayout()
            top.setSpacing(6)
            nm = QLabel(str(h.get("title", "Mythic Heirloom")))
            nm.setStyleSheet("font-size: 14.5px; font-weight: 900; color: #FFE4D6; border: none; background: transparent;")
            top.addWidget(nm)
            top.addWidget(_make_pill("ULTRA-MYTHIC", "#FF5A36", "#3A1614"))
            top.addWidget(_make_pill("PERMANENT", "#F6C85F", "#2D2414"))
            top.addStretch(1)
            mid.addLayout(top)

            sub_h = QLabel(f"Permanent World Heirloom for {h.get('hero_name', 'Hero')} — never lost on defeat!")
            sub_h.setStyleSheet("font-size: 11px; font-weight: 700; color: #FF8A4C; border: none; background: transparent;")
            mid.addWidget(sub_h)

            det = QLabel(str(h.get("detail", "")))
            det.setWordWrap(True)
            det.setStyleSheet("font-size: 11px; color: #F8FAFC; border: none; background: transparent;")
            mid.addWidget(det)
            cl.addLayout(mid, 1)
            self._reveal_box.addWidget(card)

            self._cta_btn.setStyleSheet(
                "QPushButton { background-color: #4A1C19; color: #FFE4D6; border: 1.5px solid #FF5A36; "
                "border-radius: 7px; font-weight: 800; padding: 6px 14px; } "
                "QPushButton:hover { background-color: #63241F; border-color: #FF8A4C; }"
            )
            self._cta_btn.setText("🔥 Claim Ultra-Mythic Heirloom")
            self._cta_btn.setEnabled(True)
            return

        rdef = RELICS[self._winner_rid]
        rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
        tier = int(self._state.citadel.forged_relic_levels.get(self._winner_rid, 0))
        live_tags = format_relic_live_tags(self._winner_rid, tier)

        self._sub_lbl.setText(
            f"★ UNSEALED MYTHIC RELIC: {rdef.name}!"
            if rdef.rarity == "mythic"
            else f"✦ Unsealed {rdef.rarity.title()} Relic: {rdef.name}!"
        )
        self._sub_lbl.setStyleSheet(f"font-size: 12px; font-weight: 800; color: {rcol};")

        card_r: QFrame
        if rdef.rarity == "mythic":
            card_r = _ParticleAuraFrame("mythic", active=True, radius=10)
            card_r.setStyleSheet("QFrame { background-color: #201530; border: 2px solid #C084FC; border-radius: 10px; }")
        else:
            card_r = QFrame()
            card_r.setStyleSheet(f"QFrame {{ background-color: #161E2E; border: 1.5px solid {rcol}; border-radius: 10px; }}")
        cl = QHBoxLayout(card_r)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(12)

        ic = QLabel()
        ic.setStyleSheet("border: none; background: transparent;")
        ic.setPixmap(load_pixmap("relics", self._winner_rid, 64, 64, border_radius=9, border_hex=rcol))
        cl.addWidget(ic)

        mid = QVBoxLayout()
        mid.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(6)
        nm = QLabel(rdef.name)
        nm.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {rcol}; border: none; background: transparent;")
        top.addWidget(nm)
        top.addWidget(_make_pill(rdef.rarity.upper(), rcol))
        if tier > 0:
            top.addWidget(_make_pill(f"Forge Lv {tier}", "#CBD5E1", "#141A26"))
        top.addStretch(1)
        mid.addLayout(top)

        trow = QHBoxLayout()
        trow.setSpacing(5)
        for t_txt, _ in live_tags:
            tp = QLabel(t_txt)
            tp.setStyleSheet(
                "color: #E2E8F0; background: #111622; border: 1px solid #2E3A52; "
                "border-radius: 5px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;"
            )
            trow.addWidget(tp)
        trow.addStretch(1)
        mid.addLayout(trow)

        fl = QLabel(rdef.description)
        fl.setWordWrap(True)
        fl.setStyleSheet("font-size: 11px; font-style: italic; color: #94A3B8; border: none; background: transparent;")
        mid.addWidget(fl)
        cl.addLayout(mid, 1)
        self._reveal_box.addWidget(card_r)

        self._cta_btn.setObjectName("primaryBtn")
        self._cta_btn.style().unpolish(self._cta_btn)
        self._cta_btn.style().polish(self._cta_btn)
        self._cta_btn.setText(
            f"⚒ Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — Choose Slot to Swap →"
            if self._needs_swap
            else f"✓ Equip {rdef.name}"
        )
        self._cta_btn.setEnabled(True)

    def reject(self) -> None:
        if not self._revealed and self._reel is not None:
            self._reel.skip_now()
            return
        self.accept()

    def closeEvent(self, event: Any) -> None:
        if self._reel is not None:
            self._reel.stop()
        _stop_descendant_timers(self)
        if not self._revealed:
            self._revealed = True
        if self.result() != QDialog.DialogCode.Accepted:
            self.accept()
        super().closeEvent(event)


class UltraMythicFindDialog(QDialog):
    """Celebratory Fiery Red-Orange Ultra-Mythic World Heirloom discovery modal."""

    def __init__(self, parent: Optional[QWidget], heirloom: dict[str, str]) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle("Ultra-Mythic World Discovery!")
        self.setModal(True)
        self.resize(520, 350)
        self.setStyleSheet(DIALOG_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        aura = _ParticleAuraFrame("ultra_mythic", active=True, radius=12)
        aura.setStyleSheet(
            "QFrame { background-color: #231113; border: 2px solid #FF5A36; border-radius: 12px; }"
        )
        al = QVBoxLayout(aura)
        al.setContentsMargins(18, 18, 18, 18)
        al.setSpacing(10)

        eyebrow = QLabel("🔥 ULTRA-MYTHIC WORLD DISCOVERY 🔥")
        eyebrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        eyebrow.setStyleSheet(
            "font-size: 13px; font-weight: 900; color: #FF5A36; letter-spacing: 1.1px; border: none; background: transparent;"
        )
        al.addWidget(eyebrow)

        port = QLabel()
        port.setAlignment(Qt.AlignmentFlag.AlignCenter)
        port.setStyleSheet("border: none; background: transparent;")
        port.setPixmap(load_pixmap("heroes", heirloom.get("class_id", "vanguard"), 84, 84, border_radius=12, border_hex="#FF5A36"))
        al.addWidget(port, alignment=Qt.AlignmentFlag.AlignCenter)

        title = QLabel(str(heirloom.get("title", "Mythic Heirloom")))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFE4D6; border: none; background: transparent;")
        al.addWidget(title)

        sub = QLabel(f"Permanent World Heirloom for {heirloom.get('hero_name', 'Hero')}")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #FF8A4C; border: none; background: transparent;")
        al.addWidget(sub)

        det = QLabel(str(heirloom.get("detail", "")))
        det.setAlignment(Qt.AlignmentFlag.AlignCenter)
        det.setWordWrap(True)
        det.setStyleSheet("font-size: 12px; color: #F8FAFC; border: none; background: transparent;")
        al.addWidget(det)

        perm = QLabel("100% Permanent across all Continents — never lost on defeat.")
        perm.setAlignment(Qt.AlignmentFlag.AlignCenter)
        perm.setStyleSheet("font-size: 10.5px; color: #94A3B8; border: none; background: transparent;")
        al.addWidget(perm)
        root.addWidget(aura, 1)

        btn = QPushButton("★ Claim Ultra-Mythic Heirloom")
        btn.setMinimumHeight(38)
        btn.setStyleSheet(
            "QPushButton { background-color: #4A1C19; color: #FFE4D6; border: 1.5px solid #FF5A36; "
            "border-radius: 7px; font-weight: 800; padding: 6px 14px; } "
            "QPushButton:hover { background-color: #63241F; border-color: #FF8A4C; }"
        )
        btn.clicked.connect(self.accept)
        root.addWidget(btn)

    def closeEvent(self, event: Any) -> None:
        _stop_descendant_timers(self)
        super().closeEvent(event)


class PartySwapDialog(QDialog):
    """Stat-comparison modal when adding a Reserve Hero while the 3/3 Active Squad is full."""

    def __init__(
        self,
        parent: Optional[QWidget],
        state: CampaignState,
        incoming_class_id: str,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle("Active Squad Full (3/3) — Choose Hero to Bench")
        self.setModal(True)
        self.resize(700, 500)
        self.setStyleSheet(DIALOG_QSS)

        self._state = state
        self._incoming_cid = incoming_class_id
        self._selected_outgoing_cid: Optional[str] = None
        self.selected_bench_id: Optional[str] = None

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 14)
        self._root.setSpacing(12)
        self._render()

    def _pick_outgoing(self, class_id: str) -> None:
        self._selected_outgoing_cid = class_id
        self._render()

    def _confirm_swap(self) -> None:
        if not self._selected_outgoing_cid:
            return
        self.selected_bench_id = self._selected_outgoing_cid
        self.accept()

    def _render(self) -> None:
        _clear_layout(self._root)
        st = self._state
        cont = st.continent
        inc_stats = compute_hero_combat_stats(st, self._incoming_cid)
        inc_max = max(1, int(inc_stats["max_hp"]))
        inc_hp = max(0, min(inc_max, int(cont.hero_hp.get(self._incoming_cid, inc_max)) if cont else inc_max))

        hdr = QLabel("ACTIVE SQUAD FULL (3/3) — CHOOSE WHO TO BENCH")
        hdr.setStyleSheet("font-size: 14px; font-weight: 800; color: #F6C85F; letter-spacing: 0.6px;")
        self._root.addWidget(hdr)

        # Incoming Reserve Hero Banner
        inc_card = QFrame()
        inc_card.setProperty("class", "gameCardSelected")
        il = QHBoxLayout(inc_card)
        il.setContentsMargins(12, 9, 12, 9)
        il.setSpacing(12)

        pic = QLabel()
        iborder = RARITY_COLORS["ultra_mythic"] if (inc_stats["has_weapon"] or inc_stats["awakened"]) else "#56D4E0"
        pic.setPixmap(load_pixmap("heroes", self._incoming_cid, 58, 58, border_radius=9, border_hex=iborder))
        il.addWidget(pic)

        mid = QVBoxLayout()
        mid.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(_make_pill("JOINING", "#56D4E0", "#102833"))
        nm = QLabel(f"{inc_stats['name']}  (Rank {inc_stats['rank']} • {inc_stats['role']})")
        nm.setStyleSheet("font-size: 13px; font-weight: 800; color: #F8FAFC;")
        top.addWidget(nm)
        if inc_stats["awakened"] or inc_stats["has_weapon"]:
            top.addWidget(_make_pill("🔥 Heirloom", RARITY_COLORS["ultra_mythic"], "#2A1414"))
        top.addStretch(1)
        mid.addLayout(top)

        st_line = QLabel(
            f"HP {inc_hp}/{inc_max}   •   ATK {inc_stats['atk']}   •   DEF {inc_stats['defense']}   •   "
            f"CRIT {int(round(inc_stats['crit'] * 100))}%   •   DODGE {int(round(inc_stats['dodge'] * 100))}%"
        )
        st_line.setStyleSheet("font-size: 11px; font-weight: 700; color: #E2E8F0;")
        mid.addWidget(st_line)

        sk = QLabel(f"Skill: {inc_stats['skill_name']} — {inc_stats['skill_desc']}")
        sk.setWordWrap(True)
        sk.setStyleSheet("font-size: 10.5px; color: #94A3B8;")
        mid.addWidget(sk)
        il.addLayout(mid, 1)
        self._root.addWidget(inc_card)

        sub = QLabel("CLICK AN ACTIVE HERO BELOW TO MOVE THEM TO RESERVE:")
        sub.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #94A3B8; letter-spacing: 0.4px;")
        self._root.addWidget(sub)

        cols = QHBoxLayout()
        cols.setSpacing(10)
        for cid in st.citadel.active_party[:3]:
            if cid not in GUILD_CLASSES:
                continue
            hs = compute_hero_combat_stats(st, cid)
            mhp = max(1, int(hs["max_hp"]))
            chp = max(0, min(mhp, int(cont.hero_hp.get(cid, mhp)) if cont else mhp))
            hp_col = "#6BBF7A" if chp >= mhp * 0.65 else ("#F6C85F" if chp >= mhp * 0.35 else "#E06C75")
            is_sel = cid == self._selected_outgoing_cid

            tile = _ClickableCard(lambda k=cid: self._pick_outgoing(k))
            tile.setStyleSheet(
                f"QFrame {{ background: {'#2B1722' if is_sel else '#141923'}; "
                f"border: {'2px solid #E06C75' if is_sel else '1px solid #2E3A52'}; border-radius: 10px; }}"
            )
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(10, 10, 10, 10)
            tl.setSpacing(5)

            if is_sel:
                tag = QLabel("BENCH THIS HERO")
                tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
                tag.setStyleSheet(
                    "font-size: 9.5px; font-weight: 800; color: #FFE4E6; background: #7F1D1D; "
                    "border-radius: 4px; padding: 2px 6px;"
                )
                tl.addWidget(tag, alignment=Qt.AlignmentFlag.AlignCenter)

            hpix = QLabel()
            hb = "#E06C75" if is_sel else (RARITY_COLORS["ultra_mythic"] if (hs["has_weapon"] or hs["awakened"]) else "#3B4A68")
            hpix.setPixmap(load_pixmap("heroes", cid, 54, 54, border_radius=8, border_hex=hb))
            tl.addWidget(hpix, alignment=Qt.AlignmentFlag.AlignCenter)

            hnm = QLabel(hs["name"])
            hnm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hnm.setStyleSheet(f"font-size: 12.5px; font-weight: 800; color: {'#FF8A93' if is_sel else '#F8FAFC'};")
            tl.addWidget(hnm)

            hr = QLabel(f"Rank {hs['rank']} • {hs['role']}")
            hr.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hr.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #94A3B8;")
            tl.addWidget(hr)

            hbar = QProgressBar()
            hbar.setFixedHeight(8)
            hbar.setTextVisible(False)
            hbar.setMaximum(mhp)
            hbar.setValue(chp)
            hbar.setStyleSheet(
                "QProgressBar { background: #0E131D; border: 1px solid #2A354D; border-radius: 3px; } "
                f"QProgressBar::chunk {{ background: {hp_col}; border-radius: 2px; }}"
            )
            tl.addWidget(hbar)

            hpt = QLabel(f"HP {chp}/{mhp}")
            hpt.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hpt.setStyleSheet(f"font-size: 10px; font-weight: 700; color: {hp_col};")
            tl.addWidget(hpt)

            stat_l = QLabel(f"ATK {hs['atk']}  •  DEF {hs['defense']}\nCRIT {int(round(hs['crit'] * 100))}%  •  DDG {int(round(hs['dodge'] * 100))}%")
            stat_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stat_l.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #CBD5E1;")
            tl.addWidget(stat_l)

            skl = QLabel(f"Skill: {hs['skill_name']}")
            skl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            skl.setWordWrap(True)
            skl.setStyleSheet("font-size: 10px; color: #94A3B8;")
            tl.addWidget(skl)
            tl.addStretch(1)
            cols.addWidget(tile, 1)

        self._root.addLayout(cols, 1)

        foot = QLabel("Tip: You can also drag any Reserve Hero card directly onto an Active Squad Hero to swap instantly.")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        foot.setStyleSheet("font-size: 10px; color: #64748B;")
        self._root.addWidget(foot)

        brow = QHBoxLayout()
        brow.setSpacing(8)
        if self._selected_outgoing_cid and self._selected_outgoing_cid in GUILD_CLASSES:
            out_nm = GUILD_CLASSES[self._selected_outgoing_cid].name
            swap_b = QPushButton(f"⚔ Bench {out_nm} → Deploy {inc_stats['name']}")
            swap_b.setObjectName("primaryBtn")
            swap_b.setEnabled(True)
            swap_b.clicked.connect(self._confirm_swap)
        else:
            swap_b = QPushButton("Select an Active Hero Above to Bench")
            swap_b.setEnabled(False)
        swap_b.setMinimumHeight(36)
        brow.addWidget(swap_b, 2)

        cancel_b = QPushButton("Cancel")
        cancel_b.setMinimumHeight(36)
        cancel_b.clicked.connect(self.reject)
        brow.addWidget(cancel_b, 1)
        self._root.addLayout(brow)


class _ChoiceAttentionOverlay(QWidget):
    """Click-through animated golden pulse & floating ember particles highlighting pending choices."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._active: bool = False
        self._phase: float = 0.0
        self._nudge_boost: float = 0.0
        self._rng = random.Random(777)
        # Ambient perimeter embers: [u (0..1 around edge), drift_v, size, alpha_phase, is_cyan]
        self._embers: list[list[float]] = [
            [i / 14.0, self._rng.uniform(0.004, 0.009), self._rng.uniform(2.0, 3.8), self._rng.uniform(0.0, 6.28), 1.0 if i % 5 == 0 else 0.0]
            for i in range(14)
        ]
        # Burst sparks triggered when user clicks the locked map: [x, y, vx, vy, life, max_life, size]
        self._sparks: list[list[float]] = []

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS, only runs while a choice is pending
        self._timer.timeout.connect(self._tick)
        self.hide()

    def set_active(self, active: bool) -> None:
        if active == self._active:
            return
        self._active = active
        if active:
            self.setGeometry(self.parentWidget().rect())  # type: ignore[union-attr]
            self.raise_()
            self.show()
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._sparks.clear()
            self._nudge_boost = 0.0
            self.hide()

    def trigger_nudge_burst(self) -> None:
        """Flash bright gold and spawn inward spark particles when player clicks the locked map."""
        if not self._active:
            return
        self._nudge_boost = 1.0
        w = max(80.0, float(self.width()))
        h = max(80.0, float(self.height()))
        for _ in range(18):
            edge = self._rng.randrange(4)
            if edge == 0:  # top
                x, y = self._rng.uniform(16.0, w - 16.0), 6.0
                vx, vy = self._rng.uniform(-1.5, 1.5), self._rng.uniform(1.8, 4.2)
            elif edge == 1:  # left (facing the map!)
                x, y = 6.0, self._rng.uniform(20.0, h * 0.7)
                vx, vy = self._rng.uniform(2.2, 5.2), self._rng.uniform(-1.6, 1.6)
            elif edge == 2:  # right
                x, y = w - 6.0, self._rng.uniform(20.0, h * 0.7)
                vx, vy = self._rng.uniform(-4.5, -1.8), self._rng.uniform(-1.5, 1.5)
            else:  # bottom
                x, y = self._rng.uniform(16.0, w - 16.0), h - 6.0
                vx, vy = self._rng.uniform(-1.5, 1.5), self._rng.uniform(-4.0, -1.6)
            life = self._rng.uniform(0.55, 0.95)
            self._sparks.append([x, y, vx, vy, life, life, self._rng.uniform(2.6, 4.8)])
        self.raise_()
        self.update()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.105) % (math.pi * 200.0)
        if self._nudge_boost > 0.0:
            self._nudge_boost = max(0.0, self._nudge_boost - 0.055)
        for em in self._embers:
            em[0] = (em[0] + em[1]) % 1.0
            em[3] += 0.14
        alive_sparks: list[list[float]] = []
        for sp in self._sparks:
            sp[0] += sp[2]
            sp[1] += sp[3]
            sp[2] *= 0.95
            sp[3] *= 0.95
            sp[4] -= 0.033
            if sp[4] > 0.0:
                alive_sparks.append(sp)
        self._sparks = alive_sparks
        self.update()

    def _edge_point(self, u: float, w: float, h: float, inset: float = 5.0) -> QPointF:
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

    def paintEvent(self, _event: object) -> None:
        if not self._active:
            return
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            w = float(self.width())
            h = float(self.height())
            if w < 20.0 or h < 20.0:
                return

            pulse = 0.5 + 0.5 * math.sin(self._phase)  # 0.0 .. 1.0
            boost = self._nudge_boost

            # Outer soft golden aura + crisp animated inner border
            aura_alpha = min(230, int(45 + 70 * pulse + 115 * boost))
            edge_alpha = min(255, int(130 + 115 * pulse + 90 * boost))
            border_col = QColor(255, 224, 130, edge_alpha) if boost > 0.25 else QColor(246, 200, 95, edge_alpha)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(246, 200, 95, aura_alpha), 6.5 + 3.5 * boost))
            painter.drawRoundedRect(QRectF(3.5, 3.5, w - 7.0, h - 7.0), 10.0, 10.0)

            painter.setPen(QPen(border_col, 2.4 + 1.0 * boost))
            painter.drawRoundedRect(QRectF(2.0, 2.0, w - 4.0, h - 4.0), 10.0, 10.0)

            # Subtle animated top-edge glint sweep
            sweep_x = 18.0 + ((self._phase * 28.0) % max(40.0, w - 76.0))
            painter.setPen(QPen(QColor(255, 245, 200, int(120 + 95 * pulse)), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(sweep_x, 2.2), QPointF(sweep_x + 42.0, 2.2))

            # Orbiting / shimmering perimeter ember particles
            painter.setPen(Qt.PenStyle.NoPen)
            for u, _v, sz, a_ph, is_cyan in self._embers:
                pt = self._edge_point(u, w, h, inset=6.0)
                twinkle = 0.45 + 0.55 * math.sin(a_ph)
                a = min(245, int((95 + 125 * twinkle) * (0.85 + 0.35 * boost)))
                col = QColor(86, 212, 224, a) if is_cyan > 0.5 else QColor(255, 226, 138, a)
                glow = QColor(col.red(), col.green(), col.blue(), a // 3)
                painter.setBrush(glow)
                painter.drawEllipse(pt, sz * 1.9, sz * 1.9)
                painter.setBrush(col)
                painter.drawEllipse(pt, sz * 0.85, sz * 0.85)

            # Burst nudge sparks
            for x, y, _vx, _vy, life, max_life, sz in self._sparks:
                frac = max(0.0, min(1.0, life / max(0.01, max_life)))
                a = int(255 * frac)
                painter.setBrush(QColor(255, 236, 165, a // 3))
                painter.drawEllipse(QPointF(x, y), sz * 2.0, sz * 2.0)
                painter.setBrush(QColor(255, 244, 196, a))
                painter.drawEllipse(QPointF(x, y), sz * 0.85, sz * 0.85)
        finally:
            painter.end()


class _SpotlightContainer(QWidget):
    """Wrapper keeping its click-through _ChoiceAttentionOverlay sized to match the decision scroll."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.overlay = _ChoiceAttentionOverlay(self)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self.overlay.setGeometry(self.rect())
        if self.overlay.isVisible():
            self.overlay.raise_()


class QuickGuideDialog(QDialog):
    """Compact illustrated 1-page visual Quick Guide for Guild Crusade mechanics."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle("Guild Crusade — Quick Guide")
        self.resize(650, 540)
        self.setStyleSheet(DIALOG_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        hdr = QLabel("GUILD CRUSADE — FIELD MANUAL")
        hdr.setStyleSheet("font-size: 15px; font-weight: 800; color: #F6C85F; letter-spacing: 1px;")
        root.addWidget(hdr)

        res_hdr = QLabel("How Anki Reviews Fuel Your Campaign (100% Honesty-Proof)")
        res_hdr.setStyleSheet("font-size: 12px; font-weight: 700; color: #56D4E0;")
        root.addWidget(res_hdr)

        grid = QGridLayout()
        grid.setSpacing(8)
        items = [
            ("res_gold", "Gold Crowns", "#F6C85F", "Strongest on Good / Easy. Buys Relics, Campfire Rest, and Citadel upgrades."),
            ("res_grit", "Tempered Grit", "#E06C75", "Spiked on Hard & tough FSRS cards. Fuels Relic Forge & Hero Promotions."),
            ("res_insight", "Arcane Insight", "#56D4E0", "Spiked heavily on honest Again answers! Fuels Observatory & Prestige Classes."),
            ("res_salvage", "Relic Salvage", "#C084FC", "Harvested from Overdue backlog & multi-year cards regardless of rating. Builds Wonders."),
        ]
        for idx, (em, title, col, desc) in enumerate(items):
            card = QFrame()
            card.setProperty("class", "gameCard")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(8, 8, 8, 8)
            cl.setSpacing(8)
            ic = QLabel()
            ic.setPixmap(load_pixmap("emblems", em, 40, 40, border_radius=7, border_hex=col))
            cl.addWidget(ic)
            vc = QVBoxLayout()
            vc.setSpacing(2)
            tl = QLabel(title)
            tl.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {col};")
            dl = QLabel(desc)
            dl.setWordWrap(True)
            dl.setStyleSheet("font-size: 11px; color: #CBD5E1;")
            vc.addWidget(tl)
            vc.addWidget(dl)
            cl.addLayout(vc, 1)
            grid.addWidget(card, idx // 2, idx % 2)
        root.addLayout(grid)

        rules = [
            ("Live Auto-Battles & Individual Hero HP", "#E06C75", "Each Hero carries their own HP across the Region. Tanks draw hits, Supports heal wounded allies, and Strikers land Crits & Debuffs. Downed allies revive at 25% HP if you win; all 3 falling triggers a Region Checkpoint Reset (Citadel & earlier Regions stay 100% safe!)."),
            ("Relics, 3-Slot Mystery Outposts & Relic Forge", "#F6C85F", "Carry up to 6 active Expedition Relics (acquiring a 7th swaps/dismantles for +35 Insight & +30 Salvage while unlocking its Blueprint). Outposts roll 3 Mystery Slots across Relics, Next-Battle War Tonics (max 2), Region Blessings (max 2), Caravan Trades, and Temporary Field Polish — buy up to 3 items per Outpost (Reroll refreshes all 3 slots at rising cost). Permanent Relic Forge Tiers (T0–T5) NEVER reset!"),
            ("Ultra-Rare Mythic Heirlooms (~1 every ~3 Continents)", "#C084FC", "16 permanent Hero Mythic Weapons & Evolved Skill Awakenings can be discovered rarely from Region Bosses & Ancient Shrines across multi-year campaigns."),
            ("Guided Continent Scaling & Zero-Reset Flow", "#6BBF7A", "Again never resets Flow. Between Continents, your Party Power is evaluated so Regions 1–2 reward upgrades while Regions 4–5 keep challenging you to grow."),
        ]
        for title, col, text in rules:
            box = QFrame()
            box.setProperty("class", "gameCard")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 8, 10, 8)
            bl.setSpacing(2)
            tl = QLabel(title)
            tl.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {col};")
            dl = QLabel(text)
            dl.setWordWrap(True)
            dl.setStyleSheet("font-size: 11px; color: #CBD5E1;")
            bl.addWidget(tl)
            bl.addWidget(dl)
            root.addWidget(box)

        root.addStretch(1)
        close_btn = QPushButton("Got It")
        close_btn.setObjectName("primaryBtn")
        close_btn.clicked.connect(self.accept)
        root.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)


class _DustDissolveWidget(QWidget):
    """Pure QPainter 2.5s 3-beat dust-disintegration animation dynamically colored by the dusted Relic's rarity."""

    _RARITY_DUST_PALETTES: dict[str, tuple[str, str, tuple[str, ...]]] = {
        # rarity: (halo_hex, title_hex, particle_hexes)
        "common": ("#94A3B8", "#E2E8F0", ("#CBD5E1", "#94A3B8", "#E2E8F0", "#F8FAFC")),
        "uncommon": ("#6BBF7A", "#A7F3D0", ("#6BBF7A", "#34D399", "#A7F3D0", "#D1FAE5")),
        "rare": ("#56D4E0", "#BAE6FD", ("#56D4E0", "#38BDF8", "#BAE6FD", "#E0F2FE")),
        "mythic": ("#C084FC", "#E9D5FF", ("#C084FC", "#A855F7", "#E9D5FF", "#F5D0FE")),
    }

    def __init__(
        self,
        relic_id: str,
        relic_name: str,
        rarity_hex: str,
        action_summary: str,
        on_finished: Callable[[], None],
        rarity: str = "common",
        insight_payout: Optional[int] = None,
        salvage_payout: Optional[int] = None,
        ascension: int = 0,
        temp_polish: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumSize(460, 340)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rarity = rarity if rarity in self._RARITY_DUST_PALETTES else "common"
        halo_hex, title_hex, dust_hexes = self._RARITY_DUST_PALETTES[self._rarity]
        d_ins, d_sal = relic_dismantle_payout(relic_id, ascension=ascension, temp_polish=temp_polish)
        self._insight_payout = int(insight_payout if insight_payout is not None else d_ins)
        self._salvage_payout = int(salvage_payout if salvage_payout is not None else d_sal)

        self._pixmap = load_pixmap("relics", relic_id, 92, 92, border_radius=12, border_hex=rarity_hex)
        self._relic_name = relic_name
        self._rarity_col = QColor(rarity_hex)
        self._halo_col = QColor(halo_hex)
        self._title_col = QColor(title_hex)
        self._action_summary = action_summary
        self._on_finished = on_finished
        self._elapsed_ms = 0
        self._duration_ms = 2500
        self._skip_unlock_ms = 1000
        self._done = False

        rng = random.Random(hash((relic_id, relic_name)) & 0xFFFFFFFF)
        palette = [QColor(hx) for hx in dust_hexes]
        count = 96 if self._rarity == "mythic" else (82 if self._rarity == "rare" else 74)
        self._particles: list[dict[str, float | QColor | bool]] = []
        for idx in range(count):
            self._particles.append({
                "ox": rng.uniform(-44.0, 44.0),
                "oy": rng.uniform(-44.0, 44.0),
                "vx": rng.uniform(-82.0, 82.0),
                "vy": rng.uniform(-165.0, -48.0),
                "sway_amp": rng.uniform(6.0, 18.0),
                "sway_freq": rng.uniform(5.0, 10.5),
                "phase": rng.uniform(0.0, math.tau),
                "size": rng.uniform(2.0, 5.4),
                "delay": rng.uniform(0.12, 0.44),
                "col": rng.choice(palette),
                "diamond": (self._rarity in ("rare", "mythic") and idx % 3 == 0),
            })

        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def mousePressEvent(self, event: Any) -> None:
        if self._elapsed_ms >= self._skip_unlock_ms and not self._done:
            self._finish_now()
            return
        super().mousePressEvent(event)

    def _finish_now(self) -> None:
        if self._done:
            return
        self._done = True
        self.stop()
        self._on_finished()

    def _tick(self) -> None:
        self._elapsed_ms += 25
        if self._elapsed_ms >= self._duration_ms:
            self._elapsed_ms = self._duration_ms
            self.stop()
            self.update()
            if not self._done:
                self._done = True
                QTimer.singleShot(40, self._on_finished)
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w = float(self.width())
        h = float(self.height())
        cx = w * 0.5
        cy = h * 0.42
        t = min(1.0, self._elapsed_ms / float(self._duration_ms))

        # Beat 1 (0.00-0.18): Charge glow & pulse ring; Beat 2 (0.18-0.76): Slow dust dissolve; Beat 3: Readable payout hold
        if t < 0.22:
            charge = t / 0.22
            halo_alpha = int(charge * 95.0)
            halo_r = 46.0 + charge * 22.0
        else:
            fade = min(1.0, (t - 0.22) / 0.58)
            halo_alpha = int(max(0.0, (1.0 - fade) * 95.0))
            halo_r = 68.0 + fade * 62.0

        if halo_alpha > 1:
            grad = QRadialGradient(QPointF(cx, cy), halo_r * 1.45)
            hc0 = QColor(self._halo_col)
            hc0.setAlpha(int(min(180, halo_alpha * 1.45)))
            hc1 = QColor(self._rarity_col)
            hc1.setAlpha(int(halo_alpha * 0.55))
            grad.setColorAt(0.0, hc0)
            grad.setColorAt(0.55, hc1)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(cx, cy), halo_r * 1.45, halo_r * 1.45)

        # Rarity-colored fracture shockwave ring(s) expanding outward at dissolve onset
        if 0.14 <= t <= 0.64:
            rt = (t - 0.14) / 0.50
            ring_alpha = int(max(0.0, (1.0 - rt) * 205.0))
            rc = QColor(self._rarity_col)
            rc.setAlpha(ring_alpha)
            painter.setPen(QPen(rc, 2.4 if self._rarity == "mythic" else 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), 46.0 + rt * 84.0, 46.0 + rt * 84.0)
        if self._rarity == "mythic" and 0.22 <= t <= 0.72:
            rt2 = (t - 0.22) / 0.50
            rc2 = QColor(self._title_col)
            rc2.setAlpha(int(max(0.0, (1.0 - rt2) * 160.0)))
            painter.setPen(QPen(rc2, 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), 38.0 + rt2 * 102.0, 38.0 + rt2 * 102.0)

        # Relic pixmap trembles briefly during charge, then fades smoothly across t=0.18..0.72
        if t < 0.18:
            icon_opacity = 1.0
            jitter_x = math.sin(t * 165.0) * 2.5
            jitter_y = math.cos(t * 140.0) * 1.5
            scale = 1.0 + 0.04 * (t / 0.18)
            lift_y = 0.0
        else:
            dt = min(1.0, (t - 0.18) / 0.54)
            icon_opacity = max(0.0, 1.0 - (dt ** 1.15))
            jitter_x = math.sin(dt * 45.0) * (1.8 * (1.0 - dt))
            jitter_y = 0.0
            scale = 1.04 - 0.20 * dt
            lift_y = dt * 18.0

        if icon_opacity > 0.01 and not self._pixmap.isNull():
            painter.save()
            painter.setOpacity(icon_opacity)
            dw = self._pixmap.width() * scale
            dh = self._pixmap.height() * scale
            target_rect = QRectF(cx - dw * 0.5 + jitter_x, cy - dh * 0.5 - lift_y + jitter_y, dw, dh)
            painter.drawPixmap(target_rect, self._pixmap, QRectF(self._pixmap.rect()))
            painter.restore()

        # Rising swirling dust particles disintegrating off the Relic
        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            delay = float(p["delay"])
            if t < delay:
                continue
            pt = min(1.0, (t - delay) / max(0.01, 0.94 - delay))
            ease = 1.0 - ((1.0 - pt) ** 2.2)
            px = (
                cx
                + float(p["ox"])
                + float(p["vx"]) * ease
                + math.sin(pt * float(p["sway_freq"]) + float(p["phase"])) * float(p["sway_amp"])
            )
            py = cy + float(p["oy"]) + float(p["vy"]) * ease
            alpha = int(max(0.0, (1.0 - (pt ** 1.35)) * 240.0))
            if alpha <= 2:
                continue
            col = QColor(p["col"])  # type: ignore[arg-type]
            col.setAlpha(alpha)
            rad = max(0.8, float(p["size"]) * (1.0 - 0.46 * pt))
            painter.setBrush(col)
            if p.get("diamond"):
                d = QPainterPath()
                d.moveTo(px, py - rad * 1.45)
                d.lineTo(px + rad * 0.9, py)
                d.lineTo(px, py + rad * 1.45)
                d.lineTo(px - rad * 0.9, py)
                d.closeSubpath()
                painter.drawPath(d)
            else:
                painter.drawEllipse(QPointF(px, py), rad, rad)

        # Beat 3: Floating rarity-matched loot & confirmation text emerging smoothly from the dust
        text_fade = min(1.0, max(0.0, (t - 0.30) / 0.18))
        if text_fade > 0.01:
            painter.save()
            painter.setOpacity(text_fade)
            lift = (1.0 - text_fade) * 18.0

            f_title = painter.font()
            f_title.setBold(True)
            f_title.setPointSize(11)
            painter.setFont(f_title)
            painter.setPen(self._title_col)
            painter.drawText(
                QRectF(16.0, cy + 58.0 + lift, w - 32.0, 24.0),
                Qt.AlignmentFlag.AlignCenter,
                f"DISMANTLED {self._rarity.upper()}  •  {self._relic_name}",
            )

            f_loot = painter.font()
            f_loot.setBold(True)
            f_loot.setPointSize(14)
            painter.setFont(f_loot)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(
                QRectF(16.0, cy + 86.0 + lift, w - 32.0, 30.0),
                Qt.AlignmentFlag.AlignCenter,
                f"+{self._insight_payout} Insight   •   +{self._salvage_payout} Salvage",
            )

            f_sub = painter.font()
            f_sub.setBold(False)
            f_sub.setPointSize(10)
            painter.setFont(f_sub)
            painter.setPen(QColor("#94A3B8"))
            painter.drawText(
                QRectF(16.0, cy + 120.0 + lift, w - 32.0, 22.0),
                Qt.AlignmentFlag.AlignCenter,
                self._action_summary,
            )
            painter.restore()

        # Subtle click-to-skip cue once loot readout is visible (>= 1.0s)
        if self._elapsed_ms >= self._skip_unlock_ms:
            skip_fade = min(1.0, (self._elapsed_ms - self._skip_unlock_ms) / 300.0)
            painter.save()
            painter.setOpacity(skip_fade * 0.72)
            f_hint = painter.font()
            f_hint.setPointSize(9)
            painter.setFont(f_hint)
            painter.setPen(QColor("#94A3B8"))
            painter.drawText(
                QRectF(16.0, h - 28.0, w - 32.0, 20.0),
                Qt.AlignmentFlag.AlignCenter,
                "Click anywhere to continue",
            )
            painter.restore()
        painter.end()


class RelicSwapDialog(QDialog):
    """Calm, airy 3×2 modal popup when the 6-slot Expedition Relic Pack is full."""

    def __init__(
        self,
        parent: Optional[QWidget],
        state: CampaignState,
        incoming_relic_id: str,
        source_label: str = "",
        allow_cancel: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle(f"Relic Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — Swap or Dismantle")
        self.setModal(True)
        if not allow_cancel:
            self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.resize(730, 610)
        self.setStyleSheet(DIALOG_QSS)

        self._state = state
        self._incoming_relic_id = incoming_relic_id
        self._source_label = source_label
        self._allow_cancel = allow_cancel
        self._committed: bool = False
        self._selected_replace_id: Optional[str] = None
        self._dissolve_widget: Optional[_DustDissolveWidget] = None

        self.result_mode: Optional[str] = None  # "replace" | "dismantle"
        self.replace_relic_id: Optional[str] = None

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 14)
        self._root.setSpacing(12)
        self._render_picker()

    def _finish_dissolve_commit(self) -> None:
        if self._dissolve_widget is not None:
            self._dissolve_widget._done = True
            self._dissolve_widget.stop()
        if self.result() != QDialog.DialogCode.Accepted:
            self.accept()

    def reject(self) -> None:
        """Handle Esc / Cancel: commit immediately if mid-dissolve; block on mandatory swaps."""
        if self._committed:
            self._finish_dissolve_commit()
            return
        if not self._allow_cancel:
            return
        super().reject()

    def closeEvent(self, event: Any) -> None:
        if self.result() == QDialog.DialogCode.Accepted:
            if self._dissolve_widget is not None:
                self._dissolve_widget.stop()
            super().closeEvent(event)
            return
        if self._committed:
            self._finish_dissolve_commit()
            event.accept()
            return
        if not self._allow_cancel:
            event.ignore()
            return
        if self._dissolve_widget is not None:
            self._dissolve_widget.stop()
        super().closeEvent(event)

    def _select_replace(self, relic_id: str) -> None:
        self._selected_replace_id = relic_id
        self._render_picker()

    def _render_picker(self) -> None:
        _clear_layout(self._root)
        st = self._state
        cont = st.continent
        equipped = [r for r in (cont.expedition_relics if cont else []) if r in RELICS]
        temp_polishes = cont.temp_relic_polish if cont else {}
        inc = RELICS[self._incoming_relic_id]
        inc_col = RARITY_COLORS.get(inc.rarity, "#CBD5E1")
        inc_tier = int(st.citadel.forged_relic_levels.get(inc.relic_id, 0))
        discovered = set(st.citadel.discovered_relics) | set(equipped)
        inc_new_bp = inc.relic_id not in discovered

        # 1. Clean 1-line Title Row
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        hdr = QLabel(f"RELIC PACK FULL ({len(equipped)}/{MAX_EXPEDITION_RELICS})")
        hdr.setStyleSheet("font-size: 14px; font-weight: 800; color: #F8FAFC; letter-spacing: 0.6px;")
        hdr_row.addWidget(hdr)
        if self._source_label:
            src_lbl = QLabel(f"•  {self._source_label}")
            src_lbl.setStyleSheet("font-size: 11px; color: #94A3B8; font-weight: 600;")
            hdr_row.addWidget(src_lbl)
        hdr_row.addStretch(1)
        asc = cont.ascension if cont else 0
        inc_ins, inc_sal = relic_dismantle_payout(inc.relic_id, ascension=asc, temp_polish=0)
        c_ins, c_sal = relic_dismantle_payout("whetstone_charm", ascension=asc)
        m_ins, m_sal = relic_dismantle_payout("starforged_sextant", ascension=asc)
        payout = QLabel(
            f"Dismantle (C{asc + 1}): Common +{c_ins}I/+{c_sal}S → Mythic +{m_ins}I/+{m_sal}S (+15I/+15S per Polish)"
        )
        payout.setStyleSheet("font-size: 10px; color: #94A3B8; font-weight: 600;")
        hdr_row.addWidget(payout)
        self._root.addLayout(hdr_row)

        # 2. Shop-Matched Incoming Relic Banner (true rarity color + Mythic particle aura!)
        inc_card: QFrame
        if inc.rarity == "mythic":
            inc_card = _ParticleAuraFrame("mythic", active=True, radius=10)
            inc_card.setStyleSheet(
                "QFrame { background-color: #1F162E; border: 1.8px solid #C084FC; border-radius: 10px; }"
            )
        else:
            inc_card = QFrame()
            inc_card.setStyleSheet(
                f"QFrame {{ background-color: #192030; border: 1.5px solid {inc_col}; border-radius: 10px; }}"
            )
        inc_card.setToolTip(_build_relic_tooltip_html(inc.relic_id, inc_tier, is_equipped=False, is_new_bp=inc_new_bp))
        il = QHBoxLayout(inc_card)
        il.setContentsMargins(14, 10, 14, 10)
        il.setSpacing(12)

        ic = QLabel()
        ic.setStyleSheet("border: none; background: transparent;")
        ic.setPixmap(load_pixmap("relics", inc.relic_id, 56, 56, border_radius=9, border_hex=inc_col))
        il.addWidget(ic)

        imid = QVBoxLayout()
        imid.setSpacing(4)
        itop = QHBoxLayout()
        itop.setSpacing(6)
        inc_pill = QLabel("◈ INCOMING RELIC")
        inc_pill.setStyleSheet(
            "color: #94A3B8; background: #121824; border: 1px solid #2A354D; "
            "border-radius: 5px; padding: 2px 6px; font-size: 9.5px; font-weight: 800;"
        )
        itop.addWidget(inc_pill)
        iname = QLabel(inc.name)
        iname.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {inc_col}; border: none; background: transparent;")
        itop.addWidget(iname)
        itop.addWidget(_make_pill(inc.rarity.upper(), inc_col))
        if inc_tier > 0:
            flvl = QLabel(f"Forge Lv {inc_tier}")
            flvl.setStyleSheet(
                "color: #CBD5E1; background: #141A26; border: 1px solid #3A4966; "
                "border-radius: 5px; padding: 2px 6px; font-size: 9.5px; font-weight: 700;"
            )
            itop.addWidget(flvl)
        elif inc_new_bp:
            nbp = QLabel("NEW BP")
            nbp.setStyleSheet(
                "color: #94A3B8; background: #141A26; border: 1px solid #3A4966; "
                "border-radius: 5px; padding: 2px 6px; font-size: 9.5px; font-weight: 700;"
            )
            itop.addWidget(nbp)
        itop.addStretch(1)
        imid.addLayout(itop)

        inc_tags = format_relic_live_tags(inc.relic_id, inc_tier)[:3]
        inc_chip_row = QHBoxLayout()
        inc_chip_row.setSpacing(5)
        for t_txt, _ in inc_tags:
            sp = QLabel(t_txt)
            sp.setStyleSheet(
                "color: #E2E8F0; background: #111622; border: 1px solid #2E3A52; "
                "border-radius: 5px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;"
            )
            inc_chip_row.addWidget(sp)
        inc_chip_row.addStretch(1)
        imid.addLayout(inc_chip_row)

        ifl = QLabel(inc.description)
        ifl.setWordWrap(True)
        ifl.setStyleSheet("font-size: 10.5px; font-style: italic; color: #94A3B8; border: none; background: transparent;")
        imid.addWidget(ifl)
        il.addLayout(imid, 1)
        self._root.addWidget(inc_card)

        # 3. Calm Shop-Matched 3×2 Equipped Relic Grid
        grid_hdr = QLabel("SELECT AN EQUIPPED RELIC TO DISMANTLE & REPLACE (HOVER ANY TILE FOR FULL BREAKDOWN):")
        grid_hdr.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8; letter-spacing: 0.5px;")
        self._root.addWidget(grid_hdr)

        grid = QGridLayout()
        grid.setSpacing(10)
        for idx, rid in enumerate(equipped):
            rdef = RELICS[rid]
            rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
            rtier = int(st.citadel.forged_relic_levels.get(rid, 0))
            rpol = int(temp_polishes.get(rid, 0))
            r_ins, r_sal = relic_dismantle_payout(rid, ascension=asc, temp_polish=rpol)
            is_sel = rid == self._selected_replace_id

            slot = _ClickableCard(lambda r=rid: self._select_replace(r))
            if is_sel:
                slot.setStyleSheet(
                    "QFrame { background: #2B1722; border: 2px solid #E06C75; border-radius: 10px; }"
                )
            elif rdef.rarity == "mythic":
                slot.setStyleSheet(
                    "QFrame { background: #1F162E; border: 1.5px solid #C084FC; border-radius: 10px; }"
                )
            else:
                slot.setStyleSheet(
                    f"QFrame {{ background: #171E2C; border: 1.2px solid {rcol}; border-radius: 10px; }}"
                )
            slot.setToolTip(
                _build_relic_tooltip_html(rid, rtier, temp_polish=rpol, is_equipped=True, compact_footer=True)
            )

            sl = QVBoxLayout(slot)
            sl.setContentsMargins(10, 8, 10, 8)
            sl.setSpacing(4)

            # Top badge row (Replace banner when selected, or calm Rarity + Forge/Polish pips)
            top_meta = QHBoxLayout()
            top_meta.setSpacing(4)
            top_meta.addStretch(1)
            if is_sel:
                sel_tag = QLabel("✕ REPLACE THIS SLOT")
                sel_tag.setStyleSheet(
                    "font-size: 9px; font-weight: 800; color: #FFE4E6; background: #881D2B; "
                    "border: none; border-radius: 4px; padding: 2px 6px;"
                )
                top_meta.addWidget(sel_tag)
            else:
                rp = QLabel(rdef.rarity.upper())
                rp.setStyleSheet(
                    f"color: {rcol}; background: #111622; border: 1px solid {rcol}; "
                    "border-radius: 4px; padding: 1px 5px; font-size: 8.5px; font-weight: 800;"
                )
                top_meta.addWidget(rp)
                if rtier > 0:
                    fp = QLabel(f"Lv {rtier}")
                    fp.setStyleSheet(
                        "color: #CBD5E1; background: #141A26; border: 1px solid #3A4966; "
                        "border-radius: 4px; padding: 1px 5px; font-size: 8.5px; font-weight: 700;"
                    )
                    top_meta.addWidget(fp)
                if rpol > 0:
                    pp = QLabel(f"+{rpol}")
                    pp.setStyleSheet(
                        "color: #F8FAFC; background: #26344D; border: 1px solid #64748B; "
                        "border-radius: 4px; padding: 1px 4px; font-size: 8.5px; font-weight: 800;"
                    )
                    top_meta.addWidget(pp)
            top_meta.addStretch(1)
            sl.addLayout(top_meta)

            ric = QLabel()
            ric.setStyleSheet("border: none; background: transparent;")
            ric.setPixmap(load_pixmap("relics", rid, 44, 44, border_radius=8, border_hex="#E06C75" if is_sel else rcol))
            sl.addWidget(ric, alignment=Qt.AlignmentFlag.AlignCenter)

            rnm = QLabel(rdef.name)
            rnm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rnm.setWordWrap(True)
            rnm.setStyleSheet(
                f"font-size: 11.5px; font-weight: 800; color: {'#FF8A93' if is_sel else rcol}; border: none; background: transparent;"
            )
            sl.addWidget(rnm)

            # All live effects rendered as calm neutral readable chips
            tags = format_relic_live_tags(rid, rtier, temp_polish=rpol)
            for t_txt, _ in tags:
                eff_lbl = QLabel(t_txt)
                eff_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                eff_lbl.setStyleSheet(
                    "font-size: 9.5px; font-weight: 700; color: #E2E8F0; background: #111622; "
                    "border: 1px solid #2A354D; border-radius: 4px; padding: 1px 5px;"
                )
                sl.addWidget(eff_lbl)

            sl.addStretch(1)
            pay_lbl = QLabel(f"Dismantle: +{r_ins}I / +{r_sal}S")
            pay_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pay_lbl.setStyleSheet("font-size: 9px; font-weight: 600; color: #64748B; border: none; background: transparent;")
            sl.addWidget(pay_lbl)

            grid.addWidget(slot, idx // 3, idx % 3)
        self._root.addLayout(grid, 1)

        # 4. Quiet Reassurance Footnote + Calm Action Buttons
        foot = QLabel("Permanent Citadel Forge levels and unlocked Blueprints are never lost when dismantling.")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        foot.setStyleSheet("font-size: 10px; color: #64748B;")
        self._root.addWidget(foot)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        if self._selected_replace_id and self._selected_replace_id in RELICS:
            sel_name = RELICS[self._selected_replace_id].name
            sel_pol = int(temp_polishes.get(self._selected_replace_id, 0))
            s_ins, s_sal = relic_dismantle_payout(self._selected_replace_id, ascension=asc, temp_polish=sel_pol)
            swap_btn = QPushButton(f"⚒ Swap {sel_name} (+{s_ins}I / +{s_sal}S) → Equip New")
            swap_btn.setObjectName("primaryBtn")
            swap_btn.setEnabled(True)
            swap_btn.clicked.connect(self._confirm_replace)
        else:
            swap_btn = QPushButton("Select an Equipped Relic Above to Swap")
            swap_btn.setEnabled(False)
        swap_btn.setMinimumHeight(38)
        btn_row.addWidget(swap_btn, 2)

        dism_btn = QPushButton(f"💨 Dismantle Incoming (+{inc_ins}I / +{inc_sal}S)")
        dism_btn.setObjectName("shopBuyBtn")
        dism_btn.setMinimumHeight(38)
        dism_btn.clicked.connect(self._confirm_dismantle_incoming)
        btn_row.addWidget(dism_btn, 1)

        if self._allow_cancel:
            cancel_btn = QPushButton("Cancel")
            cancel_btn.setMinimumHeight(38)
            cancel_btn.clicked.connect(self.reject)
            btn_row.addWidget(cancel_btn)

        self._root.addLayout(btn_row)

    def _confirm_replace(self) -> None:
        if not self._selected_replace_id or self._selected_replace_id not in RELICS:
            return
        old_rid = self._selected_replace_id
        old_def = RELICS[old_rid]
        inc_def = RELICS[self._incoming_relic_id]
        self._committed = True
        self.result_mode = "replace"
        self.replace_relic_id = old_rid
        old_pol = int(self._state.continent.temp_relic_polish.get(old_rid, 0)) if self._state.continent else 0
        self._play_dust_dissolve(
            discarded_rid=old_rid,
            discarded_name=old_def.name,
            rarity=old_def.rarity,
            rarity_hex=RARITY_COLORS.get(old_def.rarity, "#CBD5E1"),
            summary=f"Equipped {inc_def.name}  •  Citadel Forge upgrades remain permanent",
            temp_polish=old_pol,
        )

    def _confirm_dismantle_incoming(self) -> None:
        inc_def = RELICS[self._incoming_relic_id]
        self._committed = True
        self.result_mode = "dismantle"
        self.replace_relic_id = None
        self._play_dust_dissolve(
            discarded_rid=self._incoming_relic_id,
            discarded_name=inc_def.name,
            rarity=inc_def.rarity,
            rarity_hex=RARITY_COLORS.get(inc_def.rarity, "#CBD5E1"),
            summary="✓ Blueprint Unlocked in Citadel Forge  •  Active 6-Relic Pack Unchanged",
            temp_polish=0,
        )

    def _play_dust_dissolve(
        self,
        discarded_rid: str,
        discarded_name: str,
        rarity: str,
        rarity_hex: str,
        summary: str,
        temp_polish: int = 0,
    ) -> None:
        _clear_layout(self._root)
        asc = self._state.continent.ascension if self._state.continent else 0
        d_ins, d_sal = relic_dismantle_payout(discarded_rid, ascension=asc, temp_polish=temp_polish)
        self._dissolve_widget = _DustDissolveWidget(
            relic_id=discarded_rid,
            relic_name=discarded_name,
            rarity_hex=rarity_hex,
            action_summary=summary,
            on_finished=self._finish_dissolve_commit,
            rarity=rarity,
            insight_payout=d_ins,
            salvage_payout=d_sal,
            ascension=asc,
            temp_polish=temp_polish,
            parent=self,
        )
        self._root.addWidget(self._dissolve_widget, 1)


class TonicBlessingSwapDialog(QDialog):
    """Shop-matched explicit swap modal when 2/2 War Tonics or 2/2 Region Blessings are full."""

    def __init__(
        self,
        parent: Optional[QWidget],
        state: CampaignState,
        category: str,
        incoming_effect_id: str,
        source_label: str = "",
        allow_convert: bool = True,
        allow_cancel: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self._is_tonic = category == "tonic"
        self._catalog = WAR_TONICS if self._is_tonic else REGION_BLESSINGS
        self._art_cat = "tonics" if self._is_tonic else "blessings"
        self._cap = MAX_ACTIVE_TONICS if self._is_tonic else MAX_ACTIVE_REGION_BLESSINGS
        noun = "War Tonic Belt" if self._is_tonic else "Region Blessings"
        self.setWindowTitle(f"{noun} Full ({self._cap}/{self._cap}) — Replace or Convert")
        self.setModal(True)
        if not allow_cancel:
            self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.resize(620, 460)
        self.setStyleSheet(DIALOG_QSS)

        self._state = state
        self._incoming_id = incoming_effect_id
        self._source_label = source_label
        self._allow_convert = allow_convert
        self._allow_cancel = allow_cancel
        self._selected_replace_id: Optional[str] = None

        self.result_mode: Optional[str] = None  # "replace" | "convert"
        self.replace_effect_id: Optional[str] = None

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 14)
        self._root.setSpacing(12)
        self._render_picker()

    def _select_replace(self, effect_id: str) -> None:
        self._selected_replace_id = effect_id
        self._render_picker()

    def _render_picker(self) -> None:
        _clear_layout(self._root)
        cont = self._state.continent
        active_list = list(
            (cont.active_tonics if self._is_tonic else cont.active_region_blessings) if cont else []
        )
        inc = self._catalog[self._incoming_id]
        inc_col = RARITY_COLORS.get(inc.rarity, "#CBD5E1")
        conv_g, conv_s = effect_convert_payout(inc.rarity)

        # 1. Header Row
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        noun_up = "WAR TONIC BELT FULL" if self._is_tonic else "REGION BLESSINGS FULL"
        hdr = QLabel(f"{noun_up} ({len(active_list)}/{self._cap})")
        hdr.setStyleSheet("font-size: 14px; font-weight: 800; color: #F8FAFC; letter-spacing: 0.6px;")
        hdr_row.addWidget(hdr)
        if self._source_label:
            src_lbl = QLabel(f"•  {self._source_label}")
            src_lbl.setStyleSheet("font-size: 11px; color: #94A3B8; font-weight: 600;")
            hdr_row.addWidget(src_lbl)
        hdr_row.addStretch(1)
        self._root.addLayout(hdr_row)

        # 2. Incoming Tonic / Blessing Banner
        inc_card: QFrame
        if inc.rarity == "mythic":
            inc_card = _ParticleAuraFrame("mythic", active=True, radius=10)
            inc_card.setStyleSheet(
                "QFrame { background-color: #1F162E; border: 1.8px solid #C084FC; border-radius: 10px; }"
            )
        else:
            inc_card = QFrame()
            inc_card.setStyleSheet(
                f"QFrame {{ background-color: #192030; border: 1.5px solid {inc_col}; border-radius: 10px; }}"
            )
        il = QHBoxLayout(inc_card)
        il.setContentsMargins(14, 10, 14, 10)
        il.setSpacing(12)

        ic = QLabel()
        ic.setStyleSheet("border: none; background: transparent;")
        ic.setPixmap(load_pixmap(self._art_cat, inc.effect_id, 56, 56, border_radius=9, border_hex=inc_col))
        il.addWidget(ic)

        imid = QVBoxLayout()
        imid.setSpacing(4)
        itop = QHBoxLayout()
        itop.setSpacing(6)
        inc_pill = QLabel("⚗ INCOMING TONIC" if self._is_tonic else "✦ INCOMING BLESSING")
        inc_pill.setStyleSheet(
            "color: #94A3B8; background: #121824; border: 1px solid #2A354D; "
            "border-radius: 5px; padding: 2px 6px; font-size: 9.5px; font-weight: 800;"
        )
        itop.addWidget(inc_pill)
        iname = QLabel(inc.name)
        iname.setStyleSheet(
            f"font-size: 14px; font-weight: 800; color: {inc_col}; border: none; background: transparent;"
        )
        itop.addWidget(iname)
        itop.addWidget(_make_pill(inc.rarity.upper(), inc_col))
        if inc.exclusive_source:
            itop.addWidget(_make_pill(f"{inc.exclusive_source.upper()} EXCLUSIVE", "#E7C87B", "#292214"))
        itop.addStretch(1)
        imid.addLayout(itop)

        ichips = QHBoxLayout()
        ichips.setSpacing(5)
        for tag in inc.stat_tags[:3]:
            sp = QLabel(tag)
            sp.setStyleSheet(
                "color: #E2E8F0; background: #111622; border: 1px solid #2E3A52; "
                "border-radius: 5px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;"
            )
            ichips.addWidget(sp)
        ichips.addStretch(1)
        imid.addLayout(ichips)

        idesc = QLabel(inc.description)
        idesc.setWordWrap(True)
        idesc.setStyleSheet("font-size: 10.5px; color: #94A3B8; border: none; background: transparent;")
        imid.addWidget(idesc)
        il.addLayout(imid, 1)
        self._root.addWidget(inc_card)

        # 3. Side-by-side Clickable Active Slots
        prompt = QLabel("SELECT AN ACTIVE SLOT TO REPLACE:")
        prompt.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8; letter-spacing: 0.5px;")
        self._root.addWidget(prompt)

        slots_row = QHBoxLayout()
        slots_row.setSpacing(12)
        for slot_i, eid in enumerate(active_list[: self._cap]):
            edef = self._catalog.get(eid)
            if edef is None:
                continue
            ecol = RARITY_COLORS.get(edef.rarity, "#CBD5E1")
            is_sel = eid == self._selected_replace_id

            slot_card = _ClickableCard(lambda e=eid: self._select_replace(e))
            if is_sel:
                slot_card.setStyleSheet(
                    "QFrame { background: #2B1722; border: 2px solid #E06C75; border-radius: 10px; }"
                )
            elif edef.rarity == "mythic":
                slot_card.setStyleSheet(
                    "QFrame { background: #1F162E; border: 1.5px solid #C084FC; border-radius: 10px; }"
                )
            else:
                slot_card.setStyleSheet(
                    f"QFrame {{ background: #171E2C; border: 1.3px solid {ecol}; border-radius: 10px; }}"
                )

            sl = QVBoxLayout(slot_card)
            sl.setContentsMargins(12, 10, 12, 10)
            sl.setSpacing(6)

            top_meta = QHBoxLayout()
            top_meta.setSpacing(5)
            top_meta.addStretch(1)
            if is_sel:
                sel_tag = QLabel(f"✕ REPLACE SLOT {slot_i + 1}")
                sel_tag.setStyleSheet(
                    "font-size: 9px; font-weight: 800; color: #FFE4E6; background: #881D2B; "
                    "border: none; border-radius: 4px; padding: 2px 7px;"
                )
                top_meta.addWidget(sel_tag)
            else:
                slot_lbl = QLabel(f"SLOT {slot_i + 1}")
                slot_lbl.setStyleSheet(
                    "color: #94A3B8; background: #121824; border: 1px solid #2A354D; "
                    "border-radius: 4px; padding: 1px 6px; font-size: 8.5px; font-weight: 800;"
                )
                top_meta.addWidget(slot_lbl)
                top_meta.addWidget(_make_pill(edef.rarity.upper(), ecol))
            top_meta.addStretch(1)
            sl.addLayout(top_meta)

            eic = QLabel()
            eic.setStyleSheet("border: none; background: transparent;")
            eic.setPixmap(load_pixmap(self._art_cat, eid, 50, 50, border_radius=8, border_hex="#E06C75" if is_sel else ecol))
            sl.addWidget(eic, alignment=Qt.AlignmentFlag.AlignCenter)

            enm = QLabel(edef.name)
            enm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            enm.setWordWrap(True)
            enm.setStyleSheet(
                f"font-size: 13px; font-weight: 800; color: {'#FF8A93' if is_sel else ecol}; border: none; background: transparent;"
            )
            sl.addWidget(enm)

            chips_row = QHBoxLayout()
            chips_row.setSpacing(4)
            chips_row.addStretch(1)
            for t_txt in edef.stat_tags[:2]:
                clbl = QLabel(t_txt)
                clbl.setStyleSheet(
                    "font-size: 9.5px; font-weight: 700; color: #E2E8F0; background: #111622; "
                    "border: 1px solid #2A354D; border-radius: 4px; padding: 2px 6px;"
                )
                chips_row.addWidget(clbl)
            chips_row.addStretch(1)
            sl.addLayout(chips_row)

            edesc = QLabel(edef.description)
            edesc.setAlignment(Qt.AlignmentFlag.AlignCenter)
            edesc.setWordWrap(True)
            edesc.setStyleSheet("font-size: 10px; color: #94A3B8; border: none; background: transparent;")
            sl.addWidget(edesc)
            sl.addStretch(1)

            slots_row.addWidget(slot_card, 1)
        self._root.addLayout(slots_row, 1)

        # 4. Action Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        if self._selected_replace_id and self._selected_replace_id in self._catalog:
            sel_nm = self._catalog[self._selected_replace_id].name.replace("&", "and")
            rep_btn = QPushButton(f"Replace {sel_nm}")
            rep_btn.setObjectName("primaryBtn")
            rep_btn.setEnabled(True)
            rep_btn.clicked.connect(self._confirm_replace)
        else:
            rep_btn = QPushButton("Select an Active Slot Above to Replace")
            rep_btn.setEnabled(False)
        rep_btn.setMinimumHeight(38)
        btn_row.addWidget(rep_btn, 2)

        if self._allow_convert:
            conv_btn = QPushButton(f"Convert Incoming (+{conv_g}G / +{conv_s}S)")
            conv_btn.setObjectName("shopBuyBtn")
            conv_btn.setMinimumHeight(38)
            conv_btn.clicked.connect(self._confirm_convert)
            btn_row.addWidget(conv_btn, 1)

        if self._allow_cancel:
            cancel_btn = QPushButton("Cancel")
            cancel_btn.setMinimumHeight(38)
            cancel_btn.clicked.connect(self.reject)
            btn_row.addWidget(cancel_btn)

        self._root.addLayout(btn_row)

    def _confirm_replace(self) -> None:
        if not self._selected_replace_id or self._selected_replace_id not in self._catalog:
            return
        self.result_mode = "replace"
        self.replace_effect_id = self._selected_replace_id
        self.accept()

    def _confirm_convert(self) -> None:
        self.result_mode = "convert"
        self.replace_effect_id = None
        self.accept()


class _RelicWheelWidget(QWidget):
    """Painted QPainter End-of-Continent Relic Carry Wheel with equal slices, ticking peg & 3.4s deceleration."""

    def __init__(
        self,
        relic_ids: list[str],
        winner_relic_id: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(290, 290)
        self._relic_ids: list[str] = list(relic_ids)
        self._pixmaps: dict[str, Any] = {
            rid: load_pixmap("relics", rid, 40, 40, border_radius=8, border_hex=RARITY_COLORS.get(RELICS[rid].rarity, "#CBD5E1"))
            for rid in self._relic_ids
            if rid in RELICS
        }
        self._rot_deg: float = 0.0
        self._start_rot: float = 0.0
        self._target_rot: float = 0.0
        self._spinning: bool = False
        self._elapsed_ms: int = 0
        self._duration_ms: int = 3400
        self._peg_kick: float = 0.0
        self._last_tick_slice: int = -1
        self._winner_rid: Optional[str] = winner_relic_id
        self._celebrate_ms: int = 0
        self._sparks: list[dict[str, float | QColor]] = []
        self._on_finished: Optional[Callable[[], None]] = None

        # If already spun (reopened dialog), park immediately on the winning slice!
        if winner_relic_id and winner_relic_id in self._relic_ids:
            n = max(1, len(self._relic_ids))
            idx = self._relic_ids.index(winner_relic_id)
            slice_deg = 360.0 / n
            self._rot_deg = (90.0 - (idx + 0.5) * slice_deg) % 360.0

        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._tick)

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def closeEvent(self, event: Any) -> None:
        self.stop()
        super().closeEvent(event)

    def start_spin(self, winner_rid: str, on_finished: Callable[[], None]) -> None:
        if not self._relic_ids or winner_rid not in self._relic_ids:
            on_finished()
            return
        self._winner_rid = winner_rid
        self._on_finished = on_finished
        n = len(self._relic_ids)
        idx = self._relic_ids.index(winner_rid)
        slice_deg = 360.0 / n
        rng = random.Random(hash((winner_rid, n, int(self._rot_deg * 10))) & 0xFFFFFFFF)
        jitter = rng.uniform(-0.24 * slice_deg, 0.24 * slice_deg) if n > 1 else 0.0
        desired_mod = (90.0 - (idx + 0.5) * slice_deg - jitter) % 360.0
        cur_mod = self._rot_deg % 360.0
        cw_delta = (cur_mod - desired_mod) % 360.0
        if cw_delta < 35.0:
            cw_delta += 360.0
        revs = 2.0 if n == 1 else 5.0
        self._start_rot = self._rot_deg
        self._target_rot = self._rot_deg - (revs * 360.0 + cw_delta)
        self._duration_ms = 1200 if n == 1 else 3400
        self._elapsed_ms = 0
        self._celebrate_ms = 0
        self._sparks = []
        self._last_tick_slice = -1
        self._spinning = True
        self._timer.start()

    def _spawn_celebration_sparks(self) -> None:
        rng = random.Random(hash((self._winner_rid, 991)) & 0xFFFFFFFF)
        rcol = (
            RARITY_COLORS.get(RELICS[self._winner_rid].rarity, "#F6C85F")
            if self._winner_rid and self._winner_rid in RELICS
            else "#F6C85F"
        )
        palette = [QColor("#F6C85F"), QColor("#FFF0B3"), QColor("#56D4E0"), QColor(rcol)]
        self._sparks = []
        for _ in range(36):
            ang = rng.uniform(0.0, math.tau)
            spd = rng.uniform(42.0, 128.0)
            self._sparks.append({
                "vx": math.cos(ang) * spd,
                "vy": math.sin(ang) * spd,
                "size": rng.uniform(2.2, 4.8),
                "col": rng.choice(palette),
            })

    def _tick(self) -> None:
        if self._spinning:
            self._elapsed_ms += 25
            t = min(1.0, self._elapsed_ms / float(self._duration_ms))
            # Smooth quintic ease-out for authentic suspense crawl on final slices
            ease = 1.0 - ((1.0 - t) ** 5)
            self._rot_deg = self._start_rot + (self._target_rot - self._start_rot) * ease

            n = max(1, len(self._relic_ids))
            slice_deg = 360.0 / n
            cur_slice = int(((90.0 - self._rot_deg) % 360.0) // slice_deg) % n
            if self._last_tick_slice != -1 and cur_slice != self._last_tick_slice:
                self._peg_kick = 1.0
            self._last_tick_slice = cur_slice
            self._peg_kick *= 0.80

            if t >= 1.0:
                self._rot_deg = self._target_rot
                self._spinning = False
                self._peg_kick = 0.0
                self._celebrate_ms = 1
                self._spawn_celebration_sparks()
            self.update()
            return

        if self._celebrate_ms > 0:
            self._celebrate_ms += 25
            if self._celebrate_ms >= 680:
                self.stop()
                cb = self._on_finished
                self._on_finished = None
                self.update()
                if cb is not None:
                    cb()
                return
            self.update()

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w = float(self.width())
        h = float(self.height())
        cx = w * 0.5
        cy = h * 0.53
        outer_r = min(w, h) * 0.43
        wheel_rect = QRectF(cx - outer_r, cy - outer_r, outer_r * 2.0, outer_r * 2.0)

        # Ambient golden glow behind wheel
        glow = QRadialGradient(QPointF(cx, cy), outer_r * 1.15)
        glow.setColorAt(0.70, QColor(246, 200, 95, 42))
        glow.setColorAt(1.0, QColor(246, 200, 95, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(cx, cy), outer_r * 1.15, outer_r * 1.15)

        n = len(self._relic_ids)
        if n <= 0:
            painter.setBrush(QColor("#1A2130"))
            painter.setPen(QPen(QColor("#475569"), 2.0))
            painter.drawEllipse(wheel_rect)
            painter.end()
            return

        slice_deg = 360.0 / n
        slice_fills = {
            "common": ("#1B2333", "#232D40"),
            "uncommon": ("#142922", "#1A352C"),
            "rare": ("#15243A", "#1C304E"),
            "mythic": ("#28183A", "#341F4C"),
        }

        # Draw each equal pie slice + embedded Relic artwork
        for idx, rid in enumerate(self._relic_ids):
            rdef = RELICS.get(rid)
            rarity = rdef.rarity if rdef else "common"
            rcol = QColor(RARITY_COLORS.get(rarity, "#CBD5E1"))
            f_pair = slice_fills.get(rarity, ("#1B2333", "#232D40"))
            fill_col = QColor(f_pair[idx % 2])
            is_winner_parked = (not self._spinning) and (self._winner_rid == rid)
            if is_winner_parked:
                fill_col = QColor("#362B14")

            start_deg = self._rot_deg + idx * slice_deg
            if n == 1:
                painter.setBrush(fill_col)
                painter.setPen(QPen(QColor("#F6C85F"), 2.5))
                painter.drawEllipse(wheel_rect)
            else:
                painter.setBrush(fill_col)
                painter.setPen(QPen(QColor("#F6C85F") if is_winner_parked else QColor("#2E384E"), 2.2 if is_winner_parked else 1.4))
                painter.drawPie(wheel_rect, int(round(start_deg * 16.0)), int(round(slice_deg * 16.0)))

            # Subtle inner rarity accent arc near outer edge
            arc_r = outer_r - 5.0
            arc_rect = QRectF(cx - arc_r, cy - arc_r, arc_r * 2.0, arc_r * 2.0)
            arc_col = QColor("#F6C85F") if is_winner_parked else rcol
            arc_col.setAlpha(220 if is_winner_parked else 160)
            painter.setPen(QPen(arc_col, 3.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if n == 1:
                painter.drawEllipse(arc_rect)
            else:
                painter.drawArc(arc_rect, int(round((start_deg + 2.5) * 16.0)), int(round((slice_deg - 5.0) * 16.0)))

            # Relic icon placed cleanly along slice bisector
            mid_deg = start_deg + slice_deg * 0.5
            icon_r = 0.0 if n == 1 else (outer_r * (0.58 if n <= 4 else 0.63))
            ix = cx + icon_r * math.cos(math.radians(mid_deg))
            iy = cy - icon_r * math.sin(math.radians(mid_deg))
            pm = self._pixmaps.get(rid)
            if pm is not None and not pm.isNull():
                sz = 56.0 if n == 1 else (42.0 if n <= 4 else 36.0)
                painter.drawPixmap(
                    QRectF(ix - sz * 0.5, iy - sz * 0.5, sz, sz),
                    pm,
                    QRectF(pm.rect()),
                )

        # Outer gilded brass rim + decorative rivets
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#F6C85F"), 4.0))
        painter.drawEllipse(wheel_rect)
        painter.setPen(Qt.PenStyle.NoPen)
        for k in range(max(12, n * 2)):
            ang = math.radians(self._rot_deg + (360.0 / max(12, n * 2)) * k)
            rx = cx + outer_r * math.cos(ang)
            ry = cy - outer_r * math.sin(ang)
            painter.setBrush(QColor("#FFF0B3"))
            painter.drawEllipse(QPointF(rx, ry), 2.3, 2.3)

        # Center brass hub medallion (skipped if n == 1 so the single Relic shines in center)
        if n > 1:
            hub_r = 22.0
            hub_grad = QRadialGradient(QPointF(cx - 4.0, cy - 4.0), hub_r * 1.4)
            hub_grad.setColorAt(0.0, QColor("#FFF0B3"))
            hub_grad.setColorAt(0.55, QColor("#D49B38"))
            hub_grad.setColorAt(1.0, QColor("#5C3D12"))
            painter.setBrush(hub_grad)
            painter.setPen(QPen(QColor("#10141D"), 2.0))
            painter.drawEllipse(QPointF(cx, cy), hub_r, hub_r)

        # Top 12 o'clock golden pointer peg with realistic tick deflection
        painter.save()
        peg_pivot = QPointF(cx, cy - outer_r - 12.0)
        painter.translate(peg_pivot)
        painter.rotate(-24.0 * self._peg_kick)
        peg = QPainterPath()
        peg.moveTo(0.0, 22.0)
        peg.lineTo(-10.0, 0.0)
        peg.lineTo(10.0, 0.0)
        peg.closeSubpath()
        painter.setBrush(QColor("#F6C85F"))
        painter.setPen(QPen(QColor("#10141D"), 1.8))
        painter.drawPath(peg)
        painter.setBrush(QColor("#FFF0B3"))
        painter.drawEllipse(QPointF(0.0, 2.0), 4.0, 4.0)
        painter.restore()

        # Celebration sparks on landing!
        if self._celebrate_ms > 0 and self._sparks:
            ct = min(1.0, self._celebrate_ms / 680.0)
            ease_c = 1.0 - ((1.0 - ct) ** 2)
            origin = QPointF(cx, cy - outer_r * 0.55)
            painter.setPen(Qt.PenStyle.NoPen)
            for sp in self._sparks:
                alpha = int(max(0.0, (1.0 - ct) * 240.0))
                if alpha <= 2:
                    continue
                col = QColor(sp["col"])  # type: ignore[arg-type]
                col.setAlpha(alpha)
                painter.setBrush(col)
                sx = origin.x() + float(sp["vx"]) * ease_c
                sy = origin.y() + float(sp["vy"]) * ease_c
                painter.drawEllipse(QPointF(sx, sy), float(sp["size"]) * (1.0 - 0.45 * ct), float(sp["size"]) * (1.0 - 0.45 * ct))
        painter.end()


def _district_bonus_lines(district_id: str, lvl: int) -> list[tuple[str, str]]:
    extra = max(0, lvl - 1)
    if district_id == "hall_of_heroes":
        return [("All Heroes Max HP", f"+{extra * 10}"), ("All Heroes Attack", f"+{extra * 2}")]
    if district_id == "observatory":
        return [("Insight Yield", f"+{extra * 8}%"), ("Rare Relic Odds", f"+{extra * 8}%")]
    if district_id == "relic_forge":
        return [("Grit Yield", f"+{extra * 8}%"), ("Signature Skill Power", f"+{extra * 8}%")]
    if district_id == "guildhall":
        return [("Salvage Yield", f"+{extra * 10}%"), ("Overdue Backlog Bonus", f"+{extra * 10}%")]
    if district_id == "wayfarer_market":
        return [("Gold Yield", f"+{extra * 8}%"), ("Outpost Shop Discount", f"-{extra * 2}%")]
    return [("Flow State Gain", f"+{extra * 6}%"), ("≤1% Comet Rewards", f"+{extra * 15}%")]


class CampfireDialog(QDialog):
    """Illustrated v2 Campfire / Citadel / Grand Atlas / Chronicle / Sandbox dialog."""

    def __init__(
        self,
        parent: Optional[QWidget],
        state: CampaignState,
        storage: CrusadeStorage,
        config: AddonConfig,
        calibration: CollectionCalibration,
        on_state_changed: Callable[[], None],
        on_config_updated: Callable[[int, bool], None],
        on_open_setup_wizard: Optional[Callable[[], None]] = None,
        is_sandbox: bool = False,
        on_debug_preview_comet: Optional[Callable[[], None]] = None,
        on_debug_reset_sandbox: Optional[Callable[[], CampaignState]] = None,
        on_battle_speed_updated: Optional[Callable[[float], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle(
            "Guild Crusade — [SANDBOX DEBUG MODE]" if is_sandbox else "Guild Crusade — Campfire & Grand Atlas"
        )
        self.resize(1160, 760)
        self.setStyleSheet(DIALOG_QSS)

        self._state = state
        self._storage = storage
        self._config = config
        self._calibration = calibration
        self._on_state_changed = on_state_changed
        self._on_config_updated = on_config_updated
        self._on_battle_speed_updated = on_battle_speed_updated
        self._on_open_setup_wizard = on_open_setup_wizard
        self._is_sandbox = is_sandbox
        self._on_debug_preview_comet = on_debug_preview_comet
        self._on_debug_reset_sandbox = on_debug_reset_sandbox

        self._status_message = "Climb upward by clicking a glowing frontier medallion."
        self._battle_revealed_id: Optional[str] = None  # Tracks which active_node_offer finished animation
        self._force_rewatch_token: Optional[str] = None  # One-shot override when clicking ↻ Replay
        self._active_arena: Optional[BattleArenaWidget] = None
        self._active_node_stage: Optional[Any] = None  # ShrineStageBackdrop or ConvoyStageBackdrop
        self._selected_carry_relic_id: Optional[str] = None
        self._carry_offer_token: Optional[str] = None
        self._swap_offer_token: Optional[str] = None
        self._crate_offer_token: Optional[str] = None
        self._outpost_deal_token: Optional[str] = None
        self._outpost_deal_covers: list[_CardDealCover] = []
        self._heirloom_shown_tokens: set[str] = set()
        self._ceremony_spotlight: Optional[_SpotlightContainer] = None
        self._wheel_widget: Optional[_RelicWheelWidget] = None
        self._wheel_animating: bool = False
        self._wheel_spin_btn: Optional[QPushButton] = None
        self._wheel_pending_msg: str = ""

        # Citadel navigation & dynamic selection state
        self._citadel_subview: str = "party"  # "party" | "districts" | "relics" | "wonders"
        self._selected_hero_id: str = (
            state.citadel.active_party[0] if state.citadel.active_party else "vanguard"
        )
        self._selected_district_id: str = "hall_of_heroes"
        self._exchange_source_res: str = "gold"
        self._selected_forge_relic_id: str = next(iter(RELICS.keys()))
        self._selected_wonder_id: str = GREAT_WONDERS[0].wonder_id

        # Chronicle two-level collapse (Continent -> Region) & inline accordion expansion state
        self._chron_init_done: bool = False
        self._chron_collapsed_continents: set[int] = set()
        self._chron_collapsed_regions: set[tuple[int, str]] = set()
        self._chron_expanded_turns: set[int] = set()
        self._chron_expanded_comets: set[int] = set()

        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # --- Top Illustrated Header Bar ---
        self._header = QFrame()
        self._header.setProperty("class", "cardBox")
        h_lay = QHBoxLayout(self._header)
        h_lay.setContentsMargins(12, 8, 12, 8)
        h_lay.setSpacing(12)

        # Individual 3-Hero Party Portrait + Miniature HP Bar Strip
        self._party_portraits_row = QHBoxLayout()
        self._party_portraits_row.setSpacing(8)
        h_lay.addLayout(self._party_portraits_row)

        # Guild & Continent Title
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self._continent_lbl = QLabel("Continent I")
        self._continent_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #F6C85F;")
        self._region_lbl = QLabel("Region 1/5")
        self._region_lbl.setStyleSheet("font-size: 11px; color: #94A3B8;")
        title_col.addWidget(self._continent_lbl)
        title_col.addWidget(self._region_lbl)
        h_lay.addLayout(title_col, 1)

        if self._is_sandbox:
            sb_badge = _make_pill("🧪 SANDBOX", "#C084FC", "#251833")
            sb_badge.setToolTip(
                build_rich_tooltip_html(
                    "Sandbox Debug Mode",
                    subtitle="ISOLATED TEST DATABASE",
                    description="Writes only to crusade_sandbox.sqlite3. Your real campaign save is 100% untouched.",
                    accent_hex="#C084FC",
                )
            )
            h_lay.addWidget(sb_badge)

        # 4 Labeled Resource Chips
        gold_f, self._res_gold = _make_resource_chip(
            "res_gold", "Gold", "#F6C85F",
            "Gold Crowns — Strongest on Good / Easy. Buys Relics, Campfire Rest, and Citadel upgrades.",
        )
        grit_f, self._res_grit = _make_resource_chip(
            "res_grit", "Grit", "#E06C75",
            "Tempered Grit — Spiked on Hard & tough FSRS cards. Fuels Relic Forge & Hero Promotions.",
        )
        ins_f, self._res_insight = _make_resource_chip(
            "res_insight", "Insight", "#56D4E0",
            "Arcane Insight — Spiked heavily on honest Again answers! Fuels Observatory & Prestige Classes.",
        )
        sal_f, self._res_salvage = _make_resource_chip(
            "res_salvage", "Salvage", "#C084FC",
            "Relic Salvage — Harvested from Overdue backlog & multi-year cards regardless of rating. Builds Wonders.",
        )
        for f in (gold_f, grit_f, ins_f, sal_f):
            h_lay.addWidget(f)

        self._flow_lbl = QLabel("Stirring 0%")
        self._flow_lbl.setStyleSheet("font-weight: 700; font-size: 11px; color: #94A3B8; padding: 3px 6px;")
        self._flow_lbl.setToolTip(
            build_rich_tooltip_html(
                "Flow State Inertia",
                subtitle="NEVER RESETS ON AGAIN",
                bullets=[
                    ("Stirring:", "1.00× base review rewards"),
                    ("Focused:", "1.10× review rewards"),
                    ("Deep Flow:", "1.20× rewards + free Outpost reroll"),
                    ("Transcendent:", "1.30× peak rewards"),
                ],
                footer="Builds steadily as you review cards and cools gently only when idle.",
                accent_hex="#6BBF7A",
            )
        )
        h_lay.addWidget(self._flow_lbl)

        self._turns_lbl = QLabel("⚔ 0 Ready")
        self._turns_lbl.setStyleSheet(
            "font-weight: 800; color: #FFE8A3; background: #3D2E14; border: 1px solid #F6C85F; "
            "border-radius: 6px; padding: 5px 10px;"
        )
        h_lay.addWidget(self._turns_lbl)

        help_btn = QPushButton("?")
        help_btn.setFixedSize(30, 30)
        help_btn.setToolTip(
            build_rich_tooltip_html(
                "Campaign Quick Guide",
                subtitle="RULES & PROGRESSION OVERVIEW",
                description="Review how Turns, Flow, Relics, Defeat Protection, and Continent Progression work.",
                accent_hex="#56D4E0",
            )
        )
        help_btn.clicked.connect(self._open_quick_guide)
        h_lay.addWidget(help_btn)
        root.addWidget(self._header)

        # --- Main Tabs ---
        self._tabs = QTabWidget()
        root.addWidget(self._tabs, 1)

        # Full-Window Cinematic Battle Takeover Container (replaces header & tabs during fights!)
        self._battle_stage_container = QFrame()
        self._battle_stage_container.setProperty("class", "cardBox")
        self._battle_stage_layout = QVBoxLayout(self._battle_stage_container)
        self._battle_stage_layout.setContentsMargins(10, 10, 10, 10)
        self._battle_stage_layout.setSpacing(6)
        self._battle_stage_container.setVisible(False)
        root.addWidget(self._battle_stage_container, 1)

        # Tab 1: Expedition (Bottom-to-Top Map + Live Battle Arena / Boss Showcase)
        exp_tab = QWidget()
        exp_lay = QVBoxLayout(exp_tab)
        exp_lay.setContentsMargins(10, 10, 10, 10)
        exp_lay.setSpacing(8)

        top_strip = QHBoxLayout()
        self._ledger_lbl = QLabel("")
        self._ledger_lbl.setStyleSheet("color: #CBD5E1; font-size: 11px; font-weight: 600;")
        top_strip.addWidget(self._ledger_lbl, 1)

        pace_lbl = QLabel("Cards/Turn:")
        pace_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        top_strip.addWidget(pace_lbl)

        self._pace_spin = QSpinBox()
        self._pace_spin.setRange(10, 300)
        self._pace_spin.setSingleStep(5)
        self._pace_spin.setValue(self._config.cards_per_turn)
        self._pace_spin.valueChanged.connect(self._on_pace_changed)
        top_strip.addWidget(self._pace_spin)

        self._dynamic_cb = QCheckBox("Dynamic Stride")
        self._dynamic_cb.setChecked(self._config.dynamic_stride)
        self._dynamic_cb.toggled.connect(self._on_dynamic_toggled)
        top_strip.addWidget(self._dynamic_cb)
        exp_lay.addLayout(top_strip)

        # Normal Expedition View (Map + Decision Panel)
        self._exp_normal_container = QWidget()
        body = QHBoxLayout(self._exp_normal_container)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)

        # Left: Scrollable Bottom-to-Top Expedition Map
        map_frame = QFrame()
        map_frame.setProperty("class", "cardBox")
        mf_lay = QVBoxLayout(map_frame)
        mf_lay.setContentsMargins(6, 6, 6, 6)
        mf_lay.setSpacing(6)

        self._map_lock_banner = QLabel("🔒 MAP PAUSED — Complete your choice on the right panel to continue →")
        self._map_lock_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._map_lock_banner.setWordWrap(True)
        self._map_lock_banner.setStyleSheet(
            "background: #2C2111; border: 1.5px solid #F6C85F; border-radius: 7px; "
            "color: #FDE68A; font-size: 11.5px; font-weight: 800; padding: 5px 8px;"
        )
        self._map_lock_banner.setVisible(False)
        mf_lay.addWidget(self._map_lock_banner)

        self._map_scroll = QScrollArea()
        self._map_scroll.setWidgetResizable(True)
        self._map_canvas = RegionMapCanvas(
            self._map_scroll,
            on_node_clicked=self._on_map_node_clicked,
            on_blocked_click=self._on_map_blocked_click,
            on_camera_follow=self._on_map_camera_follow,
        )
        self._map_scroll.setWidget(self._map_canvas)
        if self._map_scroll.verticalScrollBar() is not None:
            self._map_scroll.verticalScrollBar().valueChanged.connect(self._sync_map_viewport_window)
        mf_lay.addWidget(self._map_scroll, 1)

        # Compact Always-Visible Active Tonics, Region Blessings & Wheel Banishes Bar beneath Map
        self._map_buffs_frame = QFrame()
        self._map_buffs_frame.setStyleSheet(
            "QFrame { background-color: #141A26; border: 1px solid #2A354D; border-radius: 7px; }"
        )
        self._map_buffs_layout = QVBoxLayout(self._map_buffs_frame)
        self._map_buffs_layout.setContentsMargins(8, 5, 8, 5)
        self._map_buffs_layout.setSpacing(4)
        mf_lay.addWidget(self._map_buffs_frame)

        legend_row = QHBoxLayout()
        legend_row.setSpacing(10)
        for key, label in (
            ("node_outpost", "Outpost"),
            ("node_skirmish", "Skirmish"),
            ("node_shrine", "Shrine"),
            ("node_convoy", "Convoy"),
            ("node_boss", "Region Boss"),
        ):
            ic = QLabel()
            ic.setPixmap(load_pixmap("emblems", key, 18, 18, border_radius=9))
            tx = QLabel(label)
            tx.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 600;")
            legend_row.addWidget(ic)
            legend_row.addWidget(tx)
        legend_row.addStretch(1)
        mf_lay.addLayout(legend_row)
        body.addWidget(map_frame, 5)

        # Right: Decision / Large Boss Showcase / Active Buffs Panel (with pulsing attention spotlight!)
        self._decision_spotlight = _SpotlightContainer()
        sp_lay = QVBoxLayout(self._decision_spotlight)
        sp_lay.setContentsMargins(0, 0, 0, 0)
        sp_lay.setSpacing(0)

        self._decision_scroll = QScrollArea()
        self._decision_scroll.setWidgetResizable(True)
        self._decision_scroll.setMinimumWidth(430)
        right_inner = QFrame()
        right_inner.setProperty("class", "cardBox")
        self._decision_layout = QVBoxLayout(right_inner)
        self._decision_layout.setContentsMargins(10, 8, 10, 8)
        self._decision_layout.setSpacing(6)
        self._decision_scroll.setWidget(right_inner)
        sp_lay.addWidget(self._decision_scroll, 1)
        body.addWidget(self._decision_spotlight, 5)

        exp_lay.addWidget(self._exp_normal_container, 1)

        self._tabs.addTab(exp_tab, "⚔ Expedition")

        # Tab 2: Citadel & Guild (3 Clean Sub-Views + Right-Side Dynamic Inspector)
        cit_tab = QWidget()
        cit_root = QVBoxLayout(cit_tab)
        cit_root.setContentsMargins(10, 10, 10, 10)
        cit_root.setSpacing(10)

        sub_nav = QHBoxLayout()
        sub_nav.setSpacing(8)
        self._sub_btn_party = QPushButton("⚔ Party && Roster")
        self._sub_btn_districts = QPushButton("🏰 Citadel Districts")
        self._sub_btn_relics = QPushButton("⚒ Relic Forge")
        self._sub_btn_wonders = QPushButton("🏛 Great Wonders")
        self._sub_btn_party.clicked.connect(lambda _c=False: self._set_citadel_subview("party"))
        self._sub_btn_districts.clicked.connect(lambda _c=False: self._set_citadel_subview("districts"))
        self._sub_btn_relics.clicked.connect(lambda _c=False: self._set_citadel_subview("relics"))
        self._sub_btn_wonders.clicked.connect(lambda _c=False: self._set_citadel_subview("wonders"))
        sub_nav.addWidget(self._sub_btn_party)
        sub_nav.addWidget(self._sub_btn_districts)
        sub_nav.addWidget(self._sub_btn_relics)
        sub_nav.addWidget(self._sub_btn_wonders)
        sub_nav.addStretch(1)
        self._party_rating_lbl = QLabel("")
        self._party_rating_lbl.setStyleSheet("color: #E7C87B; font-size: 12px; font-weight: 800;")
        sub_nav.addWidget(self._party_rating_lbl)
        cit_root.addLayout(sub_nav)

        cit_split = QHBoxLayout()
        cit_split.setSpacing(12)

        cit_left_scroll = QScrollArea()
        cit_left_scroll.setWidgetResizable(True)
        cit_left_inner = QWidget()
        self._citadel_left_layout = QVBoxLayout(cit_left_inner)
        self._citadel_left_layout.setContentsMargins(2, 2, 6, 2)
        self._citadel_left_layout.setSpacing(10)
        cit_left_scroll.setWidget(cit_left_inner)
        cit_split.addWidget(cit_left_scroll, 6)

        cit_right_scroll = QScrollArea()
        cit_right_scroll.setWidgetResizable(True)
        cit_right_scroll.setMinimumWidth(370)
        cit_right_inner = QFrame()
        cit_right_inner.setProperty("class", "cardBox")
        self._citadel_inspector_layout = QVBoxLayout(cit_right_inner)
        self._citadel_inspector_layout.setContentsMargins(14, 12, 14, 12)
        self._citadel_inspector_layout.setSpacing(8)
        cit_right_scroll.setWidget(cit_right_inner)
        cit_split.addWidget(cit_right_scroll, 4)

        cit_root.addLayout(cit_split, 1)
        self._tabs.addTab(cit_tab, "🏰 Citadel && Guild")

        # Tab 3: Grand Atlas
        atlas_scroll = QScrollArea()
        atlas_scroll.setWidgetResizable(True)
        atlas_inner = QWidget()
        self._atlas_layout = QVBoxLayout(atlas_inner)
        self._atlas_layout.setContentsMargins(12, 12, 12, 12)
        self._atlas_layout.setSpacing(12)
        atlas_scroll.setWidget(atlas_inner)
        self._tabs.addTab(atlas_scroll, "🗺 Grand Atlas")

        # Tab 4: Chronicle
        self._chronicle_scroll = QScrollArea()
        self._chronicle_scroll.setWidgetResizable(True)
        chron_inner = QWidget()
        self._chronicle_layout = QVBoxLayout(chron_inner)
        self._chronicle_layout.setContentsMargins(12, 12, 12, 12)
        self._chronicle_layout.setSpacing(6)
        self._chronicle_scroll.setWidget(chron_inner)
        self._tabs.addTab(self._chronicle_scroll, "📜 Chronicle (≤1%)")

        # Tab 5: Isolated Debug Sandbox (ONLY when debug_mode is ON)
        if self._is_sandbox:
            dbg_scroll = QScrollArea()
            dbg_scroll.setWidgetResizable(True)
            dbg_inner = QWidget()
            self._debug_layout = QVBoxLayout(dbg_inner)
            self._debug_layout.setContentsMargins(14, 14, 14, 14)
            self._debug_layout.setSpacing(10)
            dbg_scroll.setWidget(dbg_inner)
            self._tabs.addTab(dbg_scroll, "🧪 Debug Sandbox")
        else:
            self._debug_layout = None

        # --- Footer ---
        footer = QHBoxLayout()
        self._status_lbl = QLabel(self._status_message)
        self._status_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        footer.addWidget(self._status_lbl, 1)

        back_btn = QPushButton("Back to Reviews  (Esc)")
        back_btn.setObjectName("primaryBtn")
        back_btn.clicked.connect(self.accept)
        footer.addWidget(back_btn)
        root.addLayout(footer)

    # --- Handlers ---

    def _persist_and_refresh(self, status_msg: Optional[str] = None) -> None:
        if status_msg:
            self._status_message = status_msg
        self._storage.save_state(self._state)
        self._on_state_changed()
        self.refresh_all()

    def _set_citadel_subview(self, view: str) -> None:
        self._citadel_subview = view
        self._render_citadel_tab()

    def _select_hero(self, class_id: str) -> None:
        self._selected_hero_id = class_id
        self._status_message = f"Inspecting {GUILD_CLASSES[class_id].name}."
        self._status_lbl.setText(self._status_message)
        self._render_citadel_tab()

    def _select_district(self, district_id: str) -> None:
        self._selected_district_id = district_id
        if district_id == "arcane_exchange":
            self._status_message = "Inspecting Citadel Arcane Exchange."
        elif district_id in CITADEL_DISTRICTS:
            self._status_message = f"Inspecting {CITADEL_DISTRICTS[district_id].name}."
        self._status_lbl.setText(self._status_message)
        self._render_citadel_tab()

    def _set_exchange_source(self, source_res: str) -> None:
        if source_res in ("gold", "insight"):
            self._exchange_source_res = source_res
            self._render_citadel_tab()

    def _select_wonder(self, wonder_id: str) -> None:
        self._selected_wonder_id = wonder_id
        self._render_citadel_tab()

    def _select_forge_relic(self, relic_id: str) -> None:
        self._selected_forge_relic_id = relic_id
        if relic_id in RELICS:
            self._status_message = f"Inspecting {RELICS[relic_id].name} for Tempering."
            self._status_lbl.setText(self._status_message)
        self._render_citadel_tab()

    def _on_battle_speed_changed(self, speed: float) -> None:
        self._config = replace(self._config, battle_speed=float(speed))
        if self._on_battle_speed_updated is not None:
            self._on_battle_speed_updated(float(speed))

    def _on_pace_changed(self, value: int) -> None:
        dynamic = self._dynamic_cb.isChecked()
        self._config = replace(self._config, cards_per_turn=value, dynamic_stride=dynamic)
        banked = adjust_cards_per_turn(self._state, value, dynamic_stride=dynamic)
        self._on_config_updated(value, dynamic)
        msg = f"Turn pace set to {value} cards/turn."
        if banked > 0:
            msg += f" Banked +{banked} Turn!"
        self._persist_and_refresh(msg)

    def _on_dynamic_toggled(self, checked: bool) -> None:
        val = self._pace_spin.value()
        self._config = replace(self._config, cards_per_turn=val, dynamic_stride=checked)
        adjust_cards_per_turn(self._state, val, dynamic_stride=checked)
        self._on_config_updated(val, checked)
        self._persist_and_refresh(f"Dynamic Stride {'enabled' if checked else 'disabled'}.")

    def _on_map_node_clicked(self, node_id: str) -> None:
        self._battle_revealed_id = None
        self._force_rewatch_token = None
        ok, msg = enter_map_node(self._state, node_id, self._config, self._calibration)
        self._persist_and_refresh(msg)

    def _on_map_blocked_click(self) -> None:
        """Draw immediate visual attention to the pending choice panel when a player clicks the locked map."""
        self._decision_scroll.verticalScrollBar().setValue(0)
        self._decision_spotlight.overlay.trigger_nudge_burst()
        self._status_lbl.setText("⚡ Finish your choice on the right panel first to unlock the next map step →")

    def _on_node_action(self, action_id: str, goto_citadel: bool = False) -> None:
        pre_offer = dict(self._state.active_node_offer) if isinstance(self._state.active_node_offer, dict) else {}
        offer_kind = str(pre_offer.get("kind", ""))
        offer_title = str(pre_offer.get("title", ""))
        if offer_kind == "continent_complete":
            cont_num = int(pre_offer.get("prev_continent_number", 1) or 1)
            region_name = str(pre_offer.get("prev_continent_name", "") or "Region 5 — Apex Boss")
        else:
            cont_num = self._state.continent.number if self._state.continent else 1
            region_name = self._state.continent.region.name if self._state.continent else ""

        # Record structured Outpost receipt entries (item bought, rest, reroll) before leaving
        pre_free_rerolls = int(self._state.free_shop_rerolls)
        pre_items = list(pre_offer.get("items") or []) if offer_kind == "outpost" else []
        ok, msg = resolve_node_choice(self._state, action_id, self._config, self._calibration)
        new_offer = self._state.active_node_offer
        new_kind = str(new_offer.get("kind", "")) if isinstance(new_offer, dict) else ""

        if ok and offer_kind == "outpost" and isinstance(new_offer, dict) and new_kind == "outpost":
            vitems = new_offer.setdefault("visit_items", [])
            if isinstance(vitems, list):
                if action_id.startswith("buy_slot:"):
                    parts = action_id.split(":")
                    try:
                        sidx = int(parts[1])
                    except Exception:
                        sidx = -1
                    bought_item = pre_items[sidx] if 0 <= sidx < len(pre_items) and isinstance(pre_items[sidx], dict) else {}
                    vitems.append(
                        {
                            "type": str(bought_item.get("slot_type", "item")),
                            "label": str(bought_item.get("name") or msg),
                            "rarity": str(bought_item.get("rarity", "") or ""),
                            "cost_gold": int(bought_item.get("price_gold", 0) or 0),
                            "detail": str(msg),
                        }
                    )
                elif action_id == "rest":
                    vitems.append(
                        {
                            "type": "rest",
                            "label": f"Campfire Rest (+{int(pre_offer.get('rest_heal_pct', 38))}% Squad HP)",
                            "rarity": "",
                            "cost_gold": int(pre_offer.get("rest_cost", 35) or 0),
                            "detail": str(msg),
                        }
                    )
                elif action_id == "reroll":
                    used_free = pre_free_rerolls > int(self._state.free_shop_rerolls)
                    vitems.append(
                        {
                            "type": "reroll",
                            "label": "Rerolled Shop" + (" (Free)" if used_free else ""),
                            "rarity": "",
                            "cost_gold": 0 if used_free else int(pre_offer.get("reroll_cost", 25) or 0),
                            "detail": str(msg),
                        }
                    )

        # Keep Shrine / Convoy stage open underneath the Relic Crate Spin (and Swap) modal, preserving Shrine/Convoy context!
        if ok and offer_kind in ("shrine", "convoy") and new_kind in ("relic_crate", "relic_swap"):
            if isinstance(new_offer, dict):
                _, origin_det = _build_chronicle_event_details(pre_offer, action_id, msg, self._state)
                new_offer["origin_context"] = {
                    "origin_kind": offer_kind,
                    "origin_title": offer_title,
                    "passed_up": origin_det.get("passed_up", []),
                }
            self._status_message = msg
            self._storage.save_state(self._state)
            self._on_state_changed()
            if new_kind == "relic_crate":
                self._open_pending_relic_crate()
            else:
                self._open_pending_relic_swap()
            if self._state.active_node_offer is not None:
                self.refresh_all()
            return

        if ok and self._state.active_node_offer is None:
            self._battle_revealed_id = None
            self._force_rewatch_token = None
            if offer_kind:
                log_summary, log_details = _build_chronicle_event_details(
                    pre_offer, action_id, msg, self._state
                )
                self._storage.append_turn_history(
                    cont_num,
                    region_name,
                    offer_kind,
                    offer_title,
                    log_summary,
                    details=log_details,
                )
        self._persist_and_refresh(msg)
        if goto_citadel:
            self._tabs.setCurrentIndex(1)

    def _acquire_relic_choice(
        self,
        prefix: str,
        relic_id: str,
        source_label: str = "",
        action_target: Optional[str] = None,
    ) -> None:
        """Route Relic purchases/drafts through RelicSwapDialog when the 6-slot pack is full."""
        cont = self._state.continent
        tok = action_target if action_target is not None else relic_id
        if cont is not None and len(cont.expedition_relics) >= MAX_EXPEDITION_RELICS:
            dlg = RelicSwapDialog(
                self,
                self._state,
                incoming_relic_id=relic_id,
                source_label=source_label,
                allow_cancel=True,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            if dlg.result_mode == "replace" and dlg.replace_relic_id:
                self._on_node_action(f"{prefix}:{tok}:replace:{dlg.replace_relic_id}")
            elif dlg.result_mode == "dismantle":
                self._on_node_action(f"{prefix}:{tok}:dismantle")
            return
        self._on_node_action(f"{prefix}:{tok}")

    def _acquire_effect_choice(
        self,
        action_base: str,
        category: str,
        effect_id: str,
        source_label: str = "",
        allow_convert: bool = True,
        allow_cancel: bool = True,
        on_commit_action: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Route War Tonic / Region Blessing acquisitions through TonicBlessingSwapDialog when 2/2 full."""
        cont = self._state.continent
        is_tonic = category == "tonic"
        active = (cont.active_tonics if is_tonic else cont.active_region_blessings) if cont else []
        cap = MAX_ACTIVE_TONICS if is_tonic else MAX_ACTIVE_REGION_BLESSINGS
        final_action = action_base

        if cont is not None and len(active) >= cap:
            dlg = TonicBlessingSwapDialog(
                self,
                self._state,
                category=category,
                incoming_effect_id=effect_id,
                source_label=source_label,
                allow_convert=allow_convert,
                allow_cancel=allow_cancel,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            if dlg.result_mode == "replace" and dlg.replace_effect_id:
                final_action = f"{action_base}:replace:{dlg.replace_effect_id}"
            elif dlg.result_mode == "convert":
                final_action = f"{action_base}:convert"
            else:
                return

        if on_commit_action is not None:
            on_commit_action(final_action)
        else:
            self._on_node_action(final_action)

    def _build_bonus_tonic_banner(self, offer: dict[str, Any]) -> Optional[QFrame]:
        """Compact horizontal bonus War Tonic pickup banner for Skirmish (12% Common) & Battle 0.1% Mythic drops."""
        bonus_tid = str(offer.get("bonus_tonic_id") or "")
        tdef = WAR_TONICS.get(bonus_tid)
        if tdef is None:
            return None
        cont = self._state.continent
        claimed = bool(offer.get("bonus_tonic_claimed", False))
        is_mythic = tdef.rarity == "mythic"
        rcol = RARITY_COLORS.get(tdef.rarity, "#CBD5E1")
        active_t = list(cont.active_tonics) if cont else []
        already_active = bonus_tid in active_t
        belt_full = len(active_t) >= MAX_ACTIVE_TONICS
        conv_g, conv_s = effect_convert_payout(tdef.rarity)

        bar: QFrame
        if is_mythic and not claimed:
            bar = _ParticleAuraFrame("mythic", active=True, radius=9)
            bar.setStyleSheet(
                "QFrame { background-color: rgba(34, 21, 52, 224); border: 1.6px solid #C084FC; border-radius: 9px; }"
            )
        else:
            bar = QFrame()
            bar.setStyleSheet(
                f"QFrame {{ background-color: rgba(18, 24, 38, 210); border: 1.3px solid {'#3A4966' if claimed else rcol}; border-radius: 9px; }}"
            )
        bar.setToolTip(
            build_rich_tooltip_html(
                tdef.name,
                subtitle=f"{tdef.rarity.title()} War Tonic • {tdef.duration_badge}",
                bullets=[(t, "") for t in tdef.stat_tags],
                description=tdef.description,
                footer="Bonus battlefield drop — claim alongside your main reward!",
                accent_hex=rcol,
            )
        )
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 6, 12, 6)
        bl.setSpacing(10)

        ic = QLabel()
        ic.setStyleSheet("border: none; background: transparent;")
        ic.setPixmap(load_pixmap("tonics", bonus_tid, 36, 36, border_radius=7, border_hex="#475569" if claimed else rcol))
        bl.addWidget(ic)

        mid = QVBoxLayout()
        mid.setSpacing(2)
        top_r = QHBoxLayout()
        top_r.setSpacing(6)
        eyebrow = QLabel("⚗ BONUS BATTLE TONIC")
        eyebrow.setStyleSheet("font-size: 9px; font-weight: 800; color: #94A3B8; border: none; background: transparent;")
        top_r.addWidget(eyebrow)
        nm = QLabel(tdef.name)
        nm.setStyleSheet(f"font-size: 12.5px; font-weight: 800; color: {'#64748B' if claimed else rcol}; border: none; background: transparent;")
        top_r.addWidget(nm)
        top_r.addWidget(_make_pill(tdef.rarity.upper(), "#64748B" if claimed else rcol))
        if tdef.exclusive_source:
            top_r.addWidget(_make_pill("BATTLE EXCLUSIVE", "#E7C87B", "#292214"))
        top_r.addStretch(1)
        mid.addLayout(top_r)

        tag_lbl = QLabel("  •  ".join(tdef.stat_tags))
        tag_lbl.setStyleSheet("font-size: 10px; font-weight: 600; color: #CBD5E1; border: none; background: transparent;")
        mid.addWidget(tag_lbl)
        bl.addLayout(mid, 1)

        if claimed:
            btn = QPushButton("✓ Tonic Claimed")
            btn.setEnabled(False)
        elif already_active:
            btn = QPushButton(f"Convert Duplicate (+{conv_g}G / +{conv_s}S)")
            btn.setObjectName("shopBuyBtn")
            btn.clicked.connect(lambda _c=False: self._on_node_action("claim_bonus_tonic:convert"))
        elif belt_full:
            btn = QPushButton("Swap / Convert Tonic")
            btn.setObjectName("primaryBtn" if is_mythic else "shopBuyBtn")
            btn.clicked.connect(
                lambda _c=False, tid=bonus_tid: self._acquire_effect_choice(
                    "claim_bonus_tonic",
                    "tonic",
                    tid,
                    source_label="Battlefield Bonus Tonic",
                    allow_convert=True,
                    allow_cancel=True,
                )
            )
        else:
            btn = QPushButton("Equip Bonus Tonic")
            btn.setObjectName("primaryBtn" if is_mythic else "shopBuyBtn")
            btn.clicked.connect(lambda _c=False: self._on_node_action("claim_bonus_tonic"))
        btn.setMinimumHeight(32)
        bl.addWidget(btn)
        return bar

    def _open_pending_relic_crate(self) -> None:
        """Open the Odds-Weighted Spinning Relic Crate Reel modal for a pending Shrine or Convoy grant."""
        offer = self._state.active_node_offer
        if offer is None or offer.get("kind") != "relic_crate":
            return
        winner_rid = str(offer.get("winner_relic_id", ""))
        winner_heirloom = offer.get("winner_heirloom") if isinstance(offer.get("winner_heirloom"), dict) else None
        if winner_heirloom is None and winner_rid not in RELICS:
            return
        pool = [str(r) for r in offer.get("crate_pool", []) if str(r) in RELICS] or ([winner_rid] if winner_rid in RELICS else list(RELICS.keys()))
        r_weights = offer.get("rarity_weights") if isinstance(offer.get("rarity_weights"), dict) else None
        if not offer.get("crate_spun", False):
            dlg = RelicCrateSpinDialog(
                self,
                self._state,
                pool_ids=pool,
                winner_relic_id=winner_rid,
                source_title=str(offer.get("source_title", "Sealed Relic Crate")),
                needs_swap=False,
                rarity_weights=r_weights,
                winner_heirloom=winner_heirloom,
            )
            dlg.exec()
            offer["crate_spun"] = True
            self._storage.save_state(self._state)
        self._on_node_action("claim")

    def _open_pending_relic_swap(self) -> None:
        """Open RelicCrateSpinDialog (for Shrine/Convoy Crates) then RelicSwapDialog when the 6-slot pack is full."""
        offer = self._state.active_node_offer
        if offer is None or offer.get("kind") != "relic_swap":
            return
        incoming_rid = str(offer.get("incoming_relic_id", ""))
        if incoming_rid not in RELICS:
            return
        pool = [str(r) for r in offer.get("crate_pool", []) if str(r) in RELICS]
        r_weights = offer.get("rarity_weights") if isinstance(offer.get("rarity_weights"), dict) else None
        if pool and not offer.get("crate_spun", False):
            spin_dlg = RelicCrateSpinDialog(
                self,
                self._state,
                pool_ids=pool,
                winner_relic_id=incoming_rid,
                source_title=str(offer.get("source_title", "Sealed Relic Crate")),
                needs_swap=True,
                rarity_weights=r_weights,
            )
            spin_dlg.exec()
            offer["crate_spun"] = True
            self._storage.save_state(self._state)
        dlg = RelicSwapDialog(
            self,
            self._state,
            incoming_relic_id=incoming_rid,
            source_label=str(offer.get("source_title", "Ancient Shrine")),
            allow_cancel=False,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if dlg.result_mode == "replace" and dlg.replace_relic_id:
            self._on_node_action(f"replace:{dlg.replace_relic_id}")
        elif dlg.result_mode == "dismantle":
            self._on_node_action("dismantle_incoming")

    def _maybe_celebrate_heirloom(self, offer: dict[str, Any]) -> None:
        """Pop the fiery red-orange Ultra-Mythic celebration dialog once when a World Heirloom is found."""
        heirloom = offer.get("heirloom_found")
        if not isinstance(heirloom, dict):
            return
        tok = f"heirloom:{offer.get('node_id')}:{heirloom.get('class_id')}:{heirloom.get('title')}"
        if tok in self._heirloom_shown_tokens:
            return
        self._heirloom_shown_tokens.add(tok)
        QTimer.singleShot(90, lambda h=dict(heirloom): UltraMythicFindDialog(self, h).exec())

    def _on_export_backup(self) -> None:
        default_path = str(self._storage.db_path.parent / "guild_crusade_backup.json")
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Export Guild Crusade Save Backup", default_path, "JSON Files (*.json)"
        )
        if chosen:
            self._storage.export_backup_json(Path(chosen))
            self._status_message = f"Exported backup to {chosen}"
            self._status_lbl.setText(self._status_message)

    def _launch_setup_wizard(self) -> None:
        if self._on_open_setup_wizard is not None:
            self._on_open_setup_wizard()
            self.refresh_all()

    def _open_quick_guide(self) -> None:
        QuickGuideDialog(self).exec()

    def _sync_map_viewport_window(self, *_args: Any) -> None:
        bar = self._map_scroll.verticalScrollBar()
        vp = self._map_scroll.viewport()
        if bar is None or vp is None:
            return
        self._map_canvas.set_viewport_window(bar.value(), max(200, vp.height()))

    def _on_map_camera_follow(self, focus_y: int) -> None:
        bar = self._map_scroll.verticalScrollBar()
        vp = self._map_scroll.viewport()
        if bar is None or vp is None:
            return
        vp_h = max(200, vp.height())
        target = max(0, min(bar.maximum(), int(focus_y) - vp_h // 2))
        cur = bar.value()
        # Smooth camera interpolation toward the marching 3-Hero miniature
        step = int(round(cur + (target - cur) * 0.22))
        bar.setValue(step)
        self._map_canvas.set_viewport_window(bar.value(), vp_h)

    def _scroll_map_to_party(self) -> None:
        bar = self._map_scroll.verticalScrollBar()
        if bar is None:
            return
        focus_y = self._map_canvas.get_current_focus_y()
        vp_h = max(200, self._map_scroll.viewport().height())
        target = max(0, min(bar.maximum(), focus_y - vp_h // 2))
        bar.setValue(target)
        self._sync_map_viewport_window()

    # --- Rendering ---

    def refresh_all(self) -> None:
        st = self._state
        sync_hero_hp_map(st)
        cont = st.continent

        # Header 3-Hero Portraits with Individual Live HP Bars!
        _clear_layout(self._party_portraits_row)
        for cid in st.citadel.active_party[:3]:
            if cid not in GUILD_CLASSES:
                continue
            stats = compute_hero_combat_stats(st, cid)
            cur_hp = cont.hero_hp.get(cid, stats["max_hp"]) if cont else stats["max_hp"]

            slot = QVBoxLayout()
            slot.setSpacing(2)
            p_lbl = QLabel()
            border = RARITY_COLORS["ultra_mythic"] if (stats["has_weapon"] or stats["awakened"]) else "#6BBF7A"
            p_lbl.setPixmap(load_pixmap("heroes", cid, 42, 42, border_radius=7, border_hex=border))
            hero_tip = build_rich_tooltip_html(
                stats["name"],
                subtitle=f"Rank {stats['rank']} • {stats['role']}"
                + (" • 🔥 Heirloom" if (stats["has_weapon"] or stats["awakened"]) else ""),
                bullets=[
                    (f"HP {cur_hp}/{stats['max_hp']}", f"({int(round(100 * cur_hp / max(1, stats['max_hp'])))}%)"),
                    (f"ATK {stats['atk']} • DEF {stats['defense']}", f"• CRIT {int(round(stats['crit'] * 100))}%"),
                ],
                description=f"{stats['skill_name']}: {stats['skill_desc']}",
                accent_hex=border,
            )
            p_lbl.setToolTip(hero_tip)
            slot.addWidget(p_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

            hp_mini = QProgressBar()
            hp_mini.setObjectName("hpBar")
            hp_mini.setFixedSize(44, 8)
            hp_mini.setTextVisible(False)
            hp_mini.setMaximum(max(1, stats["max_hp"]))
            hp_mini.setValue(max(0, min(stats["max_hp"], cur_hp)))
            hp_mini.setToolTip(hero_tip)
            slot.addWidget(hp_mini, alignment=Qt.AlignmentFlag.AlignCenter)
            self._party_portraits_row.addLayout(slot)

        if cont is not None:
            self._continent_lbl.setText(f"{st.citadel.guild_name}  •  C{cont.number}: {cont.name}")
            self._region_lbl.setText(
                f"Region {cont.region_index + 1}/{cont.total_regions}: {cont.region.name}  •  "
                f"Boss: {cont.region.boss_name}"
            )
            has_pending = st.active_node_offer is not None
            self._map_lock_banner.setVisible(has_pending)
            self._map_canvas.set_region(
                cont.region,
                cont.number,
                can_spend_turn=(st.banked_turns > 0 and not has_pending),
                has_pending_choice=has_pending,
                party_ids=list(st.citadel.active_party[:3]),
            )
            QTimer.singleShot(0, self._scroll_map_to_party)

        self._res_gold.setText(f"{int(st.resources.gold):,}")
        self._res_grit.setText(f"{int(st.resources.grit):,}")
        self._res_insight.setText(f"{int(st.resources.insight):,}")
        self._res_salvage.setText(f"{int(st.resources.salvage):,}")

        tier_name, flow_mult, tier_col = get_flow_tier(st.flow.value)
        self._flow_lbl.setText(f"{tier_name} {int(st.flow.value)}% ({flow_mult:.2f}×)")
        self._flow_lbl.setStyleSheet(f"font-weight: 700; font-size: 11px; color: {tier_col}; padding: 3px 6px;")

        self._turns_lbl.setText(
            f"⚔ {st.banked_turns} Ready" if st.banked_turns > 0 else f"{st.cards_toward_next_turn}/{st.current_turn_target}"
        )

        shown_ledger = st.pending_ledgers[0] if st.pending_ledgers else st.active_ledger
        prefix = "Banked Turn" if st.pending_ledgers else "In Progress"
        self._ledger_lbl.setText(
            f"{prefix}: {shown_ledger.cards_reviewed} cards • {shown_ledger.overdue_cards} overdue • "
            f"A/H/G/E {shown_ledger.again_count}/{shown_ledger.hard_count}/"
            f"{shown_ledger.good_count}/{shown_ledger.easy_count}"
        )

        self._status_lbl.setText(self._status_message)
        self._render_map_buffs_bar()
        self._render_decision_panel()
        self._render_citadel_tab()
        self._render_atlas_tab()
        self._render_chronicle_tab()
        if self._debug_layout is not None:
            self._render_debug_tab()

    def _render_map_buffs_bar(self) -> None:
        """Render the always-visible compact War Tonics, Region Blessings & Banish Seals bar beneath the Map."""
        _clear_layout(self._map_buffs_layout)
        cont = self._state.continent
        active_tonics = list(cont.active_tonics) if cont else []
        active_blessings = list(cont.active_region_blessings) if cont else []
        wheel_banishes = int(getattr(cont, "wheel_banishes", 0)) if cont else 0

        # Row 1: Next-Battle War Tonics + Wheel Banish Seals
        r1 = QHBoxLayout()
        r1.setSpacing(5)
        tlbl = QLabel(f"⚗ Tonics ({len(active_tonics)}/{MAX_ACTIVE_TONICS}):")
        tlbl.setStyleSheet("font-size: 10px; font-weight: 800; color: #56D4E0; border: none;")
        r1.addWidget(tlbl)
        if active_tonics:
            for tid in active_tonics:
                tdef = WAR_TONICS.get(tid)
                if tdef is None:
                    continue
                tcol = RARITY_COLORS.get(tdef.rarity, "#56D4E0")
                t_eff = " • ".join(x for x in tdef.stat_tags if x != "1 Fight")
                pill = _make_pill(f"{tdef.name}: {t_eff}" if t_eff else tdef.name, tcol, "#102833")
                pill.setToolTip(
                    build_rich_tooltip_html(
                        tdef.name,
                        subtitle=f"{tdef.rarity.title()} War Tonic • NEXT BATTLE ONLY",
                        bullets=[(x, "") for x in tdef.stat_tags],
                        description=tdef.description,
                        footer="Automatically consumed at the end of your next Skirmish or Boss battle.",
                        accent_hex=tcol,
                    )
                )
                r1.addWidget(pill)
        else:
            tnone = QLabel("None")
            tnone.setStyleSheet("font-size: 10px; color: #64748B; border: none;")
            r1.addWidget(tnone)
        r1.addStretch(1)

        bpill = _make_pill(
            f"🚫 Banishes: {wheel_banishes}/{MAX_WHEEL_BANISHES}",
            "#E06C75" if wheel_banishes > 0 else "#94A3B8",
            "#2B1722" if wheel_banishes > 0 else "#141821",
        )
        bpill.setToolTip(
            build_rich_tooltip_html(
                f"Wheel Banish Seals ({wheel_banishes}/{MAX_WHEEL_BANISHES})",
                subtitle="END-OF-CONTINENT CARRY WHEEL",
                bullets=[
                    ("Before Spinning:", "Cross out unwanted Relics from the Carry Wheel"),
                    ("Unused Refund:", f"+{WHEEL_BANISH_REFUND_INSIGHT} Insight & +{WHEEL_BANISH_REFUND_SALVAGE} Salvage per unused seal"),
                ],
                footer="Stops appearing in Outposts once you hold 2/2.",
                accent_hex="#E06C75",
            )
        )
        r1.addWidget(bpill)
        self._map_buffs_layout.addLayout(r1)

        # Row 2: This-Region Blessings
        r2 = QHBoxLayout()
        r2.setSpacing(5)
        blbl = QLabel(f"✦ Blessings ({len(active_blessings)}/{MAX_ACTIVE_REGION_BLESSINGS}):")
        blbl.setStyleSheet("font-size: 10px; font-weight: 800; color: #6BBF7A; border: none;")
        r2.addWidget(blbl)
        if active_blessings:
            for bid in active_blessings:
                bdef = REGION_BLESSINGS.get(bid)
                if bdef is None:
                    continue
                bcol = RARITY_COLORS.get(bdef.rarity, "#6BBF7A")
                b_eff = " • ".join(x for x in bdef.stat_tags if x != "Until Boss Falls")
                pill = _make_pill(f"{bdef.name}: {b_eff}" if b_eff else bdef.name, bcol, "#10291D")
                pill.setToolTip(
                    build_rich_tooltip_html(
                        bdef.name,
                        subtitle=f"{bdef.rarity.title()} Region Blessing • THIS REGION ONLY",
                        bullets=[(x, "") for x in bdef.stat_tags],
                        description=bdef.description,
                        footer="Remains active across every node until this Region Boss falls or resets.",
                        accent_hex=bcol,
                    )
                )
                r2.addWidget(pill)
        else:
            bnone = QLabel("None")
            bnone.setStyleSheet("font-size: 10px; color: #64748B; border: none;")
            r2.addWidget(bnone)
        r2.addStretch(1)
        self._map_buffs_layout.addLayout(r2)

        # Row 3: Equipped Expedition Relics (Icon + Rarity badge, hover shows full Relic Forge tooltip!)
        relics = [r for r in (cont.expedition_relics if cont else []) if r in RELICS]
        temp_pol = cont.temp_relic_polish if cont else {}
        r3 = QHBoxLayout()
        r3.setSpacing(5)
        rlbl = QLabel(f"◈ Relics ({len(relics)}/{MAX_EXPEDITION_RELICS}):")
        rlbl.setStyleSheet("font-size: 10px; font-weight: 800; color: #F6C85F; border: none;")
        r3.addWidget(rlbl)
        if relics:
            for rid in relics:
                rdef = RELICS[rid]
                rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
                rtier = int(self._state.citadel.forged_relic_levels.get(rid, 0))
                rpol = int(temp_pol.get(rid, 0))

                chip = QFrame()
                chip.setStyleSheet(
                    f"QFrame {{ background: #101520; border: 1px solid {rcol}; border-radius: 5px; }}"
                )
                tip_html = _build_relic_tooltip_html(rid, rtier, temp_polish=rpol, is_equipped=True, compact_footer=True)
                chip.setToolTip(tip_html)
                cl = QHBoxLayout(chip)
                cl.setContentsMargins(3, 2, 5, 2)
                cl.setSpacing(4)
                ic = QLabel()
                ic.setStyleSheet("border: none;")
                ic.setPixmap(load_pixmap("relics", rid, 20, 20, border_radius=4))
                ic.setToolTip(tip_html)
                cl.addWidget(ic)
                rar_lbl = QLabel(rdef.rarity.title())
                rar_lbl.setStyleSheet(f"color: {rcol}; font-size: 9.5px; font-weight: 700; border: none;")
                rar_lbl.setToolTip(tip_html)
                cl.addWidget(rar_lbl)
                if rpol > 0:
                    pol_pip = QLabel(f"+{rpol}")
                    pol_pip.setStyleSheet(
                        "color: #F8FAFC; background: #26344D; border: 1px solid #64748B; "
                        "border-radius: 3px; padding: 0px 3px; font-size: 8.5px; font-weight: 800;"
                    )
                    pol_pip.setToolTip(tip_html)
                    cl.addWidget(pol_pip)
                r3.addWidget(chip)
        else:
            rnone = QLabel("None")
            rnone.setStyleSheet("font-size: 10px; color: #64748B; border: none;")
            r3.addWidget(rnone)
        r3.addStretch(1)
        self._map_buffs_layout.addLayout(r3)

    def _build_relic_card(
        self,
        relic_id: str,
        button_label: str,
        enabled: bool,
        on_click: Callable[[], None],
        primary: bool = True,
        show_scope_pill: bool = False,
    ) -> QFrame:
        rdef = RELICS[relic_id]
        rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
        cit = self._state.citadel
        tier = int(cit.forged_relic_levels.get(relic_id, 0))
        discovered = set(cit.discovered_relics)
        if self._state.continent is not None:
            discovered.update(self._state.continent.expedition_relics)
        is_new_bp = relic_id not in discovered
        live_tags = format_relic_live_tags(relic_id, tier)

        card: QFrame
        if rdef.rarity == "mythic":
            card = _ParticleAuraFrame("mythic", active=True, radius=9)
            card.setStyleSheet("QFrame { background-color: #1F162E; border: 1.5px solid #C084FC; border-radius: 9px; }")
        else:
            card = QFrame()
            card.setStyleSheet(f"QFrame {{ background-color: #192030; border: 1px solid {rcol}; border-radius: 9px; }}")
        is_eq = self._state.continent is not None and relic_id in self._state.continent.expedition_relics
        card.setToolTip(
            _build_relic_tooltip_html(
                relic_id,
                tier,
                is_equipped=is_eq,
                is_new_bp=is_new_bp,
            )
        )
        lay = QHBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)

        icon = QLabel()
        icon.setStyleSheet("border: none; background: transparent;")
        icon.setPixmap(load_pixmap("relics", relic_id, 52, 52, border_radius=8, border_hex=rcol))
        lay.addWidget(icon)

        mid = QVBoxLayout()
        mid.setSpacing(3)
        if show_scope_pill:
            srow = QHBoxLayout()
            srow.setSpacing(5)
            srow.addWidget(_make_pill("◈ RELIC • THIS CONTINENT", "#94A3B8", "#121824"))
            srow.addWidget(_make_pill(rdef.rarity.upper(), rcol))
            srow.addStretch(1)
            mid.addLayout(srow)
        trow = QHBoxLayout()
        trow.setSpacing(5)
        title = QLabel(rdef.name)
        title.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {rcol}; border: none; background: transparent;")
        trow.addWidget(title)
        if not show_scope_pill:
            trow.addWidget(_make_pill(rdef.rarity.upper(), rcol))
        if tier > 0:
            trow.addWidget(_make_pill(f"Forge Lv {tier}", "#CBD5E1", "#1B2436"))
        elif is_new_bp:
            trow.addWidget(_make_pill("NEW BP", "#94A3B8", "#141A26"))
        trow.addStretch(1)
        mid.addLayout(trow)

        pills = QHBoxLayout()
        pills.setSpacing(4)
        for tag_txt, _tag_col in live_tags[:3]:
            pills.addWidget(_make_pill(tag_txt, "#E2E8F0", "#111622"))
        pills.addStretch(1)
        mid.addLayout(pills)
        lay.addLayout(mid, 1)

        btn = QPushButton(button_label)
        if primary:
            btn.setObjectName("shopBuyBtn")
        btn.setEnabled(enabled)
        btn.clicked.connect(lambda _c=False: on_click())
        lay.addWidget(btn)
        return card

    def _build_outpost_specialty_card(
        self,
        slot_idx: int,
        slot: dict[str, Any],
        purchases_left: int,
    ) -> QFrame:
        """Render a clearly labeled Outpost Specialty card (War Tonic, Region Blessing, Caravan, or Field Polish)."""
        st = self._state
        cont = st.continent
        stype = str(slot.get("slot_type", "caravan"))
        rarity = str(slot.get("rarity", "common"))
        rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
        price = int(slot.get("price_gold", 0))
        bought = bool(slot.get("bought", False))
        name = str(slot.get("name", "Frontier Offering"))
        dur_badge = str(slot.get("duration_badge", ""))
        desc = str(slot.get("description", ""))
        tags = list(slot.get("stat_tags", []))

        badge_meta = {
            "tonic": ("⚗ WAR TONIC • NEXT BATTLE ONLY", "#56D4E0", "#102833"),
            "blessing": ("✦ BLESSING • THIS REGION ONLY", "#6BBF7A", "#10291D"),
            "caravan": ("📦 CARAVAN • INSTANT RESOURCE", "#F6C85F", "#332610"),
            "forgemaster": ("⚒ FORGEMASTER • THIS CONTINENT", "#C084FC", "#261836"),
        }
        cat_txt, cat_col, cat_bg = badge_meta.get(stype, (dur_badge, "#94A3B8", "#141821"))

        card = QFrame()
        card.setProperty("class", "gameCard")
        tip_lines = [
            f"{name} ({rarity.title()})",
            cat_txt,
            desc,
        ]
        card.setToolTip(_wrap_tooltip_html("\n".join(tip_lines), 275))

        lay = QHBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)

        icon = QLabel()
        if stype == "forgemaster":
            pid = str(slot.get("polish_id", "field_whetstone"))
            icon.setPixmap(load_pixmap("polishes", pid, 52, 52, border_radius=8, border_hex=rcol))
        elif stype == "caravan":
            tid = str(slot.get("trade_id", "grit_crate"))
            icon.setPixmap(load_pixmap("caravan", tid, 52, 52, border_radius=8, border_hex=rcol))
        elif stype == "tonic":
            eid = str(slot.get("effect_id", "ironbark_draught"))
            icon.setPixmap(load_pixmap("tonics", eid, 52, 52, border_radius=8, border_hex=rcol))
        elif stype == "banish":
            icon.setPixmap(load_pixmap("items", "wheel_banish_seal", 52, 52, border_radius=8, border_hex=rcol))
        else:
            eid = str(slot.get("effect_id", "marching_rations"))
            icon.setPixmap(load_pixmap("blessings", eid, 52, 52, border_radius=8, border_hex=rcol))
        lay.addWidget(icon)

        mid = QVBoxLayout()
        mid.setSpacing(3)

        top_badges = QHBoxLayout()
        top_badges.setSpacing(5)
        top_badges.addWidget(_make_pill(cat_txt, cat_col, cat_bg))
        top_badges.addWidget(_make_pill(rarity.upper(), rcol))
        top_badges.addStretch(1)
        mid.addLayout(top_badges)

        title = QLabel(name)
        title.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {rcol};")
        mid.addWidget(title)

        pills = QHBoxLayout()
        pills.setSpacing(4)
        for t in tags[:3]:
            pills.addWidget(_make_pill(str(t), rcol))
        pills.addStretch(1)
        mid.addLayout(pills)

        dlbl = QLabel(desc)
        dlbl.setWordWrap(True)
        dlbl.setStyleSheet("font-size: 10.5px; color: #CBD5E1;")
        mid.addWidget(dlbl)

        # Check active slot status / replacement warning / Forgemaster target validity
        already_active = False
        replace_warn = ""
        target_missing = False
        if cont is not None:
            if stype == "tonic":
                eid = str(slot.get("effect_id", ""))
                already_active = eid in cont.active_tonics
                if not already_active and len(cont.active_tonics) >= MAX_ACTIVE_TONICS:
                    old_t = WAR_TONICS.get(cont.active_tonics[0])
                    old_nm = old_t.name if old_t else cont.active_tonics[0]
                    replace_warn = f"⚠ Tonic belt full ({MAX_ACTIVE_TONICS}/{MAX_ACTIVE_TONICS}) — buying replaces oldest: {old_nm}"
            elif stype == "blessing":
                eid = str(slot.get("effect_id", ""))
                already_active = eid in cont.active_region_blessings
                if not already_active and len(cont.active_region_blessings) >= MAX_ACTIVE_REGION_BLESSINGS:
                    old_b = REGION_BLESSINGS.get(cont.active_region_blessings[0])
                    old_nm = old_b.name if old_b else cont.active_region_blessings[0]
                    replace_warn = f"⚠ Blessings full ({MAX_ACTIVE_REGION_BLESSINGS}/{MAX_ACTIVE_REGION_BLESSINGS}) — buying replaces oldest: {old_nm}"
            elif stype == "forgemaster":
                equipped_set = set(cont.expedition_relics)
                if slot.get("target_all"):
                    target_missing = len(equipped_set) == 0
                else:
                    t_ids = [str(r) for r in slot.get("target_relic_ids", [])]
                    target_missing = not any(r in equipped_set for r in t_ids)

        if replace_warn and not bought:
            wl = QLabel(replace_warn)
            wl.setWordWrap(True)
            wl.setStyleSheet("font-size: 10px; font-weight: 700; color: #F6C85F;")
            mid.addWidget(wl)

        lay.addLayout(mid, 1)

        if bought:
            btn_lbl = "✓ Bought"
            can_buy = False
        elif purchases_left <= 0:
            btn_lbl = f"Limit ({MAX_OUTPOST_PURCHASES}/{MAX_OUTPOST_PURCHASES})"
            can_buy = False
        elif already_active:
            btn_lbl = "✓ Active"
            can_buy = False
        elif target_missing:
            btn_lbl = "Target Unowned"
            can_buy = False
        else:
            btn_lbl = f"{price}G"
            can_buy = st.resources.gold + 1e-6 >= price

        btn = QPushButton(btn_lbl)
        if not bought and purchases_left > 0 and not already_active and not target_missing:
            btn.setObjectName("primaryBtn")
        btn.setEnabled(can_buy)
        btn.clicked.connect(lambda _c=False, i=slot_idx: self._on_node_action(f"buy_slot:{i}"))
        lay.addWidget(btn)
        return card

    def _render_heirloom_banner(self, heirloom: dict[str, str]) -> QFrame:
        card = _ParticleAuraFrame("ultra_mythic", active=True, radius=10)
        card.setStyleSheet(
            "QFrame { background-color: #261213; border: 2px solid #FF5A36; border-radius: 10px; }"
        )
        lay = QHBoxLayout(card)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setStyleSheet("border: none; background: transparent;")
        ic.setPixmap(load_pixmap("heroes", heirloom["class_id"], 54, 54, border_radius=8, border_hex="#FF5A36"))
        lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        h = QLabel(f"🔥 ULTRA-MYTHIC WORLD FIND!  {heirloom['title']}")
        h.setWordWrap(True)
        h.setStyleSheet("font-weight: 900; font-size: 12px; color: #FF8A4C; border: none; background: transparent;")
        d = QLabel(f"Permanent upgrade for {heirloom['hero_name']}: {heirloom['detail']}")
        d.setWordWrap(True)
        d.setStyleSheet("font-size: 11px; color: #FFE4D6; border: none; background: transparent;")
        col.addWidget(h)
        col.addWidget(d)
        lay.addLayout(col, 1)
        return card

    def _jump_to_citadel_hero(self, class_id: str) -> None:
        if class_id not in GUILD_CLASSES:
            return
        self._selected_hero_id = class_id
        self._citadel_subview = "party"
        self._status_message = f"Inspecting {GUILD_CLASSES[class_id].name} in Citadel."
        self._status_lbl.setText(self._status_message)
        self._render_citadel_tab()
        self._tabs.setCurrentIndex(1)

    def _build_battle_reward_overlay(self, offer: dict[str, Any], animate_deal: bool = True) -> QWidget:
        """Shop-matched 2-card (Skirmish) or 3-card (Boss Trophy) reward overlay floating over the frosted battlefield."""
        st = self._state
        cont = st.continent
        kind = str(offer.get("kind", "skirmish"))
        pack_cnt = len(cont.expedition_relics) if cont else 0
        pack_full = cont is not None and pack_cnt >= MAX_EXPEDITION_RELICS
        draft_relics = [r for r in offer.get("draft_relics", []) if r in RELICS]
        spoils = list(offer.get("spoils_choices", []))

        is_boss_victory = kind == "boss_victory"
        overlay = BattleRewardBackdrop(is_boss=is_boss_victory)
        root = QVBoxLayout(overlay)
        root.setContentsMargins(20, 8, 20, 10)
        root.setSpacing(8)

        # 1. Clean Top Reward Ribbon (cohesive dark painted chrome; gilded for Region Boss Trophy)
        rib = QFrame()
        rib_bdr = "#F6C85F" if is_boss_victory else "#3A4966"
        rib.setStyleSheet(
            f"QFrame {{ background-color: rgba(16, 22, 34, 204); border: 1.5px solid {rib_bdr}; border-radius: 9px; }}"
        )
        rl = QHBoxLayout(rib)
        rl.setContentsMargins(14, 7, 14, 7)
        rl.setSpacing(10)

        if is_boss_victory:
            rib_title = "♛ REGION BOSS TROPHY CHEST  —  DRAFT 1 RELIC"
            rib_col = "#F6C85F"
        elif draft_relics:
            rib_title = "✦ BATTLE SPOILS CHEST  —  CLAIM RELIC OR SALVAGE CACHE"
            rib_col = "#56D4E0"
        else:
            rib_title = "⚔ BATTLEFIELD SPOILS CHEST  —  CHOOSE 1 REWARD"
            rib_col = "#F8FAFC"

        rt = QLabel(rib_title)
        rt.setStyleSheet(
            f"font-size: 13px; font-weight: 800; color: {rib_col}; letter-spacing: 0.5px; border: none; background: transparent;"
        )
        rl.addWidget(rt)
        if offer.get("base_loot_rich_haul"):
            rl_pill = _make_pill("✦ Rich Loot", "#E7C87B", "#292214")
            rl_pill.setToolTip(
                _build_rich_haul_pill_tooltip(
                    offer.get("base_loot_variance_pct"),
                    is_battle_loot=True,
                    reward_names=(
                        ["Gold", "Grit", "Insight", "Salvage"]
                        if is_boss_victory
                        else ["Gold", "Grit", "Salvage"]
                    ),
                )
            )
            rl.addWidget(rl_pill)
        rl.addStretch(1)
        pk_col = "#F6C85F" if pack_full else "#94A3B8"
        pk_bg = "#2D2414" if pack_full else "#121824"
        pk_lbl = f"🎒 Pack {pack_cnt}/{MAX_EXPEDITION_RELICS} (FULL)" if pack_full else f"🎒 Pack {pack_cnt}/{MAX_EXPEDITION_RELICS}"
        rl.addWidget(_make_pill(pk_lbl, pk_col, pk_bg))
        root.addWidget(rib)

        if offer.get("heirloom_found"):
            root.addWidget(self._render_heirloom_banner(offer["heirloom_found"]))
            self._maybe_celebrate_heirloom(offer)

        bonus_tonic_bar = self._build_bonus_tonic_banner(offer)
        if bonus_tonic_bar is not None:
            root.addWidget(bonus_tonic_bar)

        # 2. Framed Side-by-Side Translucent Reward Cards with Live Hover Spotlight & Claim Payoff Burst
        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)
        deal_covers: list[_CardDealCover] = []
        reward_cards: list[QFrame] = []
        reward_btns: list[QPushButton] = []
        claiming = [False]
        expected_total = (len(draft_relics) + (1 if kind == "skirmish" else 0)) if draft_relics else len(spoils)
        card_w = 264 if expected_total >= 3 else 296

        def _skip_all() -> None:
            for cov in list(deal_covers):
                try:
                    cov.skip_now()
                except Exception:
                    pass
            deal_covers.clear()

        def _attach_deal(card_w_widget: QWidget, idx: int, accent_hex: str) -> None:
            if animate_deal:
                deal_covers.append(
                    _CardDealCover(card_w_widget, delay_ms=idx * 110, rarity_hex=accent_hex, on_skip_all=_skip_all)
                )

        def _claim_with_burst(chosen_card: QFrame, acc_hex: str, commit_fn: Callable[[], None], skip_burst: bool = False) -> None:
            if claiming[0]:
                return
            _skip_all()
            if skip_burst:
                commit_fn()
                return
            claiming[0] = True
            for b in reward_btns:
                b.setEnabled(False)
            unchosen = [w for w in reward_cards if w is not chosen_card]
            overlay.start_claim(
                chosen_widget=chosen_card,
                unchosen_widgets=unchosen,
                accent_hex=acc_hex,
                on_finished=commit_fn,
            )

        def _wire_hover(card_w_widget: QFrame, idx: int, acc_hex: str) -> None:
            n_tot = max(1, expected_total)
            nx = 0.0 if n_tot == 1 else ((idx / float(n_tot - 1)) * 2.0 - 1.0)
            install_hover_tracker(
                card_w_widget,
                on_enter=lambda x=nx, hx=acc_hex: overlay.set_hover_focus(x, hx),
                on_leave=lambda: overlay.set_hover_focus(0.0, None),
            )

        src_lbl = "Boss Trophy Draft" if is_boss_victory else "Skirmish Relic Drop"
        card_idx = 0

        if draft_relics:
            for rid in draft_relics:
                rdef = RELICS[rid]
                rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
                tier = int(st.citadel.forged_relic_levels.get(rid, 0))
                discovered = set(st.citadel.discovered_relics) | (set(cont.expedition_relics) if cont else set())
                is_new_bp = rid not in discovered
                is_eq = cont is not None and rid in cont.expedition_relics
                live_tags = format_relic_live_tags(rid, tier)[:3]

                card: QFrame
                if rdef.rarity == "mythic":
                    card = _ParticleAuraFrame("mythic", active=True, radius=11)
                    card.setStyleSheet(
                        "QFrame { background: rgba(28, 19, 44, 212); border: 1.8px solid #C084FC; border-radius: 11px; }"
                    )
                else:
                    card = QFrame()
                    card.setStyleSheet(
                        f"QFrame {{ background: rgba(18, 24, 38, 206); border: 1.5px solid {rcol}; border-radius: 11px; }}"
                    )
                card.setFixedWidth(card_w)
                card.setToolTip(_build_relic_tooltip_html(rid, tier, is_equipped=is_eq, is_new_bp=is_new_bp))
                _wire_hover(card, card_idx, rcol)
                cl = QVBoxLayout(card)
                cl.setContentsMargins(13, 10, 13, 10)
                cl.setSpacing(6)

                cat_txt = "♛ BOSS TROPHY • THIS CONTINENT" if is_boss_victory else "◈ RELIC DROP • THIS CONTINENT"
                cat_p = QLabel(cat_txt)
                cat_p.setStyleSheet(
                    f"color: {'#F6C85F' if is_boss_victory else '#94A3B8'}; background: #121824; "
                    f"border: 1px solid {'#5C4924' if is_boss_victory else '#2A354D'}; "
                    "border-radius: 5px; padding: 2px 7px; font-size: 9px; font-weight: 800;"
                )
                cl.addWidget(cat_p, alignment=Qt.AlignmentFlag.AlignCenter)

                art = QLabel()
                art.setStyleSheet("border: none; background: transparent;")
                art.setPixmap(load_pixmap("relics", rid, 64, 64, border_radius=9, border_hex=rcol))
                cl.addWidget(art, alignment=Qt.AlignmentFlag.AlignCenter)

                nm = QLabel(rdef.name)
                nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
                nm.setWordWrap(True)
                nm.setStyleSheet(f"font-size: 13.5px; font-weight: 800; color: {rcol}; border: none; background: transparent;")
                cl.addWidget(nm)

                rar_row = QHBoxLayout()
                rar_row.setSpacing(4)
                rar_row.addStretch(1)
                rar_row.addWidget(_make_pill(rdef.rarity.upper(), rcol))
                if tier > 0:
                    eb = QLabel(f"Forge Lv {tier}")
                    eb.setStyleSheet(
                        "color: #CBD5E1; background: #141A26; border: 1px solid #3A4966; "
                        "border-radius: 5px; padding: 2px 6px; font-size: 9px; font-weight: 700;"
                    )
                    rar_row.addWidget(eb)
                elif is_new_bp:
                    nb = QLabel("NEW BP")
                    nb.setStyleSheet(
                        "color: #94A3B8; background: #141A26; border: 1px solid #3A4966; "
                        "border-radius: 5px; padding: 2px 6px; font-size: 9px; font-weight: 700;"
                    )
                    rar_row.addWidget(nb)
                rar_row.addStretch(1)
                cl.addLayout(rar_row)

                trow = QHBoxLayout()
                trow.setSpacing(4)
                trow.addStretch(1)
                for t_txt, _ in live_tags:
                    sp = QLabel(t_txt)
                    sp.setStyleSheet(
                        "color: #E2E8F0; background: #111622; border: 1px solid #2E3A52; "
                        "border-radius: 5px; padding: 2px 6px; font-size: 10px; font-weight: 700;"
                    )
                    trow.addWidget(sp)
                trow.addStretch(1)
                cl.addLayout(trow)

                fl = QLabel(rdef.description)
                fl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                fl.setWordWrap(True)
                fl.setStyleSheet("font-size: 10px; font-style: italic; color: #94A3B8; border: none; background: transparent;")
                cl.addWidget(fl)
                cl.addStretch(1)

                btn_txt = "Swap / Equip Relic" if pack_full else ("Claim Trophy Relic" if is_boss_victory else "Claim Relic")
                btn = QPushButton(btn_txt)
                btn.setObjectName("shopBuyBtn")
                btn.setMinimumHeight(34)
                btn.clicked.connect(
                    lambda _c=False, cw=card, hx=rcol, r=rid, s=src_lbl, pf=pack_full: _claim_with_burst(
                        cw,
                        hx,
                        lambda r_=r, s_=s: self._acquire_relic_choice("draft", r_, s_),
                        skip_burst=pf,
                    )
                )
                cl.addWidget(btn)
                reward_btns.append(btn)

                if is_boss_victory or len(draft_relics) >= 2:
                    d_ins, d_sal = relic_dismantle_payout(rid, ascension=(cont.ascension if cont else 0))
                    dbtn = QPushButton(f"🔥 Dismantle (+{d_ins}I / +{d_sal}S)")
                    dbtn.setMinimumHeight(26)
                    dbtn.setStyleSheet(
                        "QPushButton { background: #141A26; color: #CBD5E1; border: 1px solid #3A4966; "
                        "border-radius: 6px; font-size: 10px; font-weight: 700; padding: 2px 8px; } "
                        "QPushButton:hover { background: #1F2A3E; color: #F8FAFC; border-color: #64748B; }"
                    )
                    dbtn.setToolTip(
                        build_rich_tooltip_html(
                            f"Dismantle {rdef.name}",
                            subtitle=f"{rdef.rarity.upper()} DISMANTLE • BLUEPRINT KEPT",
                            bullets=[
                                (f"+{d_ins} Insight", "for Observatory, Classes & Citadel"),
                                (f"+{d_sal} Salvage", "for Relic Forge & Great Wonders"),
                            ],
                            description=(
                                "Shatter this Trophy Relic instead of equipping it. "
                                "Its Blueprint is still recorded in your Relic Forge."
                            ),
                            accent_hex=rcol,
                        )
                    )
                    dbtn.clicked.connect(
                        lambda _c=False, cw=card, r=rid: _claim_with_burst(
                            cw,
                            "#94A3B8",
                            lambda r_=r: self._on_node_action(f"draft:{r_}:dismantle"),
                        )
                    )
                    cl.addWidget(dbtn)
                    reward_btns.append(dbtn)

                reward_cards.append(card)
                cards_row.addWidget(card)
                _attach_deal(card, card_idx, rcol)
                card_idx += 1

            # Single Skirmish Relic Drop pairs the Relic with a Rarity-Scaled Dismantle option (keeps Blueprint!)
            if kind == "skirmish" and len(draft_relics) == 1:
                rid0 = draft_relics[0]
                r0_def = RELICS[rid0]
                r0_col = RARITY_COLORS.get(r0_def.rarity, "#CBD5E1")
                d_ins, d_sal = relic_dismantle_payout(rid0, ascension=(cont.ascension if cont else 0))
                scard = QFrame()
                scard.setFixedWidth(card_w)
                scard.setStyleSheet(
                    "QFrame { background: rgba(18, 24, 38, 206); border: 1.5px solid #64748B; border-radius: 11px; }"
                )
                scard.setToolTip(
                    build_rich_tooltip_html(
                        f"Dismantle {r0_def.name}",
                        subtitle=f"{r0_def.rarity.upper()} DISMANTLE • BLUEPRINT KEPT",
                        bullets=[
                            (f"+{d_ins} Insight", "for Observatory, Classes & Citadel"),
                            (f"+{d_sal} Salvage", "for Relic Forge & Great Wonders"),
                        ],
                        description=(
                            f"Shatter {r0_def.name} into rarity-scaled Insight and Salvage instead of equipping it. "
                            "Its Blueprint is still unlocked in your Relic Forge."
                        ),
                        accent_hex=r0_col,
                    )
                )
                _wire_hover(scard, card_idx, "#CBD5E1")
                sl = QVBoxLayout(scard)
                sl.setContentsMargins(14, 10, 14, 10)
                sl.setSpacing(6)

                scat = QLabel("🔥 DISMANTLE RELIC • KEEP BLUEPRINT")
                scat.setStyleSheet(
                    "color: #CBD5E1; background: #121824; border: 1px solid #3A4966; "
                    "border-radius: 5px; padding: 2px 7px; font-size: 9px; font-weight: 800;"
                )
                sl.addWidget(scat, alignment=Qt.AlignmentFlag.AlignCenter)

                sart = QLabel()
                sart.setStyleSheet("border: none; background: transparent;")
                sart.setPixmap(load_pixmap("caravan", "salvage_wagon", 64, 64, border_radius=9, border_hex=r0_col))
                sl.addWidget(sart, alignment=Qt.AlignmentFlag.AlignCenter)

                snm = QLabel("Dismantle Relic")
                snm.setAlignment(Qt.AlignmentFlag.AlignCenter)
                snm.setStyleSheet("font-size: 13.5px; font-weight: 800; color: #E2E8F0; border: none; background: transparent;")
                sl.addWidget(snm)

                srow = QHBoxLayout()
                srow.setSpacing(5)
                srow.addStretch(1)
                sp_i = QLabel(f"+{d_ins} Insight")
                sp_i.setStyleSheet(
                    "color: #7EC8E3; background: #111622; border: 1px solid #2E4A62; "
                    "border-radius: 5px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
                )
                sp_s = QLabel(f"+{d_sal} Salvage")
                sp_s.setStyleSheet(
                    "color: #E7C87B; background: #111622; border: 1px solid #4F4226; "
                    "border-radius: 5px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
                )
                srow.addWidget(sp_i)
                srow.addWidget(sp_s)
                srow.addStretch(1)
                sl.addLayout(srow)

                sdesc = QLabel(
                    f"Shatter {r0_def.name} ({r0_def.rarity.title()}) into Citadel Insight & Salvage while keeping its Forge Blueprint."
                )
                sdesc.setAlignment(Qt.AlignmentFlag.AlignCenter)
                sdesc.setWordWrap(True)
                sdesc.setStyleSheet("font-size: 10px; color: #94A3B8; border: none; background: transparent;")
                sl.addWidget(sdesc)
                sl.addStretch(1)

                sbtn = QPushButton(f"Dismantle (+{d_ins}I / +{d_sal}S)")
                sbtn.setObjectName("shopBuyBtn")
                sbtn.setMinimumHeight(34)
                sbtn.clicked.connect(
                    lambda _c=False, cw=scard, r=rid0: _claim_with_burst(
                        cw, "#CBD5E1", lambda r_=r: self._on_node_action(f"draft:{r_}:dismantle")
                    )
                )
                sl.addWidget(sbtn)

                reward_cards.append(scard)
                reward_btns.append(sbtn)
                cards_row.addWidget(scard)
                _attach_deal(scard, card_idx, "#CBD5E1")
                card_idx += 1

        elif spoils:
            for sp_item in spoils:
                sid = str(sp_item.get("spoils_id", ""))
                is_heal = sid != "war_chest"
                is_rich = bool(sp_item.get("is_rich_haul", False))
                var_pct = sp_item.get("variance_pct")
                rew_names = _reward_resource_names(sp_item.get("reward"))
                has_fixed_fx = float(sp_item.get("heal_pct", 0)) > 0
                art_k = "field_bandage" if is_heal else "war_chest"
                # Calm Neutral Forged-Slate / Warm-Brass chrome for non-rarity Spoils (never fake Green/Cyan!)
                bdr_col = "#B08D42" if is_rich else "#4A5B7A"
                title_col = "#E7C87B" if is_rich else "#E2E8F0"
                hover_col = "#D4A853"
                cat_txt = "♥ FIELD PROVISIONS • SQUAD HEAL" if is_heal else "🪙 WAR SPOILS • INSTANT LOOT"
                tags = [str(t) for t in sp_item.get("stat_tags", [])]
                desc = str(sp_item.get("description", ""))

                sp_bullets = [(t, "") for t in tags]
                if is_rich:
                    sp_bullets.append(
                        _rich_haul_card_callout(
                            var_pct, has_fixed_non_resource=has_fixed_fx, reward_names=rew_names
                        )
                    )

                card = QFrame()
                card.setFixedWidth(card_w)
                card.setStyleSheet(
                    f"QFrame {{ background: rgba(18, 24, 38, 206); border: 1.5px solid {bdr_col}; border-radius: 11px; }}"
                )
                card.setToolTip(
                    build_rich_tooltip_html(
                        str(sp_item.get("label", "Battlefield Spoils")),
                        subtitle=f"{cat_txt}{' • ✦ Rich Haul' if is_rich else ''}",
                        bullets=sp_bullets,
                        description=desc,
                        accent_hex=hover_col,
                    )
                )
                _wire_hover(card, card_idx, hover_col)
                cl = QVBoxLayout(card)
                cl.setContentsMargins(15, 11, 15, 11)
                cl.setSpacing(7)

                top_p_row = QHBoxLayout()
                top_p_row.setSpacing(5)
                top_p_row.addStretch(1)
                cat_p = QLabel(cat_txt)
                cat_p.setStyleSheet(
                    "color: #94A3B8; background: #121824; border: 1px solid #2A354D; "
                    "border-radius: 5px; padding: 2px 7px; font-size: 9px; font-weight: 800;"
                )
                top_p_row.addWidget(cat_p)
                if is_rich:
                    rh_pill = _make_pill("✦ Rich Haul", "#E7C87B", "#292214")
                    rh_pill.setToolTip(
                        _build_rich_haul_pill_tooltip(
                            var_pct, has_fixed_non_resource=has_fixed_fx, reward_names=rew_names
                        )
                    )
                    top_p_row.addWidget(rh_pill)
                top_p_row.addStretch(1)
                cl.addLayout(top_p_row)

                art = QLabel()
                art.setStyleSheet("border: none; background: transparent;")
                art.setPixmap(load_pixmap("items", art_k, 64, 64, border_radius=9, border_hex=bdr_col))
                cl.addWidget(art, alignment=Qt.AlignmentFlag.AlignCenter)

                nm = QLabel(str(sp_item.get("label", "Spoils")))
                nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
                nm.setWordWrap(True)
                nm.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {title_col}; border: none; background: transparent;")
                cl.addWidget(nm)

                trow = QHBoxLayout()
                trow.setSpacing(5)
                trow.addStretch(1)
                for t_txt in tags:
                    tp = QLabel(t_txt)
                    tp.setStyleSheet(
                        "color: #E2E8F0; background: #111622; border: 1px solid #2E3A52; "
                        "border-radius: 5px; padding: 2px 8px; font-size: 10.5px; font-weight: 700;"
                    )
                    trow.addWidget(tp)
                trow.addStretch(1)
                cl.addLayout(trow)

                dl = QLabel(desc)
                dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                dl.setWordWrap(True)
                dl.setStyleSheet("font-size: 10.5px; color: #CBD5E1; border: none; background: transparent;")
                cl.addWidget(dl)
                cl.addStretch(1)

                btn = QPushButton("Claim Spoils")
                btn.setObjectName("shopBuyBtn")
                btn.setMinimumHeight(34)
                btn.clicked.connect(
                    lambda _c=False, cw=card, hx=hover_col, s=sid: _claim_with_burst(
                        cw, hx, lambda s_=s: self._on_node_action(f"spoils:{s_}")
                    )
                )
                cl.addWidget(btn)

                reward_cards.append(card)
                reward_btns.append(btn)
                cards_row.addWidget(card)
                _attach_deal(card, card_idx, hover_col)
                card_idx += 1

        wrap_row = QHBoxLayout()
        wrap_row.addStretch(1)
        wrap_row.addLayout(cards_row)
        wrap_row.addStretch(1)
        root.addStretch(1)
        root.addLayout(wrap_row)
        root.addStretch(1)

        # 3. Slick Forged-Slate Squad Vitality Dock (essential when deciding between HP Heal vs Loot Spoils!)
        if cont is not None and st.citadel.active_party:
            heal_spoil_pct = max(
                (float(sp.get("heal_pct", 0) or 0) for sp in spoils if isinstance(sp, dict)),
                default=0.0,
            )
            dock_wrap = QHBoxLayout()
            dock_wrap.addStretch(1)

            hp_dock = QFrame()
            hp_dock.setStyleSheet(
                "QFrame { background-color: rgba(14, 19, 30, 214); border: 1px solid #33425E; border-radius: 9px; }"
            )
            dl = QHBoxLayout(hp_dock)
            dl.setContentsMargins(12, 6, 12, 6)
            dl.setSpacing(10)

            tot_cur = 0
            tot_max = 0
            est_heal = 0
            hero_tiles: list[QFrame] = []

            for cid in st.citadel.active_party[:3]:
                if cid not in GUILD_CLASSES:
                    continue
                hs = compute_hero_combat_stats(st, cid)
                mhp = max(1, int(hs["max_hp"]))
                chp = max(0, min(mhp, int(cont.hero_hp.get(cid, mhp))))
                tot_cur += chp
                tot_max += mhp
                h_gain = 0
                if heal_spoil_pct > 0 and chp < mhp:
                    h_gain = min(mhp - chp, max(1, round(mhp * (heal_spoil_pct / 100.0))))
                    est_heal += h_gain
                pct = chp / float(mhp)
                hcol = "#6BBF7A" if pct >= 0.65 else ("#E7C87B" if pct >= 0.35 else "#E06C75")
                bdr_c = "#2E4A3E" if pct >= 0.65 else ("#6B572D" if pct >= 0.35 else "#7C3340")

                hslot = QFrame()
                hslot.setStyleSheet(
                    f"QFrame {{ background: #101624; border: 1px solid {bdr_c}; border-radius: 7px; }}"
                )
                tip_bullets = [(f"HP {chp}/{mhp}", f"({int(round(pct * 100))}%)")]
                if h_gain > 0:
                    tip_bullets.append((f"Field Bandage Preview", f"+{h_gain} HP → {chp + h_gain}/{mhp}"))
                hslot.setToolTip(
                    build_rich_tooltip_html(
                        hs["name"],
                        subtitle=f"Rank {hs['rank']} • {hs['role']}",
                        bullets=tip_bullets,
                        accent_hex=hcol,
                    )
                )
                hsl = QHBoxLayout(hslot)
                hsl.setContentsMargins(5, 3, 8, 3)
                hsl.setSpacing(6)

                hpix = QLabel()
                hpix.setStyleSheet("border: none; background: transparent;")
                hpix.setPixmap(load_pixmap("heroes", cid, 26, 26, border_radius=5, border_hex=hcol))
                hsl.addWidget(hpix)

                hcol_lay = QVBoxLayout()
                hcol_lay.setSpacing(2)
                top_hp = QHBoxLayout()
                top_hp.setSpacing(5)
                hnm = QLabel(hs["name"])
                hnm.setStyleSheet("font-size: 10px; font-weight: 700; color: #E2E8F0; border: none; background: transparent;")
                top_hp.addWidget(hnm)
                htxt = QLabel(f"{chp}/{mhp}")
                htxt.setStyleSheet(f"font-size: 9.5px; font-weight: 800; color: {hcol}; border: none; background: transparent;")
                top_hp.addWidget(htxt)
                hcol_lay.addLayout(top_hp)

                hbar = QProgressBar()
                hbar.setFixedSize(76, 5)
                hbar.setTextVisible(False)
                hbar.setMaximum(mhp)
                hbar.setValue(chp)
                hbar.setStyleSheet(
                    "QProgressBar { background: #0B0F17; border: none; border-radius: 2px; } "
                    f"QProgressBar::chunk {{ background: {hcol}; border-radius: 2px; }}"
                )
                hcol_lay.addWidget(hbar)
                hsl.addLayout(hcol_lay)
                hero_tiles.append(hslot)

            tot_pct = int(round(100.0 * tot_cur / max(1, tot_max)))
            pct_acc = "emerald" if tot_pct >= 65 else ("brass" if tot_pct >= 35 else "danger")
            hp_lbl = QLabel("♥ SQUAD VITALITY")
            hp_lbl.setStyleSheet(
                "font-size: 10px; font-weight: 800; color: #94A3B8; letter-spacing: 0.6px; "
                "border: none; background: transparent;"
            )
            dl.addWidget(hp_lbl)
            dl.addWidget(_make_stat_chip(f"{tot_pct}%", pct_acc))
            for tile in hero_tiles:
                dl.addWidget(tile)
            if heal_spoil_pct > 0:
                if est_heal > 0:
                    dl.addWidget(_make_stat_chip(f"Heal restores +{est_heal} HP", "emerald"))
                else:
                    dl.addWidget(_make_stat_chip("✓ Full HP", "emerald"))

            dock_wrap.addWidget(hp_dock)
            dock_wrap.addStretch(1)
            root.addLayout(dock_wrap)

        return overlay

    def _render_decision_panel(self) -> None:
        if self._ceremony_spotlight is not None:
            self._ceremony_spotlight.overlay.stop()
            self._ceremony_spotlight = None
        if self._wheel_widget is not None:
            self._wheel_widget.stop()
            self._wheel_widget = None
        self._wheel_spin_btn = None
        _clear_layout(self._decision_layout)
        if self._active_node_stage is not None:
            try:
                self._active_node_stage.stop()
            except Exception:
                pass
            self._active_node_stage = None
        _clear_layout(self._battle_stage_layout)
        self._active_arena = None
        st = self._state
        offer = st.active_node_offer
        cont = st.continent

        # --- Full-Stage Routing: All Battles, Rewards, Outposts, Shrines, Convoys, Defeat & Continent Complete ---
        if offer is not None:
            kind = offer.get("kind")
            offer_token = f"{kind}:{offer.get('node_id')}:{st.total_turns_resolved}"
            replay = offer.get("battle_replay")
            force_rewatch = self._force_rewatch_token == offer_token
            already_watched = (not force_rewatch) and (
                bool(offer.get("battle_watched", False)) or (self._battle_revealed_id == offer_token)
            )

            # Skirmish, Region Boss Victory & Region Defeat: inline overlays live DIRECTLY inside BattleArenaWidget!
            if kind in ("skirmish", "boss_victory", "region_defeat"):
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)

                def _mark_battle_watched(tok: str = offer_token) -> None:
                    self._force_rewatch_token = None
                    self._battle_revealed_id = tok
                    cur_offer = self._state.active_node_offer
                    if isinstance(cur_offer, dict) and not cur_offer.get("battle_watched"):
                        cur_offer["battle_watched"] = True
                        self._storage.save_state(self._state)

                if replay is not None:
                    if kind == "region_defeat":
                        arena = BattleArenaWidget(
                            replay,
                            on_finished=lambda: None,
                            initial_speed=self._config.battle_speed,
                            on_speed_changed=self._on_battle_speed_changed,
                            defeat_widget_factory=lambda o=offer, anim=(not already_watched): self._build_battle_defeat_overlay(
                                o, animate_shatter=anim
                            ),
                            start_at_rewards=already_watched,
                            on_battle_watched=_mark_battle_watched,
                        )
                    else:
                        arena = BattleArenaWidget(
                            replay,
                            on_finished=lambda: None,
                            initial_speed=self._config.battle_speed,
                            on_speed_changed=self._on_battle_speed_changed,
                            reward_widget_factory=lambda o=offer, anim=(not already_watched): self._build_battle_reward_overlay(
                                o, animate_deal=anim
                            ),
                            start_at_rewards=already_watched,
                            on_battle_watched=_mark_battle_watched,
                            is_boss_chest=(kind == "boss_victory"),
                        )
                    self._active_arena = arena
                    self._battle_stage_layout.addWidget(arena, 1)
                elif kind == "region_defeat":
                    self._render_defeat_fullscreen(offer)
                else:
                    self._battle_stage_layout.addWidget(
                        self._build_battle_reward_overlay(offer, animate_deal=False), 1
                    )
                return

            if replay is not None and not already_watched:
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)

                def _on_battle_done(tok: str = offer_token) -> None:
                    self._force_rewatch_token = None
                    self._battle_revealed_id = tok
                    cur_offer = self._state.active_node_offer
                    if isinstance(cur_offer, dict) and not cur_offer.get("battle_watched"):
                        cur_offer["battle_watched"] = True
                        self._storage.save_state(self._state)
                    self._render_decision_panel()

                arena = BattleArenaWidget(
                    replay,
                    on_finished=_on_battle_done,
                    initial_speed=self._config.battle_speed,
                    on_speed_changed=self._on_battle_speed_changed,
                )
                self._active_arena = arena
                self._battle_stage_layout.addWidget(arena, 1)
                return

            if kind == "continent_complete":
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)
                if self._carry_offer_token != offer_token:
                    self._carry_offer_token = offer_token
                    self._selected_carry_relic_id = None
                self._render_continent_ceremony_fullscreen(offer)
                return

            if kind == "outpost":
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)
                self._render_outpost_fullscreen(offer)
                return

            if kind == "shrine":
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)
                self._render_shrine_fullscreen(offer)
                return

            if kind == "convoy":
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)
                self._render_convoy_fullscreen(offer)
                return

            if kind in ("cavern", "ruins"):
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)
                self._render_poi_fullscreen(offer)
                return

            if kind == "region_defeat":
                self._decision_spotlight.overlay.set_active(False)
                self._header.setVisible(False)
                self._tabs.setVisible(False)
                self._battle_stage_container.setVisible(True)
                self._render_defeat_fullscreen(offer)
                return

        # Normal Header + Tabs view visible — Right Panel is 100% Static Expedition Stats!
        self._battle_stage_container.setVisible(False)
        self._header.setVisible(True)
        self._tabs.setVisible(True)
        self._exp_normal_container.setVisible(True)
        self._decision_spotlight.overlay.set_active(False)

        pending_modal_kind = str(offer.get("kind", "")) if isinstance(offer, dict) else ""
        if pending_modal_kind == "relic_crate" and offer is not None:
            win_rid = str(offer.get("winner_relic_id", ""))
            crate_tok = f"relic_crate:{offer.get('node_id')}:{win_rid}:{st.total_turns_resolved}"
            if self._crate_offer_token != crate_tok:
                self._crate_offer_token = crate_tok
                QTimer.singleShot(40, self._open_pending_relic_crate)
        elif pending_modal_kind == "relic_swap" and offer is not None:
            inc_rid = str(offer.get("incoming_relic_id", ""))
            swap_tok = f"relic_swap:{offer.get('node_id')}:{inc_rid}:{st.total_turns_resolved}"
            if self._swap_offer_token != swap_tok:
                self._swap_offer_token = swap_tok
                QTimer.singleShot(40, self._open_pending_relic_swap)

        # --- Static Right-Hand Expedition Stats Panel (Zero Rewards, Zero Vertical Scroll) ---
        if cont is not None:
            biome = get_biome_by_id(cont.region.biome_id)
            skulls = "☠" * min(5, max(1, cont.number + (1 if cont.region_index >= 3 else 0)))
            boss_wards_weakened = any(
                nd.kind == "boss" and not nd.cleared and nd.boss_max_hp > 0 and 0 < nd.boss_hp < nd.boss_max_hp
                for nd in cont.region.nodes.values()
            )

            # 1. Pure Boss Info Card (zero party readiness spoilers, zero raw Boss HP)
            bcard = QFrame()
            bcard.setProperty("class", "gameCardGold")
            bl = QHBoxLayout(bcard)
            bl.setContentsMargins(10, 8, 10, 8)
            bl.setSpacing(10)

            b_art = QLabel()
            b_art.setPixmap(load_pixmap("bosses", cont.region.biome_id, 78, 78, border_radius=9, border_hex="#F6C85F"))
            bl.addWidget(b_art)

            bm = QVBoxLayout()
            bm.setSpacing(3)
            eyebrow = QLabel(f"REGION SUMMIT BOSS  •  {skulls}")
            eyebrow.setStyleSheet("font-size: 9.5px; font-weight: 800; color: #E5A54B; letter-spacing: 0.7px;")
            bt = QLabel(cont.region.boss_name)
            bt.setWordWrap(True)
            bt.setStyleSheet("font-weight: 800; font-size: 14px; color: #F6C85F;")
            bm.addWidget(eyebrow)
            bm.addWidget(bt)
            b_fmt_type = getattr(cont.region, "boss_encounter_type", "solo")
            b_fmt_label = {
                "solo": "Solo Titan",
                "escorts": "Boss + 2 Escorts",
                "twins": "Twin Bosses",
            }.get(b_fmt_type, "Solo Titan")
            tag_row = QHBoxLayout()
            tag_row.setSpacing(5)
            tag_row.addWidget(_make_stat_chip(b_fmt_label, "brass"))
            tag_row.addWidget(_make_stat_chip(f"Trait: {biome.boss_trait_name}", "danger"))
            if boss_wards_weakened:
                tag_row.addWidget(_make_stat_chip("✦ Wards Weakened", "brass"))
            tag_row.addStretch(1)
            bm.addLayout(tag_row)
            bdesc = QLabel(biome.boss_trait_desc)
            bdesc.setWordWrap(True)
            bdesc.setStyleSheet("color: #CBD5E1; font-size: 10.5px;")
            bm.addWidget(bdesc)
            bm.addStretch(1)
            bl.addLayout(bm, 1)
            self._decision_layout.addWidget(bcard)

        # 2. Action Prompt Banner
        prompt = QFrame()
        prompt.setProperty("class", "gameCard")
        pl = QHBoxLayout(prompt)
        pl.setContentsMargins(10, 6, 10, 6)
        pl.setSpacing(8)
        if pending_modal_kind == "relic_crate":
            pt = QLabel("◈ Sealed Relic Crate ready to unseal")
            pt.setStyleSheet("color: #56D4E0; font-weight: 700; font-size: 11px;")
            pl.addWidget(pt, 1)
            reopen_b = QPushButton("Open Crate")
            reopen_b.setObjectName("shopBuyBtn")
            reopen_b.clicked.connect(lambda _c=False: self._open_pending_relic_crate())
            pl.addWidget(reopen_b)
        elif pending_modal_kind == "relic_swap":
            pt = QLabel(f"⚒ Pack Full ({MAX_EXPEDITION_RELICS}/{MAX_EXPEDITION_RELICS}) — Relic Swap pending")
            pt.setStyleSheet("color: #F6C85F; font-weight: 700; font-size: 11px;")
            pl.addWidget(pt, 1)
            reopen_b = QPushButton("Open Swap")
            reopen_b.setObjectName("shopBuyBtn")
            reopen_b.clicked.connect(lambda _c=False: self._open_pending_relic_swap())
            pl.addWidget(reopen_b)
        elif st.banked_turns > 0:
            pt = QLabel(f"⚔ {st.banked_turns} Turn(s) Ready — Click a Glowing Node on the Map to Ascend")
            pt.setStyleSheet("color: #FFE8A3; font-weight: 700; font-size: 11.5px;")
            pt.setWordWrap(True)
            pl.addWidget(pt, 1)
        else:
            rem = max(0, st.current_turn_target - st.cards_toward_next_turn)
            pt = QLabel(f"Review {rem} more card(s) to bank your next Expedition Turn")
            pt.setStyleSheet("color: #94A3B8; font-weight: 600; font-size: 11.5px;")
            pt.setWordWrap(True)
            pl.addWidget(pt, 1)
        self._decision_layout.addWidget(prompt)

        # 3. Clickable Active 3-Hero Squad Card (live HP / ATK / DEF / CRIT + click to jump to Citadel)
        sq_hdr = QHBoxLayout()
        sq_hdr.setSpacing(6)
        sq_lbl = QLabel("ACTIVE SQUAD")
        sq_lbl.setStyleSheet("font-weight: 800; font-size: 11px; color: #E2E8F0; letter-spacing: 0.4px; margin-top: 2px;")
        sq_hdr.addWidget(sq_lbl)
        sq_hdr.addWidget(_make_pill(f"Power: {int(compute_party_combat_rating(st))}", "#F6C85F", "#2C2412"))
        sq_hdr.addStretch(1)
        sq_hint = QLabel("Click hero to upgrade →")
        sq_hint.setStyleSheet("font-size: 10px; color: #64748B; font-weight: 600;")
        sq_hdr.addWidget(sq_hint)
        self._decision_layout.addLayout(sq_hdr)

        for cid in st.citadel.active_party[:3]:
            if cid not in GUILD_CLASSES:
                continue
            hstats = compute_hero_combat_stats(st, cid)
            max_hp = max(1, int(hstats["max_hp"]))
            cur_hp = max(0, min(max_hp, int(cont.hero_hp.get(cid, max_hp)) if cont else max_hp))
            hp_ratio = cur_hp / float(max_hp)
            hp_col = "#6BBF7A" if hp_ratio >= 0.65 else ("#F6C85F" if hp_ratio >= 0.35 else "#E06C75")
            crit_pct = int(round(float(hstats["crit"]) * 100))
            dodge_pct = int(round(float(hstats["dodge"]) * 100))
            has_ultra = bool(hstats["has_weapon"] or hstats["awakened"])
            hborder = RARITY_COLORS["ultra_mythic"] if has_ultra else "#3B4A68"

            hcard = _ClickableCard(on_click=lambda c=cid: self._jump_to_citadel_hero(c))
            hcard.setStyleSheet(
                "QFrame { background-color: #141A26; border: 1px solid #2A354D; border-radius: 8px; } "
                "QFrame:hover { background-color: #1B2435; border-color: #D4A853; }"
            )
            badge_bits: list[str] = [f"Rank {hstats['rank']} • {hstats['role']}"]
            if hstats["awakened"]:
                badge_bits.append("🔥 Awakened Skill")
            if hstats["has_weapon"]:
                badge_bits.append("🔥 Ultra-Mythic Weapon")
            hcard.setToolTip(
                build_rich_tooltip_html(
                    hstats["name"],
                    subtitle=" • ".join(badge_bits),
                    bullets=[
                        (f"HP {cur_hp}/{max_hp}", f"({int(round(hp_ratio * 100))}%)"),
                        (f"ATK {hstats['atk']} • DEF {hstats['defense']}", f"• CRIT {crit_pct}% • DODGE {dodge_pct}%"),
                    ],
                    description=f"{hstats['skill_name']}: {hstats['skill_desc']}",
                    footer="Click to inspect, promote, or swap this Hero in Citadel & Guild.",
                    accent_hex=RARITY_COLORS["ultra_mythic"] if has_ultra else "#F6C85F",
                    width_px=285,
                )
            )

            hl = QHBoxLayout(hcard)
            hl.setContentsMargins(8, 5, 8, 5)
            hl.setSpacing(8)

            h_pic = QLabel()
            h_pic.setStyleSheet("border: none; background: transparent;")
            h_pic.setPixmap(load_pixmap("heroes", cid, 36, 36, border_radius=7, border_hex=hborder))
            hl.addWidget(h_pic)

            h_mid = QVBoxLayout()
            h_mid.setSpacing(3)

            htop = QHBoxLayout()
            htop.setSpacing(5)
            hnm = QLabel(str(hstats["name"]))
            hnm.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #F8FAFC; border: none; background: transparent;")
            htop.addWidget(hnm)
            htop.addWidget(_make_pill(f"R{hstats['rank']}", "#CBD5E1", "#1E2636"))
            hrole = QLabel(str(hstats["role"]))
            hrole.setStyleSheet("font-size: 10px; font-weight: 600; color: #94A3B8; border: none; background: transparent;")
            htop.addWidget(hrole)
            if has_ultra:
                htop.addWidget(_make_pill("🔥", RARITY_COLORS["ultra_mythic"], "#2A1414"))
            htop.addStretch(1)
            h_mid.addLayout(htop)

            hbot = QHBoxLayout()
            hbot.setSpacing(6)
            hbar = QProgressBar()
            hbar.setFixedHeight(7)
            hbar.setTextVisible(False)
            hbar.setMaximum(max_hp)
            hbar.setValue(cur_hp)
            hbar.setStyleSheet(
                "QProgressBar { background: #0E131D; border: 1px solid #2A354D; border-radius: 3px; } "
                f"QProgressBar::chunk {{ background: {hp_col}; border-radius: 2px; }}"
            )
            hbot.addWidget(hbar, 1)
            hptxt = QLabel(f"{cur_hp}/{max_hp}")
            hptxt.setStyleSheet(
                f"font-size: 10px; font-weight: 700; color: {hp_col}; border: none; background: transparent;"
            )
            hbot.addWidget(hptxt)
            h_mid.addLayout(hbot)
            hl.addLayout(h_mid, 1)

            h_stats_col = QVBoxLayout()
            h_stats_col.setSpacing(1)
            s1 = QLabel(f"ATK {hstats['atk']}  •  DEF {hstats['defense']}")
            s1.setAlignment(Qt.AlignmentFlag.AlignRight)
            s1.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #E2E8F0; border: none; background: transparent;")
            s2_txt = f"CRIT {crit_pct}%" + (f"  •  DDG {dodge_pct}%" if dodge_pct > 0 else "")
            s2 = QLabel(s2_txt)
            s2.setAlignment(Qt.AlignmentFlag.AlignRight)
            s2.setStyleSheet("font-size: 9.5px; font-weight: 600; color: #94A3B8; border: none; background: transparent;")
            h_stats_col.addWidget(s1)
            h_stats_col.addWidget(s2)
            hl.addLayout(h_stats_col)

            self._decision_layout.addWidget(hcard)

        # 4. Combined Expedition Modifiers Totals Strip (Relics + Region Blessings + Active War Tonics)
        buff_chips = summarize_expedition_relic_buffs(st)
        mh_row = QHBoxLayout()
        mh_row.setSpacing(6)
        mh = QLabel("EXPEDITION MODIFIERS")
        mh.setStyleSheet("font-weight: 800; font-size: 11px; color: #E2E8F0; letter-spacing: 0.4px; margin-top: 2px;")
        mh.setToolTip(
            build_rich_tooltip_html(
                "Expedition Modifiers",
                subtitle="COMBINED LIVE BONUSES",
                description="Aggregated totals from your equipped Relics (under the Map), active Region Blessings, and next-battle War Tonics.",
                accent_hex="#D4A853",
            )
        )
        mh_row.addWidget(mh)
        mh_row.addStretch(1)
        mh_row.addWidget(_make_stat_chip(f"🎲 Free Rerolls: {st.free_shop_rerolls}", "brass" if st.free_shop_rerolls > 0 else "neutral"))
        self._decision_layout.addLayout(mh_row)

        if buff_chips:
            buff_box = QFrame()
            buff_box.setProperty("class", "gameCard")
            bg_grid = QGridLayout(buff_box)
            bg_grid.setContentsMargins(7, 5, 7, 5)
            bg_grid.setSpacing(4)
            for idx, (btxt, _bcol) in enumerate(buff_chips):
                bg_grid.addWidget(_make_stat_chip(btxt, "neutral"), idx // 4, idx % 4)
            self._decision_layout.addWidget(buff_box)
        else:
            empty_m = QLabel("No active modifiers yet — visit Outposts, Shrines & Bosses to power up this run.")
            empty_m.setWordWrap(True)
            empty_m.setStyleSheet("color: #64748B; font-size: 10.5px;")
            self._decision_layout.addWidget(empty_m)

        self._decision_layout.addStretch(1)

        # 5. Compact 1-Row Expedition Progress Bar (5-Region Trail Pips + Nodes Cleared + Continents Conquered)
        if cont is not None:
            prog_bar = QFrame()
            prog_bar.setStyleSheet(
                "QFrame { background-color: #141A26; border: 1px solid #2A354D; border-radius: 7px; }"
            )
            pbl = QHBoxLayout(prog_bar)
            pbl.setContentsMargins(9, 5, 9, 5)
            pbl.setSpacing(5)

            c_lbl = QLabel(f"C{cont.number} Trail:")
            c_lbl.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8; border: none;")
            pbl.addWidget(c_lbl)

            total_regs = max(1, int(cont.total_regions))
            for r_i in range(total_regs):
                if r_i < cont.region_index:
                    p_txt, p_fg, p_bg = f"✓ R{r_i + 1}", "#6BBF7A", "#10291D"
                elif r_i == cont.region_index:
                    p_txt, p_fg, p_bg = f"R{r_i + 1}", "#F6C85F", "#2D2414"
                else:
                    p_txt, p_fg, p_bg = f"R{r_i + 1}", "#64748B", "#101520"
                pip = QLabel(p_txt)
                pip.setStyleSheet(
                    f"color: {p_fg}; background: {p_bg}; border: 1px solid {p_fg}; "
                    "border-radius: 4px; padding: 1px 5px; font-size: 9px; font-weight: 800;"
                )
                pbl.addWidget(pip)

            pbl.addStretch(1)
            cleared_n = sum(1 for nd in cont.region.nodes.values() if nd.cleared and nd.kind != "start")
            total_n = max(1, sum(1 for nd in cont.region.nodes.values() if nd.kind != "start"))
            meta = QLabel(f"Cleared {cleared_n}/{total_n}  •  Continents: {len(st.monuments)}")
            meta.setStyleSheet("font-size: 10px; font-weight: 700; color: #94A3B8; border: none;")
            pbl.addWidget(meta)
            self._decision_layout.addWidget(prog_bar)

    def _select_carry_relic(self, relic_id: str) -> None:
        self._selected_carry_relic_id = relic_id
        self._render_decision_panel()

    def _render_outpost_fullscreen(self, offer: dict[str, Any]) -> None:
        """Full-width, zero-scroll 3-Column Outpost Bazaar covering the window cleanly while shopping."""
        st = self._state
        cont = st.continent
        items = list(offer.get("items", []))
        purchases_used = int(offer.get("purchases_used", 0))
        max_purchases = int(offer.get("max_purchases", MAX_OUTPOST_PURCHASES))
        purchases_left = max(0, max_purchases - purchases_used)
        at_purchase_cap = purchases_left <= 0
        pack_full = cont is not None and len(cont.expedition_relics) >= MAX_EXPEDITION_RELICS

        outer = OutpostStageBackdrop()
        self._active_node_stage = outer
        root = QVBoxLayout(outer)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        # 1. Top Bazaar Header + Live Wallet + Purchase Budget (translucent glass so campfire & awnings shine!)
        hdr = QFrame()
        hdr.setStyleSheet(
            "QFrame { background-color: rgba(16, 22, 34, 194); border: 1.5px solid #F6C85F; border-radius: 11px; }"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 9, 14, 9)
        hl.setSpacing(12)

        em = QLabel()
        em.setStyleSheet("border: none; background: transparent;")
        em.setPixmap(load_pixmap("emblems", "node_outpost", 48, 48, border_radius=9, border_hex="#F6C85F"))
        hl.addWidget(em)

        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        tl = QLabel(str(offer.get("title", "Frontier Outpost")))
        tl.setStyleSheet("font-size: 16px; font-weight: 800; color: #F6C85F; border: none; background: transparent;")
        sl = QLabel(
            f"3 Mystery Offerings — buy up to {max_purchases} items total (Reroll refreshes all 3 slots) or rest by the fire."
        )
        sl.setStyleSheet("font-size: 11px; color: #CBD5E1; border: none; background: transparent;")
        tcol.addWidget(tl)
        tcol.addWidget(sl)
        hl.addLayout(tcol, 1)

        # Live Wallet + Purchase Counter on the right
        wallet = QHBoxLayout()
        wallet.setSpacing(6)
        wallet.addWidget(_make_pill(f"🪙 {int(st.resources.gold):,} Gold", "#F6C85F", "#2D2414"))
        wallet.addWidget(_make_pill(f"🔥 {int(st.resources.grit):,} Grit", "#E06C75"))
        wallet.addWidget(_make_pill(f"✦ {int(st.resources.insight):,} Insight", "#56D4E0"))
        wallet.addWidget(_make_pill(f"◈ {int(st.resources.salvage):,} Salvage", "#C084FC"))
        p_col = "#6BBF7A" if purchases_left >= 2 else ("#F6C85F" if purchases_left == 1 else "#94A3B8")
        wallet.addWidget(_make_pill(f"Purchases Left: {purchases_left}/{max_purchases}", p_col, "#13221A" if purchases_left >= 2 else "#2A2212"))
        hl.addLayout(wallet)
        root.addWidget(hdr)

        # 2. Framed 3-Column Mystery Shelf nestled cleanly below the painted Campfire & Bazaar Awnings!
        shelf = QHBoxLayout()
        shelf.setSpacing(16)
        shelf.addStretch(1)
        outpost_btns: list[QPushButton] = []
        action_busy = [False]

        # Calm neutral-slate category headers so the item's true rarity color owns the card
        badge_meta = {
            "relic": ("◈ RELIC • THIS CONTINENT", "#94A3B8", "#121824"),
            "tonic": ("⚗ WAR TONIC • NEXT BATTLE ONLY", "#94A3B8", "#121824"),
            "blessing": ("✦ BLESSING • THIS REGION ONLY", "#94A3B8", "#121824"),
            "caravan": ("📦 CARAVAN • INSTANT RESOURCE", "#94A3B8", "#121824"),
            "forgemaster": ("⚒ FORGEMASTER • THIS CONTINENT", "#94A3B8", "#121824"),
            "banish": ("🚫 BANISH SEAL • END OF CONTINENT", "#94A3B8", "#121824"),
        }

        deal_tok = f"outpost:{offer.get('node_id')}:{st.total_turns_resolved}:{int(offer.get('reroll_count', 0))}"
        should_deal = self._outpost_deal_token != deal_tok
        if should_deal:
            self._outpost_deal_token = deal_tok
        self._outpost_deal_covers = []

        def _skip_all_deals() -> None:
            for cov in list(self._outpost_deal_covers):
                try:
                    cov.skip_now()
                except Exception:
                    pass
            self._outpost_deal_covers.clear()

        for idx, item in enumerate(items[:3]):
            stype = str(item.get("slot_type", "relic"))
            bought = bool(item.get("bought", False))
            price = int(item.get("price_gold", 0))
            cat_txt, cat_col, cat_bg = badge_meta.get(stype, ("OFFERING", "#94A3B8", "#121824"))

            if stype == "relic":
                rid = str(item["relic_id"])
                rdef = RELICS[rid]
                rarity = rdef.rarity
                rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
                tier = int(st.citadel.forged_relic_levels.get(rid, 0))
                discovered = set(st.citadel.discovered_relics) | (set(cont.expedition_relics) if cont else set())
                is_new_bp = rid not in discovered
                is_eq = cont is not None and rid in cont.expedition_relics
                name = rdef.name
                desc = rdef.description
                tags = [t for t, _ in format_relic_live_tags(rid, tier)[:3]]
                extra_badge = (f"Forge Lv {tier}", "#CBD5E1") if tier > 0 else (("NEW BP", "#94A3B8") if is_new_bp else None)
                pix = load_pixmap("relics", rid, 76, 76, border_radius=10, border_hex="#475569" if bought else rcol)
                tip_html = _build_relic_tooltip_html(rid, tier, is_equipped=is_eq, is_new_bp=is_new_bp)
                already_active = False
                target_missing = False
                replace_warn = ""
                if bought:
                    btn_lbl, can_buy = "✓ Bought", False
                elif at_purchase_cap:
                    btn_lbl, can_buy = f"Limit ({max_purchases}/{max_purchases})", False
                elif pack_full:
                    btn_lbl, can_buy = f"Swap — {price}G", st.resources.gold + 1e-6 >= price
                else:
                    btn_lbl, can_buy = f"Buy — {price}G", st.resources.gold + 1e-6 >= price
                on_buy = lambda i=idx, r=rid, p=price: self._acquire_relic_choice(
                    "buy_slot", r, f"Outpost Purchase ({p}G)", action_target=str(i)
                )
            else:
                rarity = str(item.get("rarity", "common"))
                rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
                name = str(item.get("name", "Frontier Offering"))
                desc = str(item.get("description", ""))
                tags = [str(t) for t in item.get("stat_tags", [])[:3]]
                extra_badge = None
                bdr_hex = "#475569" if bought else rcol
                if stype == "forgemaster":
                    pid = str(item.get("polish_id", "field_whetstone"))
                    pix = load_pixmap("polishes", pid, 76, 76, border_radius=10, border_hex=bdr_hex)
                elif stype == "caravan":
                    tid = str(item.get("trade_id", "grit_crate"))
                    pix = load_pixmap("caravan", tid, 76, 76, border_radius=10, border_hex=bdr_hex)
                elif stype == "tonic":
                    eid = str(item.get("effect_id", "ironbark_draught"))
                    pix = load_pixmap("tonics", eid, 76, 76, border_radius=10, border_hex=bdr_hex)
                elif stype == "banish":
                    pix = load_pixmap("items", "wheel_banish_seal", 76, 76, border_radius=10, border_hex=bdr_hex)
                else:
                    eid = str(item.get("effect_id", "marching_rations"))
                    pix = load_pixmap("blessings", eid, 76, 76, border_radius=10, border_hex=bdr_hex)

                tip_html = build_rich_tooltip_html(
                    name,
                    subtitle=f"{rarity.title()} • {cat_txt}",
                    bullets=[(t, "") for t in tags],
                    description=desc,
                    footer=f"Price: {price} Gold" if not bought else "Already purchased at this Outpost.",
                    accent_hex=rcol,
                    width_px=275,
                )
                already_active = False
                target_missing = False
                replace_warn = ""
                effect_belt_full = False
                if cont is not None:
                    if stype == "tonic":
                        eid = str(item.get("effect_id", ""))
                        already_active = eid in cont.active_tonics
                        if not already_active and len(cont.active_tonics) >= MAX_ACTIVE_TONICS:
                            effect_belt_full = True
                            replace_warn = f"Belt Full ({MAX_ACTIVE_TONICS}/{MAX_ACTIVE_TONICS}) — choose slot to swap"
                    elif stype == "blessing":
                        eid = str(item.get("effect_id", ""))
                        already_active = eid in cont.active_region_blessings
                        if not already_active and len(cont.active_region_blessings) >= MAX_ACTIVE_REGION_BLESSINGS:
                            effect_belt_full = True
                            replace_warn = f"Blessings Full ({MAX_ACTIVE_REGION_BLESSINGS}/{MAX_ACTIVE_REGION_BLESSINGS}) — choose slot to swap"
                    elif stype == "forgemaster":
                        eq_set = set(cont.expedition_relics)
                        if item.get("target_all"):
                            target_missing = len(eq_set) == 0
                        else:
                            target_missing = not any(str(r) in eq_set for r in item.get("target_relic_ids", []))
                    elif stype == "banish":
                        already_active = int(getattr(cont, "wheel_banishes", 0)) >= MAX_WHEEL_BANISHES

                if bought:
                    btn_lbl, can_buy = "✓ Bought", False
                elif at_purchase_cap:
                    btn_lbl, can_buy = f"Limit ({max_purchases}/{max_purchases})", False
                elif already_active:
                    btn_lbl = f"✓ Max ({MAX_WHEEL_BANISHES}/{MAX_WHEEL_BANISHES})" if stype == "banish" else "✓ Already Active"
                    can_buy = False
                elif target_missing:
                    btn_lbl, can_buy = "Target Unowned", False
                elif effect_belt_full:
                    btn_lbl, can_buy = f"Swap — {price}G", st.resources.gold + 1e-6 >= price
                else:
                    btn_lbl, can_buy = f"Buy — {price}G", st.resources.gold + 1e-6 >= price

                if stype in ("tonic", "blessing"):
                    eid_val = str(item.get("effect_id", ""))
                    on_buy = lambda i=idx, st_=stype, e=eid_val, p=price: self._acquire_effect_choice(
                        f"buy_slot:{i}",
                        st_,
                        e,
                        source_label=f"Outpost Purchase ({p}G)",
                        allow_convert=False,
                        allow_cancel=True,
                    )
                else:
                    on_buy = lambda i=idx: self._on_node_action(f"buy_slot:{i}")

            is_mythic_card = (rarity == "mythic") and (not bought)
            card: QFrame
            if is_mythic_card:
                card = _ParticleAuraFrame("mythic", active=True, radius=11)
                card.setStyleSheet(
                    "QFrame { background: rgba(28, 19, 44, 212); border: 1.8px solid #C084FC; border-radius: 11px; }"
                )
            else:
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background: {'rgba(15, 19, 28, 185)' if bought else 'rgba(18, 24, 38, 202)'}; "
                    f"border: 1.5px solid {'#2A3346' if bought else rcol}; border-radius: 11px; }}"
                )
            card.setFixedWidth(282)
            card.setMaximumHeight(346)
            card.setToolTip(tip_html)
            norm_x = -1.0 if idx == 0 else (1.0 if idx >= 2 else 0.0)
            install_hover_tracker(
                card,
                on_enter=lambda nx=norm_x, hx=rcol, b_flag=bought: outer.set_hover_focus(nx, None if b_flag else hx),
                on_leave=lambda: outer.set_hover_focus(0.0, None),
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(13, 10, 13, 10)
            cl.setSpacing(6)

            # Calm neutral-slate Category + Duration pill (never clashes with rarity!)
            cat_pill = QLabel(cat_txt)
            cat_pill.setStyleSheet(
                f"color: {'#64748B' if bought else cat_col}; background: {cat_bg}; "
                "border: 1px solid #2A354D; border-radius: 5px; padding: 2px 7px; font-size: 9.5px; font-weight: 800;"
            )
            cl.addWidget(cat_pill, alignment=Qt.AlignmentFlag.AlignCenter)

            # Centered Artwork
            art_lbl = QLabel()
            art_lbl.setStyleSheet("border: none; background: transparent;")
            art_lbl.setPixmap(pix)
            cl.addWidget(art_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

            # Title + Rarity Row (single unified rarity color owns the card!)
            nm_lbl = QLabel(name)
            nm_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            nm_lbl.setWordWrap(True)
            nm_lbl.setStyleSheet(
                f"font-size: 14px; font-weight: 800; color: {'#64748B' if bought else rcol}; border: none; background: transparent;"
            )
            cl.addWidget(nm_lbl)

            rar_row = QHBoxLayout()
            rar_row.setSpacing(5)
            rar_row.addStretch(1)
            rar_row.addWidget(_make_pill(rarity.upper(), "#64748B" if bought else rcol))
            if extra_badge is not None and not bought:
                eb = QLabel(extra_badge[0])
                eb.setStyleSheet(
                    f"color: {extra_badge[1]}; background: #141A26; border: 1px solid #3A4966; "
                    "border-radius: 5px; padding: 2px 6px; font-size: 9.5px; font-weight: 700;"
                )
                rar_row.addWidget(eb)
            rar_row.addStretch(1)
            cl.addLayout(rar_row)

            # Clean Neutral Stat Pills Row (easy on the eyes!)
            trow = QHBoxLayout()
            trow.setSpacing(5)
            trow.addStretch(1)
            for t_txt in tags:
                st_p = QLabel(t_txt)
                st_p.setStyleSheet(
                    f"color: {'#64748B' if bought else '#E2E8F0'}; background: #111622; "
                    "border: 1px solid #2E3A52; border-radius: 5px; padding: 2px 6px; font-size: 10px; font-weight: 700;"
                )
                trow.addWidget(st_p)
            trow.addStretch(1)
            cl.addLayout(trow)

            # Clean Description
            dlbl = QLabel(desc)
            dlbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dlbl.setWordWrap(True)
            dlbl.setStyleSheet(
                f"font-size: 10.5px; color: {'#64748B' if bought else '#94A3B8'}; border: none; background: transparent;"
            )
            cl.addWidget(dlbl)

            if replace_warn and not bought:
                wl = QLabel(replace_warn)
                wl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                wl.setWordWrap(True)
                wl.setStyleSheet("font-size: 10px; font-weight: 700; color: #F6C85F; border: none; background: transparent;")
                cl.addWidget(wl)

            cl.addStretch(1)

            btn = QPushButton(btn_lbl)
            btn.setMinimumHeight(34)
            if not bought and not at_purchase_cap and not already_active and not target_missing:
                btn.setObjectName("shopBuyBtn")
            btn.setEnabled(can_buy)
            needs_swap_modal = ((stype == "relic") and pack_full) or (
                stype in ("tonic", "blessing")
                and cont is not None
                and (
                    (stype == "tonic" and len(cont.active_tonics) >= MAX_ACTIVE_TONICS)
                    or (stype == "blessing" and len(cont.active_region_blessings) >= MAX_ACTIVE_REGION_BLESSINGS)
                )
            )

            def _trigger_buy(
                _c: bool = False,
                cw: QFrame = card,
                hx: str = rcol,
                fn: Callable[[], None] = on_buy,
                direct_swap: bool = needs_swap_modal,
            ) -> None:
                if action_busy[0]:
                    return
                _skip_all_deals()
                if direct_swap:
                    fn()
                    return
                action_busy[0] = True
                for b_ in outpost_btns:
                    b_.setEnabled(False)
                outer.trigger_purchase(cw, hx, on_finished=fn)

            btn.clicked.connect(_trigger_buy)
            cl.addWidget(btn)
            outpost_btns.append(btn)

            shelf.addWidget(card)

            if should_deal and not bought:
                cov = _CardDealCover(card, delay_ms=idx * 140, rarity_hex=rcol, on_skip_all=_skip_all_deals)
                self._outpost_deal_covers.append(cov)

        shelf.addStretch(1)
        root.addStretch(2)
        root.addLayout(shelf)
        root.addStretch(1)

        # 3. Compact Live Loadout + Individual 3-Hero Party HP Strip (so Campfire Rest decisions are instant!)
        loadout = QFrame()
        loadout.setStyleSheet(
            "QFrame { background-color: rgba(16, 22, 34, 204); border: 1px solid #303D56; border-radius: 9px; }"
        )
        ll = QHBoxLayout(loadout)
        ll.setContentsMargins(10, 6, 10, 6)
        ll.setSpacing(8)

        relics = list(cont.expedition_relics) if cont else []
        temp_polishes = cont.temp_relic_polish if cont else {}
        pk_lbl = QLabel(f"🎒 {len(relics)}/{MAX_EXPEDITION_RELICS}:")
        pk_lbl.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #CBD5E1;")
        ll.addWidget(pk_lbl)
        if relics:
            for rid in relics:
                if rid not in RELICS:
                    continue
                rtier = int(st.citadel.forged_relic_levels.get(rid, 0))
                rpol = int(temp_polishes.get(rid, 0))
                rcol = RARITY_COLORS.get(RELICS[rid].rarity, "#CBD5E1")
                tip_r = _build_relic_tooltip_html(rid, rtier, temp_polish=rpol, is_equipped=True, compact_footer=True)
                rc_chip = QFrame()
                rc_chip.setStyleSheet(f"QFrame {{ background: #101520; border: 1px solid {rcol}; border-radius: 5px; }}")
                rc_chip.setToolTip(tip_r)
                rcl = QHBoxLayout(rc_chip)
                rcl.setContentsMargins(2, 2, 3 if rpol > 0 else 2, 2)
                rcl.setSpacing(2)
                ric = QLabel()
                ric.setStyleSheet("border: none;")
                ric.setPixmap(load_pixmap("relics", rid, 24, 24, border_radius=4))
                ric.setToolTip(tip_r)
                rcl.addWidget(ric)
                if rpol > 0:
                    pp = QLabel(f"+{rpol}")
                    pp.setStyleSheet(
                        "color: #F8FAFC; background: #26344D; border-radius: 3px; "
                        "padding: 0px 3px; font-size: 8.5px; font-weight: 800; border: none;"
                    )
                    pp.setToolTip(tip_r)
                    rcl.addWidget(pp)
                ll.addWidget(rc_chip)
        else:
            none_r = QLabel("Empty")
            none_r.setStyleSheet("font-size: 10px; color: #64748B;")
            ll.addWidget(none_r)

        ll.addSpacing(4)
        t_list = list(cont.active_tonics) if cont else []
        b_list = list(cont.active_region_blessings) if cont else []
        t_pill = _make_pill(f"⚗ {len(t_list)}/{MAX_ACTIVE_TONICS}", "#94A3B8", "#121824")
        t_pill.setToolTip(
            build_rich_tooltip_html(
                f"Active War Tonics ({len(t_list)}/{MAX_ACTIVE_TONICS})",
                subtitle="CONSUMED AFTER NEXT BATTLE",
                bullets=[(WAR_TONICS[t].name, f"— {WAR_TONICS[t].description}") for t in t_list if t in WAR_TONICS],
                description="" if t_list else "No War Tonics equipped for your next fight.",
                accent_hex="#56D4E0",
            )
        )
        ll.addWidget(t_pill)

        b_pill = _make_pill(f"✦ {len(b_list)}/{MAX_ACTIVE_REGION_BLESSINGS}", "#94A3B8", "#121824")
        b_pill.setToolTip(
            build_rich_tooltip_html(
                f"Active Region Blessings ({len(b_list)}/{MAX_ACTIVE_REGION_BLESSINGS})",
                subtitle="ACTIVE UNTIL REGION ENDS",
                bullets=[(REGION_BLESSINGS[b].name, f"— {REGION_BLESSINGS[b].description}") for b in b_list if b in REGION_BLESSINGS],
                description="" if b_list else "No Region Blessings active right now.",
                accent_hex="#6BBF7A",
            )
        )
        ll.addWidget(b_pill)

        wb_cnt = int(getattr(cont, "wheel_banishes", 0)) if cont else 0
        wb_pill = _make_pill(f"🚫 {wb_cnt}/{MAX_WHEEL_BANISHES}", "#E06C75" if wb_cnt > 0 else "#94A3B8", "#2B1722" if wb_cnt > 0 else "#121824")
        wb_pill.setToolTip(
            build_rich_tooltip_html(
                f"Wheel Banish Seals ({wb_cnt}/{MAX_WHEEL_BANISHES})",
                subtitle="END-OF-CONTINENT CARRY WHEEL",
                bullets=[
                    ("Before Spinning:", "Cross out unwanted Relics from the Carry Wheel"),
                    ("Unused Refund:", f"+{WHEEL_BANISH_REFUND_INSIGHT} Insight & +{WHEEL_BANISH_REFUND_SALVAGE} Salvage per seal"),
                ],
                footer="Stops appearing in Outposts once you hold 2/2.",
                accent_hex="#E06C75",
            )
        )
        ll.addWidget(wb_pill)
        ll.addStretch(1)

        # Individual 3-Hero Live Party Health Strip (portraits + color-coded HP bars + numbers)
        if cont is not None:
            hp_hdr = QLabel("♥ Squad:")
            hp_hdr.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #CBD5E1;")
            ll.addWidget(hp_hdr)
            for cid in st.citadel.active_party[:3]:
                if cid not in GUILD_CLASSES:
                    continue
                hs = compute_hero_combat_stats(st, cid)
                mhp = max(1, int(hs["max_hp"]))
                chp = max(0, min(mhp, int(cont.hero_hp.get(cid, mhp))))
                pct = chp / float(mhp)
                hcol = "#6BBF7A" if pct >= 0.65 else ("#F6C85F" if pct >= 0.35 else "#E06C75")

                hslot = QFrame()
                hslot.setStyleSheet(
                    f"QFrame {{ background: #101520; border: 1px solid {hcol}; border-radius: 6px; }}"
                )
                hslot.setToolTip(
                    build_rich_tooltip_html(
                        hs["name"],
                        subtitle=f"Rank {hs['rank']} • {hs['role']}",
                        bullets=[
                            (f"HP {chp}/{mhp}", f"({int(round(pct * 100))}%)"),
                            (f"ATK {hs['atk']} • DEF {hs['defense']}", f"• CRIT {int(round(hs['crit'] * 100))}%"),
                        ],
                        description=f"{hs['skill_name']}: {hs['skill_desc']}",
                        accent_hex=hcol,
                    )
                )
                hsl = QHBoxLayout(hslot)
                hsl.setContentsMargins(4, 2, 6, 2)
                hsl.setSpacing(5)

                hpix = QLabel()
                hpix.setStyleSheet("border: none;")
                hpix.setPixmap(load_pixmap("heroes", cid, 24, 24, border_radius=4))
                hsl.addWidget(hpix)

                hcol_lay = QVBoxLayout()
                hcol_lay.setSpacing(1)
                htxt = QLabel(f"{chp}/{mhp}")
                htxt.setStyleSheet(f"font-size: 9.5px; font-weight: 800; color: {hcol}; border: none;")
                hcol_lay.addWidget(htxt)
                hbar = QProgressBar()
                hbar.setFixedSize(48, 5)
                hbar.setTextVisible(False)
                hbar.setMaximum(mhp)
                hbar.setValue(chp)
                hbar.setStyleSheet(
                    "QProgressBar { background: #0B0F17; border: none; border-radius: 2px; } "
                    f"QProgressBar::chunk {{ background: {hcol}; border-radius: 2px; }}"
                )
                hcol_lay.addWidget(hbar)
                hsl.addLayout(hcol_lay)
                ll.addWidget(hslot)
        root.addWidget(loadout)

        # 4. Bottom Action Bar (Campfire Rest + Reroll All 3 + Depart Outpost)
        bar = QHBoxLayout()
        bar.setSpacing(10)

        rest_cost = int(offer.get("rest_cost", 35))
        rest_pct = int(offer.get("rest_heal_pct", 38))
        rested = bool(offer.get("rested", False))
        needs_heal = cont is not None and cont.party_hp < cont.party_max_hp
        rest_btn = QPushButton(
            "✓ Rested by Fire" if rested else f"🔥 Campfire Rest (+{rest_pct}% Squad HP) — {rest_cost}G"
        )
        rest_btn.setMinimumHeight(40)
        rest_btn.setEnabled((not rested) and needs_heal and st.resources.gold + 1e-6 >= rest_cost)

        def _trigger_rest(_c: bool = False) -> None:
            if action_busy[0]:
                return
            action_busy[0] = True
            _skip_all_deals()
            for b_ in outpost_btns:
                b_.setEnabled(False)
            outer.trigger_rest(loadout, on_finished=lambda: self._on_node_action("rest"))

        rest_btn.clicked.connect(_trigger_rest)
        outpost_btns.append(rest_btn)
        bar.addWidget(rest_btn, 2)

        if at_purchase_cap:
            rr_btn = QPushButton(f"✓ Purchase Limit ({max_purchases}/{max_purchases})")
            rr_btn.setEnabled(False)
            rr_btn.setToolTip(
                _wrap_tooltip_html(f"All {max_purchases} purchases at this Outpost have been used.", 240)
            )
        elif st.free_shop_rerolls > 0:
            rr_btn = QPushButton(f"🎲 Free Reroll All 3 ({st.free_shop_rerolls})")
            rr_btn.setEnabled(True)
            rr_btn.setToolTip(
                _wrap_tooltip_html(
                    f"Refreshes ALL 3 Mystery Slots (including bought slots). Purchases left: {purchases_left}/{max_purchases}.",
                    255,
                )
            )
        else:
            rc = int(offer.get("reroll_cost", 25))
            rr_btn = QPushButton(f"🎲 Reroll All 3 ({rc}G)")
            rr_btn.setEnabled(st.resources.gold + 1e-6 >= rc)
            rr_btn.setToolTip(
                _wrap_tooltip_html(
                    f"Refreshes ALL 3 Mystery Slots (including bought slots). Cost rises each reroll. Purchases left: {purchases_left}/{max_purchases}.",
                    255,
                )
            )
        rr_btn.setMinimumHeight(40)

        def _trigger_reroll(_c: bool = False) -> None:
            if action_busy[0]:
                return
            action_busy[0] = True
            _skip_all_deals()
            for b_ in outpost_btns:
                b_.setEnabled(False)
            outer.trigger_reroll(on_finished=lambda: self._on_node_action("reroll"))

        rr_btn.clicked.connect(_trigger_reroll)
        outpost_btns.append(rr_btn)
        bar.addWidget(rr_btn, 2)

        leave_btn = QPushButton("Depart Outpost →")
        leave_btn.setObjectName("primaryBtn")
        leave_btn.setMinimumHeight(40)
        leave_btn.clicked.connect(lambda _c=False: self._on_node_action("leave"))
        outpost_btns.append(leave_btn)
        bar.addWidget(leave_btn, 2)

        root.addLayout(bar)
        self._battle_stage_layout.addWidget(outer, 1)

    def _build_fullscreen_loadout_hp_bar(self) -> QFrame:
        """Shared compact Loadout + Individual 3-Hero Live HP bar for Outpost, Shrine, and Convoy full-screen stages."""
        st = self._state
        cont = st.continent
        loadout = QFrame()
        loadout.setProperty("class", "gameCard")
        ll = QHBoxLayout(loadout)
        ll.setContentsMargins(10, 6, 10, 6)
        ll.setSpacing(8)

        relics = list(cont.expedition_relics) if cont else []
        temp_polishes = cont.temp_relic_polish if cont else {}
        pk_lbl = QLabel(f"🎒 {len(relics)}/{MAX_EXPEDITION_RELICS}:")
        pk_lbl.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #CBD5E1;")
        ll.addWidget(pk_lbl)
        if relics:
            for rid in relics:
                if rid not in RELICS:
                    continue
                rtier = int(st.citadel.forged_relic_levels.get(rid, 0))
                rpol = int(temp_polishes.get(rid, 0))
                rcol = RARITY_COLORS.get(RELICS[rid].rarity, "#CBD5E1")
                tip_r = _build_relic_tooltip_html(rid, rtier, temp_polish=rpol, is_equipped=True, compact_footer=True)
                rc_chip = QFrame()
                rc_chip.setStyleSheet(f"QFrame {{ background: #101520; border: 1px solid {rcol}; border-radius: 5px; }}")
                rc_chip.setToolTip(tip_r)
                rcl = QHBoxLayout(rc_chip)
                rcl.setContentsMargins(2, 2, 3 if rpol > 0 else 2, 2)
                rcl.setSpacing(2)
                ric = QLabel()
                ric.setStyleSheet("border: none;")
                ric.setPixmap(load_pixmap("relics", rid, 24, 24, border_radius=4))
                ric.setToolTip(tip_r)
                rcl.addWidget(ric)
                if rpol > 0:
                    pp = QLabel(f"+{rpol}")
                    pp.setStyleSheet(
                        "color: #F8FAFC; background: #26344D; border-radius: 3px; "
                        "padding: 0px 3px; font-size: 8.5px; font-weight: 800; border: none;"
                    )
                    pp.setToolTip(tip_r)
                    rcl.addWidget(pp)
                ll.addWidget(rc_chip)
        else:
            none_r = QLabel("Empty")
            none_r.setStyleSheet("font-size: 10px; color: #64748B;")
            ll.addWidget(none_r)

        ll.addSpacing(4)
        t_list = list(cont.active_tonics) if cont else []
        b_list = list(cont.active_region_blessings) if cont else []
        t_pill = _make_pill(f"⚗ {len(t_list)}/{MAX_ACTIVE_TONICS}", "#94A3B8", "#121824")
        t_pill.setToolTip(
            build_rich_tooltip_html(
                f"Active War Tonics ({len(t_list)}/{MAX_ACTIVE_TONICS})",
                subtitle="CONSUMED AFTER NEXT BATTLE",
                bullets=[(WAR_TONICS[t].name, f"— {WAR_TONICS[t].description}") for t in t_list if t in WAR_TONICS],
                description="" if t_list else "No War Tonics equipped for your next fight.",
                accent_hex="#56D4E0",
            )
        )
        ll.addWidget(t_pill)

        b_pill = _make_pill(f"✦ {len(b_list)}/{MAX_ACTIVE_REGION_BLESSINGS}", "#94A3B8", "#121824")
        b_pill.setToolTip(
            build_rich_tooltip_html(
                f"Active Region Blessings ({len(b_list)}/{MAX_ACTIVE_REGION_BLESSINGS})",
                subtitle="ACTIVE UNTIL REGION ENDS",
                bullets=[(REGION_BLESSINGS[b].name, f"— {REGION_BLESSINGS[b].description}") for b in b_list if b in REGION_BLESSINGS],
                description="" if b_list else "No Region Blessings active right now.",
                accent_hex="#6BBF7A",
            )
        )
        ll.addWidget(b_pill)
        ll.addStretch(1)

        if cont is not None:
            hp_hdr = QLabel("♥ Squad:")
            hp_hdr.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #CBD5E1;")
            ll.addWidget(hp_hdr)
            for cid in st.citadel.active_party[:3]:
                if cid not in GUILD_CLASSES:
                    continue
                hs = compute_hero_combat_stats(st, cid)
                mhp = max(1, int(hs["max_hp"]))
                chp = max(0, min(mhp, int(cont.hero_hp.get(cid, mhp))))
                pct = chp / float(mhp)
                hcol = "#6BBF7A" if pct >= 0.65 else ("#F6C85F" if pct >= 0.35 else "#E06C75")

                hslot = QFrame()
                hslot.setStyleSheet(
                    f"QFrame {{ background: #101520; border: 1px solid {hcol}; border-radius: 6px; }}"
                )
                hslot.setToolTip(
                    build_rich_tooltip_html(
                        hs["name"],
                        subtitle=f"Rank {hs['rank']} • {hs['role']}",
                        bullets=[
                            (f"HP {chp}/{mhp}", f"({int(round(pct * 100))}%)"),
                            (f"ATK {hs['atk']} • DEF {hs['defense']}", f"• CRIT {int(round(hs['crit'] * 100))}%"),
                        ],
                        description=f"{hs['skill_name']}: {hs['skill_desc']}",
                        accent_hex=hcol,
                    )
                )
                hsl = QHBoxLayout(hslot)
                hsl.setContentsMargins(4, 2, 6, 2)
                hsl.setSpacing(5)
                hpix = QLabel()
                hpix.setStyleSheet("border: none;")
                hpix.setPixmap(load_pixmap("heroes", cid, 24, 24, border_radius=4))
                hsl.addWidget(hpix)
                hcol_lay = QVBoxLayout()
                hcol_lay.setSpacing(1)
                htxt = QLabel(f"{chp}/{mhp}")
                htxt.setStyleSheet(f"font-size: 9.5px; font-weight: 800; color: {hcol}; border: none;")
                hcol_lay.addWidget(htxt)
                hbar = QProgressBar()
                hbar.setFixedSize(48, 5)
                hbar.setTextVisible(False)
                hbar.setMaximum(mhp)
                hbar.setValue(chp)
                hbar.setStyleSheet(
                    "QProgressBar { background: #0B0F17; border: none; border-radius: 2px; } "
                    f"QProgressBar::chunk {{ background: {hcol}; border-radius: 2px; }}"
                )
                hcol_lay.addWidget(hbar)
                hsl.addLayout(hcol_lay)
                ll.addWidget(hslot)
        return loadout

    def _render_shrine_fullscreen(self, offer: dict[str, Any]) -> None:
        """Full-width, zero-scroll illustrated Shrine Dilemma stage with arcane rune backdrop, entrance & resolve effects."""
        st = self._state
        event_id = str(offer.get("event_id", ""))
        mood_hex = SHRINE_MOOD_COLORS.get(event_id, "#56D4E0")
        outer = ShrineStageBackdrop(event_id=event_id)
        self._active_node_stage = outer

        root = QVBoxLayout(outer)
        root.setContentsMargins(24, 16, 24, 16)
        root.setSpacing(14)

        # 1. Atmospheric Shrine Header + Live Wallet
        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame {{ background-color: rgba(16, 22, 34, 192); border: 1.5px solid {mood_hex}; border-radius: 11px; }}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(14)

        em = QLabel()
        em.setStyleSheet("border: none; background: transparent;")
        em.setPixmap(load_pixmap("emblems", "node_shrine", 54, 54, border_radius=10, border_hex=mood_hex))
        hl.addWidget(em)

        tcol = QVBoxLayout()
        tcol.setSpacing(3)
        eyebrow = QLabel("✦ ANCIENT SHRINE DILEMMA  •  CHOOSE ONE PATH")
        eyebrow.setStyleSheet("font-size: 9.5px; font-weight: 800; color: #94A3B8; letter-spacing: 0.7px; border: none; background: transparent;")
        tl = QLabel(str(offer.get("title", "Ancient Shrine")))
        tl.setStyleSheet("font-size: 17px; font-weight: 800; color: #F8FAFC; border: none; background: transparent;")
        sl = QLabel(str(offer.get("subtitle", "Weigh your sacrifice and claim your blessing.")))
        sl.setWordWrap(True)
        sl.setStyleSheet("font-size: 11.5px; font-style: italic; color: #CBD5E1; border: none; background: transparent;")
        tcol.addWidget(eyebrow)
        tcol.addWidget(tl)
        tcol.addWidget(sl)
        hl.addLayout(tcol, 1)

        wallet = QHBoxLayout()
        wallet.setSpacing(6)
        wallet.addWidget(_make_pill(f"🪙 {int(st.resources.gold):,} Gold", "#F6C85F", "#2D2414"))
        wallet.addWidget(_make_pill(f"🔥 {int(st.resources.grit):,} Grit", "#E06C75"))
        wallet.addWidget(_make_pill(f"✦ {int(st.resources.insight):,} Insight", "#56D4E0"))
        wallet.addWidget(_make_pill(f"◈ {int(st.resources.salvage):,} Salvage", "#C084FC"))
        hl.addLayout(wallet)
        root.addWidget(hdr)

        if offer.get("heirloom_found"):
            root.addWidget(self._render_heirloom_banner(offer["heirloom_found"]))
            self._maybe_celebrate_heirloom(offer)

        # 2. Framed Side-by-Side Illustrated Dilemma Cards flanking the open spinning Shrine Altar
        choices_row = QHBoxLayout()
        choices_row.setSpacing(14)
        choices_row.addStretch(1)

        choice_art_map = {
            "blood_oath": ("items", "blood_oath_chalice", "#8B9CF6", "◈ MYSTERY RARE+ RELIC BOX", "rare_box"),
            "buy_crate": ("items", "sealed_relic_crate", "#8B9CF6", "◈ MYSTERY RARE+ RELIC BOX", "rare_box"),
            "harvest_dust": ("caravan", "salvage_crate", "#D4A853", "✦ SAFE HARVEST  •  INSTANT RESOURCES", "blessing"),
            "escort_free": ("items", "field_bandage", "#D4A853", "♥ SAFE AID  •  GOLD & HEAL", "heal"),
            "light_beacon": ("caravan", "salvage_wagon", "#D4A853", "✦ SIGNAL DROP  •  SALVAGE & GOLD", "blessing"),
            "study_charts": ("blessings", "bounty_charter", "#D4A853", "⚔ TACTICAL INTEL  •  WEAKEN BOSS WARDS", "boss_ward"),
            "pay_temper": ("polishes", "masterwork_burnish", "#D4A853", "⚔ FORGE TEMPER  •  WEAKEN BOSS WARDS", "boss_ward"),
            "rest_hearth": ("blessings", "marching_rations", "#D4A853", "♥ HEARTH REST  •  HEAL & INSIGHT", "heal"),
            "amber_pedestal": ("tonics", "purifying_phial", "#D4A853", "♥ AMBER CHALICE  •  HEAL & INSIGHT", "heal"),
            "iron_pedestal": ("blessings", "sharpened_banner", "#D4A853", "⚔ SIEGE STANDARD  •  WEAKEN BOSS WARDS", "boss_ward"),
            "decode_scrolls": ("caravan", "insight_wagon", "#D4A853", "✦ ARCANE RESEARCH  •  INSIGHT", "blessing"),
            "salvage_brass": ("caravan", "salvage_crate", "#D4A853", "✦ RELIC SALVAGE  •  MATERIALS", "blessing"),
        }

        shrine_cards: list[QFrame] = []
        shrine_btns: list[QPushButton] = []
        deal_covers: list[_CardDealCover] = []
        resolving = [False]
        play_intro = not bool(offer.get("shrine_seen", False))

        def _mark_shrine_seen() -> None:
            cur = self._state.active_node_offer
            if isinstance(cur, dict) and cur.get("kind") == "shrine" and not cur.get("shrine_seen"):
                cur["shrine_seen"] = True
                self._storage.save_state(self._state)

        def _skip_all_deals() -> None:
            for cov in list(deal_covers):
                try:
                    cov.skip_now()
                except Exception:
                    pass
            deal_covers.clear()

        def _commit_shrine_resolve(final_action: str, chosen_card: QFrame, eff_kind: str, acc_hex: str) -> None:
            if resolving[0]:
                return
            resolving[0] = True
            _skip_all_deals()
            for b in shrine_btns:
                b.setEnabled(False)
            unchosen = [w for w in shrine_cards if w is not chosen_card]
            outer.start_resolve(
                chosen_widget=chosen_card,
                unchosen_widgets=unchosen,
                effect_kind=eff_kind,
                accent_hex=acc_hex,
                on_finished=lambda act=final_action: self._on_node_action(act),
            )

        def _choose_shrine_path(
            choice_id: str,
            chosen_card: QFrame,
            eff_kind: str,
            acc_hex: str,
            slot_kind: str = "fixed",
            effect_id: str = "",
        ) -> None:
            if resolving[0]:
                return
            if slot_kind in ("tonic", "blessing") and effect_id:
                self._acquire_effect_choice(
                    choice_id,
                    slot_kind,
                    effect_id,
                    source_label=str(offer.get("title", "Ancient Shrine")),
                    allow_convert=True,
                    allow_cancel=True,
                    on_commit_action=lambda act: _commit_shrine_resolve(act, chosen_card, eff_kind, acc_hex),
                )
                return
            _commit_shrine_resolve(choice_id, chosen_card, eff_kind, acc_hex)

        cont = st.continent
        choices_list = list(offer.get("choices", []))
        for idx, ch in enumerate(choices_list):
            cid = str(ch.get("choice_id", ""))
            slot_kind = str(ch.get("slot_kind", ""))
            if not slot_kind:
                slot_kind = "rare_box" if (bool(ch.get("grant_relic_rarity")) or cid in ("blood_oath", "buy_crate")) else "fixed"
            rarity = str(ch.get("rarity", "rare" if slot_kind == "rare_box" else "fixed"))
            effect_id = str(ch.get("effect_id", ""))
            is_exclusive = bool(ch.get("is_exclusive", False))
            is_rich = bool(ch.get("is_rich_haul", False))
            var_pct = ch.get("variance_pct")
            rew_names = _reward_resource_names(ch.get("reward"))
            has_fixed_fx = int(ch.get("hp_delta", 0)) != 0 or float(ch.get("boss_damage_pct", 0.0)) > 0.0
            tags = [str(t) for t in ch.get("stat_tags", [])]
            desc = str(ch.get("description", ""))
            cost = ch.get("cost", {}) or {}
            can_pay = (
                st.resources.gold + 1e-6 >= cost.get("gold", 0)
                and st.resources.grit + 1e-6 >= cost.get("grit", 0)
                and st.resources.insight + 1e-6 >= cost.get("insight", 0)
                and st.resources.salvage + 1e-6 >= cost.get("salvage", 0)
            )
            is_rare_box = slot_kind == "rare_box"
            is_scroll_slot = slot_kind == "scroll"
            is_effect_slot = slot_kind in ("tonic", "blessing") and bool(effect_id)
            is_mythic_effect = is_effect_slot and rarity == "mythic"

            if is_effect_slot:
                art_cat = "tonics" if slot_kind == "tonic" else "blessings"
                art_key = effect_id
                rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
                accent_hex = rcol
                border_hex = rcol
                title_col = rcol
                hover_hex = rcol
                dur_badge = str(ch.get("duration_badge") or ("NEXT BATTLE ONLY" if slot_kind == "tonic" else "THIS REGION ONLY"))
                cat_badge = f"{'⚗ WAR TONIC' if slot_kind == 'tonic' else '✦ REGION BLESSING'}  •  {dur_badge}"
                eff_kind = "blessing"
            elif is_scroll_slot:
                art_cat = "items"
                art_key = str(ch.get("art_key") or ch.get("scroll_id") or "siege_barrage_scroll")
                rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
                accent_hex = rcol
                border_hex = rcol
                title_col = rcol
                hover_hex = rcol
                dur_badge = str(ch.get("duration_badge") or "INSTANT TACTICAL")
                cat_badge = f"📜 TACTICAL SCROLL  •  {dur_badge}"
                eff_kind = "blessing"
            elif is_rare_box:
                art_cat, art_key, _, cat_badge, eff_kind = choice_art_map.get(
                    cid, ("items", "sealed_relic_crate", "#8B9CF6", "◈ MYSTERY RARE+ RELIC BOX", "rare_box")
                )
                accent_hex = "#8B9CF6"
                border_hex = "#56D4E0"
                title_col = "#9CEBFF"
                hover_hex = "#C084FC"
            else:
                default_eff = "heal" if int(ch.get("hp_delta", 0)) > 0 else "blessing"
                art_cat, art_key, _, cat_badge, eff_kind = choice_art_map.get(
                    cid, ("emblems", "node_shrine", "#D4A853", "✦ SHRINE OFFERING", default_eff)
                )
                # Calm Neutral Forged-Slate / Warm-Brass chrome for Non-Rarity Common Shrine choices
                accent_hex = "#D4A853"
                border_hex = "#B08D42" if is_rich else "#4A5B7A"
                title_col = "#E7C87B" if is_rich else "#E2E8F0"
                hover_hex = "#D4A853"

            card: QFrame
            if is_rare_box:
                card = RarePrismaticCard(active=can_pay, radius=12)
                card.setStyleSheet("QFrame { background: transparent; border: none; }")
            elif is_mythic_effect:
                card = _ParticleAuraFrame("mythic", active=True, radius=12)
                card.setStyleSheet(
                    "QFrame { background-color: rgba(28, 19, 44, 214); border: 1.8px solid #C084FC; border-radius: 12px; }"
                )
            else:
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background-color: rgba(18, 24, 38, 198); border: 1.5px solid {border_hex if can_pay else '#2A3346'}; "
                    "border-radius: 12px; }}"
                )
            card.setFixedWidth(325)
            card.setMaximumHeight(355)
            sh_bullets = (
                [
                    ("74% Rare Relic", "(Sky Cyan tier)"),
                    ("26% Mythic Relic", "(Royal Purple tier)"),
                    *[(t, "") for t in tags if "Rare+" not in t],
                ]
                if is_rare_box
                else [(t, "") for t in tags]
            )
            if is_rich and not is_rare_box:
                sh_bullets.append(
                    _rich_haul_card_callout(
                        var_pct, has_fixed_non_resource=has_fixed_fx, reward_names=rew_names
                    )
                )
            card.setToolTip(
                build_rich_tooltip_html(
                    str(ch.get("label", "Shrine Choice")),
                    subtitle=f"{cat_badge}{' • ✦ Rich Haul' if is_rich else ''}",
                    bullets=sh_bullets,
                    description=desc,
                    footer="Unseals an odds-weighted Rare/Mythic Relic spin!" if (is_rare_box and can_pay) else (
                        "Shrine choices resolve immediately and unlock the Map." if can_pay else "Insufficient Gold for this offering."
                    ),
                    accent_hex="#56D4E0" if is_rare_box else accent_hex,
                )
            )
            side_dir = -1 if idx == 0 else 1
            install_hover_tracker(
                card,
                on_enter=lambda s=side_dir, hx=hover_hex, ok=can_pay: outer.set_hover_focus(s, hx if ok else None),
                on_leave=lambda: outer.set_hover_focus(0, None),
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 12, 16, 12)
            cl.setSpacing(7)

            cat_lbl = QLabel(cat_badge)
            if is_rare_box and can_pay:
                cat_lbl.setStyleSheet(
                    "color: #BAE6FD; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #142B3B, stop:1 #2A1940); "
                    "border: 1px solid #8B9CF6; border-radius: 5px; padding: 3px 9px; font-size: 9.5px; font-weight: 800;"
                )
            else:
                cat_lbl.setStyleSheet(
                    "color: #94A3B8; background: #121824; border: 1px solid #2A354D; "
                    "border-radius: 5px; padding: 3px 8px; font-size: 9.5px; font-weight: 800;"
                )
            cl.addWidget(cat_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

            pic = QLabel()
            pic.setStyleSheet("border: none; background: transparent;")
            pic.setPixmap(load_pixmap(art_cat, art_key, 80, 80, border_radius=12, border_hex=border_hex if can_pay else "#475569"))
            cl.addWidget(pic, alignment=Qt.AlignmentFlag.AlignCenter)

            title = QLabel(str(ch.get("label", "Choose")))
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title.setWordWrap(True)
            title.setStyleSheet(
                f"font-size: 15px; font-weight: 800; color: {title_col if can_pay else '#64748B'}; border: none; background: transparent;"
            )
            cl.addWidget(title)

            # Rarity / Rich Haul / Exclusive Badge Row
            if is_effect_slot or is_rich:
                meta_row = QHBoxLayout()
                meta_row.setSpacing(5)
                meta_row.addStretch(1)
                if is_effect_slot:
                    meta_row.addWidget(_make_pill(rarity.upper(), accent_hex))
                    if is_exclusive:
                        meta_row.addWidget(_make_pill("SHRINE EXCLUSIVE", "#E7C87B", "#292214"))
                elif is_rich:
                    rh_pill = _make_pill("✦ Rich Haul", "#E7C87B", "#292214")
                    rh_pill.setToolTip(
                        _build_rich_haul_pill_tooltip(
                            var_pct, has_fixed_non_resource=has_fixed_fx, reward_names=rew_names
                        )
                    )
                    meta_row.addWidget(rh_pill)
                meta_row.addStretch(1)
                cl.addLayout(meta_row)

            prow = QHBoxLayout()
            prow.setSpacing(6)
            prow.addStretch(1)
            for tag in tags:
                is_cost = tag.startswith("-") and "Boss" not in tag
                is_rare_tag = "Rare+" in tag or "Relic" in tag
                if is_cost:
                    pcol, pbg, pbdr = "#E06C75", "#2B161D", "#8B3B45"
                elif is_rare_tag and is_rare_box:
                    pcol, pbg, pbdr = "#E9D5FF", "#1E1F3A", "#8B9CF6"
                else:
                    pcol, pbg, pbdr = "#E2E8F0", "#111622", "#2E3A52"
                plbl = QLabel(tag)
                plbl.setStyleSheet(
                    f"color: {pcol}; background: {pbg}; border: 1px solid {pbdr}; "
                    "border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
                )
                prow.addWidget(plbl)
            prow.addStretch(1)
            cl.addLayout(prow)

            dlbl = QLabel(desc)
            dlbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dlbl.setWordWrap(True)
            dlbl.setStyleSheet("font-size: 11px; color: #CBD5E1; border: none; background: transparent;")
            cl.addWidget(dlbl)
            cl.addStretch(1)

            raw_label = str(ch.get("label", "Select")).replace("&", "and")
            eff_full = False
            if is_effect_slot and cont is not None:
                eff_full = (
                    len(cont.active_tonics) >= MAX_ACTIVE_TONICS
                    if slot_kind == "tonic"
                    else len(cont.active_region_blessings) >= MAX_ACTIVE_REGION_BLESSINGS
                )
            if not can_pay:
                btn_text = f"Insufficient Gold (Need {int(cost.get('gold', 0))}G)"
            elif eff_full:
                btn_text = f"Swap / Claim — {raw_label}"
            else:
                btn_text = f"Choose — {raw_label}"
            btn = QPushButton(btn_text)
            btn.setObjectName("primaryBtn" if is_mythic_effect else "shopBuyBtn")
            btn.setMinimumHeight(38)
            btn.setEnabled(can_pay)
            btn.clicked.connect(
                lambda _c=False, c=cid, cw=card, ek=eff_kind, hx=accent_hex, sk=slot_kind, eid_=effect_id: _choose_shrine_path(
                    c, cw, ek, hx, sk, eid_
                )
            )
            cl.addWidget(btn)

            shrine_cards.append(card)
            shrine_btns.append(btn)
            choices_row.addWidget(card)
            if idx == 0 and len(choices_list) >= 2:
                # Wide open central window so the painted runic altar & spinning rune seal shine between the cards!
                choices_row.addStretch(3)

            if play_intro:
                deal_covers.append(
                    _CardDealCover(card, delay_ms=340 + idx * 120, rarity_hex=accent_hex, on_skip_all=_skip_all_deals)
                )

        choices_row.addStretch(1)
        root.addStretch(2)
        root.addLayout(choices_row)
        root.addStretch(2)
        root.addWidget(self._build_fullscreen_loadout_hp_bar())
        self._battle_stage_layout.addWidget(outer, 1)

        if play_intro:
            outer.start_entrance(on_finished=lambda: (_skip_all_deals(), _mark_shrine_seen()))

    def _render_convoy_fullscreen(self, offer: dict[str, Any]) -> None:
        """Full-width, zero-scroll illustrated Supply Convoy stage with drop-in crates, 5% Contraband Jackpot & unseal payoff."""
        st = self._state
        crates_list = list(offer.get("crates", []))
        has_contraband = bool(offer.get("has_contraband", False)) or any(
            bool(c.get("is_contraband")) for c in crates_list
        )
        outer = ConvoyStageBackdrop(has_contraband=has_contraband)
        self._active_node_stage = outer

        root = QVBoxLayout(outer)
        root.setContentsMargins(24, 16, 24, 16)
        root.setSpacing(14)

        # 1. Convoy Header + Live Wallet
        hdr_bdr = "#C084FC" if has_contraband else "#3B4C6B"
        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame {{ background-color: rgba(16, 22, 34, 192); border: 1.5px solid {hdr_bdr}; border-radius: 11px; }}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(14)

        em = QLabel()
        em.setStyleSheet("border: none; background: transparent;")
        em.setPixmap(load_pixmap("emblems", "node_convoy", 54, 54, border_radius=10, border_hex="#F6C85F" if has_contraband else "#6BBF7A"))
        hl.addWidget(em)

        tcol = QVBoxLayout()
        tcol.setSpacing(3)
        eyebrow_txt = (
            "✦ CITADEL SUPPLY CONVOY  •  RARE CONTRABAND MANIFEST!"
            if has_contraband
            else "📦 CITADEL SUPPLY CONVOY  •  CLAIM 1 CRATE"
        )
        eyebrow = QLabel(eyebrow_txt)
        eyebrow.setStyleSheet(
            f"font-size: 9.5px; font-weight: 800; color: {'#F6C85F' if has_contraband else '#94A3B8'}; "
            "letter-spacing: 0.7px; border: none; background: transparent;"
        )
        tl = QLabel(str(offer.get("title", "Supply Convoy")))
        tl.setStyleSheet("font-size: 17px; font-weight: 800; color: #F8FAFC; border: none; background: transparent;")
        sl = QLabel(str(offer.get("subtitle", "Citadel supply caravan arrived. Claim 1 crate:")))
        sl.setWordWrap(True)
        sl.setStyleSheet("font-size: 11.5px; color: #CBD5E1; border: none; background: transparent;")
        tcol.addWidget(eyebrow)
        tcol.addWidget(tl)
        tcol.addWidget(sl)
        hl.addLayout(tcol, 1)

        wallet = QHBoxLayout()
        wallet.setSpacing(6)
        wallet.addWidget(_make_pill(f"🪙 {int(st.resources.gold):,} Gold", "#F6C85F", "#2D2414"))
        wallet.addWidget(_make_pill(f"🔥 {int(st.resources.grit):,} Grit", "#E06C75"))
        wallet.addWidget(_make_pill(f"✦ {int(st.resources.insight):,} Insight", "#56D4E0"))
        wallet.addWidget(_make_pill(f"◈ {int(st.resources.salvage):,} Salvage", "#C084FC"))
        hl.addLayout(wallet)
        root.addWidget(hdr)

        # 2. Framed Supply Crate Cards nestled cleanly over the lower Caravan Campfire vista
        crates_row = QHBoxLayout()
        crates_row.setSpacing(14 if len(crates_list) >= 4 else 18)
        crates_row.addStretch(1)
        crate_meta = {
            "gold_salvage": ("items", "war_chest", "#D4A853", "📦 TREASURY & FORGE SUPPLY", "treasury"),
            "insight_pack": ("caravan", "insight_wagon", "#D4A853", "📦 ARCANE STUDY SUPPLY", "insight"),
            "provisions_siege": ("items", "siege_provisions", "#D4A853", "♥ FIELD RATIONS & SIEGE", "provisions"),
            "imperial_contraband": ("items", "imperial_contraband", "#C084FC", "✦ RARE CONTRABAND • FREE SPIN", "contraband"),
        }

        convoy_cards: list[QFrame] = []
        convoy_btns: list[QPushButton] = []
        resolving = [False]
        play_intro = not bool(offer.get("convoy_seen", False))
        remaining_drops = [len(crates_list) if play_intro else 0]

        def _mark_convoy_seen() -> None:
            cur = self._state.active_node_offer
            if isinstance(cur, dict) and cur.get("kind") == "convoy" and not cur.get("convoy_seen"):
                cur["convoy_seen"] = True
                self._storage.save_state(self._state)

        def _on_single_drop_done() -> None:
            remaining_drops[0] = max(0, remaining_drops[0] - 1)
            if remaining_drops[0] == 0:
                _mark_convoy_seen()

        def _skip_all_drops() -> None:
            outer.skip_all_drops()
            remaining_drops[0] = 0
            _mark_convoy_seen()

        def _commit_convoy_resolve(final_action: str, chosen_card: QFrame, eff_kind: str, acc_hex: str) -> None:
            if resolving[0]:
                return
            resolving[0] = True
            _skip_all_drops()
            for b in convoy_btns:
                b.setEnabled(False)
            unchosen = [w for w in convoy_cards if w is not chosen_card]
            outer.start_resolve(
                chosen_widget=chosen_card,
                unchosen_widgets=unchosen,
                effect_kind=eff_kind,
                accent_hex=acc_hex,
                on_finished=lambda act=final_action: self._on_node_action(act),
            )

        def _claim_convoy_crate(
            crate_id: str,
            chosen_card: QFrame,
            eff_kind: str,
            acc_hex: str,
            slot_kind: str = "fixed",
            effect_id: str = "",
        ) -> None:
            if resolving[0]:
                return
            if slot_kind in ("tonic", "blessing") and effect_id:
                self._acquire_effect_choice(
                    crate_id,
                    slot_kind,
                    effect_id,
                    source_label=str(offer.get("title", "Supply Convoy")),
                    allow_convert=True,
                    allow_cancel=True,
                    on_commit_action=lambda act: _commit_convoy_resolve(act, chosen_card, eff_kind, acc_hex),
                )
                return
            _commit_convoy_resolve(crate_id, chosen_card, eff_kind, acc_hex)

        cont = st.continent
        n_crates = max(1, len(crates_list))
        for idx, crate in enumerate(crates_list):
            cid = str(crate.get("crate_id", ""))
            is_contra = bool(crate.get("is_contraband", False))
            slot_kind = str(crate.get("slot_kind", "contraband" if is_contra else "fixed"))
            rarity = str(crate.get("rarity", "fixed"))
            effect_id = str(crate.get("effect_id", ""))
            is_exclusive = bool(crate.get("is_exclusive", False))
            is_rich = bool(crate.get("is_rich_haul", False))
            var_pct = crate.get("variance_pct")
            rew_names = _reward_resource_names(crate.get("reward"))
            has_fixed_fx = int(crate.get("hp_delta", 0)) > 0 or float(crate.get("boss_damage_pct", 0.0)) > 0.0
            is_scroll_crate = (not is_contra) and slot_kind == "scroll"
            is_effect_crate = (not is_contra) and slot_kind in ("tonic", "blessing") and bool(effect_id)
            is_mythic_crate = is_effect_crate and rarity == "mythic"
            tags = [str(t) for t in crate.get("stat_tags", [])]
            desc = str(crate.get("description", ""))

            if is_contra:
                art_cat, em_key, accent_hex, cat_txt, eff_kind = crate_meta["imperial_contraband"]
                border_hex = "#C084FC"
                title_col = "#C084FC"
            elif is_effect_crate:
                art_cat = "tonics" if slot_kind == "tonic" else "blessings"
                em_key = effect_id
                rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
                accent_hex = rcol
                border_hex = rcol
                title_col = rcol
                dur_c = str(crate.get("duration_badge") or ("NEXT BATTLE" if slot_kind == "tonic" else "THIS REGION"))
                cat_txt = f"{'⚗ WAR TONIC' if slot_kind == 'tonic' else '✦ BLESSING'} • {dur_c}"
                eff_kind = "treasury"
            elif is_scroll_crate:
                art_cat = "items"
                em_key = str(crate.get("art_key") or crate.get("scroll_id") or "siege_barrage_scroll")
                rcol = RARITY_COLORS.get(rarity, "#CBD5E1")
                accent_hex = rcol
                border_hex = rcol
                title_col = rcol
                dur_c = str(crate.get("duration_badge") or "INSTANT TACTICAL")
                cat_txt = f"📜 TACTICAL SCROLL • {dur_c}"
                eff_kind = "treasury"
            else:
                art_cat, em_key, _, cat_txt, eff_kind = crate_meta.get(
                    cid, ("emblems", "node_convoy", "#D4A853", "📦 SUPPLY CRATE", "treasury")
                )
                # Calm Neutral Forged-Slate / Warm-Brass chrome for Non-Rarity Common Convoy crates
                accent_hex = "#D4A853"
                border_hex = "#B08D42" if is_rich else "#4A5B7A"
                title_col = "#E7C87B" if is_rich else "#E2E8F0"

            card: QFrame
            if is_contra:
                card = RarePrismaticCard(active=True, radius=12)
                card.setStyleSheet("QFrame { background: transparent; border: none; }")
                tip_html = build_rich_tooltip_html(
                    "Imperial Contraband Crate",
                    subtitle="RARE FREE JACKPOT • ODDS-WEIGHTED SPIN",
                    bullets=[
                        ("58.0% Common", "Relic"),
                        ("25.0% Uncommon", "Relic"),
                        ("11.0% Rare", "Relic"),
                        ("5.8% Mythic", "Relic"),
                        ("Ultra-Mythic", "Permanent Hero Weapon or Skill Awakening (scales with Pity!)"),
                    ],
                    description="Free bonus contraband crate! Unsealing spins an odds-weighted reel and builds your shared Ultra-Mythic pity.",
                    footer="Guaranteed free — pack-full Relics hand off cleanly to Relic Swap.",
                    accent_hex="#C084FC",
                    width_px=295,
                )
            elif is_mythic_crate:
                card = _ParticleAuraFrame("mythic", active=True, radius=12)
                card.setStyleSheet(
                    "QFrame { background-color: rgba(28, 19, 44, 214); border: 1.8px solid #C084FC; border-radius: 12px; }"
                )
                tip_html = build_rich_tooltip_html(
                    str(crate.get("label", "Mythic Tonic")),
                    subtitle=f"{rarity.title()} • {cat_txt}",
                    bullets=[(t, "") for t in tags],
                    description=desc,
                    footer="Ultra-rare 0.1% Convoy-exclusive vintage — claim or convert if belt is full!",
                    accent_hex="#C084FC",
                )
            else:
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background-color: rgba(18, 24, 38, 198); border: 1.5px solid {border_hex}; border-radius: 12px; }}"
                )
                cv_bullets = [(t, "") for t in tags]
                if is_rich:
                    cv_bullets.append(
                        _rich_haul_card_callout(
                            var_pct, has_fixed_non_resource=has_fixed_fx, reward_names=rew_names
                        )
                    )
                tip_html = build_rich_tooltip_html(
                    str(crate.get("label", "Supply Crate")),
                    subtitle=f"{cat_txt}{' • ✦ Rich Haul' if is_rich else ''}",
                    bullets=cv_bullets,
                    description=desc,
                    footer="Free Citadel supply drop — choose 1 crate to continue your climb.",
                    accent_hex=accent_hex,
                )
            card.setFixedWidth(238 if n_crates >= 4 else 264)
            card.setMaximumHeight(335)
            card.setToolTip(tip_html)

            norm_x = 0.0 if n_crates == 1 else ((idx / float(n_crates - 1)) * 2.0 - 1.0)
            install_hover_tracker(
                card,
                on_enter=lambda nx=norm_x, hx=accent_hex: outer.set_hover_focus(nx, hx),
                on_leave=lambda: outer.set_hover_focus(0.0, None),
            )

            cl = QVBoxLayout(card)
            cl.setContentsMargins(12 if n_crates >= 4 else 14, 10, 12 if n_crates >= 4 else 14, 10)
            cl.setSpacing(6)

            cat_lbl = QLabel(cat_txt)
            cat_lbl.setStyleSheet(
                f"color: {'#F6C85F' if is_contra else '#94A3B8'}; background: {'#2A1E3D' if is_contra else '#121824'}; "
                f"border: 1px solid {'#C084FC' if is_contra else '#2A354D'}; "
                "border-radius: 5px; padding: 3px 8px; font-size: 9px; font-weight: 800;"
            )
            cl.addWidget(cat_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

            pic = QLabel()
            pic.setStyleSheet("border: none; background: transparent;")
            pic_sz = 62 if n_crates >= 4 else 68
            pic.setPixmap(load_pixmap(art_cat, em_key, pic_sz, pic_sz, border_radius=12, border_hex=border_hex))
            cl.addWidget(pic, alignment=Qt.AlignmentFlag.AlignCenter)

            title = QLabel(str(crate.get("label", "Supply Crate")))
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title.setWordWrap(True)
            title.setStyleSheet(
                f"font-size: {'13.5px' if n_crates >= 4 else '14.5px'}; font-weight: 800; "
                f"color: {title_col}; border: none; background: transparent;"
            )
            cl.addWidget(title)

            if is_effect_crate or is_rich:
                meta_row = QHBoxLayout()
                meta_row.setSpacing(4)
                meta_row.addStretch(1)
                if is_effect_crate:
                    meta_row.addWidget(_make_pill(rarity.upper(), accent_hex))
                    if is_exclusive:
                        meta_row.addWidget(_make_pill("CONVOY EXCLUSIVE", "#E7C87B", "#292214"))
                elif is_rich:
                    rh_pill = _make_pill("✦ Rich Haul", "#E7C87B", "#292214")
                    rh_pill.setToolTip(
                        _build_rich_haul_pill_tooltip(
                            var_pct, has_fixed_non_resource=has_fixed_fx, reward_names=rew_names
                        )
                    )
                    meta_row.addWidget(rh_pill)
                meta_row.addStretch(1)
                cl.addLayout(meta_row)

            prow = QHBoxLayout()
            prow.setSpacing(4)
            prow.addStretch(1)
            if is_contra:
                for pt, pc, pbg in (
                    ("Sealed Relic", "#9CEBFF", "#132532"),
                    ("Ultra-Mythic?", "#FF8A4C", "#2F1517"),
                ):
                    plbl = QLabel(pt)
                    plbl.setStyleSheet(
                        f"color: {pc}; background: {pbg}; border: 1px solid {pc}; "
                        "border-radius: 5px; padding: 3px 7px; font-size: 9.5px; font-weight: 800;"
                    )
                    prow.addWidget(plbl)
            else:
                for tag in tags:
                    plbl = QLabel(tag)
                    plbl.setStyleSheet(
                        "color: #E2E8F0; background: #111622; border: 1px solid #2E3A52; "
                        "border-radius: 5px; padding: 3px 7px; font-size: 10px; font-weight: 700;"
                    )
                    prow.addWidget(plbl)
            prow.addStretch(1)
            cl.addLayout(prow)

            dlbl = QLabel(desc)
            dlbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dlbl.setWordWrap(True)
            dlbl.setStyleSheet("font-size: 10px; color: #CBD5E1; border: none; background: transparent;")
            cl.addWidget(dlbl)
            cl.addStretch(1)

            eff_full = False
            if is_effect_crate and cont is not None:
                eff_full = (
                    len(cont.active_tonics) >= MAX_ACTIVE_TONICS
                    if slot_kind == "tonic"
                    else len(cont.active_region_blessings) >= MAX_ACTIVE_REGION_BLESSINGS
                )
            if is_contra:
                btn_lbl_c = "Unseal Contraband Spin"
            elif eff_full:
                btn_lbl_c = "Swap / Claim Crate"
            else:
                btn_lbl_c = "Claim Supply Crate"
            btn = QPushButton(btn_lbl_c)
            btn.setObjectName("primaryBtn" if (is_contra or is_mythic_crate) else "shopBuyBtn")
            btn.setMinimumHeight(36)
            btn.clicked.connect(
                lambda _c=False, c=cid, cw=card, ek=eff_kind, hx=accent_hex, sk=slot_kind, eid_=effect_id: _claim_convoy_crate(
                    c, cw, ek, hx, sk, eid_
                )
            )
            cl.addWidget(btn)

            convoy_cards.append(card)
            convoy_btns.append(btn)
            crates_row.addWidget(card)

            if play_intro:
                delay_ms = 420 if is_contra else (idx * 130)
                cov = ConvoyCrateDropCover(
                    parent_card=card,
                    delay_ms=delay_ms,
                    accent_hex=accent_hex,
                    is_contraband=is_contra,
                    on_skip_all=_skip_all_drops,
                    on_done=_on_single_drop_done,
                )
                outer.register_drop_cover(cov)

        crates_row.addStretch(1)
        root.addStretch(3)
        root.addLayout(crates_row)
        root.addStretch(1)
        root.addWidget(self._build_fullscreen_loadout_hp_bar())
        self._battle_stage_layout.addWidget(outer, 1)

    def _render_poi_fullscreen(self, offer: dict[str, Any]) -> None:
        """Render Forgotten Cavern or Abandoned Town fullscreen scenic encounter view."""
        self._clear_layout(self._battle_stage_layout)
        self._active_battle_arena = None

        def _on_poi_blessing(district_action: str, blessing_id: str) -> None:
            self._acquire_effect_choice(
                district_action,
                "blessing",
                blessing_id,
                source_label="Abandoned Town" if offer.get("kind") == "ruins" else "Forgotten Cavern",
            )

        widget = build_poi_fullscreen_widget(
            self._state,
            offer,
            on_action=self._on_node_action,
            on_blessing_choice=_on_poi_blessing,
        )
        self._battle_stage_layout.addWidget(widget, 1)

    def _build_battle_defeat_overlay(self, offer: dict[str, Any], animate_shatter: bool = True) -> QWidget:
        """Compact, low-text floating Death Summary card with continuing blood-fill & auto-shattering lost Relics."""
        st = self._state
        cont = st.continent
        kept_ids = [r for r in offer.get("kept_relics", []) if r in RELICS]
        dism_ids = [r for r in offer.get("dismantled_relics", []) if r in RELICS]
        dism_payouts = offer.get("dismantled_payouts") or {}
        kept_polish = offer.get("kept_temp_polish") or (cont.temp_relic_polish if cont else {})
        cleared_blessings = [b for b in offer.get("cleared_blessings", []) if b in REGION_BLESSINGS]
        cleared_tonics = [t for t in offer.get("cleared_tonics", []) if t in WAR_TONICS]
        kept_banishes = int(offer.get("kept_banishes", getattr(cont, "wheel_banishes", 0) if cont else 0))
        reg_num = int(offer.get("region_number", (cont.region_index + 1) if cont else 1))
        ins_total = int(offer.get("lessons_insight", 45))
        sal_total = int(offer.get("lessons_salvage", 40))

        replay = offer.get("battle_replay")
        slain_by = str(replay.get("enemy_name", "")) if isinstance(replay, dict) else ""
        if not slain_by:
            raw_t = str(offer.get("title", ""))
            slain_by = raw_t.split("—", 1)[-1].strip() if "—" in raw_t else "Frontier Foes"

        backdrop = DefeatStageBackdrop()
        outer_lay = QVBoxLayout(backdrop)
        outer_lay.setContentsMargins(16, 12, 16, 12)
        outer_lay.setSpacing(0)

        card = BloodFillSummaryCard(radius=14)
        card.setFixedWidth(568)
        card.setStyleSheet("QFrame { background: transparent; border: none; }")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 16, 20, 16)
        cl.setSpacing(12)

        # 1. Clean Dramatic Header (Zero Prose)
        hdr_col = QVBoxLayout()
        hdr_col.setSpacing(3)
        slain_lbl = QLabel("☠  SLAIN")
        slain_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        slain_lbl.setStyleSheet(
            "font-size: 22px; font-weight: 900; color: #FFE4E6; letter-spacing: 3px; "
            "border: none; background: transparent;"
        )
        hdr_col.addWidget(slain_lbl)

        by_lbl = QLabel(f"Felled by {slain_by}  •  Region {reg_num} Restarted")
        by_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        by_lbl.setStyleSheet(
            "font-size: 11px; font-weight: 700; color: #FDA4AF; border: none; background: transparent;"
        )
        hdr_col.addWidget(by_lbl)
        cl.addLayout(hdr_col)

        # 2. Compact Status Pill Strip (Instant visual clarity, full safety details on hover)
        pills_row = QHBoxLayout()
        pills_row.setSpacing(6)
        pills_row.addStretch(1)

        reset_pill = _make_pill(f"↻ Region {reg_num} Reset", "#FF8A93", "#2E1019")
        reset_pill.setToolTip(
            build_rich_tooltip_html(
                f"Region {reg_num} Checkpoint Reset",
                subtitle="PROGRESS SAFEGUARDED",
                bullets=[
                    ("Reset", f"Region {reg_num} map route refreshed"),
                    ("Kept Forever", "Earlier Regions, Citadel, Hero Ranks, Forge Tiers & Wonders"),
                ],
                accent_hex="#FF8A93",
            )
        )
        pills_row.addWidget(reset_pill)
        pills_row.addWidget(_make_pill("♥ 100% HP", "#6BBF7A", "#10291D"))
        pills_row.addWidget(_make_pill(f"✦ +{ins_total} Insight", "#56D4E0", "#102833"))
        pills_row.addWidget(_make_pill(f"◈ +{sal_total} Salvage", "#C084FC", "#241634"))
        pills_row.addStretch(1)
        cl.addLayout(pills_row)

        # 3. Visual Relic Shelf — Side-by-Side Icon Grids (Kept vs. Auto-Shattered)
        shelf_row = QHBoxLayout()
        shelf_row.setSpacing(10)

        # Left Panel: KEPT
        kept_box = QFrame()
        kept_box.setStyleSheet(
            "QFrame { background-color: rgba(14, 24, 22, 186); border: 1px solid #2A5C48; border-radius: 10px; }"
        )
        kl = QVBoxLayout(kept_box)
        kl.setContentsMargins(10, 8, 10, 10)
        kl.setSpacing(8)

        khdr = QLabel(f"🛡  KEPT ({len(kept_ids)})")
        khdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        khdr.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #6BBF7A; letter-spacing: 0.8px; "
            "border: none; background: transparent;"
        )
        khdr.setToolTip(_wrap_tooltip_html("Top 50% highest-rarity Relics (minimum 2) stay equipped for your retry.", 230))
        kl.addWidget(khdr)

        kept_grid = QGridLayout()
        kept_grid.setSpacing(6)
        kept_grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        k_items_count = 0
        for idx, rid in enumerate(kept_ids):
            rdef = RELICS[rid]
            rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
            rtier = int(st.citadel.forged_relic_levels.get(rid, 0))
            rpol = int(kept_polish.get(rid, 0))

            tile = QFrame()
            tile.setFixedSize(64, 74)
            tile.setStyleSheet("QFrame { background: transparent; border: none; }")
            tile.setToolTip(_build_relic_tooltip_html(rid, rtier, temp_polish=rpol, is_equipped=True, compact_footer=True))
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(2, 2, 2, 2)
            tl.setSpacing(3)

            ic = QLabel()
            ic.setStyleSheet("border: none; background: transparent;")
            ic.setPixmap(load_pixmap("relics", rid, 52, 52, border_radius=9, border_hex=rcol))
            tl.addWidget(ic, alignment=Qt.AlignmentFlag.AlignCenter)

            pip_txt = f"✓ +{rpol}" if rpol > 0 else "✓ KEPT"
            pip = QLabel(pip_txt)
            pip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pip.setStyleSheet(
                "font-size: 8.5px; font-weight: 800; color: #A7F3D0; background: #10291D; "
                "border: 1px solid #2A5C48; border-radius: 4px; padding: 1px 4px;"
            )
            tl.addWidget(pip, alignment=Qt.AlignmentFlag.AlignCenter)
            kept_grid.addWidget(tile, k_items_count // 3, k_items_count % 3)
            k_items_count += 1

        if kept_banishes > 0:
            btile = QFrame()
            btile.setFixedSize(64, 74)
            btile.setStyleSheet("QFrame { background: transparent; border: none; }")
            btile.setToolTip(
                _wrap_tooltip_html(
                    f"Wheel Banish Seals ({kept_banishes}/{MAX_WHEEL_BANISHES}) — kept safely for the Continent Carry Wheel.",
                    235,
                )
            )
            bl = QVBoxLayout(btile)
            bl.setContentsMargins(2, 2, 2, 2)
            bl.setSpacing(3)
            bic = QLabel()
            bic.setStyleSheet("border: none; background: transparent;")
            bic.setPixmap(load_pixmap("items", "wheel_banish_seal", 52, 52, border_radius=9, border_hex="#56D4E0"))
            bl.addWidget(bic, alignment=Qt.AlignmentFlag.AlignCenter)
            bpip = QLabel(f"✓ ×{kept_banishes}")
            bpip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bpip.setStyleSheet(
                "font-size: 8.5px; font-weight: 800; color: #A7F3D0; background: #10291D; "
                "border: 1px solid #2A5C48; border-radius: 4px; padding: 1px 4px;"
            )
            bl.addWidget(bpip, alignment=Qt.AlignmentFlag.AlignCenter)
            kept_grid.addWidget(btile, k_items_count // 3, k_items_count % 3)
            k_items_count += 1

        if k_items_count > 0:
            kl.addLayout(kept_grid)
        else:
            emp = QLabel("No Relics Carried")
            emp.setAlignment(Qt.AlignmentFlag.AlignCenter)
            emp.setStyleSheet("font-size: 10.5px; color: #64748B; border: none; background: transparent; padding: 18px 4px;")
            kl.addWidget(emp)
        kl.addStretch(1)
        shelf_row.addWidget(kept_box, 1)

        # Right Panel: SHATTERED -> DUST
        lost_box = QFrame()
        lost_box.setStyleSheet(
            "QFrame { background-color: rgba(28, 12, 18, 186); border: 1px solid #6E2837; border-radius: 10px; }"
        )
        ll = QVBoxLayout(lost_box)
        ll.setContentsMargins(10, 8, 10, 10)
        ll.setSpacing(8)

        lhdr = QLabel(f"💥  SHATTERED ({len(dism_ids)})")
        lhdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lhdr.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #FDA4AF; letter-spacing: 0.8px; "
            "border: none; background: transparent;"
        )
        lhdr.setToolTip(_wrap_tooltip_html("Lower-rarity Relics shatter into Insight & Salvage. Blueprints and Citadel Forge Tiers remain permanent.", 240))
        ll.addWidget(lhdr)

        if dism_ids:
            lost_grid = QGridLayout()
            lost_grid.setSpacing(4)
            lost_grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
            for idx, rid in enumerate(dism_ids):
                rdef = RELICS[rid]
                rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
                rtier = int(st.citadel.forged_relic_levels.get(rid, 0))
                pair = dism_payouts.get(rid)
                if isinstance(pair, (list, tuple)) and len(pair) == 2:
                    p_ins, p_sal = int(pair[0]), int(pair[1])
                else:
                    p_ins, p_sal = relic_dismantle_payout(rid, ascension=(cont.ascension if cont else 0))

                shatter_tile = RelicShatterTile(
                    relic_id=rid,
                    rarity_hex=rcol,
                    payout_text=f"+{p_ins}I / +{p_sal}S",
                    delay_ms=600 + idx * 380,
                    animate=animate_shatter,
                )
                shatter_tile.setToolTip(
                    _build_relic_tooltip_html(rid, rtier, is_equipped=False, compact_footer=True)
                )
                lost_grid.addWidget(shatter_tile, idx // 3, idx % 3)
            ll.addLayout(lost_grid)
        else:
            prot_pill = _make_pill("🛡 All Relics Protected", "#6BBF7A", "#10291D")
            prot_pill.setToolTip(
                _wrap_tooltip_html(
                    f"Small Pack Protection (≤2 Relics): 0 Relics shattered, plus +{ins_total} Insight & +{sal_total} Salvage.",
                    235,
                )
            )
            ll.addStretch(1)
            ll.addWidget(prot_pill, alignment=Qt.AlignmentFlag.AlignCenter)
        ll.addStretch(1)
        shelf_row.addWidget(lost_box, 1)

        cl.addLayout(shelf_row)

        # 4. Always-Visible Compact Tonics & Blessings Fate Strip (Clear Rule + Active Cleared Items)
        exp_frame = QFrame()
        exp_frame.setStyleSheet(
            "QFrame { background-color: rgba(18, 13, 22, 185); border: 1px solid #4A2838; border-radius: 8px; }"
        )
        exp_frame.setToolTip(
            build_rich_tooltip_html(
                "Tonics & Region Blessings",
                subtitle="CLEARED ON DEFEAT",
                bullets=[
                    ("War Tonics", "Consumed after 1 fight (even on defeat)"),
                    ("Region Blessings", "Expire whenever the current Region resets"),
                ],
                accent_hex="#FDA4AF",
            )
        )
        exp_row = QHBoxLayout(exp_frame)
        exp_row.setContentsMargins(10, 5, 10, 5)
        exp_row.setSpacing(6)
        if cleared_blessings or cleared_tonics:
            elbl = QLabel("⚗ Lost Buffs:")
            elbl.setStyleSheet(
                "font-size: 9.5px; font-weight: 800; color: #FDA4AF; border: none; background: transparent;"
            )
            exp_row.addWidget(elbl)
            for bid in cleared_blessings:
                bdef = REGION_BLESSINGS[bid]
                bcol = RARITY_COLORS.get(bdef.rarity, "#6BBF7A")
                chip = QFrame()
                chip.setStyleSheet(
                    "QFrame { background: #1E131B; border: 1px solid #5A3340; border-radius: 6px; }"
                )
                chip.setToolTip(
                    build_rich_tooltip_html(
                        bdef.name,
                        subtitle="REGION BLESSING • LOST ON REGION RESET",
                        bullets=[(t, "") for t in bdef.stat_tags],
                        description=bdef.description,
                        accent_hex=bcol,
                    )
                )
                chl = QHBoxLayout(chip)
                chl.setContentsMargins(4, 2, 6, 2)
                chl.setSpacing(4)
                bic = QLabel()
                bic.setStyleSheet("border: none; background: transparent;")
                bic.setPixmap(load_pixmap("blessings", bid, 20, 20, border_radius=4, border_hex="#5A3340"))
                chl.addWidget(bic)
                bnm = QLabel(bdef.name)
                bnm.setStyleSheet(
                    "font-size: 9.5px; font-weight: 700; color: #CBD5E1; text-decoration: line-through; "
                    "border: none; background: transparent;"
                )
                chl.addWidget(bnm)
                exp_row.addWidget(chip)
            for tid in cleared_tonics:
                tdef = WAR_TONICS[tid]
                tcol = RARITY_COLORS.get(tdef.rarity, "#56D4E0")
                chip = QFrame()
                chip.setStyleSheet(
                    "QFrame { background: #1E131B; border: 1px solid #5A3340; border-radius: 6px; }"
                )
                chip.setToolTip(
                    build_rich_tooltip_html(
                        tdef.name,
                        subtitle="WAR TONIC • CONSUMED IN BATTLE",
                        bullets=[(t, "") for t in tdef.stat_tags],
                        description=tdef.description,
                        accent_hex=tcol,
                    )
                )
                chl = QHBoxLayout(chip)
                chl.setContentsMargins(4, 2, 6, 2)
                chl.setSpacing(4)
                tic = QLabel()
                tic.setStyleSheet("border: none; background: transparent;")
                tic.setPixmap(load_pixmap("tonics", tid, 20, 20, border_radius=4, border_hex="#5A3340"))
                chl.addWidget(tic)
                tnm = QLabel(tdef.name)
                tnm.setStyleSheet(
                    "font-size: 9.5px; font-weight: 700; color: #CBD5E1; text-decoration: line-through; "
                    "border: none; background: transparent;"
                )
                chl.addWidget(tnm)
                exp_row.addWidget(chip)
            exp_row.addStretch(1)
        else:
            exp_row.addStretch(1)
            elbl = QLabel("⚗ Tonics & Region Blessings — Cleared on defeat (none active)")
            elbl.setStyleSheet(
                "font-size: 9.5px; font-weight: 700; color: #94A3B8; border: none; background: transparent;"
            )
            exp_row.addWidget(elbl)
            exp_row.addStretch(1)
        cl.addWidget(exp_frame)

        # 5. Two Crisp Action Buttons
        cta_row = QHBoxLayout()
        cta_row.setSpacing(10)
        retry_btn = QPushButton(f"↻ Retry Region {reg_num}")
        retry_btn.setObjectName("primaryBtn")
        retry_btn.setMinimumHeight(38)
        retry_btn.clicked.connect(lambda _c=False: self._on_node_action("continue", goto_citadel=False))
        cta_row.addWidget(retry_btn, 2)

        cit_btn = QPushButton("🏰 Citadel")
        cit_btn.setObjectName("shopBuyBtn")
        cit_btn.setMinimumHeight(38)
        cit_btn.clicked.connect(lambda _c=False: self._on_node_action("continue", goto_citadel=True))
        cta_row.addWidget(cit_btn, 1)
        cl.addLayout(cta_row)

        center_row = QHBoxLayout()
        center_row.addStretch(1)
        center_row.addWidget(card)
        center_row.addStretch(1)

        outer_lay.addStretch(1)
        outer_lay.addLayout(center_row)
        outer_lay.addStretch(1)
        return backdrop

    def _render_defeat_fullscreen(self, offer: dict[str, Any]) -> None:
        """Fallback defeat view when no battle replay is attached (reuses the Blood-Fill Death Summary overlay)."""
        overlay = self._build_battle_defeat_overlay(offer, animate_shatter=False)
        self._active_node_stage = overlay
        self._battle_stage_layout.addWidget(overlay, 1)

    def _render_continent_ceremony_fullscreen(self, offer: dict[str, Any]) -> None:
        """Full-dialog, zero-scroll Continent Reclaimed Ceremony with single-row Carry-Forward Relic picker."""
        st = self._state
        cont = st.continent
        prev_num = int(offer.get("prev_continent_number", max(1, (cont.number - 1) if cont else 1)))
        prev_name = str(offer.get("prev_continent_name", f"Continent {prev_num}"))
        next_num = int(offer.get("next_continent_number", cont.number if cont else prev_num + 1))
        next_name = str(offer.get("next_continent_name", cont.name if cont else f"Continent {next_num}"))
        mon_name = str(offer.get("monument_name", "Continent Monument"))
        carry_ids = [r for r in offer.get("carry_relics", []) if r in RELICS]
        if self._selected_carry_relic_id not in carry_ids:
            self._selected_carry_relic_id = None

        outer = ContinentCeremonyBackdrop()
        self._active_node_stage = outer
        outer_lay = QHBoxLayout(outer)
        outer_lay.setContentsMargins(20, 12, 20, 12)
        outer_lay.addStretch(1)

        center = QWidget()
        center.setMaximumWidth(860)
        center.setMinimumWidth(720)
        lay = QVBoxLayout(center)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # 1. Translucent Gilded Monument Hero Banner over the sunlit painted Triumphal Arch
        hero = QFrame()
        hero.setStyleSheet(
            "QFrame { background-color: rgba(24, 20, 14, 208); border: 1.6px solid #D4A853; border-radius: 11px; }"
        )
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(16, 11, 16, 11)
        hl.setSpacing(14)

        art = QLabel()
        art.setStyleSheet("border: none; background: transparent;")
        art.setPixmap(load_pixmap("emblems", "atlas_monument", 70, 70, border_radius=10, border_hex="#D4A853"))
        hl.addWidget(art)

        hcol = QVBoxLayout()
        hcol.setSpacing(3)
        eye = QLabel(f"★ CONTINENT {prev_num} RECLAIMED")
        eye.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #D4A853; letter-spacing: 1.2px; border: none; background: transparent;")
        title = QLabel(prev_name)
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #F7E1A0; border: none; background: transparent;")
        mon = QLabel(f"Monument Erected: {mon_name}")
        mon.setStyleSheet("font-size: 12px; font-weight: 700; color: #E2E8F0; border: none; background: transparent;")
        hcol.addWidget(eye)
        hcol.addWidget(title)
        hcol.addWidget(mon)

        bon = QHBoxLayout()
        bon.setSpacing(6)
        bon.addWidget(_make_stat_chip("+4% All Yields", "brass"))
        bon.addWidget(_make_stat_chip("+2 Hero ATK", "neutral"))
        bon.addWidget(_make_stat_chip("+8 Hero HP", "neutral"))
        bon.addWidget(_make_stat_chip("♥ Squad Healed 100%", "emerald"))
        bon.addStretch(1)
        hcol.addLayout(bon)
        hl.addLayout(hcol, 1)

        if offer.get("battle_replay") is not None:
            rep_btn = QPushButton("↻ Replay Boss")
            rep_btn.clicked.connect(lambda _c=False: self._rewatch_battle())
            hl.addWidget(rep_btn, alignment=Qt.AlignmentFlag.AlignTop)

        lay.addWidget(hero)

        # 2. Compact Boss Loot & Heirloom Row (if present)
        boss_loot = offer.get("boss_loot")
        if isinstance(boss_loot, dict) and any(boss_loot.values()):
            loot_bar = QFrame()
            loot_bar.setStyleSheet(
                "QFrame { background-color: rgba(16, 20, 30, 198); border: 1px solid #3A4966; border-radius: 8px; }"
            )
            lrow = QHBoxLayout(loot_bar)
            lrow.setContentsMargins(12, 6, 12, 6)
            lrow.setSpacing(6)
            llbl = QLabel("Boss Spoils:")
            llbl.setStyleSheet("font-size: 11px; font-weight: 800; color: #94A3B8; border: none; background: transparent;")
            lrow.addWidget(llbl)
            if boss_loot.get("gold"):
                lrow.addWidget(_make_pill(f"🪙 +{int(boss_loot['gold']):,} Gold", "#F6C85F"))
            if boss_loot.get("grit"):
                lrow.addWidget(_make_pill(f"🔥 +{int(boss_loot['grit']):,} Grit", "#E06C75"))
            if boss_loot.get("insight"):
                lrow.addWidget(_make_pill(f"✦ +{int(boss_loot['insight']):,} Insight", "#56D4E0"))
            if boss_loot.get("salvage"):
                lrow.addWidget(_make_pill(f"◈ +{int(boss_loot['salvage']):,} Salvage", "#C084FC"))
            if offer.get("base_loot_rich_haul"):
                cont_rl_pill = _make_pill("✦ Rich Loot", "#E7C87B", "#292214")
                cont_rl_pill.setToolTip(
                    _build_rich_haul_pill_tooltip(
                        offer.get("base_loot_variance_pct"),
                        is_battle_loot=True,
                        reward_names=["Gold", "Grit", "Insight", "Salvage"],
                    )
                )
                lrow.addWidget(cont_rl_pill)
            lrow.addStretch(1)
            lay.addWidget(loot_bar)

        if offer.get("heirloom_found"):
            lay.addWidget(self._render_heirloom_banner(offer["heirloom_found"]))
            self._maybe_celebrate_heirloom(offer)

        cont_bonus_bar = self._build_bonus_tonic_banner(offer)
        if cont_bonus_bar is not None:
            lay.addWidget(cont_bonus_bar)

        # 3. 4 Clean Visual Glass KPI Tiles (Strict Slate/Warm-Brass Hierarchy)
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        prev_sc = float(offer.get("prev_scale", 1.0))
        next_sc = float(offer.get("next_scale", cont.difficulty_scale if cont else 1.15))
        scale_tag = str(offer.get("scale_tag", "Balanced"))
        kpis = [
            ("CARDS REVIEWED", f"{int(offer.get('cards_reviewed', 0)):,}", "This Continent", "#F8FAFC"),
            ("TURNS TAKEN", f"{int(offer.get('turns_taken', 0))}", "Expedition Steps", "#E2E8F0"),
            ("REGION RESETS", f"{int(offer.get('resets_in_continent', 0))}", "Defeats Recovered", "#FCA5A5" if int(offer.get("resets_in_continent", 0)) > 0 else "#A7F3D0"),
            (f"CONTINENT {next_num} SCALE", f"{prev_sc:.2f}× → {next_sc:.2f}×", scale_tag, "#E7C87B"),
        ]
        for idx, (k_lbl, k_val, k_sub, k_col) in enumerate(kpis):
            tile = QFrame()
            tile.setStyleSheet(
                "QFrame { background-color: rgba(16, 20, 30, 202); border: 1px solid #3A4966; border-radius: 9px; }"
            )
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(12, 8, 12, 8)
            tl.setSpacing(2)
            lbl = QLabel(k_lbl)
            lbl.setStyleSheet("font-size: 9.5px; font-weight: 800; color: #94A3B8; letter-spacing: 0.6px; border: none; background: transparent;")
            val = QLabel(k_val)
            val.setStyleSheet(f"font-size: 17px; font-weight: 800; color: {k_col}; border: none; background: transparent;")
            sub = QLabel(k_sub)
            sub.setStyleSheet("font-size: 10px; color: #64748B; font-weight: 600; border: none; background: transparent;")
            tl.addWidget(lbl)
            tl.addWidget(val)
            tl.addWidget(sub)
            kpi_grid.addWidget(tile, 0, idx)
        lay.addLayout(kpi_grid)

        # 4. End-of-Continent Relic Carry Wheel + Banish Seals (Translucent Glass Panel!)
        banish_seals = min(MAX_WHEEL_BANISHES, max(0, int(offer.get("banish_seals", 0))))
        banished_ids = [r for r in offer.get("banished_relics", []) if r in carry_ids]
        remaining_ids = [r for r in carry_ids if r not in banished_ids]
        wheel_winner = offer.get("wheel_result_relic_id")
        if wheel_winner not in carry_ids:
            wheel_winner = None
        banish_refund = offer.get("banish_refund")
        needs_spin = bool(carry_ids) and (wheel_winner is None or self._wheel_animating)

        picker_wrap = _SpotlightContainer()
        pw_lay = QVBoxLayout(picker_wrap)
        pw_lay.setContentsMargins(0, 0, 0, 0)
        pw_lay.setSpacing(0)

        picker = QFrame()
        picker.setStyleSheet(
            "QFrame { background-color: rgba(16, 20, 30, 210); border: 1.3px solid #4A5B7A; border-radius: 11px; }"
        )
        play = QVBoxLayout(picker)
        play.setContentsMargins(14, 10, 14, 10)
        play.setSpacing(8)

        phdr = QHBoxLayout()
        if not carry_ids:
            pt_txt = f"CARRY RELIC WHEEL — CONTINENT {next_num}"
        elif wheel_winner is not None and not self._wheel_animating:
            pt_txt = f"★ WHEEL RESULT: CARRYING {RELICS[wheel_winner].name.upper()} INTO CONTINENT {next_num}!"
        else:
            pt_txt = f"✦ SPIN THE RELIC CARRY WHEEL FOR CONTINENT {next_num}"
        pt = QLabel(pt_txt)
        pt.setStyleSheet(
            f"font-size: 11.5px; font-weight: 800; color: {'#6BBF7A' if (wheel_winner and not self._wheel_animating) else '#F6C85F'}; letter-spacing: 0.5px;"
        )
        phdr.addWidget(pt)
        phdr.addStretch(1)

        # Banish Seals Pips Indicator
        seals_left = max(0, banish_seals - len(banished_ids))
        pips_str = ("● " * seals_left + "○ " * (banish_seals - seals_left)).strip() if banish_seals > 0 else "None"
        b_status = _make_pill(
            f"🚫 Banish Seals: {pips_str} ({seals_left}/{banish_seals} left)"
            if banish_seals > 0
            else "🚫 Banish Seals: 0 (Buy at Outposts)",
            "#E06C75" if seals_left > 0 else "#94A3B8",
            "#2B1722" if seals_left > 0 else "#141821",
        )
        b_status.setToolTip(
            _wrap_tooltip_html(
                "Click any Relic on the right before spinning to cross it off the Wheel (click again to undo). "
                f"Unused seals convert into +{WHEEL_BANISH_REFUND_INSIGHT} Insight & +{WHEEL_BANISH_REFUND_SALVAGE} Salvage.",
                265,
            )
        )
        phdr.addWidget(b_status)
        play.addLayout(phdr)

        if carry_ids:
            split = QHBoxLayout()
            split.setSpacing(16)

            # Left: Gorgeous Animated QPainter Equal-Slice Wheel
            wheel_col = QVBoxLayout()
            wheel_col.setSpacing(4)
            self._wheel_widget = _RelicWheelWidget(
                relic_ids=remaining_ids if remaining_ids else carry_ids,
                winner_relic_id=wheel_winner if not self._wheel_animating else None,
            )
            wheel_col.addWidget(self._wheel_widget, alignment=Qt.AlignmentFlag.AlignCenter)
            chance_pct = round(100.0 / max(1, len(remaining_ids)), 1)
            odds_lbl = QLabel(
                f"{len(remaining_ids)} Relic(s) on Wheel  •  {chance_pct:.0f}% Equal Odds Each"
                if wheel_winner is None
                else f"★ Won: {RELICS[wheel_winner].name} (Citadel Forge levels never reset)"
            )
            odds_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            odds_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #94A3B8;")
            wheel_col.addWidget(odds_lbl)
            split.addLayout(wheel_col)

            # Right: Compact Clickable Relic List (Toggle Banishes) + Spin CTA
            right_col = QVBoxLayout()
            right_col.setSpacing(5)
            sub_hint = QLabel(
                "Click a Relic to Banish / Unbanish before spinning:"
                if (wheel_winner is None and banish_seals > 0 and len(carry_ids) > 1)
                else (
                    "Your Continent Relics (hover any row for full details):"
                    if wheel_winner is None
                    else "Spin complete — carried Relic locked for next Continent:"
                )
            )
            sub_hint.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #CBD5E1;")
            right_col.addWidget(sub_hint)

            for rid in carry_ids:
                rdef = RELICS[rid]
                rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
                rtier = int(st.citadel.forged_relic_levels.get(rid, 0))
                is_ban = rid in banished_ids
                is_win = (wheel_winner == rid) and (not self._wheel_animating)
                can_toggle = (
                    wheel_winner is None
                    and not self._wheel_animating
                    and (is_ban or (seals_left > 0 and len(remaining_ids) > 1))
                )

                row_card = _ClickableCard(
                    (lambda r=rid: self._on_node_action(f"toggle_banish:{r}")) if can_toggle else (lambda: None)
                )
                if not can_toggle:
                    row_card.setCursor(Qt.CursorShape.ArrowCursor)
                row_card.setStyleSheet(
                    f"background: {'#2B2614' if is_win else ('#22151C' if is_ban else '#141923')}; "
                    f"border: {'2px solid #F6C85F' if is_win else ('1px dashed #8B3B45' if is_ban else f'1px solid {rcol}')}; "
                    "border-radius: 7px;"
                )
                row_card.setToolTip(_build_relic_tooltip_html(rid, rtier, is_equipped=True, compact_footer=True))

                rl = QHBoxLayout(row_card)
                rl.setContentsMargins(7, 4, 8, 4)
                rl.setSpacing(8)

                ric = QLabel()
                ric.setPixmap(load_pixmap("relics", rid, 30, 30, border_radius=5, border_hex="#F6C85F" if is_win else ("#64748B" if is_ban else rcol)))
                rl.addWidget(ric)

                rnm = QLabel(rdef.name + (f"  (Forge Lv {rtier})" if rtier > 0 else ""))
                if is_ban:
                    rnm.setStyleSheet("font-size: 11px; font-weight: 700; color: #64748B; text-decoration: line-through;")
                elif is_win:
                    rnm.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #F6C85F;")
                else:
                    rnm.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {rcol};")
                rl.addWidget(rnm, 1)

                if is_win:
                    rl.addWidget(_make_pill("★ CARRIED", "#F6C85F", "#3A2A12"))
                elif is_ban:
                    rl.addWidget(_make_pill("✕ BANISHED", "#E06C75", "#3A1722"))
                elif wheel_winner is None and can_toggle:
                    rl.addWidget(_make_pill("Banish", "#E06C75", "#24131B"))

                right_col.addWidget(row_card)

            right_col.addStretch(1)

            # Refund notice if unused Banish Seals were converted on spin
            if isinstance(banish_refund, dict) and banish_refund.get("count", 0) > 0 and not self._wheel_animating:
                ref_lbl = QLabel(
                    f"✦ {banish_refund['count']} unused Banish Seal(s) refunded: "
                    f"+{banish_refund['insight']} Insight  •  +{banish_refund['salvage']} Salvage"
                )
                ref_lbl.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #56D4E0;")
                right_col.addWidget(ref_lbl)

            # Spin Button (or Won summary pill)
            if wheel_winner is None:
                spin_lbl = (
                    f"★ CLAIM GUARANTEED: {RELICS[remaining_ids[0]].name}"
                    if len(remaining_ids) == 1
                    else f"🎡 SPIN RELIC WHEEL ({len(remaining_ids)} Relics)"
                )
                spin_btn = QPushButton(spin_lbl)
                spin_btn.setObjectName("primaryBtn")
                spin_btn.setMinimumHeight(38)
                spin_btn.clicked.connect(self._on_spin_continent_wheel)
                self._wheel_spin_btn = spin_btn
                right_col.addWidget(spin_btn)
            else:
                self._wheel_spin_btn = None

            split.addLayout(right_col, 1)
            play.addLayout(split)
        else:
            self._wheel_widget = None
            self._wheel_spin_btn = None
            empty_p = QLabel(f"No Relics carried — starting Continent {next_num} with a fresh pack.")
            empty_p.setStyleSheet("font-size: 11px; color: #94A3B8;")
            play.addWidget(empty_p)

        pw_lay.addWidget(picker)
        self._ceremony_spotlight = picker_wrap
        picker_wrap.overlay.set_active(needs_spin)
        lay.addWidget(picker_wrap)

        # 5. Bottom Action Row (explicitly shows locked reason + nudges Wheel if clicked early!)
        ready = not needs_spin

        def _nudge_picker() -> None:
            if self._ceremony_spotlight is not None:
                self._ceremony_spotlight.overlay.trigger_nudge_burst()

        cta_row = QHBoxLayout()
        cta_row.setSpacing(10)

        cit_btn = QPushButton("🏰 Visit Citadel First" if ready else "🔒 Visit Citadel (Spin Wheel First)")
        cit_btn.setMinimumHeight(36)
        if ready:
            cit_btn.clicked.connect(lambda _c=False: self._on_node_action("continue", goto_citadel=True))
        else:
            cit_btn.setStyleSheet("color: #94A3B8; background: #141923; border: 1px dashed #475569;")
            cit_btn.setToolTip(_wrap_tooltip_html("Spin the Relic Carry Wheel above first to unlock this button.", 240))
            cit_btn.clicked.connect(lambda _c=False: _nudge_picker())
        cta_row.addWidget(cit_btn, 1)

        sail_btn = QPushButton(
            f"⛵ Set Sail for Continent {next_num}: {next_name} →"
            if ready
            else f"🔒 Spin Wheel Above to Set Sail for Continent {next_num}"
        )
        sail_btn.setMinimumHeight(36)
        if ready:
            sail_btn.setObjectName("primaryBtn")
            sail_btn.clicked.connect(lambda _c=False: self._on_node_action("continue", goto_citadel=False))
        else:
            sail_btn.setStyleSheet("color: #94A3B8; background: #141923; border: 1px dashed #475569;")
            sail_btn.setToolTip(_wrap_tooltip_html("Spin the Relic Carry Wheel above first to unlock departure.", 240))
            sail_btn.clicked.connect(lambda _c=False: _nudge_picker())
        cta_row.addWidget(sail_btn, 2)

        lay.addLayout(cta_row)
        lay.addStretch(1)

        outer_lay.addWidget(center)
        outer_lay.addStretch(1)
        self._battle_stage_layout.addWidget(outer, 1)

    def _on_spin_continent_wheel(self) -> None:
        """Lock the Wheel result in the engine immediately (anti-save-scum) and run the 3.4s spin animation."""
        if self._wheel_animating:
            return
        ok, msg = resolve_node_choice(self._state, "spin_wheel", self._config, self._calibration)
        if not ok:
            self._status_message = msg
            self._status_lbl.setText(msg)
            return
        self._storage.save_state(self._state)
        self._on_state_changed()
        offer = self._state.active_node_offer or {}
        winner_rid = offer.get("wheel_result_relic_id")
        self._wheel_pending_msg = msg
        if self._wheel_widget is not None and winner_rid:
            self._wheel_animating = True
            if self._wheel_spin_btn is not None:
                self._wheel_spin_btn.setText("🎡 Spinning...")
                self._wheel_spin_btn.setEnabled(False)
            self._wheel_widget.start_spin(str(winner_rid), on_finished=self._on_wheel_spin_finished)
        else:
            self._persist_and_refresh(msg)

    def _on_wheel_spin_finished(self) -> None:
        self._wheel_animating = False
        self._persist_and_refresh(self._wheel_pending_msg or "Carry Relic Wheel finished!")

    def _rewatch_battle(self) -> None:
        offer = self._state.active_node_offer
        if isinstance(offer, dict):
            kind = offer.get("kind")
            self._force_rewatch_token = f"{kind}:{offer.get('node_id')}:{self._state.total_turns_resolved}"
        self._battle_revealed_id = None
        self._render_decision_panel()

    def keyPressEvent(self, event: Any) -> None:
        if self._battle_stage_container.isVisible():
            if self._active_arena is not None and self._active_arena.handle_key_press(event.key()):
                event.accept()
                return
            if (
                self._active_node_stage is not None
                and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and self._active_node_stage.skip_active_animation()
            ):
                event.accept()
                return
        super().keyPressEvent(event)

    def closeEvent(self, event: Any) -> None:
        self._map_canvas.stop_animations()
        self._decision_spotlight.overlay.stop()
        if self._ceremony_spotlight is not None:
            self._ceremony_spotlight.overlay.stop()
            self._ceremony_spotlight = None
        if self._wheel_widget is not None:
            self._wheel_widget.stop()
            self._wheel_widget = None
        if self._active_node_stage is not None:
            try:
                self._active_node_stage.stop()
            except Exception:
                pass
            self._active_node_stage = None
        for cov in list(self._outpost_deal_covers):
            try:
                cov.stop()
            except Exception:
                pass
        self._outpost_deal_covers.clear()
        self._wheel_animating = False
        self._force_rewatch_token = None
        self._active_arena = None
        _stop_descendant_timers(self)
        _clear_layout(self._battle_stage_layout)
        super().closeEvent(event)

    # --- Tab 2: De-Cluttered Citadel & Guild + Right-Side Dynamic Inspector ---

    def _render_citadel_tab(self) -> None:
        st = self._state
        self._party_rating_lbl.setText(f"Active Squad Power: {int(compute_party_combat_rating(st))}")

        for btn, key in (
            (self._sub_btn_party, "party"),
            (self._sub_btn_districts, "districts"),
            (self._sub_btn_relics, "relics"),
            (self._sub_btn_wonders, "wonders"),
        ):
            btn.setObjectName("subTabActive" if self._citadel_subview == key else "")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        _clear_layout(self._citadel_left_layout)
        _clear_layout(self._citadel_inspector_layout)

        if self._citadel_subview == "party":
            self._render_citadel_party_view()
            self._render_hero_inspector()
        elif self._citadel_subview == "districts":
            self._render_citadel_districts_view()
            self._render_district_inspector()
        elif self._citadel_subview == "relics":
            self._render_citadel_relic_forge_view()
            self._render_relic_forge_inspector()
        else:
            self._render_citadel_wonders_view()
            self._render_wonder_inspector()

    def _on_hero_card_dropped(self, src_cid: str, dst_cid: str) -> None:
        """Handle drag-and-drop between Reserve <-> Active (auto-swap) or Active <-> Active (reorder)."""
        cit = self._state.citadel
        party = cit.active_party
        src_active = src_cid in party
        dst_active = dst_cid in party
        if src_active and dst_active:
            ok, msg = reorder_party_member(self._state, src_cid, dst_cid)
        elif (not src_active) and dst_active:
            ok, msg = swap_party_member(self._state, src_cid, dst_cid)
        elif src_active and (not dst_active):
            ok, msg = swap_party_member(self._state, dst_cid, src_cid)
        else:
            return
        if ok:
            self._selected_hero_id = src_cid
            self._persist_and_refresh(msg)
        else:
            self._status_message = msg
            self._status_lbl.setText(msg)

    def _on_toggle_or_swap_party_member(self, class_id: str) -> None:
        """Bench an active Hero, add to an open slot, or open PartySwapDialog when 3/3 full."""
        cit = self._state.citadel
        if class_id not in cit.active_party and len(cit.active_party) >= 3:
            dlg = PartySwapDialog(self, self._state, incoming_class_id=class_id)
            if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.selected_bench_id:
                return
            ok, msg = swap_party_member(self._state, class_id, dlg.selected_bench_id)
            if ok:
                self._persist_and_refresh(msg)
            else:
                self._status_message = msg
                self._status_lbl.setText(msg)
            return
        self._handle_citadel(toggle_party_member, class_id)

    def _render_citadel_party_view(self) -> None:
        st = self._state
        cit = st.citadel
        cont = st.continent

        # Prominent Active 3-Hero Party Showcase Stage (supports Drag & Drop Swap + Reorder!)
        hdr1 = QLabel(
            f"ACTIVE EXPEDITION SQUAD ({len(cit.active_party)} / 3)  —  Click to Inspect or Drag Reserve ↔ Active to Swap"
        )
        hdr1.setStyleSheet("font-size: 12px; font-weight: 800; color: #F6C85F; letter-spacing: 0.6px;")
        self._citadel_left_layout.addWidget(hdr1)

        active_row = QHBoxLayout()
        active_row.setSpacing(10)
        for cid in cit.active_party[:3]:
            if cid not in GUILD_CLASSES:
                continue
            stats = compute_hero_combat_stats(st, cid)
            cur_hp = cont.hero_hp.get(cid, stats["max_hp"]) if cont else stats["max_hp"]
            selected = cid == self._selected_hero_id
            has_ultra = bool(stats["has_weapon"] or stats["awakened"])

            drag_pix = load_pixmap("heroes", cid, 52, 52, border_radius=8, border_hex="#56D4E0")
            card = _DraggableHeroCard(
                class_id=cid,
                on_click=lambda k=cid: self._select_hero(k),
                on_drop_hero=self._on_hero_card_dropped,
                draggable=True,
                drag_pixmap=drag_pix,
            )
            card.setProperty("class", "gameCardSelected" if selected else ("gameCardUltraMythic" if has_ultra else "gameCardGold"))
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(6)

            top = QHBoxLayout()
            port = QLabel()
            port.setPixmap(
                load_pixmap(
                    "heroes",
                    cid,
                    68,
                    68,
                    border_radius=9,
                    border_hex=RARITY_COLORS["ultra_mythic"] if has_ultra else "#F6C85F",
                )
            )
            top.addWidget(port)

            mc = QVBoxLayout()
            mc.setSpacing(2)
            nl = QLabel(stats["name"])
            nl.setStyleSheet("font-weight: 800; font-size: 13px; color: #FFE8A3;")
            rl = QLabel(f"Rank {stats['rank']} • {stats['role']}")
            rl.setStyleSheet("font-size: 10px; font-weight: 700; color: #CBD5E1;")
            mc.addWidget(nl)
            mc.addWidget(rl)
            if has_ultra:
                badges = ("🔥 Weapon " if stats["has_weapon"] else "") + ("✦ Awakened" if stats["awakened"] else "")
                mc.addWidget(_make_pill(badges.strip(), RARITY_COLORS["ultra_mythic"], "#2A1414"))
            top.addLayout(mc, 1)
            cl.addLayout(top)

            hp_bar = QProgressBar()
            hp_bar.setObjectName("hpBar")
            hp_bar.setMaximum(max(1, stats["max_hp"]))
            hp_bar.setValue(max(0, min(stats["max_hp"], cur_hp)))
            hp_bar.setFormat(f"♥ {cur_hp} / {stats['max_hp']} HP")
            cl.addWidget(hp_bar)

            srow = QHBoxLayout()
            srow.setSpacing(4)
            srow.addWidget(_make_stat_chip(f"ATK {stats['atk']}"))
            srow.addWidget(_make_stat_chip(f"DEF {stats['defense']}"))
            srow.addWidget(_make_stat_chip(f"CRIT {int(round(stats['crit'] * 100))}%"))
            srow.addStretch(1)
            cl.addLayout(srow)
            active_row.addWidget(card)

        self._citadel_left_layout.addLayout(active_row)

        # Clean Reserve & Recruitable Roster (2-Column spacious cards — drag unlocked Reserve onto Active to swap!)
        hdr2 = QLabel("RESERVE & RECRUITABLE GUILD ROSTER  —  Drag any Unlocked Hero onto an Active Hero above to Swap")
        hdr2.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #94A3B8; letter-spacing: 0.5px; margin-top: 8px;")
        self._citadel_left_layout.addWidget(hdr2)

        reserve_ids = [cid for cid in GUILD_CLASSES if cid not in cit.active_party]
        r_grid = QGridLayout()
        r_grid.setSpacing(8)
        for idx, cid in enumerate(reserve_ids):
            cdef = GUILD_CLASSES[cid]
            unlocked = cid in cit.unlocked_classes
            selected = cid == self._selected_hero_id
            rank = cit.class_ranks.get(cid, 1)
            has_ultra = (cid in cit.unlocked_weapons) or (cid in cit.awakened_skills)

            drag_pix = load_pixmap("heroes", cid, 50, 50, border_radius=8, border_hex="#56D4E0") if unlocked else None
            card = _DraggableHeroCard(
                class_id=cid,
                on_click=lambda k=cid: self._select_hero(k),
                on_drop_hero=self._on_hero_card_dropped if unlocked else None,
                draggable=unlocked,
                drag_pixmap=drag_pix,
            )
            card.setProperty("class", "gameCardSelected" if selected else ("gameCardUltraMythic" if has_ultra else "gameCard"))
            cl = QHBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(10)

            p_col = RARITY_COLORS["ultra_mythic"] if has_ultra else ("#C084FC" if cdef.tier == "prestige" else "#475569")
            port = QLabel()
            port.setPixmap(load_pixmap("heroes", cid, 54, 54, border_radius=8, border_hex=p_col))
            cl.addWidget(port)

            mc = QVBoxLayout()
            mc.setSpacing(2)
            t = QLabel(f"{cdef.name} (Rank {rank})" if unlocked else f"🔒 {cdef.name}")
            t.setStyleSheet("font-weight: 800; font-size: 12px; color: #F8FAFC;")
            r = QLabel(f"{cdef.tier.upper()} • {cdef.role}" + ("  •  Drag to Swap" if unlocked else ""))
            r.setStyleSheet(f"font-size: 10px; font-weight: 700; color: {'#C084FC' if cdef.tier == 'prestige' else '#94A3B8'};")
            sk = QLabel(f"Skill: {cdef.skill_name}")
            sk.setStyleSheet("font-size: 10px; color: #94A3B8;")
            mc.addWidget(t)
            mc.addWidget(r)
            mc.addWidget(sk)
            cl.addLayout(mc, 1)
            r_grid.addWidget(card, idx // 2, idx % 2)

        self._citadel_left_layout.addLayout(r_grid)
        self._citadel_left_layout.addStretch(1)

    def _render_hero_inspector(self) -> None:
        st = self._state
        cit = st.citadel
        cid = self._selected_hero_id if self._selected_hero_id in GUILD_CLASSES else "vanguard"
        cdef = GUILD_CLASSES[cid]
        unlocked = cid in cit.unlocked_classes
        active = cid in cit.active_party
        rank = cit.class_ranks.get(cid, 1)
        cur = compute_hero_combat_stats(st, cid, rank_override=rank)
        nxt = compute_hero_combat_stats(st, cid, rank_override=min(HERO_MAX_RANK, rank + 1))

        # Hero Banner
        top = QHBoxLayout()
        port = QLabel()
        port.setPixmap(load_pixmap("heroes", cid, 82, 82, border_radius=10, border_hex="#F6C85F" if active else "#56D4E0"))
        top.addWidget(port)
        hc = QVBoxLayout()
        hc.setSpacing(2)
        hl = QLabel(cdef.name)
        hl.setStyleSheet("font-size: 16px; font-weight: 800; color: #F6C85F;")
        sub = QLabel(f"{cdef.tier.title()} Class • {cdef.role}" + (f" • Rank {rank}/{HERO_MAX_RANK}" if unlocked else " • Locked"))
        sub.setStyleSheet("font-size: 11px; color: #CBD5E1; font-weight: 600;")
        desc = QLabel(cdef.description)
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hc.addWidget(hl)
        hc.addWidget(sub)
        hc.addWidget(desc)
        top.addLayout(hc, 1)
        self._citadel_inspector_layout.addLayout(top)

        # Signature Skill & Ultra-Mythic Heirloom Box (Fiery Red-Orange particle aura when unlocked!)
        has_ultra_heirloom = bool(cur["awakened"] or cur["has_weapon"])
        sk_box: QFrame
        if has_ultra_heirloom:
            sk_box = _ParticleAuraFrame("ultra_mythic", active=True, radius=9)
            sk_box.setStyleSheet(
                "QFrame { background-color: #261213; border: 2px solid #FF5A36; border-radius: 9px; }"
            )
        else:
            sk_box = QFrame()
            sk_box.setProperty("class", "gameCard")
        sl = QVBoxLayout(sk_box)
        sl.setContentsMargins(10, 8, 10, 8)
        sl.setSpacing(4)
        stitle = QLabel(f"Signature Skill: {cur['skill_name']}" + ("  🔥 AWAKENED" if cur["awakened"] else ""))
        stitle.setStyleSheet(
            f"font-weight: 800; font-size: 12px; color: {'#FF8A4C' if cur['awakened'] else '#56D4E0'}; "
            "border: none; background: transparent;"
        )
        sdesc = QLabel(cur["skill_desc"])
        sdesc.setWordWrap(True)
        sdesc.setStyleSheet("font-size: 11px; color: #CBD5E1; border: none; background: transparent;")
        sl.addWidget(stitle)
        sl.addWidget(sdesc)

        if cur["has_weapon"]:
            w_lbl = QLabel(f"🔥 Ultra-Mythic Weapon: {cdef.mythic_weapon_name} — {cdef.mythic_weapon_desc}")
            w_lbl.setWordWrap(True)
            w_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #FFE4D6; border: none; background: transparent;")
        else:
            w_lbl = QLabel(f"🔒 Ultra-Mythic Weapon ({cdef.mythic_weapon_name}): Ultra-rare world discovery")
            w_lbl.setWordWrap(True)
            w_lbl.setStyleSheet("font-size: 10px; color: #64748B; border: none; background: transparent;")
        sl.addWidget(w_lbl)
        self._citadel_inspector_layout.addWidget(sk_box)

        # Explicit Current -> Next Rank Stat Comparison Table!
        tbl_hdr = QLabel(
            f"Promotion Preview: Rank {rank} → Rank {rank + 1}" if (unlocked and rank < HERO_MAX_RANK) else "Combat & Campaign Stats"
        )
        tbl_hdr.setStyleSheet("font-size: 12px; font-weight: 800; color: #F6C85F; margin-top: 4px;")
        self._citadel_inspector_layout.addWidget(tbl_hdr)

        stat_box = QFrame()
        stat_box.setProperty("class", "gameCard")
        gl = QGridLayout(stat_box)
        gl.setContentsMargins(10, 8, 10, 8)
        gl.setSpacing(5)

        rows = [
            ("Max Vitality (HP)", f"{cur['max_hp']}", f"{nxt['max_hp']}", f"+{nxt['max_hp'] - cur['max_hp']}"),
            ("Attack (ATK)", f"{cur['atk']}", f"{nxt['atk']}", f"+{nxt['atk'] - cur['atk']}"),
            ("Armor (DEF)", f"{cur['defense']}", f"{nxt['defense']}", f"+{nxt['defense'] - cur['defense']}"),
            ("Crit Chance", f"{cur['crit']*100:.1f}%", f"{nxt['crit']*100:.1f}%", f"+{(nxt['crit']-cur['crit'])*100:.1f}%"),
            ("Dodge Chance", f"{cur['dodge']*100:.0f}%", f"{nxt['dodge']*100:.0f}%", "—"),
            ("Skill Power", f"{int(round(cur['skill_power_mult']*100))}%", f"{int(round(nxt['skill_power_mult']*100))}%", f"+{int(round((nxt['skill_power_mult']-cur['skill_power_mult'])*100))}%"),
            ("Anki Passive", f"{cur['passive_scale_pct']}%", f"{nxt['passive_scale_pct']}%", f"+{nxt['passive_scale_pct'] - cur['passive_scale_pct']}%"),
        ]
        for r_i, (name, cur_s, nxt_s, delta_s) in enumerate(rows):
            n_l = QLabel(name)
            n_l.setStyleSheet("font-size: 11px; color: #94A3B8; font-weight: 600;")
            c_l = QLabel(cur_s)
            c_l.setStyleSheet("font-size: 11px; color: #F8FAFC; font-weight: 700;")
            gl.addWidget(n_l, r_i, 0)
            gl.addWidget(c_l, r_i, 1)
            if unlocked and rank < HERO_MAX_RANK:
                arr = QLabel(f"→  {nxt_s}  ({delta_s})")
                arr.setStyleSheet("font-size: 11px; color: #6BBF7A; font-weight: 700;")
                gl.addWidget(arr, r_i, 2)
        self._citadel_inspector_layout.addWidget(stat_box)

        # Action Buttons with Clear Affordability Costs
        if not unlocked:
            cost_panel, can_rec = _build_material_cost_panel(
                st.resources,
                {"gold": cdef.unlock_gold, "insight": cdef.unlock_insight},
                title="RECRUIT COST",
                columns=2,
            )
            self._citadel_inspector_layout.addWidget(cost_panel)

            rec_btn = QPushButton(f"Recruit {cdef.name}")
            rec_btn.setObjectName("primaryBtn")
            rec_btn.setEnabled(can_rec)
            rec_btn.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(unlock_guild_class, k))
            self._citadel_inspector_layout.addWidget(rec_btn)
        else:
            if rank < HERO_MAX_RANK:
                rc = hero_promotion_cost(rank)
                cost_panel, can_pro = _build_material_cost_panel(
                    st.resources,
                    rc,
                    title=f"PROMOTION COST (RANK {rank + 1})",
                    columns=2,
                )
                self._citadel_inspector_layout.addWidget(cost_panel)

                pro_btn = QPushButton(f"⬆ Promote {cdef.name} to Rank {rank + 1}")
                pro_btn.setObjectName("primaryBtn")
                pro_btn.setEnabled(can_pro)
                pro_btn.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(promote_guild_class, k))
                self._citadel_inspector_layout.addWidget(pro_btn)

            tog_btn = QPushButton("Move to Reserve (Bench)" if active else "⚔ Add to Active Squad")
            tog_btn.clicked.connect(lambda _c=False, k=cid: self._on_toggle_or_swap_party_member(k))
            self._citadel_inspector_layout.addWidget(tog_btn)

        self._citadel_inspector_layout.addStretch(1)

    def _render_citadel_districts_view(self) -> None:
        st = self._state
        cit = st.citadel

        hdr = QLabel("CITADEL DISTRICTS — Permanent Upgrades & Arcane Exchange")
        hdr.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px;")
        self._citadel_left_layout.addWidget(hdr)

        d_grid = QGridLayout()
        d_grid.setContentsMargins(0, 0, 0, 0)
        d_grid.setSpacing(8)

        for idx, (did, ddef) in enumerate(CITADEL_DISTRICTS.items()):
            lvl = cit.districts.get(did, 1)
            selected = did == self._selected_district_id
            at_max = lvl >= ddef.max_level

            # Order materials: Primary first, then Secondary (Sub) material(s)
            ordered_mats: list[str] = []
            if ddef.primary_resource in ddef.base_cost:
                ordered_mats.append(ddef.primary_resource)
            for rk in ddef.base_cost:
                if rk not in ordered_mats:
                    ordered_mats.append(rk)

            mat_html_parts: list[str] = []
            mat_plain_parts: list[str] = []
            for m_idx, rk in enumerate(ordered_mats):
                m_icon, m_name, m_col = _RESOURCE_UI_META.get(rk, ("•", rk.title(), "#CBD5E1"))
                if m_idx == 0:
                    mat_html_parts.append(f"<span style='color:{m_col};font-weight:800;'>{m_icon} {m_name}</span>")
                    mat_plain_parts.append(f"{m_icon} {m_name} (Primary)")
                else:
                    mat_html_parts.append(
                        f"<span style='color:#64748B;'>+</span> "
                        f"<span style='color:{m_col};font-weight:700;'>{m_icon} {m_name}</span>"
                    )
                    mat_plain_parts.append(f"{m_icon} {m_name} (Sub)")
            mats_html = " ".join(mat_html_parts)

            can_upgrade = False
            if not at_max:
                dcost = district_upgrade_cost(did, lvl)
                can_upgrade = all(float(getattr(st.resources, rk, 0.0)) + 1e-6 >= rv for rk, rv in dcost.items())

            card = _ClickableCard(lambda k=did: self._select_district(k))
            card.setProperty("class", "gameCardSelected" if selected else ("gameCardGold" if at_max else "gameCard"))
            card.setToolTip(
                build_rich_tooltip_html(
                    ddef.name,
                    subtitle=f"LEVEL {lvl} / {ddef.max_level}",
                    bullets=[
                        (ddef.stat_tag, ""),
                        ("Upgrade Materials: " + " + ".join(mat_plain_parts), ""),
                    ],
                    description=ddef.subtitle,
                    accent_hex="#D4A853",
                )
            )
            cl = QHBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(10)

            art = QLabel()
            art.setStyleSheet("border: none; background: transparent;")
            art.setPixmap(load_pixmap("districts", did, 50, 50, border_radius=8, border_hex="#D4A853" if (selected or at_max) else "#4A5B7A"))
            cl.addWidget(art)

            mc = QVBoxLayout()
            mc.setSpacing(4)

            top_row = QHBoxLayout()
            top_row.setSpacing(5)
            t = QLabel(ddef.name)
            t.setStyleSheet("font-weight: 800; font-size: 12px; color: #F8FAFC; border: none; background: transparent;")
            top_row.addWidget(t)
            top_row.addStretch(1)
            top_row.addWidget(_make_stat_chip(f"Lv {lvl}/{ddef.max_level}", "brass" if at_max else "neutral"))
            mc.addLayout(top_row)

            mat_row = QHBoxLayout()
            mat_row.setSpacing(5)
            mat_lbl = QLabel(mats_html)
            mat_lbl.setTextFormat(Qt.TextFormat.RichText)
            mat_lbl.setStyleSheet("font-size: 10px; border: none; background: transparent;")
            mat_row.addWidget(mat_lbl)
            mat_row.addStretch(1)
            if at_max:
                mat_row.addWidget(_make_stat_chip("MAX", "brass"))
            elif can_upgrade:
                mat_row.addWidget(_make_stat_chip("⬆ Ready", "emerald"))
            mc.addLayout(mat_row)

            bar = QProgressBar()
            bar.setFixedHeight(5)
            bar.setTextVisible(False)
            bar.setMaximum(max(1, ddef.max_level))
            bar.setValue(min(ddef.max_level, lvl))
            mc.addWidget(bar)

            cl.addLayout(mc, 1)
            d_grid.addWidget(card, idx // 2, idx % 2)

        self._citadel_left_layout.addLayout(d_grid)

        # Citadel Arcane Exchange — pinned full-width card right beneath the 3x2 grid (always above the fold!)
        ex_selected = self._selected_district_id == "arcane_exchange"
        ex_card = _ClickableCard(lambda: self._select_district("arcane_exchange"))
        ex_card.setProperty("class", "gameCardSelected" if ex_selected else "gameCard")
        ex_card.setToolTip(
            build_rich_tooltip_html(
                "Arcane Exchange",
                subtitle=f"{CITADEL_EXCHANGE_RATE:.1f} : 1 SURPLUS CONVERSION",
                description="Convert surplus Gold or Insight into scarce Salvage, Grit, Gold, or Insight.",
                accent_hex="#D4A853",
            )
        )
        el = QHBoxLayout(ex_card)
        el.setContentsMargins(11, 8, 11, 8)
        el.setSpacing(11)

        ex_art = QLabel()
        ex_art.setStyleSheet("border: none; background: transparent;")
        ex_art.setPixmap(load_pixmap("districts", "arcane_exchange", 52, 52, border_radius=8, border_hex="#D4A853" if ex_selected else "#4A5B7A"))
        el.addWidget(ex_art)

        ex_mc = QVBoxLayout()
        ex_mc.setSpacing(4)
        ex_top = QHBoxLayout()
        ex_top.setSpacing(6)
        ex_t = QLabel("✦ Citadel Arcane Exchange")
        ex_t.setStyleSheet("font-weight: 800; font-size: 12.5px; color: #E7C87B; border: none; background: transparent;")
        ex_top.addWidget(ex_t)
        ex_top.addWidget(_make_stat_chip(f"{CITADEL_EXCHANGE_RATE:.1f} : 1 Rate", "brass"))
        ex_top.addStretch(1)
        ex_max_gold = _max_citadel_exchange_gain(st.resources.gold)
        ex_max_ins = _max_citadel_exchange_gain(st.resources.insight)
        if ex_max_gold > 0 or ex_max_ins > 0:
            ex_top.addWidget(_make_stat_chip("Open for Trade", "emerald"))
        ex_mc.addLayout(ex_top)

        ex_sub = QLabel(
            "<span style='color:#F6C85F;font-weight:700;'>🪙 Gold</span> "
            "<span style='color:#64748B;'>/</span> "
            "<span style='color:#56D4E0;font-weight:700;'>✦ Insight</span> "
            "<span style='color:#94A3B8;'>→ Convert surpluses into</span> "
            "<span style='color:#C084FC;font-weight:700;'>◈ Salvage</span>"
            "<span style='color:#64748B;'>, </span>"
            "<span style='color:#E06C75;font-weight:700;'>🔥 Grit</span>"
            "<span style='color:#64748B;'>, </span>"
            "<span style='color:#F6C85F;font-weight:700;'>🪙 Gold</span>"
            "<span style='color:#64748B;'>, or </span>"
            "<span style='color:#56D4E0;font-weight:700;'>✦ Insight</span>"
        )
        ex_sub.setTextFormat(Qt.TextFormat.RichText)
        ex_sub.setStyleSheet("font-size: 10.5px; border: none; background: transparent;")
        ex_mc.addWidget(ex_sub)

        el.addLayout(ex_mc, 1)
        self._citadel_left_layout.addWidget(ex_card)

        self._citadel_left_layout.addStretch(1)

    def _render_district_inspector(self) -> None:
        st = self._state
        if self._selected_district_id == "arcane_exchange":
            top = QHBoxLayout()
            art = QLabel()
            art.setStyleSheet("border: none; background: transparent;")
            art.setPixmap(load_pixmap("districts", "arcane_exchange", 72, 72, border_radius=10, border_hex="#D4A853"))
            top.addWidget(art)
            mc = QVBoxLayout()
            mc.setSpacing(3)
            hdr_r = QHBoxLayout()
            hdr_r.setSpacing(6)
            t = QLabel("Citadel Arcane Exchange")
            t.setStyleSheet("font-size: 15px; font-weight: 800; color: #E7C87B;")
            hdr_r.addWidget(t)
            hdr_r.addStretch(1)
            hdr_r.addWidget(_make_stat_chip(f"{CITADEL_EXCHANGE_RATE:.1f} : 1", "brass"))
            mc.addLayout(hdr_r)
            d = QLabel(
                "Convert late-campaign Gold or Insight surpluses into scarce materials. "
                "Outpost Caravans always offer better rates."
            )
            d.setWordWrap(True)
            d.setStyleSheet("font-size: 11px; color: #CBD5E1;")
            mc.addWidget(d)
            top.addLayout(mc, 1)
            self._citadel_inspector_layout.addLayout(top)

            # Live 4-Resource Stockpile Strip
            bal_row = QHBoxLayout()
            bal_row.setSpacing(6)
            for rk in ("gold", "grit", "insight", "salvage"):
                icon, rname, rcol = _RESOURCE_UI_META[rk]
                val = int(getattr(st.resources, rk, 0.0))
                tile = QFrame()
                tile.setStyleSheet(
                    "QFrame { background-color: #131A27; border: 1px solid #2A364F; border-radius: 7px; }"
                )
                tl = QVBoxLayout(tile)
                tl.setContentsMargins(6, 5, 6, 5)
                tl.setSpacing(1)
                n_lbl = QLabel(f"{icon} {rname}")
                n_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                n_lbl.setStyleSheet(f"font-size: 9.5px; font-weight: 700; color: {rcol}; border: none; background: transparent;")
                v_lbl = QLabel(f"{val:,}")
                v_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                v_lbl.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #F8FAFC; border: none; background: transparent;")
                tl.addWidget(n_lbl)
                tl.addWidget(v_lbl)
                bal_row.addWidget(tile, 1)
            self._citadel_inspector_layout.addLayout(bal_row)

            # Source Toggle Bar (Spend Gold vs Spend Insight)
            src_key = self._exchange_source_res if self._exchange_source_res in ("gold", "insight") else "gold"
            tog_row = QHBoxLayout()
            tog_row.setSpacing(6)
            for s_key in ("gold", "insight"):
                s_icon, s_name, _s_col = _RESOURCE_UI_META[s_key]
                have_s = int(getattr(st.resources, s_key, 0.0))
                tb = QPushButton(f"{s_icon} Spend {s_name} ({have_s:,})")
                if src_key == s_key:
                    tb.setObjectName("subTabActive")
                tb.clicked.connect(lambda _c=False, sk=s_key: self._set_exchange_source(sk))
                tog_row.addWidget(tb, 1)
            self._citadel_inspector_layout.addLayout(tog_row)

            # 3 Spacious Target Rows for Selected Source (Zero Scroll!)
            src_icon, src_name, src_col = _RESOURCE_UI_META[src_key]
            have_src = float(getattr(st.resources, src_key, 0.0))
            have_src_int = int(have_src)
            max_gain = _max_citadel_exchange_gain(have_src, CITADEL_EXCHANGE_RATE)
            max_cost = int(round(max_gain * CITADEL_EXCHANGE_RATE)) if max_gain >= 10 else 0
            targets = ("salvage", "grit", "insight") if src_key == "gold" else ("salvage", "grit", "gold")

            desk = QFrame()
            desk.setStyleSheet(
                "QFrame { background-color: #131A27; border: 1px solid #2A364F; border-radius: 9px; }"
            )
            dl = QVBoxLayout(desk)
            dl.setContentsMargins(10, 9, 10, 10)
            dl.setSpacing(8)

            dhdr = QHBoxLayout()
            dhdr_lbl = QLabel(f"CONVERT {src_icon} {src_name.upper()} INTO:")
            dhdr_lbl.setStyleSheet(
                f"font-size: 10px; font-weight: 800; color: {src_col}; letter-spacing: 0.7px; "
                "border: none; background: transparent;"
            )
            dhdr.addWidget(dhdr_lbl)
            dhdr.addStretch(1)
            min_cost = int(round(10 * CITADEL_EXCHANGE_RATE))
            dhdr.addWidget(_make_stat_chip(f"Min: -{min_cost} → +10", "neutral"))
            dl.addLayout(dhdr)

            for dst_key in targets:
                dst_icon, dst_name, dst_col = _RESOURCE_UI_META[dst_key]
                have_dst = int(getattr(st.resources, dst_key, 0.0))

                row_card = QFrame()
                row_card.setStyleSheet(
                    "QFrame { background-color: #182233; border: 1px solid #2E3E5A; border-radius: 7px; }"
                )
                rl = QVBoxLayout(row_card)
                rl.setContentsMargins(9, 7, 9, 8)
                rl.setSpacing(6)

                rtop = QHBoxLayout()
                rtop.setSpacing(6)
                lbl = QLabel(f"→  {dst_icon} {dst_name}")
                lbl.setStyleSheet(
                    f"font-size: 12px; font-weight: 800; color: {dst_col}; border: none; background: transparent;"
                )
                rtop.addWidget(lbl)
                rtop.addStretch(1)
                h_lbl = QLabel(f"Have {have_dst:,}")
                h_lbl.setStyleSheet(
                    "font-size: 10px; font-weight: 600; color: #94A3B8; border: none; background: transparent;"
                )
                rtop.addWidget(h_lbl)
                rl.addLayout(rtop)

                brow = QHBoxLayout()
                brow.setSpacing(6)
                for gain in (100, 500):
                    cost_amt = int(round(gain * CITADEL_EXCHANGE_RATE))
                    b = QPushButton(f"+{gain:,}  (-{cost_amt:,})")
                    b.setEnabled(have_src + 1e-6 >= cost_amt)
                    b.setToolTip(
                        f"Spend {cost_amt:,} {src_name} ({have_src_int:,} → {max(0, have_src_int - cost_amt):,})\n"
                        f"Receive +{gain:,} {dst_name} ({have_dst:,} → {have_dst + gain:,})"
                    )
                    b.clicked.connect(
                        lambda _c=False, f=src_key, t_r=dst_key, g=gain: self._handle_citadel(
                            exchange_citadel_resources, f, t_r, g
                        )
                    )
                    brow.addWidget(b, 1)

                b_max = QPushButton(f"Max +{max_gain:,}" if max_gain >= 10 else "Max (—)")
                b_max.setObjectName("primaryBtn" if max_gain >= 10 else "")
                b_max.setEnabled(max_gain >= 10)
                if max_gain >= 10:
                    b_max.setToolTip(
                        f"Spend {max_cost:,} {src_name} ({have_src_int:,} → {max(0, have_src_int - max_cost):,})\n"
                        f"Receive +{max_gain:,} {dst_name} ({have_dst:,} → {have_dst + max_gain:,})"
                    )
                    b_max.clicked.connect(
                        lambda _c=False, f=src_key, t_r=dst_key, g=max_gain: self._handle_citadel(
                            exchange_citadel_resources, f, t_r, g
                        )
                    )
                else:
                    b_max.setToolTip(f"Requires at least {min_cost:,} {src_name} for the minimum +10 {dst_name} trade.")
                brow.addWidget(b_max, 1)

                rl.addLayout(brow)
                dl.addWidget(row_card)

            self._citadel_inspector_layout.addWidget(desk)
            self._citadel_inspector_layout.addStretch(1)
            return

        did = self._selected_district_id if self._selected_district_id in CITADEL_DISTRICTS else "hall_of_heroes"
        ddef = CITADEL_DISTRICTS[did]
        lvl = st.citadel.districts.get(did, 1)

        # Build Primary + Sub material display list
        ordered_mats: list[str] = []
        if ddef.primary_resource in ddef.base_cost:
            ordered_mats.append(ddef.primary_resource)
        for rk in ddef.base_cost:
            if rk not in ordered_mats:
                ordered_mats.append(rk)

        top = QHBoxLayout()
        art = QLabel()
        art.setStyleSheet("border: none; background: transparent;")
        art.setPixmap(load_pixmap("districts", did, 80, 80, border_radius=10, border_hex="#D4A853"))
        top.addWidget(art)
        mc = QVBoxLayout()
        mc.setSpacing(3)
        t = QLabel(ddef.name)
        t.setStyleSheet("font-size: 16px; font-weight: 800; color: #E7C87B;")
        sub = QLabel(f"Level {lvl} of {ddef.max_level}")
        sub.setStyleSheet("font-size: 11px; color: #CBD5E1; font-weight: 700;")
        d = QLabel(ddef.subtitle)
        d.setWordWrap(True)
        d.setStyleSheet("font-size: 11px; color: #94A3B8;")
        mc.addWidget(t)
        mc.addWidget(sub)
        mc.addWidget(d)
        top.addLayout(mc, 1)
        self._citadel_inspector_layout.addLayout(top)

        # Explicit Primary & Sub Material Strip
        mat_parts: list[str] = []
        for m_i, rk in enumerate(ordered_mats):
            m_ic, m_nm, m_col = _RESOURCE_UI_META.get(rk, ("•", rk.title(), "#CBD5E1"))
            role_lbl = "Primary" if m_i == 0 else "Sub"
            mat_parts.append(
                f"<span style='color:#94A3B8;'>{role_lbl}:</span> "
                f"<span style='color:{m_col};font-weight:800;'>{m_ic} {m_nm}</span>"
            )
        mat_strip = QLabel("   •   ".join(mat_parts))
        mat_strip.setTextFormat(Qt.TextFormat.RichText)
        mat_strip.setStyleSheet(
            "font-size: 10.5px; background: #131A27; border: 1px solid #2A364F; "
            "border-radius: 7px; padding: 5px 9px;"
        )
        self._citadel_inspector_layout.addWidget(mat_strip)

        cur_lines = _district_bonus_lines(did, lvl)
        nxt_lines = _district_bonus_lines(did, min(ddef.max_level, lvl + 1))

        box = QFrame()
        box.setProperty("class", "gameCard")
        gl = QGridLayout(box)
        gl.setContentsMargins(10, 8, 10, 8)
        gl.setSpacing(6)
        for i, ((k, cv), (_, nv)) in enumerate(zip(cur_lines, nxt_lines)):
            gl.addWidget(QLabel(k), i, 0)
            cl = QLabel(cv)
            cl.setStyleSheet("font-weight: 700; color: #F8FAFC;")
            gl.addWidget(cl, i, 1)
            if lvl < ddef.max_level:
                nl = QLabel(f"→  {nv}")
                nl.setStyleSheet("font-weight: 800; color: #6BBF7A;")
                gl.addWidget(nl, i, 2)
        self._citadel_inspector_layout.addWidget(box)

        if lvl < ddef.max_level:
            cost_dict = district_upgrade_cost(did, lvl)
            ordered_cost = {rk: cost_dict[rk] for rk in ordered_mats if rk in cost_dict}
            for rk, rv in cost_dict.items():
                if rk not in ordered_cost:
                    ordered_cost[rk] = rv
            cost_panel, can_pay = _build_material_cost_panel(
                st.resources,
                ordered_cost,
                title=f"UPGRADE COST (LEVEL {lvl + 1})",
                columns=2,
                primary_key=ddef.primary_resource,
            )
            self._citadel_inspector_layout.addWidget(cost_panel)

            up_btn = QPushButton(f"⬆ Upgrade {ddef.name} to Level {lvl + 1}")
            up_btn.setObjectName("primaryBtn")
            up_btn.setEnabled(can_pay)
            up_btn.clicked.connect(lambda _c=False, k=did: self._handle_citadel(upgrade_district, k))
            self._citadel_inspector_layout.addWidget(up_btn)
        else:
            self._citadel_inspector_layout.addWidget(_make_stat_chip("★ MAXIMUM LEVEL REACHED", "brass"))

        self._citadel_inspector_layout.addStretch(1)

    def _render_citadel_relic_forge_view(self) -> None:
        st = self._state
        cit = st.citadel
        equipped = set(st.continent.expedition_relics) if st.continent else set()
        discovered = [rid for rid in cit.discovered_relics if rid in RELICS]
        for rid in equipped:
            if rid in RELICS and rid not in discovered:
                discovered.append(rid)

        hdr = QLabel(
            f"RELIC TEMPERING FORGE ({len(discovered)} / {len(RELICS)} Discovered)"
        )
        hdr.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px;")
        self._citadel_left_layout.addWidget(hdr)

        if not discovered:
            empty = QLabel("Discover Expedition Relics from Outposts, Shrines, or Bosses to unlock permanent Tempering.")
            empty.setWordWrap(True)
            empty.setStyleSheet("font-size: 11.5px; color: #94A3B8; padding: 10px 4px;")
            self._citadel_left_layout.addWidget(empty)
            self._citadel_left_layout.addStretch(1)
            return

        rarity_rank = {"mythic": 0, "rare": 1, "uncommon": 2, "common": 3}
        discovered.sort(key=lambda r: (0 if r in equipped else 1, rarity_rank.get(RELICS[r].rarity, 4), RELICS[r].name))
        if self._selected_forge_relic_id not in discovered:
            self._selected_forge_relic_id = discovered[0]

        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, rid in enumerate(discovered):
            rdef = RELICS[rid]
            tier = int(cit.forged_relic_levels.get(rid, 0))
            rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
            selected = rid == self._selected_forge_relic_id
            is_eq = rid in equipped

            card = _ClickableCard(lambda k=rid: self._select_forge_relic(k))
            if selected:
                card.setStyleSheet(
                    f"QFrame {{ background-color: #23201A; border: 1.8px solid #D4A853; border-radius: 9px; }}"
                )
            elif rdef.rarity == "mythic":
                card.setStyleSheet(
                    "QFrame { background-color: #1F162E; border: 1.3px solid #C084FC; border-radius: 9px; }"
                )
            else:
                card.setStyleSheet(
                    f"QFrame {{ background-color: #171E2D; border: 1.2px solid {rcol}; border-radius: 9px; }}"
                )
            card.setToolTip(_build_relic_tooltip_html(rid, tier, is_equipped=is_eq, compact_footer=True))
            cl = QHBoxLayout(card)
            cl.setContentsMargins(9, 7, 9, 7)
            cl.setSpacing(9)

            ic = QLabel()
            ic.setStyleSheet("border: none; background: transparent;")
            ic.setPixmap(load_pixmap("relics", rid, 48, 48, border_radius=8, border_hex=rcol))
            cl.addWidget(ic)

            mc = QVBoxLayout()
            mc.setSpacing(4)
            top_r = QHBoxLayout()
            top_r.setSpacing(5)
            nm = QLabel(rdef.name)
            nm.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {rcol}; border: none; background: transparent;")
            top_r.addWidget(nm)
            top_r.addStretch(1)
            mc.addLayout(top_r)

            meta_row = QHBoxLayout()
            meta_row.setSpacing(4)
            meta_row.addWidget(_make_stat_chip(f"T{tier}/{MAX_RELIC_FORGE_TIER}", "brass" if tier > 0 else "neutral"))
            if is_eq:
                meta_row.addWidget(_make_stat_chip("EQUIPPED", "brass"))
            meta_row.addStretch(1)
            mc.addLayout(meta_row)

            stat_row = QHBoxLayout()
            stat_row.setSpacing(4)
            for t_txt, _t_col in format_relic_live_tags(rid, tier)[:2]:
                stat_row.addWidget(_make_stat_chip(t_txt, "neutral"))
            stat_row.addStretch(1)
            mc.addLayout(stat_row)
            cl.addLayout(mc, 1)

            grid.addWidget(card, idx // 2, idx % 2)
        self._citadel_left_layout.addLayout(grid)
        self._citadel_left_layout.addStretch(1)

    def _render_relic_forge_inspector(self) -> None:
        st = self._state
        cit = st.citadel
        equipped = set(st.continent.expedition_relics) if st.continent else set()
        discovered = set(cit.discovered_relics)
        discovered.update(equipped)

        rid = self._selected_forge_relic_id
        if rid not in RELICS or rid not in discovered:
            lbl = QLabel("Discover any Expedition Relic to inspect and permanently temper it here using Salvage and Grit.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 12px; color: #94A3B8;")
            self._citadel_inspector_layout.addWidget(lbl)
            self._citadel_inspector_layout.addStretch(1)
            return

        rdef = RELICS[rid]
        rcol = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
        tier = int(cit.forged_relic_levels.get(rid, 0))
        is_eq = rid in equipped

        hdr_frame: QFrame
        if rdef.rarity == "mythic":
            hdr_frame = _ParticleAuraFrame("mythic", active=True, radius=10)
            hdr_frame.setStyleSheet(
                "QFrame { background-color: #1F162E; border: 1.5px solid #C084FC; border-radius: 10px; }"
            )
        else:
            hdr_frame = QFrame()
            hdr_frame.setStyleSheet("QFrame { background: transparent; border: none; }")
        top = QHBoxLayout(hdr_frame)
        top.setContentsMargins(8 if rdef.rarity == "mythic" else 0, 8 if rdef.rarity == "mythic" else 0, 8 if rdef.rarity == "mythic" else 0, 8 if rdef.rarity == "mythic" else 0)
        art = QLabel()
        art.setStyleSheet("border: none; background: transparent;")
        art.setPixmap(load_pixmap("relics", rid, 80, 80, border_radius=10, border_hex=rcol))
        top.addWidget(art)
        mc = QVBoxLayout()
        mc.setSpacing(3)
        t = QLabel(rdef.name)
        t.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {rcol}; border: none; background: transparent;")
        sub = QLabel(f"{rdef.rarity.title()} Relic • Temper Tier {tier} / {MAX_RELIC_FORGE_TIER}")
        sub.setStyleSheet("font-size: 11px; color: #CBD5E1; font-weight: 700; border: none; background: transparent;")
        d = QLabel(rdef.description)
        d.setWordWrap(True)
        d.setStyleSheet("font-size: 11px; font-style: italic; color: #94A3B8; border: none; background: transparent;")
        mc.addWidget(t)
        mc.addWidget(sub)
        mc.addWidget(d)
        top.addLayout(mc, 1)
        self._citadel_inspector_layout.addWidget(hdr_frame)

        # Detailed Stat-by-Stat Base -> Current -> Next Upgrade Breakdown Table
        rows = get_relic_stat_breakdown(rid, tier)
        cur_mult = 100 + tier * 15
        nxt_mult = 100 + min(MAX_RELIC_FORGE_TIER, tier + 1) * 15
        has_next = tier < MAX_RELIC_FORGE_TIER

        box = QFrame()
        box.setProperty("class", "gameCard")
        gl = QGridLayout(box)
        gl.setContentsMargins(10, 8, 10, 8)
        gl.setSpacing(6)

        hdrs = ["Stat Effect", "Base (T0)", f"Now (T{tier})"]
        if has_next:
            hdrs.append(f"Next (T{tier + 1})")
        for col_i, htxt in enumerate(hdrs):
            hlbl = QLabel(htxt)
            hlbl.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8;")
            gl.addWidget(hlbl, 0, col_i)

        any_frac_flat = False
        for r_i, row in enumerate(rows, start=1):
            if row["has_fractional_flat"]:
                any_frac_flat = True
            scope_sfx = f" ({row['scope']})" if row["scope"] else ""
            sl = QLabel(f"{row['label']}{scope_sfx}")
            sl.setStyleSheet("font-size: 11px; color: #E2E8F0; font-weight: 600;")
            gl.addWidget(sl, r_i, 0)

            bl = QLabel(row["base_str"])
            bl.setStyleSheet("font-size: 11px; color: #94A3B8;")
            gl.addWidget(bl, r_i, 1)

            cl = QLabel(row["cur_str"])
            cl.setStyleSheet(f"font-size: 11.5px; font-weight: 800; color: {row['accent_hex']};")
            gl.addWidget(cl, r_i, 2)

            if has_next and row["next_str"] is not None:
                nl = QLabel(f"→ {row['next_str']} ({row['delta_str']})")
                nl.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #6BBF7A;")
                gl.addWidget(nl, r_i, 3)

        scale_row = len(rows) + 1
        ml = QLabel("Power Multiplier")
        ml.setStyleSheet("font-size: 10.5px; color: #94A3B8; font-weight: 700;")
        gl.addWidget(ml, scale_row, 0)
        mbase = QLabel("100%")
        mbase.setStyleSheet("font-size: 10.5px; color: #94A3B8;")
        gl.addWidget(mbase, scale_row, 1)
        mcur = QLabel(f"{cur_mult}%")
        mcur.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #F8FAFC;")
        gl.addWidget(mcur, scale_row, 2)
        if has_next:
            mnxt = QLabel(f"→ {nxt_mult}% (+15%)")
            mnxt.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #6BBF7A;")
            gl.addWidget(mnxt, scale_row, 3)
        self._citadel_inspector_layout.addWidget(box)

        if any_frac_flat:
            frac_note = QLabel(
                "Note: Fractional flat bonuses (e.g. +2.3 ATK) sum across all equipped Relics before rounding to whole hero stats."
            )
            frac_note.setWordWrap(True)
            frac_note.setStyleSheet("font-size: 10px; color: #94A3B8;")
            self._citadel_inspector_layout.addWidget(frac_note)

        # Active vs Blueprint status clarity + compact Lifecycle hover tooltip
        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        status_chip = _make_stat_chip(
            "✓ Equipped — Boosts Active Squad" if is_eq else "📦 Blueprint — Permanent Upgrade",
            "brass" if is_eq else "neutral",
        )
        status_chip.setToolTip(
            "Currently equipped on this Expedition — tempering immediately increases your squad's live stats."
            if is_eq
            else "Not in your current expedition pack — tempering permanently raises this Relic's power every time you draft or buy it."
        )
        status_row.addWidget(status_chip)
        status_row.addStretch(1)
        life_chip = _make_stat_chip("ℹ Lifecycle Rules", "neutral")
        life_chip.setToolTip(
            build_rich_tooltip_html(
                "Relic Temper Lifecycle",
                subtitle="PERMANENT CITADEL PROGRESSION",
                bullets=[
                    ("Temper Tiers NEVER reset across defeats or Continents.", ""),
                    ("On defeat: top 50% highest-rarity Expedition Relics (min 2) are kept; the rest dismantle into Insight & Salvage.", ""),
                    ("Clearing Region 5 lets you carry 1 owned Relic to the next Continent; re-acquiring any Relic equips it at its permanent Temper Tier.", ""),
                ],
                accent_hex="#D4A853",
            )
        )
        status_row.addWidget(life_chip)
        self._citadel_inspector_layout.addLayout(status_row)

        if tier < MAX_RELIC_FORGE_TIER:
            cost = relic_temper_cost(rid, tier)
            ordered_cost = {
                "salvage": int(cost.get("salvage", 0)),
                "grit": int(cost.get("grit", 0)),
                "gold": int(cost.get("gold", 0)),
                "insight": int(cost.get("insight", 0)),
            }
            cost_panel, can_pay = _build_material_cost_panel(
                st.resources,
                ordered_cost,
                title=f"TEMPERING COST (TIER {tier + 1})",
                columns=2,
            )
            self._citadel_inspector_layout.addWidget(cost_panel)

            btn = QPushButton(f"⬆ Temper {rdef.name} to Tier {tier + 1}")
            btn.setObjectName("primaryBtn")
            btn.setEnabled(can_pay)
            btn.clicked.connect(lambda _c=False, k=rid: self._handle_citadel(temper_relic, k))
            self._citadel_inspector_layout.addWidget(btn)
        else:
            self._citadel_inspector_layout.addWidget(_make_stat_chip("★ MAXIMUM TEMPER TIER REACHED (+75%)", "brass"))

        self._citadel_inspector_layout.addStretch(1)

    def _render_citadel_wonders_view(self) -> None:
        st = self._state
        cit = st.citadel

        hdr = QLabel("GREAT WONDERS — Multi-Month Salvage Mega-Projects")
        hdr.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px;")
        self._citadel_left_layout.addWidget(hdr)

        for wdef in GREAT_WONDERS:
            prog = cit.wonders_progress.get(wdef.wonder_id, 0)
            done = wdef.wonder_id in cit.completed_wonders
            selected = wdef.wonder_id == self._selected_wonder_id

            card = _ClickableCard(lambda wid=wdef.wonder_id: self._select_wonder(wid))
            card.setProperty("class", "gameCardSelected" if selected else ("gameCardGold" if done else "gameCard"))
            wl = QHBoxLayout(card)
            wl.setContentsMargins(11, 9, 11, 9)
            wl.setSpacing(11)

            art = QLabel()
            art.setStyleSheet("border: none; background: transparent;")
            art.setPixmap(load_pixmap("wonders", wdef.wonder_id, 64, 64, border_radius=8, border_hex="#D4A853" if (done or selected) else "#4A5B7A"))
            wl.addWidget(art)

            col = QVBoxLayout()
            col.setSpacing(5)
            wt = QLabel(f"{'★ ' if done else ''}{wdef.name}")
            wt.setStyleSheet(f"font-weight: 800; font-size: 13px; color: {'#E7C87B' if done else '#F8FAFC'}; border: none; background: transparent;")
            col.addWidget(wt)
            prow = QHBoxLayout()
            prow.setSpacing(5)
            for tag in wdef.stat_tags:
                prow.addWidget(_make_stat_chip(tag, "brass" if done else "neutral"))
            prow.addStretch(1)
            col.addLayout(prow)

            bar = QProgressBar()
            bar.setMaximum(wdef.total_salvage_required)
            bar.setValue(min(wdef.total_salvage_required, prog))
            bar.setFormat(f"{prog:,} / {wdef.total_salvage_required:,} Salvage")
            col.addWidget(bar)
            wl.addLayout(col, 1)
            self._citadel_left_layout.addWidget(card)

        # Uncapped Endgame Sink: Eternal Spire of Mastery (unlocks at 4/4 Great Wonders)
        all_done = len(cit.completed_wonders) >= len(GREAT_WONDERS)
        spire_tier = max(0, int(getattr(cit, "eternal_spire_tier", 0)))
        spire_selected = self._selected_wonder_id == "eternal_spire"

        spire_card = _ClickableCard(lambda: self._select_wonder("eternal_spire"))
        spire_card.setProperty(
            "class",
            "gameCardSelected" if spire_selected else ("gameCardGold" if all_done else "gameCard"),
        )
        sl = QHBoxLayout(spire_card)
        sl.setContentsMargins(11, 9, 11, 9)
        sl.setSpacing(11)

        s_art = QLabel()
        s_art.setStyleSheet("border: none; background: transparent;")
        s_art.setPixmap(
            load_pixmap(
                "wonders",
                "bridge_of_continents",
                64,
                64,
                border_radius=8,
                border_hex="#D4A853" if all_done else "#4A5B7A",
            )
        )
        sl.addWidget(s_art)

        scol = QVBoxLayout()
        scol.setSpacing(5)
        stitle = QLabel(
            f"✦ Eternal Spire of Mastery — Tier {spire_tier}"
            if all_done
            else "🔒 Eternal Spire of Mastery (Endgame)"
        )
        stitle.setStyleSheet(
            f"font-weight: 800; font-size: 13px; color: {'#E7C87B' if all_done else '#94A3B8'}; border: none; background: transparent;"
        )
        scol.addWidget(stitle)

        srow = QHBoxLayout()
        srow.setSpacing(5)
        if all_done:
            srow.addWidget(_make_stat_chip(f"+{3 * spire_tier} ATK", "brass"))
            srow.addWidget(_make_stat_chip(f"+{14 * spire_tier} HP", "neutral"))
            srow.addWidget(_make_stat_chip(f"+{3 * spire_tier}% All Yields", "neutral"))
        else:
            srow.addWidget(_make_stat_chip(f"Requires {len(cit.completed_wonders)}/{len(GREAT_WONDERS)} Great Wonders", "neutral"))
        srow.addStretch(1)
        scol.addLayout(srow)

        if all_done:
            scost = eternal_spire_cost(spire_tier)
            s_sub = QLabel(
                f"Next Tier {spire_tier + 1}: {scost['gold']:,} G · {scost['salvage']:,} S · "
                f"{scost['grit']:,} Gr · {scost['insight']:,} I"
            )
            s_sub.setStyleSheet("font-size: 11px; color: #CBD5E1;")
        else:
            s_sub = QLabel("Uncapped repeatable ascension (+3 ATK, +14 HP, +3% All Yields per tier).")
            s_sub.setStyleSheet("font-size: 11px; color: #94A3B8;")
        scol.addWidget(s_sub)
        sl.addLayout(scol, 1)
        self._citadel_left_layout.addWidget(spire_card)

        self._citadel_left_layout.addStretch(1)

    def _render_wonder_inspector(self) -> None:
        st = self._state
        cit = st.citadel

        if self._selected_wonder_id == "eternal_spire":
            all_done = len(cit.completed_wonders) >= len(GREAT_WONDERS)
            spire_tier = max(0, int(getattr(cit, "eternal_spire_tier", 0)))
            scost = eternal_spire_cost(spire_tier)

            art = QLabel()
            art.setPixmap(
                load_pixmap(
                    "wonders",
                    "bridge_of_continents",
                    132,
                    132,
                    border_radius=10,
                    border_hex="#F6C85F" if all_done else "#475569",
                )
            )
            self._citadel_inspector_layout.addWidget(art, alignment=Qt.AlignmentFlag.AlignCenter)

            t = QLabel(f"Eternal Spire of Mastery (Tier {spire_tier})")
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setStyleSheet("font-size: 16px; font-weight: 800; color: #F6C85F;")
            self._citadel_inspector_layout.addWidget(t)

            desc = QLabel(
                "An uncapped endgame monument erected once all 4 Great Wonders stand complete. "
                "Channels late-campaign Gold, Salvage, Grit, and Insight surpluses into eternal Guild power.\n\n"
                "Each Ascension Tier grants: +3 Party ATK, +14 Hero Max HP, and +3% to all 4 resource yields."
            )
            desc.setWordWrap(True)
            desc.setStyleSheet("font-size: 12px; color: #CBD5E1;")
            self._citadel_inspector_layout.addWidget(desc)

            cur_lbl = QLabel(
                f"Active Total Bonus: +{3 * spire_tier} ATK  •  +{14 * spire_tier} Max HP  •  +{3 * spire_tier}% All Yields"
            )
            cur_lbl.setWordWrap(True)
            cur_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #6BBF7A;")
            self._citadel_inspector_layout.addWidget(cur_lbl)

            if not all_done:
                lock_pill = _make_pill(
                    f"LOCKED — Complete all {len(GREAT_WONDERS)} Great Wonders ({len(cit.completed_wonders)}/{len(GREAT_WONDERS)})",
                    "#94A3B8",
                )
                self._citadel_inspector_layout.addWidget(lock_pill)
            else:
                spire_cost_ordered = {
                    "gold": scost["gold"],
                    "salvage": scost["salvage"],
                    "grit": scost["grit"],
                    "insight": scost["insight"],
                }
                cost_panel, can_ascend = _build_material_cost_panel(
                    st.resources,
                    spire_cost_ordered,
                    title=f"ASCENSION COST (TIER {spire_tier + 1})",
                    columns=2,
                )
                self._citadel_inspector_layout.addWidget(cost_panel)

                btn = QPushButton(f"Ascend Eternal Spire (Tier {spire_tier + 1})")
                btn.setObjectName("primaryBtn")
                btn.setEnabled(can_ascend)
                btn.clicked.connect(lambda _c=False: self._handle_ascend_spire())
                self._citadel_inspector_layout.addWidget(btn)

            self._citadel_inspector_layout.addStretch(1)
            return

        wdef = next((w for w in GREAT_WONDERS if w.wonder_id == self._selected_wonder_id), GREAT_WONDERS[0])
        prog = cit.wonders_progress.get(wdef.wonder_id, 0)
        done = wdef.wonder_id in cit.completed_wonders

        art = QLabel()
        art.setPixmap(load_pixmap("wonders", wdef.wonder_id, 132, 132, border_radius=10, border_hex="#F6C85F" if done else "#C084FC"))
        self._citadel_inspector_layout.addWidget(art, alignment=Qt.AlignmentFlag.AlignCenter)

        t = QLabel(wdef.name)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet("font-size: 16px; font-weight: 800; color: #F6C85F;")
        self._citadel_inspector_layout.addWidget(t)

        desc = QLabel(f"{wdef.description}\n\nPermanent Reward: {wdef.passive_summary}")
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 12px; color: #CBD5E1;")
        self._citadel_inspector_layout.addWidget(desc)

        bar = QProgressBar()
        bar.setMaximum(wdef.total_salvage_required)
        bar.setValue(min(wdef.total_salvage_required, prog))
        bar.setFormat(f"{prog:,} / {wdef.total_salvage_required:,} Salvage")
        self._citadel_inspector_layout.addWidget(bar)

        if not done:
            rem = max(0, wdef.total_salvage_required - prog)
            b100 = QPushButton("Invest +100 Salvage")
            b100.setObjectName("primaryBtn")
            b100.setEnabled(st.resources.salvage >= 1.0)
            b100.clicked.connect(lambda _c=False, wid=wdef.wonder_id: self._handle_wonder(wid, 100))
            bmax = QPushButton(f"Invest All Available Salvage (Need {rem:,})")
            bmax.setEnabled(st.resources.salvage >= 1.0)
            bmax.clicked.connect(lambda _c=False, wid=wdef.wonder_id: self._handle_wonder(wid, 999999))
            self._citadel_inspector_layout.addWidget(b100)
            self._citadel_inspector_layout.addWidget(bmax)
        else:
            self._citadel_inspector_layout.addWidget(_make_pill("★ WONDER COMPLETED — PERMANENT PASSIVE ACTIVE", "#F6C85F"))

        self._citadel_inspector_layout.addStretch(1)

    def _handle_citadel(self, fn: Callable[..., tuple[bool, str]], *args: Any) -> None:
        _, msg = fn(self._state, *args)
        self._persist_and_refresh(msg)

    def _handle_wonder(self, wonder_id: str, amount: int) -> None:
        _, msg = contribute_to_wonder(self._state, wonder_id, max_salvage=amount)
        self._persist_and_refresh(msg)

    def _handle_ascend_spire(self) -> None:
        _, msg = ascend_eternal_spire(self._state)
        self._persist_and_refresh(msg)

    # --- Tab 3: Grand Atlas ---

    def _render_atlas_tab(self) -> None:
        _clear_layout(self._atlas_layout)
        st = self._state
        cit = st.citadel
        dp = cit.deck_profile
        cont = st.continent

        legacy_card = QFrame()
        legacy_card.setProperty("class", "gameCardGold")
        ll = QHBoxLayout(legacy_card)
        ll.setContentsMargins(14, 10, 14, 10)
        ll.setSpacing(14)

        ic = QLabel()
        ic.setStyleSheet("border: none; background: transparent;")
        ic.setPixmap(load_pixmap("emblems", "atlas_monument", 64, 64, border_radius=9, border_hex="#D4A853"))
        ll.addWidget(ic)

        lc = QVBoxLayout()
        lc.setSpacing(5)
        lt = QLabel(f"Ancient Foundation — Tier {cit.legacy_foundation_tier}: {cit.legacy_foundation_title}")
        lt.setStyleSheet("font-size: 15px; font-weight: 800; color: #F7E1A0; border: none; background: transparent;")
        lc.addWidget(lt)

        heirlooms_n = len(cit.unlocked_weapons) + len(cit.awakened_skills)
        pills = QHBoxLayout()
        pills.setSpacing(6)
        pills.addWidget(_make_stat_chip(f"{cit.legacy_reviews:,} Imported", "brass"))
        pills.addWidget(_make_stat_chip(f"{st.total_cards_reviewed:,} Campaign Reviews", "neutral"))
        pills.addWidget(_make_stat_chip(f"{st.total_bosses_slain} Bosses Slain", "neutral"))
        pills.addWidget(_make_pill(f"🔥 {heirlooms_n}/16 Ultra-Mythic Heirlooms", RARITY_COLORS["ultra_mythic"], "#2A1414"))
        pills.addStretch(1)
        lc.addLayout(pills)
        ll.addLayout(lc, 1)

        if self._on_open_setup_wizard is not None:
            wiz_btn = QPushButton("⚙ Recalibrate Decks")
            wiz_btn.setObjectName("primaryBtn")
            wiz_btn.clicked.connect(self._launch_setup_wizard)
            ll.addWidget(wiz_btn)
        self._atlas_layout.addWidget(legacy_card)

        # Compact World Calibration Strip
        fsrs_card = QFrame()
        fsrs_card.setProperty("class", "gameCard")
        fl = QVBoxLayout(fsrs_card)
        fl.setContentsMargins(13, 9, 13, 9)
        fl.setSpacing(5)
        frow = QHBoxLayout()
        frow.setSpacing(6)
        ft = QLabel(f"WORLD CALIBRATION  •  {dp.world_archetype_title.upper()}")
        ft.setStyleSheet("font-size: 10.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.6px; border: none; background: transparent;")
        frow.addWidget(ft)
        if cont is not None:
            frow.addWidget(_make_stat_chip(f"Scale {cont.difficulty_scale:.2f}×", "brass"))
        if dp.has_fsrs_data:
            frow.addWidget(_make_stat_chip(f"Mean D {dp.mean_fsrs_difficulty:.1f}", "neutral"))
        frow.addStretch(1)
        fl.addLayout(frow)
        eval_text = dp.world_archetype_summary
        if cont is not None and cont.difficulty_eval_note:
            eval_text += f"  •  {cont.difficulty_eval_note}"
        fs = QLabel(eval_text)
        fs.setWordWrap(True)
        fs.setStyleSheet("color: #94A3B8; font-size: 11px; border: none; background: transparent;")
        fl.addWidget(fs)
        self._atlas_layout.addWidget(fsrs_card)

        # Lifetime Combat Records — Clean 3×2 Forged-Slate KPI Tiles
        rec = st.combat_records or {}
        rec_hdr = QLabel("LIFETIME COMBAT RECORDS")
        rec_hdr.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px;")
        self._atlas_layout.addWidget(rec_hdr)

        hero_battles = rec.get("hero_battles") or {}
        fav_str = "—"
        fav_sub = "Most deployed"
        if hero_battles:
            fav_cid, fav_n = max(hero_battles.items(), key=lambda kv: int(kv[1]))
            fav_str = GUILD_CLASSES[fav_cid].name if fav_cid in GUILD_CLASSES else fav_cid
            fav_sub = f"{fav_n} fights"
        hi_crit = int(rec.get("highest_crit", 0))
        hi_hero = str(rec.get("highest_crit_hero", ""))
        crit_val = f"{hi_crit:,}" if hi_crit > 0 else "—"
        crit_sub = hi_hero if hi_crit > 0 else "Peak single strike"

        solo_w = int(rec.get("boss_wins_solo", 0))
        esc_w = int(rec.get("boss_wins_escorts", 0))
        tw_w = int(rec.get("boss_wins_twins", 0))
        boss_losses = int(rec.get("boss_losses", 0))

        kpi_specs = [
            ("HIGHEST CRIT", crit_val, crit_sub, "#E7C87B"),
            ("FAVORITE HERO", fav_str, fav_sub, "#F8FAFC"),
            ("BOSS VICTORIES", f"{solo_w + esc_w + tw_w}", f"Solo {solo_w} · Escorts {esc_w} · Twins {tw_w}", "#F8FAFC"),
            ("SWARMS CLEARED", f"{int(rec.get('swarms_cleared', 0))}", "5-Enemy encounters", "#E2E8F0"),
            ("PACKS & DUOS", f"{int(rec.get('packs_cleared', 0))} / {int(rec.get('duos_cleared', 0))}", "3-Foe packs · 2-Foe duos", "#E2E8F0"),
            ("DEFEATS RECOVERED", f"{boss_losses}", "Region resets survived", "#FCA5A5" if boss_losses > 0 else "#A7F3D0"),
        ]
        rec_grid = QGridLayout()
        rec_grid.setSpacing(8)
        for idx, (k_lbl, k_val, k_sub, k_col) in enumerate(kpi_specs):
            tile = QFrame()
            tile.setProperty("class", "gameCard")
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(12, 8, 12, 8)
            tl.setSpacing(2)
            l1 = QLabel(k_lbl)
            l1.setStyleSheet("font-size: 9px; font-weight: 800; color: #94A3B8; letter-spacing: 0.6px; border: none; background: transparent;")
            l2 = QLabel(k_val)
            l2.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {k_col}; border: none; background: transparent;")
            l3 = QLabel(k_sub)
            l3.setStyleSheet("font-size: 10px; font-weight: 600; color: #64748B; border: none; background: transparent;")
            tl.addWidget(l1)
            tl.addWidget(l2)
            tl.addWidget(l3)
            rec_grid.addWidget(tile, idx // 3, idx % 3)
        self._atlas_layout.addLayout(rec_grid)

        mh = QLabel(f"RECLAIMED CONTINENT MONUMENTS ({len(st.monuments)})")
        mh.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px; margin-top: 2px;")
        self._atlas_layout.addWidget(mh)

        if not st.monuments:
            empty = QLabel("Vanquish all 5 Region Bosses on your Continent to erect your first Monument.")
            empty.setWordWrap(True)
            empty.setStyleSheet("color: #94A3B8; font-size: 11.5px;")
            self._atlas_layout.addWidget(empty)
        else:
            for mon in reversed(st.monuments):
                mc = QFrame()
                mc.setProperty("class", "gameCardGold")
                ml = QHBoxLayout(mc)
                ml.setContentsMargins(12, 8, 12, 8)
                ml.setSpacing(11)
                mi = QLabel()
                mi.setStyleSheet("border: none; background: transparent;")
                mi.setPixmap(load_pixmap("emblems", "atlas_monument", 42, 42, border_radius=7, border_hex="#D4A853"))
                ml.addWidget(mi)
                mcol = QVBoxLayout()
                mcol.setSpacing(2)
                mt = QLabel(f"{mon.monument_name}  —  Continent {mon.continent_number}: {mon.continent_name}")
                mt.setStyleSheet("font-weight: 800; font-size: 12.5px; color: #F7E1A0; border: none; background: transparent;")
                md = QLabel(f"{_format_ts(mon.completed_ts)}  •  {mon.cards_reviewed:,} cards  •  {mon.passive_summary}")
                md.setStyleSheet("color: #CBD5E1; font-size: 10.5px; border: none; background: transparent;")
                mcol.addWidget(mt)
                mcol.addWidget(md)
                ml.addLayout(mcol, 1)
                self._atlas_layout.addWidget(mc)

        self._atlas_layout.addStretch(1)

    # --- Tab 4: Chronicle ---

    def _refresh_chronicle_preserve_scroll(self) -> None:
        vbar = self._chronicle_scroll.verticalScrollBar()
        saved_pos = vbar.value() if vbar is not None else 0
        self._render_chronicle_tab()
        QTimer.singleShot(
            0,
            lambda pos=saved_pos: self._chronicle_scroll.verticalScrollBar().setValue(pos),
        )

    def _toggle_chron_continent(self, continent_num: int) -> None:
        if continent_num in self._chron_collapsed_continents:
            self._chron_collapsed_continents.remove(continent_num)
        else:
            self._chron_collapsed_continents.add(continent_num)
        self._refresh_chronicle_preserve_scroll()

    def _toggle_chron_region(self, continent_num: int, region_label: str) -> None:
        key = (continent_num, region_label)
        if key in self._chron_collapsed_regions:
            self._chron_collapsed_regions.remove(key)
        else:
            self._chron_collapsed_regions.add(key)
        self._refresh_chronicle_preserve_scroll()

    def _toggle_chron_turn(self, turn_id: int) -> None:
        if turn_id in self._chron_expanded_turns:
            self._chron_expanded_turns.remove(turn_id)
        else:
            self._chron_expanded_turns.add(turn_id)
        self._refresh_chronicle_preserve_scroll()

    def _toggle_chron_comet(self, card_id: int) -> None:
        if card_id in self._chron_expanded_comets:
            self._chron_expanded_comets.remove(card_id)
        else:
            self._chron_expanded_comets.add(card_id)
        self._refresh_chronicle_preserve_scroll()

    def _set_all_chron_collapsed(self, collapsed: bool, all_continents: list[int]) -> None:
        self._chron_init_done = True
        if collapsed:
            self._chron_collapsed_continents = set(all_continents)
            self._chron_expanded_turns.clear()
        else:
            self._chron_collapsed_continents.clear()
            self._chron_collapsed_regions.clear()
        self._refresh_chronicle_preserve_scroll()

    def _populate_chronicle_detail_drawer(self, parent_layout: QVBoxLayout, h: dict[str, Any]) -> None:
        """Render high-signal, non-redundant verbose info inside an expanded Chronicle event card."""
        det = h.get("details") if isinstance(h.get("details"), dict) else {}
        if not det:
            return
        ev_kind = str(h.get("node_kind", "") or "")
        node_title = str(h.get("node_title", "") or "").strip()
        summary = str(h.get("summary", "") or "").strip()

        drawer = QFrame()
        drawer.setStyleSheet(
            "QFrame { background-color: #101622; border: 1px solid #26324A; border-radius: 6px; }"
        )
        dl = QVBoxLayout(drawer)
        dl.setContentsMargins(10, 8, 10, 8)
        dl.setSpacing(6)

        # Compact header strip: only non-redundant context + exact timestamp (never floating Rich Haul!)
        meta = QHBoxLayout()
        meta.setSpacing(5)
        origin_title = str(det.get("origin_title", "") or "").strip()
        header_title = origin_title or node_title
        if header_title and header_title.lower() not in summary.lower():
            meta.addWidget(_make_stat_chip(header_title, "neutral"))
        if ev_kind == "region_defeat" and int(det.get("region_number", 0) or 0) > 0:
            meta.addWidget(_make_stat_chip(f"Region {int(det['region_number'])} Reset", "danger"))
        meta.addStretch(1)
        ts_full = QLabel(_format_ts_verbose(float(h.get("resolved_ts", 0.0) or 0.0)))
        ts_full.setStyleSheet("color: #7C8CA6; font-size: 9.5px; font-weight: 600; border: none; background: transparent;")
        meta.addWidget(ts_full)
        dl.addLayout(meta)

        def _add_note(text: str, color: str = "#CBD5E1", bold: bool = False) -> None:
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setStyleSheet(
                f"color: {color}; font-size: 10.5px; font-weight: {'700' if bold else '500'}; "
                "border: none; background: transparent;"
            )
            dl.addWidget(lbl)

        def _add_resource_row(
            label_prefix: str,
            res_dict: dict[str, Any],
            rich_pct: int = 0,
            rich_label: str = "Rich Haul",
        ) -> None:
            parts: list[str] = []
            for rk, rv in res_dict.items():
                amt = int(round(float(rv or 0)))
                if amt <= 0:
                    continue
                ic, rnm, rcol = _RESOURCE_UI_META.get(rk, ("•", rk.title(), "#CBD5E1"))
                parts.append(f"<span style='color:{rcol};font-weight:800;'>{ic} +{amt:,} {rnm}</span>")
            if parts:
                rich_sfx = (
                    f"   <span style='color:#E7C87B;font-weight:800;'>(✦ {rich_label} +{rich_pct}%)</span>"
                    if rich_pct > 0
                    else ""
                )
                rlbl = QLabel(
                    f"<span style='color:#94A3B8;font-weight:700;'>{label_prefix}:</span>  "
                    + "   ".join(parts)
                    + rich_sfx
                )
                rlbl.setTextFormat(Qt.TextFormat.RichText)
                rlbl.setWordWrap(True)
                rlbl.setStyleSheet("font-size: 10.5px; border: none; background: transparent;")
                dl.addWidget(rlbl)

        def _add_scorecard(sc: dict[str, Any], defeated: bool = False) -> None:
            if not isinstance(sc, dict) or not sc:
                return
            enemy = str(sc.get("enemy_name", "") or "Enemy")
            enc_lbl = str(sc.get("encounter_label", "") or "")
            e_hp = int(sc.get("enemy_total_hp", 0) or 0)
            e_rem = int(sc.get("enemy_hp_remaining", 0) or 0)
            rounds = int(sc.get("rounds", 0) or 0)
            dmg_out = int(sc.get("total_damage_dealt", 0) or 0)
            dmg_in = int(sc.get("total_damage_taken", 0) or 0)

            hp_tag = f" ({e_hp:,} HP)" if e_hp > 0 else ""
            top_parts = [f"{'☠' if defeated else '⚔'} {enemy}{hp_tag}"]
            if enc_lbl:
                top_parts.append(enc_lbl)
            if rounds > 0:
                top_parts.append(f"{rounds} Round" + ("s" if rounds != 1 else ""))
            if dmg_out > 0 or dmg_in > 0:
                top_parts.append(f"Dealt {dmg_out:,} / Taken {dmg_in:,}")
            if defeated and e_rem > 0:
                top_parts.append(f"Survived with {e_rem:,} HP")
            _add_note("  •  ".join(top_parts), color="#FCA5A5" if defeated else "#E7C87B", bold=True)

            roster = [str(r) for r in (sc.get("enemy_roster") or []) if str(r).strip()]
            if roster and not (len(roster) == 1 and roster[0].lower() == enemy.lower()):
                _add_note(f"Foes: {', '.join(roster)}", color="#94A3B8")

            heroes = [x for x in (sc.get("heroes") or []) if isinstance(x, dict)]
            if heroes:
                tbl = QFrame()
                tbl.setStyleSheet(
                    "QFrame { background-color: #141C2B; border: 1px solid #243149; border-radius: 6px; }"
                )
                gl = QGridLayout(tbl)
                gl.setContentsMargins(8, 6, 8, 6)
                gl.setHorizontalSpacing(10)
                gl.setVerticalSpacing(3)
                for col_i, col_title in enumerate(("Hero", "Damage", "Highlights", "HP")):
                    hl = QLabel(col_title)
                    hl.setStyleSheet("color: #7C8CA6; font-size: 9.5px; font-weight: 800; border: none; background: transparent;")
                    gl.addWidget(hl, 0, col_i)
                for r_i, hr in enumerate(heroes, start=1):
                    nm = QLabel(str(hr.get("name", "Hero")))
                    nm.setStyleSheet("color: #F8FAFC; font-size: 10.5px; font-weight: 700; border: none; background: transparent;")
                    gl.addWidget(nm, r_i, 0)

                    dmg_l = QLabel(f"{int(hr.get('damage', 0)):,}")
                    dmg_l.setStyleSheet("color: #E7C87B; font-size: 10.5px; font-weight: 800; border: none; background: transparent;")
                    gl.addWidget(dmg_l, r_i, 1)

                    bits: list[str] = []
                    cr = int(hr.get("crits", 0) or 0)
                    sk = int(hr.get("skills", 0) or 0)
                    hl_v = int(hr.get("healing", 0) or 0)
                    if cr > 0:
                        bits.append(f"{cr} crit" + ("s" if cr != 1 else ""))
                    if sk > 0:
                        bits.append(f"{sk} skill" + ("s" if sk != 1 else ""))
                    if hl_v > 0:
                        bits.append(f"+{hl_v:,} heal")
                    hi_l = QLabel(" · ".join(bits) if bits else "—")
                    hi_l.setStyleSheet("color: #94A3B8; font-size: 10px; font-weight: 600; border: none; background: transparent;")
                    gl.addWidget(hi_l, r_i, 2)

                    s_hp = int(hr.get("start_hp", 0) or 0)
                    e_hp_h = int(hr.get("end_hp", 0) or 0)
                    m_hp = max(1, int(hr.get("max_hp", 1) or 1))
                    hp_col = "#E06C75" if e_hp_h <= 0 else ("#6BBF7A" if e_hp_h * 2 >= m_hp else "#E7C87B")
                    delta = e_hp_h - s_hp
                    delta_str = f" ({delta:+d})" if delta != 0 else ""
                    hp_l = QLabel(f"{e_hp_h}/{m_hp}{delta_str}")
                    hp_l.setStyleSheet(f"color: {hp_col}; font-size: 10.5px; font-weight: 700; border: none; background: transparent;")
                    gl.addWidget(hp_l, r_i, 3)
                dl.addWidget(tbl)

            tonics = sc.get("tonics_used") or []
            blessings = sc.get("blessings_active") or []
            if tonics or blessings:
                erow = QHBoxLayout()
                erow.setSpacing(5)
                for tn in tonics:
                    erow.addWidget(_make_stat_chip(f"🧪 {tn}", "brass"))
                for bn in blessings:
                    erow.addWidget(_make_stat_chip(f"✦ {bn}", "neutral"))
                erow.addStretch(1)
                dl.addLayout(erow)

        def _add_passed_up(passed: list[Any]) -> None:
            valid = [p for p in passed if isinstance(p, dict) and p.get("label")]
            if not valid:
                return
            pbox = QFrame()
            pbox.setStyleSheet(
                "QFrame { background-color: #141A26; border: 1px solid #242F44; border-radius: 6px; }"
            )
            pl = QVBoxLayout(pbox)
            pl.setContentsMargins(8, 6, 8, 6)
            pl.setSpacing(3)
            ph = QLabel("PASSED UP:")
            ph.setStyleSheet("color: #7C8CA6; font-size: 9px; font-weight: 800; letter-spacing: 0.6px; border: none; background: transparent;")
            pl.addWidget(ph)
            for opt in valid:
                rar = str(opt.get("rarity", "") or "")
                rar_pfx = f"[{rar.replace('_', ' ').title()}] " if rar and rar != "fixed" else ""
                tags_sfx = f"  —  {' · '.join(opt.get('tags') or [])}" if opt.get("tags") else ""
                rh_sfx = f"  (✦ Rich +{int(opt['rich_haul_pct'])}%)" if int(opt.get("rich_haul_pct", 0) or 0) > 0 else ""
                ol = QLabel(f"• {rar_pfx}{opt['label']}{tags_sfx}{rh_sfx}")
                ol.setWordWrap(True)
                ol.setStyleSheet("color: #94A3B8; font-size: 10px; font-weight: 600; border: none; background: transparent;")
                pl.addWidget(ol)
            dl.addWidget(pbox)

        if ev_kind in ("skirmish", "boss_victory"):
            _add_scorecard(det.get("scorecard") or {}, defeated=False)
            if isinstance(det.get("base_loot"), dict) and det["base_loot"]:
                _add_resource_row(
                    "Base Loot",
                    det["base_loot"],
                    rich_pct=int(det.get("rich_loot_pct", 0) or 0),
                    rich_label="Rich Loot",
                )
            if det.get("choice_label"):
                if isinstance(det.get("spoil_reward"), dict) and det["spoil_reward"]:
                    _add_resource_row(
                        f"Spoil ({det['choice_label']})",
                        det["spoil_reward"],
                        rich_pct=int(det.get("spoil_rich_pct", 0) or 0),
                        rich_label="Rich Haul",
                    )
                    if int(det.get("spoil_heal_pct", 0) or 0) > 0:
                        _add_note(f"Squad Healed: +{int(det['spoil_heal_pct'])}% HP", color="#6BBF7A")
                else:
                    _add_note(f"Claimed Reward: {det['choice_label']}", color="#A7F3D0", bold=True)
            if det.get("bonus_tonic"):
                _add_note(f"Bonus Battle Tonic: 🧪 {_humanize_tonic_name(str(det['bonus_tonic']))}", color="#E7C87B", bold=True)
            if det.get("heirloom"):
                _add_note(f"🔥 Ultra-Mythic Discovery: {det['heirloom']}", color="#FF8A4C", bold=True)

        elif ev_kind == "region_defeat":
            _add_scorecard(det.get("scorecard") or {}, defeated=True)
            lessons = {}
            if int(det.get("lessons_insight", 0) or 0) > 0:
                lessons["insight"] = int(det["lessons_insight"])
            if int(det.get("lessons_salvage", 0) or 0) > 0:
                lessons["salvage"] = int(det["lessons_salvage"])
            if lessons:
                _add_resource_row("Lessons & Dismantle Payout", lessons)
            kept = det.get("kept_relics") or []
            if kept:
                krow = QHBoxLayout()
                krow.setSpacing(5)
                kl = QLabel("Kept Relics:")
                kl.setStyleSheet("color: #6BBF7A; font-size: 10px; font-weight: 700; border: none; background: transparent;")
                krow.addWidget(kl)
                for kr in kept:
                    if isinstance(kr, dict):
                        rcol = RARITY_COLORS.get(str(kr.get("rarity", "common")), "#CBD5E1")
                        krow.addWidget(_make_pill(str(kr.get("name", "")), rcol))
                krow.addStretch(1)
                dl.addLayout(krow)
            lost = det.get("dismantled_relics") or []
            if lost:
                lrow = QHBoxLayout()
                lrow.setSpacing(5)
                ll = QLabel("Shattered Relics:")
                ll.setStyleSheet("color: #E06C75; font-size: 10px; font-weight: 700; border: none; background: transparent;")
                lrow.addWidget(ll)
                for lr in lost:
                    if isinstance(lr, dict):
                        l_name = str(lr.get("name", ""))
                        if int(lr.get("insight", 0) or 0) > 0 or int(lr.get("salvage", 0) or 0) > 0:
                            l_name += f" (+{int(lr.get('insight', 0))}I / +{int(lr.get('salvage', 0))}S)"
                        lrow.addWidget(_make_stat_chip(l_name, "danger"))
                lrow.addStretch(1)
                dl.addLayout(lrow)
            c_tonics = [_humanize_tonic_name(str(t)) for t in (det.get("cleared_tonics") or []) if str(t).strip()]
            c_bless = [_humanize_blessing_name(str(b)) for b in (det.get("cleared_blessings") or []) if str(b).strip()]
            if c_tonics or c_bless:
                brow = QHBoxLayout()
                brow.setSpacing(5)
                bl = QLabel("Lost Buffs:")
                bl.setStyleSheet("color: #E06C75; font-size: 10px; font-weight: 700; border: none; background: transparent;")
                brow.addWidget(bl)
                for tn in c_tonics:
                    brow.addWidget(_make_stat_chip(f"🧪 {tn}", "danger"))
                for bn in c_bless:
                    brow.addWidget(_make_stat_chip(f"✦ {bn}", "danger"))
                brow.addStretch(1)
                dl.addLayout(brow)

        elif ev_kind in ("shrine", "convoy"):
            chosen = det.get("chosen") if isinstance(det.get("chosen"), dict) else {}
            if chosen:
                crow = QHBoxLayout()
                crow.setSpacing(6)
                cl = QLabel(f"Chose: {chosen.get('label', '')}")
                cl.setStyleSheet("color: #F8FAFC; font-size: 11px; font-weight: 800; border: none; background: transparent;")
                crow.addWidget(cl)
                rar = str(chosen.get("rarity", "") or "")
                if rar and rar in RARITY_COLORS:
                    crow.addWidget(_make_pill(rar.replace("_", " ").title(), RARITY_COLORS[rar]))
                if chosen.get("is_contraband"):
                    crow.addWidget(_make_stat_chip("Contraband Crate", "brass"))
                crow.addStretch(1)
                dl.addLayout(crow)
                if isinstance(chosen.get("reward"), dict) and chosen["reward"]:
                    _add_resource_row(
                        "Gained",
                        chosen["reward"],
                        rich_pct=int(chosen.get("rich_haul_pct", 0) or 0),
                        rich_label="Rich Haul",
                    )
                extras: list[str] = []
                if int(chosen.get("heal_pct", 0) or 0) > 0:
                    extras.append(f"+{int(chosen['heal_pct'])}% Squad HP")
                cost_d = chosen.get("cost") if isinstance(chosen.get("cost"), dict) else {}
                if cost_d:
                    c_bits = [f"-{int(v):,} {k.title()}" for k, v in cost_d.items() if int(v or 0) > 0]
                    if c_bits:
                        extras.append("Cost: " + ", ".join(c_bits))
                elif int(chosen.get("cost_gold", 0) or 0) > 0:
                    extras.append(f"Cost: -{int(chosen['cost_gold']):,} Gold")
                if extras:
                    _add_note("  •  ".join(extras), color="#CBD5E1")
            _add_passed_up(det.get("passed_up") or [])

        elif ev_kind in ("relic_crate", "relic_swap"):
            if det.get("relic_name"):
                rrow = QHBoxLayout()
                rrow.setSpacing(6)
                rcol = RARITY_COLORS.get(str(det.get("relic_rarity", "common")), "#CBD5E1")
                rrow.addWidget(_make_pill(str(det["relic_name"]), rcol))
                if det.get("replaced_relic"):
                    rrow.addWidget(_make_stat_chip(f"Replaced {det['replaced_relic']}", "neutral"))
                elif det.get("outcome"):
                    rrow.addWidget(_make_stat_chip(str(det["outcome"]), "brass"))
                rrow.addStretch(1)
                dl.addLayout(rrow)
            if det.get("relic_desc"):
                _add_note(str(det["relic_desc"]), color="#94A3B8")
            if det.get("heirloom"):
                _add_note(f"🔥 Ultra-Mythic Heirloom: {det['heirloom']}", color="#FF8A4C", bold=True)
            _add_passed_up(det.get("passed_up") or [])

        elif ev_kind == "outpost":
            vitems = [x for x in (det.get("visit_items") or []) if isinstance(x, dict)]
            if vitems:
                rbox = QFrame()
                rbox.setStyleSheet(
                    "QFrame { background-color: #141C2B; border: 1px solid #243149; border-radius: 6px; }"
                )
                rl = QVBoxLayout(rbox)
                rl.setContentsMargins(8, 6, 8, 6)
                rl.setSpacing(4)
                for vi in vitems:
                    irow = QHBoxLayout()
                    irow.setSpacing(6)
                    ilbl = QLabel(f"• {vi.get('label', 'Item')}")
                    ilbl.setStyleSheet("color: #E2E8F0; font-size: 10.5px; font-weight: 700; border: none; background: transparent;")
                    irow.addWidget(ilbl)
                    rar = str(vi.get("rarity", "") or "")
                    if rar and rar in RARITY_COLORS:
                        irow.addWidget(_make_pill(rar.replace("_", " ").title(), RARITY_COLORS[rar]))
                    irow.addStretch(1)
                    cg = int(vi.get("cost_gold", 0) or 0)
                    cost_txt = f"-{cg:,} Gold" if cg > 0 else "Free"
                    clbl = QLabel(cost_txt)
                    clbl.setStyleSheet(
                        f"color: {'#F6C85F' if cg > 0 else '#6BBF7A'}; font-size: 10px; font-weight: 800; "
                        "border: none; background: transparent;"
                    )
                    irow.addWidget(clbl)
                    rl.addLayout(irow)
                dl.addWidget(rbox)
                total_g = int(det.get("total_gold_spent", 0) or 0)
                if total_g > 0:
                    _add_note(f"Total Outpost Spend: -{total_g:,} Gold", color="#F6C85F", bold=True)

        elif ev_kind == "continent_complete":
            if det.get("monument_name"):
                _add_note(
                    f"★ Monument Erected: {det['monument_name']}"
                    + (f" — {det['monument_passive']}" if det.get("monument_passive") else ""),
                    color="#E7C87B",
                    bold=True,
                )
            _add_scorecard(det.get("scorecard") or {}, defeated=False)
            if isinstance(det.get("boss_loot"), dict) and det["boss_loot"]:
                _add_resource_row("Apex Boss Spoils", det["boss_loot"])
            if det.get("carried_relic"):
                _add_note(f"Carried Relic: {det['carried_relic']}", color="#A7F3D0", bold=True)
            stat_row = QHBoxLayout()
            stat_row.setSpacing(5)
            stat_row.addWidget(_make_stat_chip(f"{int(det.get('cards_reviewed', 0)):,} Cards", "neutral"))
            stat_row.addWidget(_make_stat_chip(f"{int(det.get('turns_taken', 0))} Turns", "neutral"))
            if int(det.get("overdue_cleared", 0)) > 0:
                stat_row.addWidget(_make_stat_chip(f"{int(det['overdue_cleared'])} Overdue", "brass"))
            resets = int(det.get("resets_in_continent", 0))
            stat_row.addWidget(_make_stat_chip(f"{resets} Defeats", "emerald" if resets == 0 else "danger"))
            if det.get("scale_change"):
                stat_row.addWidget(_make_stat_chip(f"Scale {det['scale_change']}", "neutral"))
            stat_row.addStretch(1)
            dl.addLayout(stat_row)
            if det.get("eval_note"):
                _add_note(str(det["eval_note"]), color="#94A3B8")

        parent_layout.addWidget(drawer)

    def _render_chronicle_tab(self) -> None:
        _clear_layout(self._chronicle_layout)
        st = self._state

        top = QHBoxLayout()
        rate = (st.total_comets_triggered / st.total_cards_reviewed) * 100.0 if st.total_cards_reviewed > 0 else 0.0
        ch_hdr = QLabel(f"≤ 1% COMET BESTIARY  ({st.total_comets_triggered} Sighted  •  {rate:.2f}%)")
        ch_hdr.setStyleSheet("font-size: 12px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px;")
        top.addWidget(ch_hdr, 1)

        backup_btn = QPushButton("Export Save Backup (JSON)")
        backup_btn.clicked.connect(self._on_export_backup)
        top.addWidget(backup_btn)
        self._chronicle_layout.addLayout(top)

        archetype_labels = {
            "dread_nemesis": "Dread Nemesis",
            "timeworn_titan": "Timeworn Titan",
            "ancient_relic": "Ancient Relic",
        }
        entries = self._storage.list_chronicle_entries(limit=None)
        if not entries:
            empty = QLabel("No Comet Encounters logged yet. Only the rarest ≤1% of reviews trigger a painted crest.")
            empty.setWordWrap(True)
            empty.setStyleSheet("color: #94A3B8; font-size: 11.5px;")
            self._chronicle_layout.addWidget(empty)
        else:
            for e in entries:
                cid_num = int(e["card_id"])
                is_exp = cid_num in self._chron_expanded_comets
                accent = {"dread_nemesis": "#E06C75", "timeworn_titan": "#D4A853", "ancient_relic": "#F6C85F"}.get(
                    e["archetype"], "#CBD5E1"
                )
                card = _ClickableCard(lambda k=cid_num: self._toggle_chron_comet(k))
                card.setProperty("class", "gameCardSelected" if is_exp else "gameCard")
                card.setToolTip("Click to toggle full Comet encounter record.")
                outer = QVBoxLayout(card)
                outer.setContentsMargins(10, 7, 10, 7)
                outer.setSpacing(6)

                el = QHBoxLayout()
                el.setSpacing(10)
                crest = QLabel()
                crest.setStyleSheet("border: none; background: transparent;")
                crest.setPixmap(load_pixmap("emblems", f"comet_{e['archetype']}", 40, 40, border_radius=7, border_hex=accent))
                el.addWidget(crest)
                ec = QVBoxLayout()
                ec.setSpacing(3)
                t = QLabel(f"{e['title']}  •  Seen {e['encounter_count']}×")
                t.setStyleSheet(f"font-weight: 800; font-size: 12px; color: {accent}; border: none; background: transparent;")
                ec.addWidget(t)
                crow = QHBoxLayout()
                crow.setSpacing(5)
                crow.addWidget(_make_stat_chip(str(e["deck_name"] or "Deck"), "neutral"))
                crow.addWidget(_make_stat_chip(f"D {e['peak_difficulty']:.1f}", "neutral"))
                if int(e.get("peak_overdue_days", 0)) > 0:
                    crow.addWidget(_make_stat_chip(f"Overdue {e['peak_overdue_days']}d", "brass"))
                crow.addWidget(_make_stat_chip(f"Ivl {e['peak_ivl_days']}d", "neutral"))
                crow.addStretch(1)
                ec.addLayout(crow)
                el.addLayout(ec, 1)

                chev = QLabel("▾" if is_exp else "▸")
                chev.setStyleSheet(
                    f"color: {'#E7C87B' if is_exp else '#64748B'}; font-size: 12px; font-weight: 800; "
                    "border: none; background: transparent;"
                )
                el.addWidget(chev)
                outer.addLayout(el)

                if is_exp:
                    cdrawer = QFrame()
                    cdrawer.setStyleSheet(
                        "QFrame { background-color: #101622; border: 1px solid #26324A; border-radius: 6px; }"
                    )
                    cdl = QVBoxLayout(cdrawer)
                    cdl.setContentsMargins(10, 7, 10, 7)
                    cdl.setSpacing(5)
                    r1 = QHBoxLayout()
                    r1.setSpacing(5)
                    r1.addWidget(_make_stat_chip(archetype_labels.get(str(e["archetype"]), str(e["archetype"]).title()), "brass"))
                    if e.get("last_rating"):
                        r1.addWidget(_make_stat_chip(f"Last Rating: {str(e['last_rating']).title()}", "neutral"))
                    r1.addWidget(_make_stat_chip(f"Card #{cid_num}", "neutral"))
                    r1.addStretch(1)
                    cdl.addLayout(r1)
                    meta_lbl = QLabel(
                        f"First Sighted: {_format_ts_verbose(float(e.get('first_seen_ts', 0.0) or 0.0))}   •   "
                        f"Last Sighted: {_format_ts_verbose(float(e.get('last_seen_ts', 0.0) or 0.0))}   •   "
                        f"Peak Difficulty: {float(e.get('peak_difficulty', 0.0)):.2f}"
                    )
                    meta_lbl.setWordWrap(True)
                    meta_lbl.setStyleSheet("color: #94A3B8; font-size: 10.5px; border: none; background: transparent;")
                    cdl.addWidget(meta_lbl)
                    outer.addWidget(cdrawer)

                self._chronicle_layout.addWidget(card)

        # --- Two-Level Expedition Chronicle (Continent -> Region -> Expandable Events) ---
        history = self._storage.list_turn_history(limit=None)

        # Group newest-first by Continent, then by Region preserving reverse-chronological order
        continent_order: list[int] = []
        continent_map: dict[int, list[dict[str, Any]]] = {}
        for h in history:
            c_num = int(h.get("continent_num", 1) or 1)
            if c_num not in continent_map:
                continent_order.append(c_num)
                continent_map[c_num] = []
            continent_map[c_num].append(h)

        # Default collapse state on first open: keep latest Continent expanded, collapse older Continents
        if not self._chron_init_done and continent_order:
            self._chron_collapsed_continents = set(continent_order[1:])
            self._chron_init_done = True

        hist_top = QHBoxLayout()
        hist_top.setSpacing(6)
        hist_hdr = QLabel(
            f"EXPEDITION CHRONICLE  ({len(history)} Events"
            + (f"  •  {len(continent_order)} Continent" + ("s" if len(continent_order) != 1 else "") if continent_order else "")
            + ")"
        )
        hist_hdr.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #E7C87B; letter-spacing: 0.7px; margin-top: 6px;")
        hist_top.addWidget(hist_hdr, 1)

        if continent_order:
            exp_all_btn = QPushButton("Expand All")
            exp_all_btn.setFixedHeight(24)
            exp_all_btn.clicked.connect(lambda _c=False, cs=list(continent_order): self._set_all_chron_collapsed(False, cs))
            col_all_btn = QPushButton("Collapse All")
            col_all_btn.setFixedHeight(24)
            col_all_btn.clicked.connect(lambda _c=False, cs=list(continent_order): self._set_all_chron_collapsed(True, cs))
            hist_top.addWidget(exp_all_btn)
            hist_top.addWidget(col_all_btn)
        self._chronicle_layout.addLayout(hist_top)

        kind_emblems = {
            "skirmish": "node_skirmish",
            "boss_victory": "node_boss",
            "continent_complete": "atlas_monument",
            "shrine": "node_shrine",
            "convoy": "node_convoy",
            "outpost": "node_outpost",
            "region_defeat": "defeat_banner",
            "relic_crate": "node_shrine",
            "relic_swap": "node_shrine",
        }

        if not history:
            no_h = QLabel("No expedition turns recorded yet.")
            no_h.setStyleSheet("color: #64748B; font-size: 11px;")
            self._chronicle_layout.addWidget(no_h)
        else:
            for c_num in continent_order:
                c_rows = continent_map[c_num]
                c_collapsed = c_num in self._chron_collapsed_continents

                # Group regions within this Continent
                region_order: list[str] = []
                region_map: dict[str, list[dict[str, Any]]] = {}
                for row in c_rows:
                    r_lbl = str(row.get("region_name", "") or "").strip() or "Expedition Route"
                    if r_lbl not in region_map:
                        region_order.append(r_lbl)
                        region_map[r_lbl] = []
                    region_map[r_lbl].append(row)

                boss_cnt = sum(1 for r in c_rows if str(r.get("node_kind", "")) == "boss_victory")
                def_cnt = sum(1 for r in c_rows if str(r.get("node_kind", "")) == "region_defeat")
                reclaimed = any(str(r.get("node_kind", "")) == "continent_complete" for r in c_rows)
                newest_ts = float(c_rows[0].get("resolved_ts", 0.0) or 0.0)
                oldest_ts = float(c_rows[-1].get("resolved_ts", 0.0) or 0.0)
                d_start, d_end = _format_ts(oldest_ts), _format_ts(newest_ts)
                date_span = d_end if d_start == d_end else f"{d_start} → {d_end}"

                # Level 1: Collapsible Continent Header
                cont_hdr = _ClickableCard(lambda cn=c_num: self._toggle_chron_continent(cn))
                if c_collapsed:
                    cont_hdr.setStyleSheet(
                        "QFrame { background-color: #161D2B; border: 1px solid #2C3952; border-radius: 8px; }"
                    )
                else:
                    cont_hdr.setStyleSheet(
                        "QFrame { background-color: #1C2332; border: 1.2px solid #8A6D35; border-radius: 8px; }"
                    )
                cont_hdr.setToolTip("Click to collapse or expand this Continent's events.")
                chl = QHBoxLayout(cont_hdr)
                chl.setContentsMargins(11, 7, 11, 7)
                chl.setSpacing(8)

                c_chev = QLabel("▸" if c_collapsed else "▾")
                c_chev.setStyleSheet("color: #E7C87B; font-size: 13px; font-weight: 800; border: none; background: transparent;")
                chl.addWidget(c_chev)

                c_title = QLabel(f"Continent {c_num}")
                c_title.setStyleSheet(
                    f"color: {'#E7C87B' if not c_collapsed else '#F8FAFC'}; font-size: 12.5px; font-weight: 800; "
                    "border: none; background: transparent;"
                )
                chl.addWidget(c_title)
                chl.addWidget(_make_stat_chip(f"{len(c_rows)} Events", "neutral"))
                chl.addWidget(
                    _make_stat_chip(f"{len(region_order)} Region" + ("s" if len(region_order) != 1 else ""), "neutral")
                )
                if reclaimed:
                    chl.addWidget(_make_stat_chip("★ Reclaimed", "emerald"))
                if boss_cnt > 0:
                    chl.addWidget(_make_stat_chip(f"{boss_cnt} Boss" + ("es" if boss_cnt != 1 else ""), "brass"))
                if def_cnt > 0:
                    chl.addWidget(_make_stat_chip(f"{def_cnt} Defeat" + ("s" if def_cnt != 1 else ""), "danger"))
                chl.addStretch(1)

                c_date = QLabel(date_span)
                c_date.setStyleSheet("color: #7C8CA6; font-size: 9.5px; font-weight: 600; border: none; background: transparent;")
                chl.addWidget(c_date)
                self._chronicle_layout.addWidget(cont_hdr)

                if c_collapsed:
                    continue

                # Level 2: Collapsible Region Sub-Groups inside this Continent
                for r_lbl in region_order:
                    r_rows = region_map[r_lbl]
                    r_collapsed = (c_num, r_lbl) in self._chron_collapsed_regions
                    r_boss = sum(1 for r in r_rows if str(r.get("node_kind", "")) == "boss_victory")
                    r_def = sum(1 for r in r_rows if str(r.get("node_kind", "")) == "region_defeat")

                    reg_wrap = QHBoxLayout()
                    reg_wrap.setContentsMargins(14, 0, 0, 0)
                    reg_wrap.setSpacing(0)

                    reg_hdr = _ClickableCard(lambda cn=c_num, rl=r_lbl: self._toggle_chron_region(cn, rl))
                    reg_hdr.setStyleSheet(
                        "QFrame { background-color: #131A27; border: 1px solid #26334B; border-radius: 6px; }"
                    )
                    reg_hdr.setToolTip("Click to collapse or expand this Region's events.")
                    rhl = QHBoxLayout(reg_hdr)
                    rhl.setContentsMargins(9, 5, 10, 5)
                    rhl.setSpacing(7)

                    r_chev = QLabel("▸" if r_collapsed else "▾")
                    r_chev.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 800; border: none; background: transparent;")
                    rhl.addWidget(r_chev)

                    r_name_lbl = QLabel(r_lbl)
                    r_name_lbl.setStyleSheet("color: #CBD5E1; font-size: 11.5px; font-weight: 800; border: none; background: transparent;")
                    rhl.addWidget(r_name_lbl)
                    rhl.addWidget(_make_stat_chip(f"{len(r_rows)}", "neutral"))
                    if r_boss > 0:
                        rhl.addWidget(_make_stat_chip("Boss Cleared", "brass"))
                    if r_def > 0:
                        rhl.addWidget(_make_stat_chip(f"{r_def} Defeat" + ("s" if r_def != 1 else ""), "danger"))
                    rhl.addStretch(1)

                    r_ts = QLabel(_format_ts(float(r_rows[0].get("resolved_ts", 0.0) or 0.0)))
                    r_ts.setStyleSheet("color: #64748B; font-size: 9.5px; font-weight: 600; border: none; background: transparent;")
                    rhl.addWidget(r_ts)

                    reg_wrap.addWidget(reg_hdr, 1)
                    self._chronicle_layout.addLayout(reg_wrap)

                    if r_collapsed:
                        continue

                    # Event Rows inside this Region (left-click to open inline detail drawer if appropriate)
                    for h in r_rows:
                        tid = int(h.get("turn_id", 0) or 0)
                        can_expand = _has_chronicle_details(h)
                        is_open = can_expand and (tid in self._chron_expanded_turns)

                        ev_wrap = QHBoxLayout()
                        ev_wrap.setContentsMargins(28, 0, 0, 0)
                        ev_wrap.setSpacing(0)

                        if can_expand:
                            row_f: QFrame = _ClickableCard(lambda t_id=tid: self._toggle_chron_turn(t_id))
                            row_f.setToolTip("Click to toggle full event details.")
                        else:
                            row_f = QFrame()

                        if is_open:
                            row_f.setStyleSheet(
                                "QFrame { background-color: #1A2130; border: 1.2px solid #8A6D35; border-radius: 7px; }"
                            )
                        else:
                            row_f.setStyleSheet(
                                "QFrame { background-color: #161D2B; border: 1px solid #283349; border-radius: 7px; }"
                            )

                        outer_rl = QVBoxLayout(row_f)
                        outer_rl.setContentsMargins(9, 5, 10, 5)
                        outer_rl.setSpacing(6)

                        rl = QHBoxLayout()
                        rl.setSpacing(8)
                        emb_key = kind_emblems.get(str(h.get("node_kind", "")), "node_start")
                        eic = QLabel()
                        eic.setStyleSheet("border: none; background: transparent;")
                        eic.setPixmap(load_pixmap("emblems", emb_key, 22, 22, border_radius=5))
                        rl.addWidget(eic)

                        sum_lbl = QLabel(str(h.get("summary", "")))
                        sum_lbl.setWordWrap(True)
                        sum_lbl.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 600; border: none; background: transparent;")
                        rl.addWidget(sum_lbl, 1)

                        ts_lbl = QLabel(_format_ts(float(h.get("resolved_ts", 0.0) or 0.0)))
                        ts_lbl.setStyleSheet("color: #64748B; font-size: 9.5px; font-weight: 600; border: none; background: transparent;")
                        rl.addWidget(ts_lbl)

                        if can_expand:
                            ev_chev = QLabel("▾" if is_open else "▸")
                            ev_chev.setStyleSheet(
                                f"color: {'#E7C87B' if is_open else '#7C8CA6'}; font-size: 11px; font-weight: 800; "
                                "border: none; background: transparent;"
                            )
                            rl.addWidget(ev_chev)

                        outer_rl.addLayout(rl)

                        if is_open:
                            self._populate_chronicle_detail_drawer(outer_rl, h)

                        ev_wrap.addWidget(row_f, 1)
                        self._chronicle_layout.addLayout(ev_wrap)

        self._chronicle_layout.addStretch(1)

    # --- Tab 5: Isolated Sandbox Debug Panel ---

    def _render_debug_tab(self) -> None:
        assert self._debug_layout is not None
        _clear_layout(self._debug_layout)

        banner = QFrame()
        banner.setProperty("class", "gameCardMythic")
        bl = QVBoxLayout(banner)
        bl.setContentsMargins(12, 10, 12, 10)
        bt = QLabel("🧪 ISOLATED SANDBOX DEBUG ENVIRONMENT")
        bt.setStyleSheet("font-size: 14px; font-weight: 800; color: #E9D5FF;")
        bd = QLabel(
            "All actions here write ONLY to crusade_sandbox.sqlite3. Your real crusade.sqlite3 campaign save is 100% untouched. "
            "Disable Debug Mode anytime from Tools → Guild Crusade — Toggle Sandbox Debug Mode."
        )
        bd.setWordWrap(True)
        bd.setStyleSheet("font-size: 12px; color: #CBD5E1;")
        bl.addWidget(bt)
        bl.addWidget(bd)
        self._debug_layout.addWidget(banner)

        grid = QGridLayout()
        grid.setSpacing(10)

        def _add_dbg_btn(row: int, col: int, label: str, fn: Callable[[], None], primary: bool = False) -> None:
            b = QPushButton(label)
            if primary:
                b.setObjectName("primaryBtn")
            b.clicked.connect(lambda _c=False: fn())
            grid.addWidget(b, row, col)

        _add_dbg_btn(0, 0, "+3 Banked Turns", self._dbg_add_turns, primary=True)
        _add_dbg_btn(0, 1, "+1,000 All Resources", self._dbg_add_resources, primary=True)
        _add_dbg_btn(1, 0, "⚔ Launch 5-Enemy Swarm Skirmish", lambda: self._dbg_battle(False, False, "swarm"), primary=True)
        _add_dbg_btn(1, 1, "⚔ Launch 3-Enemy Pack Skirmish", lambda: self._dbg_battle(False, False, "pack"))
        _add_dbg_btn(2, 0, "♛ Launch Boss + 2 Escorts", lambda: self._dbg_battle(True, False, "boss_escorts"))
        _add_dbg_btn(2, 1, "♛ Launch Twin Bosses", lambda: self._dbg_battle(True, False, "boss_twins"))
        _add_dbg_btn(3, 0, "♛ Launch Solo Region Boss", lambda: self._dbg_battle(True, False, "boss_solo"))
        _add_dbg_btn(3, 1, "☠ Force Boss Defeat (Test Region Reset)", lambda: self._dbg_battle(True, True, "boss_solo"))
        _add_dbg_btn(4, 0, "🔥 Grant Ultra-Mythic World Heirloom", self._dbg_grant_heirloom)
        _add_dbg_btn(4, 1, "→ Jump to Next Region", lambda: self._dbg_jump(False))
        _add_dbg_btn(5, 0, "🏆 Preview Continent Complete Screen", self._dbg_preview_continent_complete, primary=True)
        _add_dbg_btn(5, 1, "🎒 Fill 6 Sample Relics (Test Swap)", self._dbg_grant_sample_relics)
        _add_dbg_btn(6, 0, "🏪 Open 3-Slot Mystery Outpost", self._dbg_preview_outpost, primary=True)
        _add_dbg_btn(6, 1, "💨 Trigger 6/6 Relic Swap Popup", self._dbg_trigger_relic_swap, primary=True)
        _add_dbg_btn(7, 0, "◈ Spin Sealed Relic Crate (Rare+)", self._dbg_trigger_relic_crate, primary=True)
        _add_dbg_btn(7, 1, "⚗ Showcase Outpost: Tonics + Blessings", lambda: self._dbg_preview_outpost_showcase("tonics_blessings"))
        _add_dbg_btn(8, 0, "⚒ Showcase Outpost: Caravan + Field Polish", lambda: self._dbg_preview_outpost_showcase("caravan_polish"))
        _add_dbg_btn(8, 1, "🎲 +3 Free Shop Rerolls", self._dbg_add_free_rerolls)
        _add_dbg_btn(9, 0, "♥ Full Heal All Heroes", self._dbg_heal_all)
        _add_dbg_btn(9, 1, "🗺 Complete Continent (Current Pack)", lambda: self._dbg_jump(True))
        _add_dbg_btn(10, 0, "☄ Preview ≤1% Comet Crest Overlay", self._dbg_preview_comet)
        _add_dbg_btn(10, 1, "🚫 +2 Wheel Banish Seals", self._dbg_add_banishes)
        _add_dbg_btn(11, 0, "⛩ Preview Shrine Dilemma", self._dbg_preview_shrine)
        _add_dbg_btn(11, 1, "📦 Preview Supply Convoy", self._dbg_preview_convoy)
        _add_dbg_btn(12, 0, "✦ Preview Rich Haul + Exclusive Shrine", self._dbg_preview_rich_haul_shrine, primary=True)
        _add_dbg_btn(12, 1, "✦ Preview Rich Haul + Exclusive Convoy", self._dbg_preview_rich_haul_convoy, primary=True)
        _add_dbg_btn(13, 0, "✦ Preview Rich Loot + Battle Mythic", self._dbg_preview_rich_battle_rewards, primary=True)
        _add_dbg_btn(13, 1, "⚗ Fill 2/2 Tonics + Blessings (Test Swap)", self._dbg_fill_tonics_and_blessings)
        _add_dbg_btn(14, 0, "♻ Reset Sandbox Database", self._dbg_reset_sandbox)
        _add_dbg_btn(14, 1, "✦ Showcase: Ultimates && Debuffs Battle", self._dbg_ultimates_debuffs_battle, primary=True)
        _add_dbg_btn(15, 0, "◈ Preview Forgotten Cavern", lambda: self._dbg_preview_poi("cavern"))
        _add_dbg_btn(15, 1, "🏛 Preview Abandoned Town", lambda: self._dbg_preview_poi("ruins"))
        _add_dbg_btn(16, 0, "⚔ Launch Cursed Arena Trial", lambda: self._dbg_preview_poi("elite"), primary=True)

        self._debug_layout.addLayout(grid)
        self._debug_layout.addStretch(1)

    def _dbg_add_turns(self) -> None:
        self._state.banked_turns += 3
        self._persist_and_refresh("[Sandbox] Added +3 Banked Turns.")

    def _dbg_add_resources(self) -> None:
        self._state.resources.add(ResourceBundle(gold=1000, grit=1000, insight=1000, salvage=1000))
        self._persist_and_refresh("[Sandbox] Added +1,000 Gold, Grit, Insight & Salvage.")

    def _dbg_battle(self, is_boss: bool, force_defeat: bool, encounter_style: Optional[str] = None) -> None:
        self._battle_revealed_id = None
        msg = debug_launch_test_battle(
            self._state,
            self._config,
            is_boss=is_boss,
            force_defeat=force_defeat,
            calibration=self._calibration,
            encounter_style=encounter_style,
        )
        self._persist_and_refresh(msg)
        self._tabs.setCurrentIndex(0)

    def _dbg_grant_heirloom(self) -> None:
        found = grant_ultra_rare_heirloom(self._state)
        msg = f"[Sandbox] Unlocked {found['title']} for {found['hero_name']}!" if found else "[Sandbox] All 16 Ultra-Mythic Heirlooms already unlocked!"
        self._persist_and_refresh(msg)
        if found is not None:
            UltraMythicFindDialog(self, found).exec()

    def _dbg_jump(self, whole_continent: bool) -> None:
        self._battle_revealed_id = None
        msg = debug_advance_stage(self._state, self._config, whole_continent=whole_continent, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        if whole_continent:
            self._tabs.setCurrentIndex(0)

    def _dbg_grant_sample_relics(self) -> None:
        msg = debug_grant_sample_relics(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")

    def _dbg_preview_continent_complete(self) -> None:
        self._battle_revealed_id = None
        msg = debug_preview_continent_complete(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_outpost(self) -> None:
        self._battle_revealed_id = None
        self._outpost_deal_token = None
        msg = debug_preview_outpost(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_outpost_showcase(self, mode: str) -> None:
        self._battle_revealed_id = None
        self._outpost_deal_token = None
        msg = debug_preview_outpost_showcase(self._state, self._config, mode=mode, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_trigger_relic_swap(self) -> None:
        self._battle_revealed_id = None
        self._swap_offer_token = None
        msg = debug_trigger_relic_swap(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_trigger_relic_crate(self) -> None:
        self._battle_revealed_id = None
        self._crate_offer_token = None
        self._swap_offer_token = None
        msg = debug_trigger_relic_crate(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_shrine(self) -> None:
        self._battle_revealed_id = None
        msg = debug_preview_shrine(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_convoy(self) -> None:
        self._battle_revealed_id = None
        msg = debug_preview_convoy(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_rich_haul_shrine(self) -> None:
        self._battle_revealed_id = None
        msg = debug_preview_rich_haul_shrine(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_rich_haul_convoy(self) -> None:
        self._battle_revealed_id = None
        msg = debug_preview_rich_haul_convoy(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_rich_battle_rewards(self) -> None:
        self._battle_revealed_id = None
        msg = debug_preview_rich_battle_rewards(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_fill_tonics_and_blessings(self) -> None:
        msg = debug_fill_tonics_and_blessings(self._state, self._config, calibration=self._calibration)
        self._persist_and_refresh(f"[Sandbox] {msg}")

    def _dbg_add_free_rerolls(self) -> None:
        self._state.free_shop_rerolls = min(9, self._state.free_shop_rerolls + 3)
        self._persist_and_refresh(f"[Sandbox] Added +3 Free Shop Rerolls (now {self._state.free_shop_rerolls}).")

    def _dbg_add_banishes(self) -> None:
        if self._state.continent is not None:
            self._state.continent.wheel_banishes = MAX_WHEEL_BANISHES
        self._persist_and_refresh(f"[Sandbox] Set Wheel Banish Seals to {MAX_WHEEL_BANISHES}/{MAX_WHEEL_BANISHES}.")

    def _dbg_heal_all(self) -> None:
        sync_hero_hp_map(self._state, full_heal=True)
        self._persist_and_refresh("[Sandbox] All Heroes healed to 100%.")

    def _dbg_preview_comet(self) -> None:
        if self._on_debug_preview_comet is not None:
            self._on_debug_preview_comet()
            self._status_message = "[Sandbox] Triggered ≤1% Comet Crest preview on Anki window."
            self._status_lbl.setText(self._status_message)

    def _dbg_ultimates_debuffs_battle(self) -> None:
        self._battle_revealed_id = None
        msg = debug_launch_ultimates_debuffs_showcase(
            self._state, self._config, calibration=self._calibration
        )
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_preview_poi(self, poi_kind: str) -> None:
        self._battle_revealed_id = None
        msg = debug_launch_poi_preview(self._state, self._config, poi_kind=poi_kind)
        self._persist_and_refresh(f"[Sandbox] {msg}")
        self._tabs.setCurrentIndex(0)

    def _dbg_reset_sandbox(self) -> None:
        if self._on_debug_reset_sandbox is not None:
            self._state = self._on_debug_reset_sandbox()
            self._battle_revealed_id = None
            self._chron_init_done = False
            self._chron_collapsed_continents.clear()
            self._chron_collapsed_regions.clear()
            self._chron_expanded_turns.clear()
            self._chron_expanded_comets.clear()
            self._persist_and_refresh("[Sandbox] Reset isolated sandbox database & Chronicle cleanly.")
