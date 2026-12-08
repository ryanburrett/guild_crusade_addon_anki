"""Atomic SQLite persistence for Guild Crusade (stored in user_files/)."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

from .economy import compute_card_difficulty
from .models import CampaignState, CometEncounter, PreAnswerSnapshot

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS campaign_snapshot (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    schema_version INTEGER NOT NULL,
    state_json TEXT NOT NULL,
    updated_ts REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS comet_chronicle (
    card_id INTEGER PRIMARY KEY,
    archetype TEXT NOT NULL,
    title TEXT NOT NULL,
    deck_name TEXT NOT NULL DEFAULT '',
    first_seen_ts REAL NOT NULL,
    last_seen_ts REAL NOT NULL,
    encounter_count INTEGER NOT NULL DEFAULT 1,
    peak_difficulty REAL NOT NULL DEFAULT 5.0,
    peak_overdue_days INTEGER NOT NULL DEFAULT 0,
    peak_ivl_days INTEGER NOT NULL DEFAULT 0,
    last_rating TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS turn_history (
    turn_id INTEGER PRIMARY KEY AUTOINCREMENT,
    resolved_ts REAL NOT NULL,
    continent_num INTEGER NOT NULL,
    region_name TEXT NOT NULL,
    node_kind TEXT NOT NULL,
    node_title TEXT NOT NULL,
    summary TEXT NOT NULL
);
"""


class CrusadeStorage:
    """Thread-safe SQLite store for campaign state, cross-year Chronicle, and turn history."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    @property
    def db_path(self) -> Path:
        return self._db_path

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def load_state(self) -> CampaignState:
        row = self._conn.execute(
            "SELECT state_json FROM campaign_snapshot WHERE id = 1"
        ).fetchone()
        if row is None:
            return CampaignState()
        try:
            raw = json.loads(row["state_json"])
            return CampaignState.from_dict(raw)
        except Exception:
            return CampaignState()

    def save_state(self, state: CampaignState) -> None:
        payload = json.dumps(state.to_dict(), separators=(",", ":"))
        now = time.time()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO campaign_snapshot (id, schema_version, state_json, updated_ts)
                VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    schema_version = excluded.schema_version,
                    state_json = excluded.state_json,
                    updated_ts = excluded.updated_ts
                """,
                (state.schema_version, payload, now),
            )

    def get_chronicle_entry(self, card_id: int) -> Optional[dict[str, Any]]:
        row = self._conn.execute(
            "SELECT * FROM comet_chronicle WHERE card_id = ?",
            (int(card_id),),
        ).fetchone()
        return dict(row) if row is not None else None

    def record_comet_encounter(
        self,
        encounter: CometEncounter,
        snapshot: PreAnswerSnapshot,
        rating: str,
        now_ts: float,
    ) -> None:
        difficulty = compute_card_difficulty(snapshot)
        overdue = max(0, snapshot.overdue_days) if snapshot.queue == 2 else 0
        ivl = max(0, snapshot.ivl)
        existing = self.get_chronicle_entry(encounter.card_id)

        with self._conn:
            if existing is None:
                self._conn.execute(
                    """
                    INSERT INTO comet_chronicle (
                        card_id, archetype, title, deck_name,
                        first_seen_ts, last_seen_ts, encounter_count,
                        peak_difficulty, peak_overdue_days, peak_ivl_days, last_rating
                    ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                    """,
                    (
                        encounter.card_id,
                        encounter.archetype,
                        encounter.title,
                        snapshot.deck_name,
                        now_ts,
                        now_ts,
                        round(difficulty, 2),
                        overdue,
                        ivl,
                        rating,
                    ),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE comet_chronicle
                    SET archetype = ?,
                        title = ?,
                        deck_name = ?,
                        last_seen_ts = ?,
                        encounter_count = encounter_count + 1,
                        peak_difficulty = MAX(peak_difficulty, ?),
                        peak_overdue_days = MAX(peak_overdue_days, ?),
                        peak_ivl_days = MAX(peak_ivl_days, ?),
                        last_rating = ?
                    WHERE card_id = ?
                    """,
                    (
                        encounter.archetype,
                        encounter.title,
                        snapshot.deck_name or existing["deck_name"],
                        now_ts,
                        round(difficulty, 2),
                        overdue,
                        ivl,
                        rating,
                        encounter.card_id,
                    ),
                )

    def list_chronicle_entries(self, limit: int = 120) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT * FROM comet_chronicle
            ORDER BY last_seen_ts DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
        return [dict(r) for r in rows]

    def append_turn_history(
        self,
        continent_num: int,
        region_name: str,
        node_kind: str,
        node_title: str,
        summary: str,
        now_ts: Optional[float] = None,
    ) -> None:
        ts = now_ts if now_ts is not None else time.time()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO turn_history (resolved_ts, continent_num, region_name, node_kind, node_title, summary)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts, continent_num, region_name, node_kind, node_title, summary),
            )

    def list_turn_history(self, limit: int = 40) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT * FROM turn_history
            ORDER BY turn_id DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
        return [dict(r) for r in rows]

    def export_backup_json(self, output_path: Path) -> Path:
        state = self.load_state()
        payload = {
            "exported_ts": time.time(),
            "campaign": state.to_dict(),
            "chronicle": self.list_chronicle_entries(limit=5000),
            "turn_history": self.list_turn_history(limit=500),
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return output_path
