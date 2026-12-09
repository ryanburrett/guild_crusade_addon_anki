"""Anki hook controller for Guild Crusade (loaded only inside Anki's Qt6 runtime)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

from aqt import gui_hooks, mw
from aqt.qt import QAction, QKeySequence, QTimer

from .anki_bridge import (
    analyze_selected_decks,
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
    DeckProfile,
    PreAnswerSnapshot,
    normalize_config,
)
from .engine.storage import CrusadeStorage
from .engine.world import (
    apply_legacy_foundation,
    ensure_campaign_initialized,
    initialize_campaign_from_wizard,
    process_card_answer,
    should_track_snapshot,
)
from .ui.campfire_dialog import CampfireDialog
from .ui.hud_overlay import (
    CometEntranceOverlay,
    FlowBarOverlay,
    TurnReadyBoxOverlay,
    is_qt_object_alive,
)
from .ui.setup_wizard import CampaignSetupWizard

_ADDON_DIR = Path(__file__).resolve().parent
_REAL_DB_PATH = _ADDON_DIR / "user_files" / "crusade.sqlite3"
_SANDBOX_DB_PATH = _ADDON_DIR / "user_files" / "crusade_sandbox.sqlite3"


class GuildCrusadeController:
    """Owns campaign state, SQLite storage, overlays, setup wizard, and safe Anki hooks."""

    def __init__(self, package_name: str) -> None:
        self._package_name = package_name
        self._storage: Optional[CrusadeStorage] = None
        self._state: Optional[CampaignState] = None
        self._active_is_sandbox: Optional[bool] = None
        self._calibration: CollectionCalibration = CollectionCalibration()

        self._pre_snapshot: Optional[PreAnswerSnapshot] = None
        self._active_comet: Optional[CometEncounter] = None

        self._flow_overlay: Optional[FlowBarOverlay] = None
        self._turn_box_overlay: Optional[TurnReadyBoxOverlay] = None
        self._comet_overlay: Optional[CometEntranceOverlay] = None
        self._campfire_dialog: Optional[CampfireDialog] = None
        self._setup_wizard: Optional[CampaignSetupWizard] = None
        self._menu_action: Optional[QAction] = None
        self._wizard_menu_action: Optional[QAction] = None
        self._debug_menu_action: Optional[QAction] = None
        self._idle_timer: Optional[QTimer] = None

    def _get_config(self) -> AddonConfig:
        raw: Optional[dict[str, Any]] = None
        if mw is not None and getattr(mw, "addonManager", None) is not None:
            try:
                raw = mw.addonManager.getConfig(self._package_name)
            except Exception:
                raw = None
        return normalize_config(raw)

    def _update_config_fields(self, **updates: Any) -> None:
        if mw is None or getattr(mw, "addonManager", None) is None:
            return
        try:
            raw = mw.addonManager.getConfig(self._package_name) or {}
            raw.update(updates)
            mw.addonManager.writeConfig(self._package_name, raw)
        except Exception:
            pass

    def _save_pace_config(self, cards_per_turn: int, dynamic_stride: bool) -> None:
        self._update_config_fields(
            cards_per_turn=int(cards_per_turn),
            dynamic_stride=bool(dynamic_stride),
        )

    def _save_battle_speed_config(self, battle_speed: float) -> None:
        self._update_config_fields(battle_speed=float(battle_speed))

    def _save_turn_box_position(self, rel_x: float, rel_y: float) -> None:
        self._update_config_fields(turn_box_rel_x=float(rel_x), turn_box_rel_y=float(rel_y))

    def _db_path_for(self, is_sandbox: bool) -> Path:
        return _SANDBOX_DB_PATH if is_sandbox else _REAL_DB_PATH

    def _switch_storage_if_needed(self, want_sandbox: bool) -> None:
        if self._storage is not None and self._active_is_sandbox == want_sandbox:
            return
        # Cleanly save & close the currently loaded DB before switching
        if self._storage is not None:
            try:
                if self._state is not None:
                    self._storage.save_state(self._state)
            except Exception:
                pass
            try:
                self._storage.close()
            except Exception:
                pass
            self._storage = None
            self._state = None

        self._storage = CrusadeStorage(self._db_path_for(want_sandbox))
        self._state = self._storage.load_state()
        self._active_is_sandbox = want_sandbox

    def _ensure_initialized(self) -> bool:
        config = self._get_config()
        self._switch_storage_if_needed(bool(config.debug_mode))
        assert self._state is not None
        ensure_campaign_initialized(self._state, config, self._calibration)
        if config.debug_mode and not self._state.citadel.setup_completed:
            self._state.citadel.setup_completed = True
            self._state.citadel.guild_name = "Sandbox Vanguard"
            if self._state.banked_turns == 0:
                self._state.banked_turns = 3
            if self._storage is not None:
                self._storage.save_state(self._state)
        if self._debug_menu_action is not None and is_qt_object_alive(self._debug_menu_action):
            self._debug_menu_action.blockSignals(True)
            self._debug_menu_action.setChecked(bool(config.debug_mode))
            self._debug_menu_action.blockSignals(False)
        return True

    def _ensure_overlays(self) -> None:
        if mw is None or not is_qt_object_alive(mw):
            return
        if self._flow_overlay is None or not is_qt_object_alive(self._flow_overlay):
            self._flow_overlay = FlowBarOverlay(mw)
        if self._turn_box_overlay is None or not is_qt_object_alive(self._turn_box_overlay):
            self._turn_box_overlay = TurnReadyBoxOverlay(
                mw,
                on_click=self.open_campfire,
                on_moved=self._save_turn_box_position,
            )
        if self._comet_overlay is None or not is_qt_object_alive(self._comet_overlay):
            self._comet_overlay = CometEntranceOverlay(mw)
        if self._idle_timer is None or not is_qt_object_alive(self._idle_timer):
            self._idle_timer = QTimer(mw)
            self._idle_timer.setInterval(10_000)
            self._idle_timer.timeout.connect(self._on_idle_tick)

    def _ensure_menu(self) -> None:
        if mw is None or not is_qt_object_alive(mw):
            return
        try:
            config = self._get_config()
            if self._menu_action is None or not is_qt_object_alive(self._menu_action):
                action = QAction("Guild Crusade — Campfire && Atlas", mw)
                if config.hotkey:
                    action.setShortcut(QKeySequence(config.hotkey))
                action.triggered.connect(self.open_campfire)
                mw.form.menuTools.addAction(action)
                self._menu_action = action
            if self._wizard_menu_action is None or not is_qt_object_alive(self._wizard_menu_action):
                w_action = QAction("Guild Crusade — Campaign Setup Wizard", mw)
                w_action.triggered.connect(lambda _c=False: self.open_setup_wizard(is_rerun=True))
                mw.form.menuTools.addAction(w_action)
                self._wizard_menu_action = w_action
            if self._debug_menu_action is None or not is_qt_object_alive(self._debug_menu_action):
                d_action = QAction("Guild Crusade — Toggle Sandbox Debug Mode", mw)
                d_action.setCheckable(True)
                d_action.setChecked(bool(config.debug_mode))
                d_action.triggered.connect(self.toggle_debug_mode)
                mw.form.menuTools.addAction(d_action)
                self._debug_menu_action = d_action
        except Exception:
            pass

    def toggle_debug_mode(self, checked: Optional[bool] = None) -> None:
        try:
            current = self._get_config().debug_mode
            new_mode = (not current) if checked is None else bool(checked)
            self._update_config_fields(debug_mode=new_mode)

            # Close any open Campfire dialog so it re-binds cleanly to the switched DB
            if self._campfire_dialog is not None and is_qt_object_alive(self._campfire_dialog):
                try:
                    self._campfire_dialog.close()
                except Exception:
                    pass
                self._campfire_dialog = None

            self._ensure_initialized()
            if mw is not None and getattr(mw, "state", "") == "review":
                self._refresh_hud(pulse_amber=False)

            try:
                from aqt.utils import tooltip

                if new_mode:
                    tooltip(
                        "Guild Crusade: SANDBOX DEBUG MODE enabled (isolated crusade_sandbox.sqlite3).",
                        period=3000,
                    )
                else:
                    tooltip(
                        "Guild Crusade: Returned to real campaign save (crusade.sqlite3).",
                        period=2600,
                    )
            except Exception:
                pass
        except Exception:
            pass

    def _debug_preview_comet(self) -> None:
        try:
            config = self._get_config()
            self._ensure_overlays()
            if self._comet_overlay is not None and is_qt_object_alive(self._comet_overlay):
                sample = CometEncounter(
                    archetype="dread_nemesis",
                    card_id=999_999,
                    title="Dread Nemesis — Sandbox Preview",
                    subtitle="Encounter #3 • Difficulty 9.4 • High-value leech challenge",
                    encounter_count=3,
                    days_since_last=14,
                    bonus_insight=24.0,
                    bonus_salvage=18.0,
                    accent_hex="#E06C75",
                )
                self._comet_overlay.show_encounter(sample, config)
        except Exception:
            pass

    def _debug_reset_sandbox(self) -> CampaignState:
        config = self._get_config()
        if not config.debug_mode or self._active_is_sandbox is not True:
            assert self._state is not None
            return self._state
        fresh = CampaignState(banked_turns=3)
        ensure_campaign_initialized(fresh, config, self._calibration)
        fresh.citadel.setup_completed = True
        fresh.citadel.guild_name = "Sandbox Vanguard"
        self._state = fresh
        if self._storage is not None:
            self._storage.clear_campaign_history()
            self._storage.save_state(self._state)
        return self._state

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
        if self._turn_box_overlay is not None and is_qt_object_alive(self._turn_box_overlay):
            cont = self._state.continent
            tip_lines: list[str] = []
            if cont is not None:
                hp_pct = round(100 * cont.party_hp / max(1, cont.party_max_hp))
                tip_lines.append(
                    f"C{cont.number} Region {cont.region_index + 1}/{cont.total_regions}: {cont.region.name}  •  Squad HP {hp_pct}%"
                )
            res = self._state.resources
            tip_lines.append(
                f"Banked: {int(res.gold):,} Gold • {int(res.grit):,} Grit • {int(res.insight):,} Insight • {int(res.salvage):,} Salvage"
            )
            self._turn_box_overlay.update_state(
                cards_done=self._state.cards_toward_next_turn,
                cards_target=self._state.current_turn_target,
                banked_turns=self._state.banked_turns,
                flow_value=self._state.flow.value,
                config=config,
                tooltip_detail="\n".join(tip_lines),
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
            self._ensure_initialized()
            assert self._state is not None and self._storage is not None

            dp = self._state.citadel.deck_profile
            _, self._calibration = analyze_selected_decks(
                col, dp.selected_deck_ids, restrict_live_tracking=dp.restrict_live_tracking
            )

            self._ensure_menu()

            # Auto-open First-Startup Campaign Setup Wizard cleanly once Anki finishes painting
            config = self._get_config()
            if not self._state.citadel.setup_completed and not config.debug_mode:
                if mw is not None and is_qt_object_alive(mw):
                    QTimer.singleShot(450, self._auto_launch_first_setup)
            elif not self._state.citadel.legacy_imported and not config.debug_mode:
                legacy = read_legacy_revlog_stats(col, dp.selected_deck_ids)
                if apply_legacy_foundation(self._state, legacy):
                    self._storage.save_state(self._state)
        except Exception:
            pass

    def _auto_launch_first_setup(self) -> None:
        try:
            if self._state is None or self._state.citadel.setup_completed:
                return
            self.open_setup_wizard(is_rerun=False)
        except Exception:
            pass

    def open_setup_wizard(self, is_rerun: bool = False) -> None:
        try:
            self._ensure_initialized()
            assert self._state is not None and self._storage is not None
            col = getattr(mw, "col", None) if mw is not None else None
            config = self._get_config()

            if self._setup_wizard is not None and is_qt_object_alive(self._setup_wizard):
                self._setup_wizard.raise_()
                self._setup_wizard.activateWindow()
                return

            def _handle_complete(
                guild_name: str,
                starter_party: list[str],
                deck_profile: DeckProfile,
                cal: CollectionCalibration,
                cards_per_turn: int,
                dynamic_stride: bool,
                reset_progress: bool,
            ) -> None:
                assert self._state is not None and self._storage is not None
                self._save_pace_config(cards_per_turn, dynamic_stride)
                new_cfg = self._get_config()
                personalized_cal = initialize_campaign_from_wizard(
                    state=self._state,
                    guild_name=guild_name,
                    starter_party=starter_party,
                    deck_profile=deck_profile,
                    config=new_cfg,
                    calibration=cal,
                    reset_progress=reset_progress,
                )
                self._calibration = personalized_cal
                if reset_progress:
                    self._storage.clear_campaign_history()
                self._storage.save_state(self._state)
                if mw is not None and getattr(mw, "state", "") == "review":
                    self._refresh_hud(pulse_amber=False)

            def _handle_skip() -> None:
                assert self._state is not None and self._storage is not None
                if not self._state.citadel.setup_completed:
                    profile, cal = analyze_selected_decks(col, [], restrict_live_tracking=False)
                    self._calibration = initialize_campaign_from_wizard(
                        state=self._state,
                        guild_name=self._state.citadel.guild_name,
                        starter_party=["vanguard", "archivist", "cartographer"],
                        deck_profile=profile,
                        config=self._get_config(),
                        calibration=cal,
                        reset_progress=False,
                    )
                    self._storage.save_state(self._state)

            wiz = CampaignSetupWizard(
                parent=mw,
                col=col,
                config=config,
                existing_guild_name=self._state.citadel.guild_name,
                existing_party=list(self._state.citadel.active_party),
                existing_profile=self._state.citadel.deck_profile,
                is_rerun=is_rerun,
                on_complete=_handle_complete,
                on_skip=_handle_skip,
            )
            self._setup_wizard = wiz
            wiz.exec()
            self._setup_wizard = None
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

            if snapshot is not None and should_track_snapshot(self._state, snapshot):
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

            result = process_card_answer(
                state=self._state,
                snapshot=snapshot,
                rating=rating,
                elapsed_sec=elapsed,
                now_ts=now_ts,
                config=config,
                calibration=self._calibration,
                active_comet=comet,
            )

            # Silent self-calibration at 200 live reviews for zero-history Uncharted Frontier decks
            dp = self._state.citadel.deck_profile
            if (
                result.get("tracked")
                and not dp.has_history
                and not dp.auto_recalibrated_at_200
                and self._state.total_cards_reviewed >= 200
            ):
                new_profile, new_cal = analyze_selected_decks(
                    col, dp.selected_deck_ids, restrict_live_tracking=dp.restrict_live_tracking
                )
                new_profile.auto_recalibrated_at_200 = True
                self._state.citadel.deck_profile = new_profile
                self._calibration = new_cal

            if result.get("tracked") and comet is not None and comet.card_id == snapshot.card_id:
                self._storage.record_comet_encounter(comet, snapshot, rating, now_ts)

            self._storage.save_state(self._state)
            self._refresh_hud(pulse_amber=(result.get("tracked") and rating == "again"))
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
                on_battle_speed_updated=self._save_battle_speed_config,
                on_open_setup_wizard=lambda: self.open_setup_wizard(is_rerun=True),
                is_sandbox=bool(config.debug_mode),
                on_debug_preview_comet=self._debug_preview_comet,
                on_debug_reset_sandbox=self._debug_reset_sandbox,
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
            if self._turn_box_overlay is not None and is_qt_object_alive(self._turn_box_overlay):
                self._turn_box_overlay.dismiss()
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
        for dlg in (self._campfire_dialog, self._setup_wizard):
            try:
                if dlg is not None and is_qt_object_alive(dlg):
                    dlg.close()
            except Exception:
                pass
        self._campfire_dialog = None
        self._setup_wizard = None

        for ov in (self._flow_overlay, self._turn_box_overlay, self._comet_overlay):
            try:
                if ov is not None and is_qt_object_alive(ov):
                    ov.cleanup()
            except Exception:
                pass
        self._flow_overlay = None
        self._turn_box_overlay = None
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
        self._active_is_sandbox = None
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
