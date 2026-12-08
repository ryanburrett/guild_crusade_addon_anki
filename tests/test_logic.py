"""Unit tests for Cat Answer Feedback pure logic and bundled assets."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_DIR = REPO_ROOT / "addon"

_spec = importlib.util.spec_from_file_location("cat_feedback_logic", ADDON_DIR / "logic.py")
assert _spec is not None and _spec.loader is not None
_logic = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _logic
_spec.loader.exec_module(_logic)

RATING_NAMES = _logic.RATING_NAMES
compute_overlay_position = _logic.compute_overlay_position
compute_scaled_size = _logic.compute_scaled_size
is_animated_extension = _logic.is_animated_extension
map_ease_to_rating = _logic.map_ease_to_rating
normalize_config = _logic.normalize_config
resolve_asset_path = _logic.resolve_asset_path


class TestEaseMapping(unittest.TestCase):
    def test_four_button_v3_scheduler(self) -> None:
        self.assertEqual(map_ease_to_rating(1, 4), "again")
        self.assertEqual(map_ease_to_rating(2, 4), "hard")
        self.assertEqual(map_ease_to_rating(3, 4), "good")
        self.assertEqual(map_ease_to_rating(4, 4), "easy")
        self.assertIsNone(map_ease_to_rating(0, 4))
        self.assertIsNone(map_ease_to_rating(5, 4))

    def test_two_and_three_button_fallbacks(self) -> None:
        self.assertEqual(map_ease_to_rating(1, 2), "again")
        self.assertEqual(map_ease_to_rating(2, 2), "good")
        self.assertIsNone(map_ease_to_rating(3, 2))

        self.assertEqual(map_ease_to_rating(1, 3), "again")
        self.assertEqual(map_ease_to_rating(2, 3), "good")
        self.assertEqual(map_ease_to_rating(3, 3), "easy")


class TestConfigNormalization(unittest.TestCase):
    def test_defaults_on_none_or_empty(self) -> None:
        cfg = normalize_config(None)
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.duration_ms, 1000)
        self.assertEqual(cfg.fade_ms, 220)
        self.assertEqual(cfg.hold_ms, 780)
        self.assertEqual(cfg.max_size_px, 140)
        self.assertEqual(cfg.corner, "bottom_right")

    def test_clamping_and_invalid_values(self) -> None:
        cfg = normalize_config(
            {
                "enabled": "yes",  # non-bool falls back to default True
                "duration_ms": 50,  # clamped to 200
                "fade_ms": 999,  # clamped to duration_ms (200)
                "max_size_px": 9999,  # clamped to 600
                "corner": "center",  # invalid -> default bottom_right
                "margin_x": -10,  # clamped to 0
                "margin_y": True,  # bool rejected -> default 76
                "border_radius_px": 100,  # clamped to 64
            }
        )
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.duration_ms, 200)
        self.assertEqual(cfg.fade_ms, 200)
        self.assertEqual(cfg.hold_ms, 0)
        self.assertEqual(cfg.max_size_px, 600)
        self.assertEqual(cfg.corner, "bottom_right")
        self.assertEqual(cfg.margin_x, 0)
        self.assertEqual(cfg.margin_y, 76)
        self.assertEqual(cfg.border_radius_px, 64)


class TestAssetResolution(unittest.TestCase):
    def test_bundled_gifs_exist_and_resolve(self) -> None:
        for rating in RATING_NAMES:
            resolved = resolve_asset_path(ADDON_DIR, rating)
            self.assertIsNotNone(resolved, f"Missing bundled asset for {rating}")
            assert resolved is not None
            self.assertEqual(resolved.suffix.lower(), ".gif")
            header = resolved.read_bytes()[:6]
            self.assertIn(header, (b"GIF89a", b"GIF87a"))
            self.assertGreater(resolved.stat().st_size, 1024)

    def test_user_files_override_and_extension_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            (root / "user_files").mkdir()
            (root / "assets" / "easy.gif").write_bytes(b"GIF89a")
            (root / "user_files" / "EASY.png").write_bytes(b"\x89PNG")

            # user_files/ PNG overrides bundled assets/ GIF (case-insensitive)
            resolved = resolve_asset_path(root, "easy")
            self.assertEqual(resolved, root / "user_files" / "EASY.png")

            # user_files/ GIF takes priority over user_files/ PNG
            (root / "user_files" / "easy.gif").write_bytes(b"GIF89a")
            resolved_gif = resolve_asset_path(root, "easy")
            self.assertEqual(resolved_gif, root / "user_files" / "easy.gif")

    def test_animated_extension_detection(self) -> None:
        self.assertTrue(is_animated_extension(Path("easy.gif")))
        self.assertTrue(is_animated_extension(Path("easy.GIF")))
        self.assertTrue(is_animated_extension(Path("easy.webp")))
        self.assertFalse(is_animated_extension(Path("easy.png")))
        self.assertFalse(is_animated_extension(Path("easy.jpg")))


class TestGeometry(unittest.TestCase):
    def test_corner_positions(self) -> None:
        self.assertEqual(
            compute_overlay_position(1000, 800, 140, 140, "bottom_right", 24, 76),
            (836, 584),
        )
        self.assertEqual(
            compute_overlay_position(1000, 800, 140, 140, "bottom_left", 24, 76),
            (24, 584),
        )
        self.assertEqual(
            compute_overlay_position(1000, 800, 140, 140, "top_right", 24, 76),
            (836, 76),
        )
        self.assertEqual(
            compute_overlay_position(1000, 800, 140, 140, "top_left", 24, 76),
            (24, 76),
        )

    def test_position_clamps_on_small_window(self) -> None:
        self.assertEqual(
            compute_overlay_position(100, 100, 140, 140, "bottom_right", 24, 76),
            (0, 0),
        )

    def test_scaled_size(self) -> None:
        self.assertEqual(compute_scaled_size(280, 280, 140), (140, 140))
        self.assertEqual(compute_scaled_size(400, 200, 140), (140, 70))
        self.assertEqual(compute_scaled_size(200, 400, 140), (70, 140))
        self.assertEqual(compute_scaled_size(0, 0, 140), (140, 140))


class TestMetadataFiles(unittest.TestCase):
    def test_manifest_and_config_valid_json(self) -> None:
        manifest = json.loads((ADDON_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["package"], "cat_answer_feedback")
        self.assertEqual(manifest["name"], "Cat Answer Feedback")

        config_raw = json.loads((ADDON_DIR / "config.json").read_text(encoding="utf-8"))
        cfg = normalize_config(config_raw)
        self.assertEqual(cfg.duration_ms, 1000)

    def test_built_ankiaddon_package_contents(self) -> None:
        pkg = REPO_ROOT / "dist" / "cat_answer_feedback.ankiaddon"
        self.assertTrue(pkg.is_file(), "Run build_addon.py before verifying package")
        with zipfile.ZipFile(pkg, "r") as zf:
            names = set(zf.namelist())
        expected = {
            "__init__.py",
            "config.json",
            "config.md",
            "logic.py",
            "manifest.json",
            "overlay.py",
            "assets/again.gif",
            "assets/hard.gif",
            "assets/good.gif",
            "assets/easy.gif",
            "user_files/README.txt",
        }
        self.assertTrue(expected.issubset(names), f"Missing files: {expected - names}")
        for name in names:
            self.assertNotIn("__pycache__", name)
            self.assertFalse(name.endswith(".pyc"))


if __name__ == "__main__":
    unittest.main()
