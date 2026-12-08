"""Build script that packages guild_crusade/ into dist/guild_crusade.ankiaddon."""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
ADDON_DIR = REPO_ROOT / "guild_crusade"
DIST_DIR = REPO_ROOT / "dist"
OUTPUT_FILE = DIST_DIR / "guild_crusade.ankiaddon"

EXCLUDED_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db", "meta.json"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".db"}


def should_include(path: Path) -> bool:
    if any(part in EXCLUDED_NAMES for part in path.parts):
        return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    return True


def build_package() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(
        p for p in ADDON_DIR.rglob("*") if p.is_file() and should_include(p.relative_to(ADDON_DIR))
    )
    if not files:
        raise RuntimeError(f"No add-on files found in {ADDON_DIR}")

    # Build in local temp file, then write + fsync to OUTPUT_FILE so cloud-mounted drives
    # (e.g. Google Drive) flush the zip central directory cleanly before immediate read-back.
    with tempfile.NamedTemporaryFile(suffix=".ankiaddon", delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in files:
                arcname = file_path.relative_to(ADDON_DIR).as_posix()
                zf.write(file_path, arcname)
        raw = tmp_path.read_bytes()
        with open(OUTPUT_FILE, "wb") as out_f:
            out_f.write(raw)
            out_f.flush()
            os.fsync(out_f.fileno())
    finally:
        tmp_path.unlink(missing_ok=True)

    return OUTPUT_FILE


if __name__ == "__main__":
    out = build_package()
    with zipfile.ZipFile(out, "r") as zf:
        names = zf.namelist()
    print(f"Built {out} ({out.stat().st_size:,} bytes, {len(names)} files):")
    for name in names:
        print(f"  - {name}")
