"""Anki hook controller for Guild Crusade (loaded only inside Anki's Qt6 runtime)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

from aqt import gui_hooks, mw
from aqt.qt import QAction, QKeySequence, QTimer

from .anki_bridge import (
    compute_collection_calibration,
    extract_pre_answer_snapshot,
    read_legacy_revlog_stats,
)
from .engine.content import aggregate_party_and_citadel_mods
from .engine.economy import (
    apply_flow_idle_decay,
    evaluate_comet_encounter,
    map_ease_to_rating,
)
from .engine.models import (
    AddonConfig,
    CampaignState,
    CollectionCalibration,
    CometEncounter,
    PreAnswerSnapshot,
    normalize_config,
)
from .engine.storage import CrusadeStorage
from .engine.world import (
    apply_legacy_foundation,
    ensure_campaign_initialized,
    process_card_answer,
)
from .ui.campfire_dialog import CampfireDialog
from .ui.hud_overlay import (
    CometEntranceOverlay,
    FlowBarOverlay,
    TurnPillOverlay,
    is_qt_object_alive,
)

_ADDON_DIR = Path(__file__).resolve().parent
_DB_PATH = _ADDON_DIR / "user_files" / "crusade.sqlite3"


class GuildCrusadeController:
    """Owns campaign state, SQLite storage, overlays, and safe Anki hook wiring."""

    def __init__(self, package_name: str) -> None:
        self._package_name = package_name
        self._storage: Optional[CrusadeStorage] = None
        self._state: Optional[CampaignState] = None
        self._calibration: CollectionCalibration = CollectionCalibration()

        self._pre_snapshot: Optional[PreAnswerSnapshot] = None
        self._active_comet: Optional[CometEncounter] = None

        self._flow_overlay: Optional[FlowBarOverlay] = None
        self._pill_overlay: Optional[TurnPillOverlay] = None
        self._comet_overlay: Optional[CometEntranceOverlay] = None
        self._campfire_dialog: Optional[CampfireDialog] = None
        self._menu_action: Optional[QAction] = None
        self._idle_timer: Optional[QTimer] = None

    def _get_config(self) -> AddonConfig:
        raw: Optional[dict[str, Any]] = None
        if mw is not None and getattr(mw, "addonManager", None) is not None:
            try:
                raw = mw.addonManager.getConfig(self._package_name)
            except Exception:
                raw = None
        return normalize_config(raw)

    def _save_pace_config(self, cards_per_turn: int, dynamic_stride: bool) -> None:
        if mw is None or getattr(mw, "addonManager", None) is None:
            return
        try:
            raw = mw.addonManager.getConfig(self._package_name) or {}
            raw["cards_per_turn"] = int(cards_per_turn)
            raw["dynamic_stride"] = bool(dynamic_stride)
            mw.addonManager.writeConfig(self._package_name, raw)
        except Exception:
            pass

    def _ensure_initialized(self) -> bool:
        if self._storage is None:
            self._storage = CrusadeStorage(_DB_PATH)
        if self._state is None:
            self._state = self._storage.load_state()
        config = self._get_config()
        ensure_campaign_initialized(self._state, config, self._calibration)
        return True

    def _ensure_overlays(self) -> None:
        if mw is None or not is_qt_object_alive(mw):
            return
        if self._flow_overlay is None or not is_qt_object_alive(self._flow_overlay):
            self._flow_overlay = FlowBarOverlay(mw)
        if self._pill_overlay is None or not is_qt_object_alive(self._pill_overlay):
            self._pill_overlay = TurnPillOverlay(mw, on_click=self.open_campfire)
        if self._comet_overlay is None or not is_qt_object_alive(self._comet_overlay):
            self._comet_overlay = CometEntranceOverlay(mw)
        if self._idle_timer is None or not is_qt_object_alive(self._idle_timer):
            self._idle_timer = QTimer(mw)
            self._idle_timer.setInterval(10_000)
            self._idle_timer.timeout.connect(self._on_idle_tick)

    def _ensure_menu(self) -> None:
        if mw is None or not is_qt_object_alive(mw):
            return
        if self._menu_action is not None and is_qt_object_alive(self._menu_action):
            return
        try:
            config = self._get_config()
            action = QAction("Guild Crusade — Campfire && Atlas", mw)
            if config.hotkey:
                action.setShortcut(QKeySequence(config.hotkey))
            action.triggered.connect(self.open_campfire)
            mw.form.menuTools.addAction(action)
            self._menu_action = action
        except Exception:
            pass

    def _refresh_hud(self, pulse_amber: bool = False) -> None:
        if self._state is None:
            return
        config = self._get_config()
        if not config.enabled:
            self.hide_hud()
            return
        self._ensure_overlays()
        if self._flow_overlay is not None and is_qt_object_alive(self._flow_overlay):
            self._flow_overlay.update_flow(self._state.flow.value, config, pulse_amber=pulse_amber)
        if self._pill_overlay is not None and is_qt_object_alive(self._pill_overlay):
            self._pill_overlay.update_state(
                cards_done=self._state.cards_toward_next_turn,
                cards_target=self._state.current_turn_target,
                banked_turns=self._state.banked_turns,
                flow_value=self._state.flow.value,
                config=config,
            )

    def _on_idle_tick(self) -> None:
        try:
            if mw is None or getattr(mw, "state", "") != "review" or self._state is None:
                return
            cooled = apply_flow_idle_decay(self._state.flow, time.time())
            if abs(cooled.value - self._state.flow.value) >= 0.25:
                self._state.flow = cooled
                self._refresh_hud(pulse_amber=False)
        except Exception:
            pass

    # --- Official Anki Hooks ---

    def on_profile_did_open(self) -> None:
        try:
            col = getattr(mw, "col", None) if mw is not None else None
            self._calibration = compute_collection_calibration(col)
            self._ensure_initialized()
            assert self._state is not None and self._storage is not None

            if not self._state.citadel.legacy_imported:
                legacy = read_legacy_revlog_stats(col)
                if apply_legacy_foundation(self._state, legacy):
                    self._storage.save_state(self._state)

            self._ensure_menu()
        except Exception:
            pass

    def on_reviewer_did_show_question(self, card: Any) -> None:
        try:
            config = self._get_config()
            if not config.enabled:
                self.hide_hud()
                return

            self._ensure_initialized()
            assert self._state is not None and self._storage is not None
            col = getattr(mw, "col", None) if mw is not None else None

            self._state.flow = apply_flow_idle_decay(self._state.flow, time.time())

            snapshot = extract_pre_answer_snapshot(col, card, time.monotonic())
            self._pre_snapshot = snapshot
            self._active_comet = None

            self._refresh_hud(pulse_amber=False)
            if self._idle_timer is not None and is_qt_object_alive(self._idle_timer):
                if not self._idle_timer.isActive():
                    self._idle_timer.start()

            if snapshot is not None:
                prior = self._storage.get_chronicle_entry(snapshot.card_id)
                mods = aggregate_party_and_citadel_mods(self._state)
                comet = evaluate_comet_encounter(
                    snapshot=snapshot,
                    calibration=self._calibration,
                    config=config,
                    cards_since_last_comet=self._state.cards_since_last_comet,
                    total_cards_reviewed=self._state.total_cards_reviewed,
                    total_comets_triggered=self._state.total_comets_triggered,
                    prior_chronicle_entry=prior,
                    now_ts=time.time(),
                    comet_bonus_mult=mods.get("comet_bonus_mult", 0.0),
                )
                if comet is not None:
                    self._active_comet = comet
                    self._state.cards_since_last_comet = 0
                    self._state.total_comets_triggered += 1
                    if self._comet_overlay is not None and is_qt_object_alive(self._comet_overlay):
                        self._comet_overlay.show_encounter(comet, config)
        except Exception:
            pass

    def on_reviewer_did_answer_card(self, reviewer: Any, card: Any, ease: int) -> None:
        try:
            config = self._get_config()
            if not config.enabled:
                self.hide_hud()
                return

            if self._comet_overlay is not None and is_qt_object_alive(self._comet_overlay):
                self._comet_overlay.dismiss()

            self._ensure_initialized()
            assert self._state is not None and self._storage is not None

            button_count = 4
            col = getattr(mw, "col", None) if mw is not None else None
            try:
                if col is not None and card is not None:
                    button_count = int(col.sched.answerButtons(card))
            except Exception:
                button_count = 4

            rating = map_ease_to_rating(int(ease), button_count=button_count)
            if rating is None:
                return

            now_mono = time.monotonic()
            now_ts = time.time()
            card_id = int(getattr(card, "id", 0)) if card is not None else 0

            snapshot = self._pre_snapshot
            if snapshot is None or (card_id and snapshot.card_id != card_id):
                snapshot = extract_pre_answer_snapshot(col, card, now_mono - 3.0)
            self._pre_snapshot = None

            if snapshot is None:
                return

            elapsed = max(0.0, now_mono - snapshot.shown_at_monotonic)
            comet = self._active_comet
            self._active_comet = None

            process_card_answer(
                state=self._state,
                snapshot=snapshot,
                rating=rating,
                elapsed_sec=elapsed,
                now_ts=now_ts,
                config=config,
                calibration=self._calibration,
                active_comet=comet,
            )

            if comet is not None and comet.card_id == snapshot.card_id:
                self._storage.record_comet_encounter(comet, snapshot, rating, now_ts)

            self._storage.save_state(self._state)
            self._refresh_hud(pulse_amber=(rating == "again"))
        except Exception:
            pass

    def open_campfire(self, *_args: Any) -> None:
        try:
            self._ensure_initialized()
            assert self._state is not None and self._storage is not None
            config = self._get_config()

            if self._campfire_dialog is not None and is_qt_object_alive(self._campfire_dialog):
                self._campfire_dialog.refresh_all()
                self._campfire_dialog.raise_()
                self._campfire_dialog.activateWindow()
                return

            dlg = CampfireDialog(
                parent=mw,
                state=self._state,
                storage=self._storage,
                config=config,
                calibration=self._calibration,
                on_state_changed=lambda: self._refresh_hud(pulse_amber=False)
                if mw is not None and getattr(mw, "state", "") == "review"
                else None,
                on_config_updated=self._save_pace_config,
            )
            self._campfire_dialog = dlg
            dlg.exec()
            self._campfire_dialog = None
            if mw is not None and getattr(mw, "state", "") == "review":
                self._refresh_hud(pulse_amber=False)
        except Exception:
            pass

    def hide_hud(self, *_args: Any) -> None:
        try:
            if self._idle_timer is not None and is_qt_object_alive(self._idle_timer):
                self._idle_timer.stop()
            if self._flow_overlay is not None and is_qt_object_alive(self._flow_overlay):
                self._flow_overlay.dismiss()
            if self._pill_overlay is not None and is_qt_object_alive(self._pill_overlay):
                self._pill_overlay.dismiss()
            if self._comet_overlay is not None and is_qt_object_alive(self._comet_overlay):
                self._comet_overlay.dismiss()
        except Exception:
            pass

    def on_state_did_change(self, new_state: str, _old_state: str) -> None:
        if new_state != "review":
            self.hide_hud()

    def on_profile_will_close(self) -> None:
        try:
            if self._state is not None and self._storage is not None:
                self._storage.save_state(self._state)
        except Exception:
            pass
        try:
            if self._campfire_dialog is not None and is_qt_object_alive(self._campfire_dialog):
                self._campfire_dialog.close()
        except Exception:
            pass
        self._campfire_dialog = None

        for ov in (self._flow_overlay, self._pill_overlay, self._comet_overlay):
            try:
                if ov is not None and is_qt_object_alive(ov):
                    ov.cleanup()
            except Exception:
                pass
        self._flow_overlay = None
        self._pill_overlay = None
        self._comet_overlay = None

        if self._idle_timer is not None and is_qt_object_alive(self._idle_timer):
            try:
                self._idle_timer.stop()
            except Exception:
                pass
        self._idle_timer = None

        if self._storage is not None:
            self._storage.close()
            self._storage = None
        self._state = None
        self._pre_snapshot = None
        self._active_comet = None


_controller: Optional[GuildCrusadeController] = None


def register_addon(package_name: str) -> GuildCrusadeController:
    global _controller
    _controller = GuildCrusadeController(package_name)
    gui_hooks.profile_did_open.append(_controller.on_profile_did_open)
    gui_hooks.reviewer_did_show_question.append(_controller.on_reviewer_did_show_question)
    gui_hooks.reviewer_did_answer_card.append(_controller.on_reviewer_did_answer_card)
    gui_hooks.reviewer_will_end.append(_controller.hide_hud)
    gui_hooks.state_did_change.append(_controller.on_state_did_change)
    gui_hooks.profile_will_close.append(_controller.on_profile_will_close)
    return _controller
