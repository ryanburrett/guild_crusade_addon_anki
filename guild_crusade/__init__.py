"""Guild Crusade — Long-term, non-intrusive Anki gamification add-on."""

from __future__ import annotations

try:
    from .controller import register_addon as _register_addon
except ImportError:
    # Allow pure-Python engine & tests to import cleanly outside Anki's Qt6 runtime.
    _register_addon = None  # type: ignore[assignment]

if _register_addon is not None:
    _register_addon(__name__)
