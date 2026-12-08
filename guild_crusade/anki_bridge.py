"""100% read-only bridge between Anki's collection/cards and Guild Crusade's pure engine."""

from __future__ import annotations

import json
import statistics
from typing import Any, Optional, Sequence

from .engine.models import (
    CollectionCalibration,
    DeckProfile,
    DeckSummary,
    LegacyStats,
    PreAnswerSnapshot,
)
from .engine.world import evaluate_deck_world_archetype


def extract_pre_answer_snapshot(
    col: Any,
    card: Any,
    shown_at_monotonic: float,
) -> Optional[PreAnswerSnapshot]:
    """Read an immutable snapshot of card scheduling/FSRS state BEFORE the card is answered."""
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

    home_did = odid if odid != 0 else did
    deck_name = ""
    try:
        if col is not None and getattr(col, "decks", None) is not None and home_did:
            deck_name = str(col.decks.name(home_did) or "")
    except Exception:
        deck_name = ""

    return PreAnswerSnapshot(
        card_id=card_id,
        note_id=note_id,
        deck_id=did,
        home_deck_id=home_did,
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


def list_deck_summaries(col: Any) -> list[DeckSummary]:
    """List non-filtered Anki decks with card counts, overdue backlog, and historical reviews."""
    if col is None or getattr(col, "decks", None) is None or getattr(col, "db", None) is None:
        return []

    summaries: list[DeckSummary] = []
    try:
        today = int(getattr(getattr(col, "sched", None), "today", 0))
        all_decks = col.decks.all_names_and_ids(include_filtered=False)
        card_counts: dict[int, int] = {}
        overdue_counts: dict[int, int] = {}
        rev_counts: dict[int, int] = {}

        for did, cnt in col.db.all("SELECT did, COUNT(*) FROM cards GROUP BY did"):
            card_counts[int(did)] = int(cnt)

        if today > 0:
            for did, cnt in col.db.all(
                "SELECT did, COUNT(*) FROM cards WHERE queue = 2 AND due < ? GROUP BY did", today
            ):
                overdue_counts[int(did)] = int(cnt)

        for did, cnt in col.db.all(
            "SELECT c.did, COUNT(r.id) FROM revlog r JOIN cards c ON c.id = r.cid GROUP BY c.did"
        ):
            rev_counts[int(did)] = int(cnt)

        # Build parent->descendant rollup so selecting a parent deck shows full subtree totals
        name_to_id: dict[str, int] = {}
        raw_items: list[tuple[int, str]] = []
        for entry in all_decks:
            did = int(getattr(entry, "id", entry["id"] if isinstance(entry, dict) else 0))
            name = str(getattr(entry, "name", entry["name"] if isinstance(entry, dict) else ""))
            if did and name:
                name_to_id[name] = did
                raw_items.append((did, name))

        for did, name in sorted(raw_items, key=lambda x: x[1].lower()):
            prefix = name + "::"
            matching_ids = [d for d, n in raw_items if n == name or n.startswith(prefix)]
            summaries.append(
                DeckSummary(
                    deck_id=did,
                    name=name,
                    card_count=sum(card_counts.get(d, 0) for d in matching_ids),
                    overdue_count=sum(overdue_counts.get(d, 0) for d in matching_ids),
                    review_count=sum(rev_counts.get(d, 0) for d in matching_ids),
                )
            )
    except Exception:
        return []
    return summaries


def expand_selected_deck_ids(col: Any, selected_ids: Sequence[int]) -> tuple[list[int], list[str]]:
    """Expand parent deck IDs to include all child subdecks cleanly."""
    if not selected_ids or col is None or getattr(col, "decks", None) is None:
        return [], []
    try:
        all_decks = col.decks.all_names_and_ids(include_filtered=False)
        id_to_name: dict[int, str] = {}
        for entry in all_decks:
            did = int(getattr(entry, "id", entry["id"] if isinstance(entry, dict) else 0))
            name = str(getattr(entry, "name", entry["name"] if isinstance(entry, dict) else ""))
            if did and name:
                id_to_name[did] = name

        chosen_names = [id_to_name[d] for d in selected_ids if d in id_to_name]
        expanded: list[int] = []
        for did, name in id_to_name.items():
            if any(name == cn or name.startswith(cn + "::") for cn in chosen_names):
                expanded.append(did)
        return sorted(set(expanded)), sorted(set(chosen_names))
    except Exception:
        return list(selected_ids), []


def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    if not sorted_vals:
        return 5.0
    idx = max(0, min(len(sorted_vals) - 1, int(round((len(sorted_vals) - 1) * pct))))
    return float(sorted_vals[idx])


def analyze_selected_decks(
    col: Any,
    selected_deck_ids: Sequence[int],
    restrict_live_tracking: bool = False,
) -> tuple[DeckProfile, CollectionCalibration]:
    """Inspect selected decks' revlog, backlog, and FSRS difficulty/stability (read-only).

    Adapts gracefully when zero history or no FSRS data is available.
    """
    expanded_ids, selected_names = expand_selected_deck_ids(col, selected_deck_ids)
    profile = DeckProfile(
        selected_deck_ids=expanded_ids,
        selected_deck_names=selected_names,
        restrict_live_tracking=restrict_live_tracking,
    )

    if col is None or getattr(col, "db", None) is None:
        return evaluate_deck_world_archetype(profile, CollectionCalibration())

    db = col.db
    today = int(getattr(getattr(col, "sched", None), "today", 0))
    where_sql = ""
    params: tuple[Any, ...] = ()
    if expanded_ids:
        placeholders = ",".join("?" for _ in expanded_ids)
        where_sql = f" AND did IN ({placeholders})"
        params = tuple(expanded_ids)

    nemesis_min_lapses = 5
    titan_min_overdue = 90
    relic_min_ivl = 730
    top_subdecks: list[str] = []

    try:
        # 1. Historical reviews scoped to selected decks (or whole collection if empty)
        if expanded_ids:
            placeholders = ",".join("?" for _ in expanded_ids)
            rev_cnt = int(
                db.scalar(
                    f"SELECT COUNT(r.id) FROM revlog r JOIN cards c ON c.id = r.cid WHERE c.did IN ({placeholders})",
                    *expanded_ids,
                )
                or 0
            )
        else:
            rev_cnt = int(db.scalar("SELECT COUNT(*) FROM revlog") or 0)
        profile.total_historical_reviews = rev_cnt
        profile.has_history = rev_cnt >= 50

        # 2. Overdue backlog count
        if today > 0:
            profile.overdue_backlog_count = int(
                db.scalar(
                    f"SELECT COUNT(*) FROM cards WHERE queue = 2 AND due < ?{where_sql}",
                    today,
                    *params,
                )
                or 0
            )

        # 3. Sample up to 6,000 review cards to parse FSRS difficulty/stability (or SM-2 fallback)
        rows = db.all(
            f"SELECT data, factor, lapses, ivl, due FROM cards WHERE queue = 2{where_sql} LIMIT 6000",
            *params,
        )
        fsrs_ds: list[float] = []
        fsrs_stabs: list[float] = []
        sm2_ds: list[float] = []
        lapses_list: list[int] = []
        ivl_list: list[int] = []
        overdue_list: list[int] = []

        for data_str, factor, lapses, ivl, due in rows:
            lapses_list.append(int(lapses or 0))
            ivl_list.append(max(0, int(ivl or 0)))
            if today > 0 and due is not None and int(due) < today:
                overdue_list.append(max(0, today - int(due)))

            parsed_fsrs = False
            if isinstance(data_str, str) and '"d"' in data_str:
                try:
                    parsed = json.loads(data_str)
                    if isinstance(parsed, dict) and "d" in parsed:
                        fsrs_ds.append(max(1.0, min(10.0, float(parsed["d"]))))
                        if "s" in parsed:
                            fsrs_stabs.append(max(0.1, float(parsed["s"])))
                        parsed_fsrs = True
                except Exception:
                    pass
            if not parsed_fsrs:
                f_val = max(1300, min(2800, int(factor or 2500)))
                d_est = 10.0 - ((f_val - 1300.0) / 1500.0) * 7.5 + min(2.0, int(lapses or 0) * 0.25)
                sm2_ds.append(max(1.0, min(10.0, d_est)))

        if fsrs_ds:
            fsrs_ds.sort()
            profile.has_fsrs_data = True
            profile.mean_fsrs_difficulty = statistics.fmean(fsrs_ds)
            profile.p90_fsrs_difficulty = _percentile(fsrs_ds, 0.90)
            profile.p99_fsrs_difficulty = _percentile(fsrs_ds, 0.985)
            if fsrs_stabs:
                profile.median_stability_days = float(statistics.median(fsrs_stabs))
        elif sm2_ds:
            sm2_ds.sort()
            profile.has_fsrs_data = False
            profile.mean_fsrs_difficulty = statistics.fmean(sm2_ds)
            profile.p90_fsrs_difficulty = _percentile(sm2_ds, 0.90)
            profile.p99_fsrs_difficulty = _percentile(sm2_ds, 0.985)
            if ivl_list:
                profile.median_stability_days = float(statistics.median(ivl_list))

        if len(lapses_list) >= 50:
            lapses_list.sort()
            nemesis_min_lapses = max(4, min(15, int(_percentile([float(x) for x in lapses_list], 0.985))))
        if len(ivl_list) >= 50:
            ivl_list.sort()
            relic_min_ivl = max(540, min(1825, int(_percentile([float(x) for x in ivl_list], 0.985))))
        if len(overdue_list) >= 50:
            overdue_list.sort()
            titan_min_overdue = max(45, min(730, int(_percentile([float(x) for x in overdue_list], 0.97))))

        if today > 0:
            deck_rows = db.all(
                f"SELECT did, COUNT(*) AS cnt FROM cards WHERE queue = 2 AND due <= ?{where_sql} GROUP BY did ORDER BY cnt DESC LIMIT 5",
                today,
                *params,
            )
            decks_mgr = getattr(col, "decks", None)
            if decks_mgr is not None:
                for did, _cnt in deck_rows:
                    try:
                        name = str(decks_mgr.name(int(did)) or "").strip()
                        if name and name not in top_subdecks:
                            top_subdecks.append(name)
                    except Exception:
                        continue
    except Exception:
        pass

    base_cal = CollectionCalibration(
        nemesis_min_difficulty=profile.p99_fsrs_difficulty if profile.has_fsrs_data else 8.6,
        nemesis_min_lapses=nemesis_min_lapses,
        titan_min_overdue_days=titan_min_overdue,
        relic_min_ivl_days=relic_min_ivl,
        top_due_subdecks=tuple(top_subdecks),
    )
    return evaluate_deck_world_archetype(profile, base_cal)


def compute_collection_calibration(
    col: Any,
    selected_deck_ids: Optional[Sequence[int]] = None,
) -> CollectionCalibration:
    """Return deck-calibrated Comet Encounter thresholds."""
    _, cal = analyze_selected_decks(col, selected_deck_ids or [], restrict_live_tracking=False)
    return cal


def read_legacy_revlog_stats(col: Any, selected_deck_ids: Optional[Sequence[int]] = None) -> LegacyStats:
    """Fast read-only summary of historical revlog activity (optionally scoped to selected decks)."""
    if col is None or getattr(col, "db", None) is None:
        return LegacyStats()
    try:
        expanded_ids, _ = expand_selected_deck_ids(col, selected_deck_ids or [])
        if expanded_ids:
            placeholders = ",".join("?" for _ in expanded_ids)
            row = col.db.first(
                f"SELECT COUNT(r.id), COALESCE(MIN(r.id), 0), COALESCE(SUM(r.time), 0) "
                f"FROM revlog r JOIN cards c ON c.id = r.cid WHERE c.did IN ({placeholders})",
                *expanded_ids,
            )
        else:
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
