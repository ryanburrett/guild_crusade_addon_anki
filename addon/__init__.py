"""Cat Answer Feedback — Anki add-on entry point.

Displays a brief animated cat GIF (or custom image) in a non-blocking Qt6 overlay
whenever a card is answered as Again, Hard, Good, or Easy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from aqt import gui_hooks, mw

from .logic import AddonConfig, map_ease_to_rating, normalize_config, resolve_asset_path
from .overlay import CatOverlayWidget, is_qt_object_alive

_ADDON_DIR = Path(__file__).resolve().parent


class _CatFeedbackController:
    """Owns the single overlay instance and coordinates Anki gui_hooks safely."""

    def __init__(self) -> None:
        self._overlay: Optional[CatOverlayWidget] = None

    def _get_config(self) -> AddonConfig:
        raw: Optional[dict[str, Any]] = None
        if mw is not None and getattr(mw, "addonManager", None) is not None:
            try:
                raw = mw.addonManager.getConfig(__name__)
            except Exception:
                raw = None
        return normalize_config(raw)

    def _ensure_overlay(self) -> Optional[CatOverlayWidget]:
        if mw is None or not is_qt_object_alive(mw):
            return None
        if self._overlay is not None and is_qt_object_alive(self._overlay):
            return self._overlay
        self._overlay = CatOverlayWidget(mw)
        return self._overlay

    def on_reviewer_did_answer_card(self, reviewer: Any, card: Any, ease: int) -> None:
        try:
            config = self._get_config()
            if not config.enabled:
                self.hide()
                return

            button_count = 4
            try:
                if mw is not None and getattr(mw, "col", None) is not None and card is not None:
                    button_count = int(mw.col.sched.answerButtons(card))
            except Exception:
                button_count = 4

            rating = map_ease_to_rating(int(ease), button_count=button_count)
            if rating is None:
                return

            asset_path = resolve_asset_path(_ADDON_DIR, rating)
            if asset_path is None:
                return

            overlay = self._ensure_overlay()
            if overlay is not None:
                overlay.show_image(asset_path, config)
        except Exception:
            # Never disrupt Anki's reviewer or other add-ons (such as AnkiHub).
            pass

    def hide(self, *_args: Any) -> None:
        try:
            if self._overlay is not None and is_qt_object_alive(self._overlay):
                self._overlay.dismiss()
        except Exception:
            pass

    def on_state_did_change(self, new_state: str, _old_state: str) -> None:
        if new_state != "review":
            self.hide()

    def on_profile_will_close(self) -> None:
        try:
            if self._overlay is not None and is_qt_object_alive(self._overlay):
                self._overlay.cleanup()
        except Exception:
            pass
        self._overlay = None


_controller = _CatFeedbackController()

gui_hooks.reviewer_did_answer_card.append(_controller.on_reviewer_did_answer_card)
gui_hooks.reviewer_will_end.append(_controller.hide)
gui_hooks.state_did_change.append(_controller.on_state_did_change)
gui_hooks.profile_will_close.append(_controller.on_profile_will_close)
