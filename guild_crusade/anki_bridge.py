"""100% read-only bridge between Anki's collection/cards and Guild Crusade's pure engine."""

from __future__ import annotations

from typing import Any, Optional

from .engine.models import CollectionCalibration, LegacyStats, PreAnswerSnapshot


def extract_pre_answer_snapshot(
    col: Any,
    card: Any,
    shown_at_monotonic: float,
) -> Optional[PreAnswerSnapshot]:
    """Read an immutable snapshot of card scheduling/FSRS state BEFORE the card is answered.

    Strictly read-only: never mutates the card, note, or collection.
    """
    if card is None:
        return None

    try:
        card_id = int(getattr(card, "id", 0))
        note_id = int(getattr(card, "nid", 0))
        did = int(getattr(card, "did", 0))
        odid = int(getattr(card, "odid", 0))
        queue = int(getattr(card, "queue", 0))
        due = int(getattr(card, "due", 0))
        odue = int(getattr(card, "odue", 0))
        ivl = int(getattr(card, "ivl", 0))
        lapses = int(getattr(card, "lapses", 0))
        reps = int(getattr(card, "reps", 0))
        factor = int(getattr(card, "factor", 2500))
    except Exception:
        return None

    # FSRS memory state (Anki 23.10+ with FSRS enabled)
    fsrs_difficulty: Optional[float] = None
    fsrs_stability: Optional[float] = None
    try:
        mem_state = getattr(card, "memory_state", None)
        if mem_state is not None:
            d_val = getattr(mem_state, "difficulty", None)
            s_val = getattr(mem_state, "stability", None)
            if d_val is not None:
                fsrs_difficulty = float(d_val)
            if s_val is not None:
                fsrs_stability = float(s_val)
    except Exception:
        pass

    # Compute overdue days safely for review cards (including filtered decks via odue)
    overdue_days = 0
    try:
        sched = getattr(col, "sched", None) if col is not None else None
        today = int(getattr(sched, "today", 0)) if sched is not None else 0
        if queue == 2 and today > 0:
            effective_due = odue if (odid != 0 and odue > 0) else due
            if effective_due > 0:
                overdue_days = max(0, today - effective_due)
    except Exception:
        overdue_days = 0

    deck_name = ""
    try:
        effective_did = odid if odid != 0 else did
        if col is not None and getattr(col, "decks", None) is not None and effective_did:
            deck_name = str(col.decks.name(effective_did) or "")
    except Exception:
        deck_name = ""

    return PreAnswerSnapshot(
        card_id=card_id,
        note_id=note_id,
        deck_id=did,
        deck_name=deck_name,
        queue=queue,
        due=due,
        ivl=ivl,
        lapses=lapses,
        reps=reps,
        factor=factor,
        fsrs_difficulty=fsrs_difficulty,
        fsrs_stability=fsrs_stability,
        overdue_days=overdue_days,
        shown_at_monotonic=shown_at_monotonic,
    )


def compute_collection_calibration(col: Any) -> CollectionCalibration:
    """Fast read-only SQL percentile calibration so Comet Encounters stay strictly <= 1%."""
    if col is None or getattr(col, "db", None) is None:
        return CollectionCalibration()

    nemesis_min_lapses = 5
    titan_min_overdue = 90
    relic_min_ivl = 730
    top_subdecks: list[str] = []

    try:
        db = col.db
        today = int(getattr(getattr(col, "sched", None), "today", 0))

        # 1. Calibrate ~99th percentile lapses among review cards
        total_rev = int(db.scalar("SELECT COUNT(*) FROM cards WHERE queue = 2") or 0)
        if total_rev >= 200:
            offset_1pct = max(0, int(total_rev * 0.01))
            val = db.scalar(
                "SELECT lapses FROM cards WHERE queue = 2 ORDER BY lapses DESC LIMIT 1 OFFSET ?",
                offset_1pct,
            )
            if val is not None:
                nemesis_min_lapses = max(4, min(15, int(val)))

            # 2. Calibrate ~99th percentile interval for Ancient Relics
            ivl_val = db.scalar(
                "SELECT ivl FROM cards WHERE queue = 2 ORDER BY ivl DESC LIMIT 1 OFFSET ?",
                offset_1pct,
            )
            if ivl_val is not None:
                relic_min_ivl = max(540, min(1825, int(ivl_val)))

        # 3. Calibrate deep overdue Titan threshold among overdue review cards
        if today > 0:
            overdue_cnt = int(
                db.scalar("SELECT COUNT(*) FROM cards WHERE queue = 2 AND due < ?", today) or 0
            )
            if overdue_cnt >= 100:
                offset_titan = max(0, int(overdue_cnt * 0.02))
                due_val = db.scalar(
                    "SELECT (? - due) AS od FROM cards WHERE queue = 2 AND due < ? ORDER BY od DESC LIMIT 1 OFFSET ?",
                    today,
                    today,
                    offset_titan,
                )
                if due_val is not None:
                    titan_min_overdue = max(45, min(730, int(due_val)))

            # 4. Top due subdecks for optional subdeck region naming
            rows = db.all(
                """
                SELECT did, COUNT(*) AS cnt
                FROM cards
                WHERE queue = 2 AND due <= ?
                GROUP BY did
                ORDER BY cnt DESC
                LIMIT 5
                """,
                today,
            )
            decks_mgr = getattr(col, "decks", None)
            if decks_mgr is not None:
                for did, _cnt in rows:
                    try:
                        name = str(decks_mgr.name(int(did)) or "").strip()
                        if name and name not in top_subdecks:
                            top_subdecks.append(name)
                    except Exception:
                        continue
    except Exception:
        pass

    return CollectionCalibration(
        nemesis_min_difficulty=8.6,
        nemesis_min_lapses=nemesis_min_lapses,
        titan_min_overdue_days=titan_min_overdue,
        relic_min_ivl_days=relic_min_ivl,
        top_due_subdecks=tuple(top_subdecks),
    )


def read_legacy_revlog_stats(col: Any) -> LegacyStats:
    """Fast one-time read-only summary of historical revlog activity (e.g. 120k reviews)."""
    if col is None or getattr(col, "db", None) is None:
        return LegacyStats()
    try:
        row = col.db.first(
            "SELECT COUNT(*), COALESCE(MIN(id), 0), COALESCE(SUM(time), 0) FROM revlog"
        )
        if row is None:
            return LegacyStats()
        return LegacyStats(
            total_reviews=int(row[0] or 0),
            first_review_ms=int(row[1] or 0),
            total_time_ms=int(row[2] or 0),
        )
    except Exception:
        return LegacyStats()
