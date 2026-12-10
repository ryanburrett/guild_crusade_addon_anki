"""Phase 5: AST/safety guardrails for extracted ui/tabs modules."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

TABS = Path(__file__).resolve().parents[1] / "guild_crusade" / "ui" / "tabs"


class TestTabsGuardrails(unittest.TestCase):
    def test_tabs_parse_and_follow_qt6_rules(self) -> None:
        files = [p for p in TABS.glob("*.py")]
        self.assertTrue((TABS / "roster_tab.py").exists())
        for path in files:
            src = path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(path))
            self.assertNotIn("QGraphics", src, path.name)  # no QGraphics*Effect (Qt6 safety)
            # '&' in button labels must be doubled (mnemonic safety)
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("QLabel", "QPushButton") and n.args:
                    a = n.args[0]
                    if isinstance(a, ast.Constant) and isinstance(a.value, str) and getattr(n.func, "id", "") == "QPushButton":
                        self.assertNotRegex(a.value, r"(?<!&)&(?!&)\w", (path.name, a.value))

    def test_tooltip_html_and_slots_with_stubbed_qt(self) -> None:
        import sys
        from unittest import mock

        from guild_crusade.engine.content import GUILD_CLASSES
        from guild_crusade.engine.models import AddonConfig, CampaignState
        from guild_crusade.engine.stats import compute_hero_stats
        from guild_crusade.engine.world import ensure_campaign_initialized

        fake_qt = mock.MagicMock()
        fake_aqt = mock.MagicMock()
        fake_aqt.qt = fake_qt
        with mock.patch.dict(sys.modules, {"aqt": fake_aqt, "aqt.qt": fake_qt}):
            for name in [m for m in sys.modules if m.startswith("guild_crusade.ui")]:
                sys.modules.pop(name, None)
            from guild_crusade.ui.tabs import roster_tab

            st = CampaignState()
            ensure_campaign_initialized(st, AddonConfig())
            cid = next(iter(GUILD_CLASSES))
            st.citadel.unlocked_weapons.append(cid)
            bd = compute_hero_stats(st, cid)
            html = roster_tab.breakdown_tooltip_html(bd, "atk")
            self.assertIn("Class Base", html)
            self.assertIn(f"Attack: {bd.final['atk']}", html)
            self.assertIn("Equipment", html)
            roster_tab.build_equipment_slots(bd)  # builds without error
            for name in [m for m in sys.modules if m.startswith("guild_crusade.ui")]:
                sys.modules.pop(name, None)

    def test_roster_tab_free_names_resolve(self) -> None:
        import builtins
        path = TABS / "roster_tab.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        defined = set(dir(builtins))
        for n in ast.walk(tree):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                defined.update((a.asname or a.name).split(".")[0] for a in n.names)
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                defined.add(n.name)
                if isinstance(n, ast.FunctionDef):
                    defined.update(a.arg for a in n.args.args)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                defined.add(n.id)
            elif isinstance(n, ast.arg):
                defined.add(n.arg)
        for n in ast.walk(tree):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                self.assertIn(n.id, defined, f"Undefined name {n.id!r} at roster_tab.py:{n.lineno}")


if __name__ == "__main__":
    unittest.main()
