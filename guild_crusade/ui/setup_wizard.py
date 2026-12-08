"""First-Startup Campaign Setup Wizard for Guild Crusade.

3 visual steps:
1. Deck Scope & History Selection (checkable decks + optional live-review filter)
2. Cartographer's FSRS & History Survey (world archetype & boss/yield calibration; adapts to zero history)
3. Assemble 3 Painted Core Starter Heroes + Guild Name & Turn Pace -> Embark!
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from aqt.qt import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    Qt,
    QVBoxLayout,
    QWidget,
)

from ..anki_bridge import analyze_selected_decks, list_deck_summaries
from ..engine.content import (
    CORE_STARTER_IDS,
    GUILD_CLASSES,
    PRESTIGE_CLASS_IDS,
    build_rich_tooltip_html,
    resolve_foundation_tier,
)
from ..engine.models import AddonConfig, CollectionCalibration, DeckProfile, DeckSummary
from .assets import load_pixmap

WIZARD_QSS = """
QDialog#GuildCrusadeWizard {
    background-color: #11151E;
    color: #E2E8F0;
    font-family: "Segoe UI", sans-serif;
}
QToolTip {
    background-color: #121826;
    color: #E2E8F0;
    border: 1px solid #33425E;
    border-radius: 7px;
    padding: 7px 9px;
    font-family: "Segoe UI", sans-serif;
}
QLabel {
    color: #E2E8F0;
}
QFrame.panel {
    background-color: #181E2C;
    border: 1px solid #2E384E;
    border-radius: 10px;
}
QFrame.heroCard {
    background-color: #1A2130;
    border: 2px solid #2E384E;
    border-radius: 10px;
}
QFrame.heroCardSelected {
    background-color: #262219;
    border: 2px solid #F6C85F;
    border-radius: 10px;
}
QListWidget {
    background-color: #131823;
    border: 1px solid #2E384E;
    border-radius: 8px;
    padding: 6px;
    color: #E2E8F0;
}
QListWidget::item {
    padding: 6px 8px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #27324A;
}
QLineEdit, QSpinBox {
    background-color: #131823;
    color: #F8FAFC;
    border: 1px solid #3B4966;
    border-radius: 6px;
    padding: 5px 8px;
}
QPushButton {
    background-color: #263147;
    color: #E2E8F0;
    border: 1px solid #3E4D6B;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #32405D;
    border-color: #F6C85F;
}
QPushButton#goldBtn {
    background-color: #423318;
    color: #FFE8A3;
    border: 1px solid #F6C85F;
    font-weight: 700;
}
QPushButton#goldBtn:hover {
    background-color: #59441E;
}
"""


class CampaignSetupWizard(QDialog):
    """Visual 3-step campaign setup dialog for deck selection, FSRS survey, and party draft."""

    def __init__(
        self,
        parent: Optional[QWidget],
        col: Any,
        config: AddonConfig,
        existing_guild_name: str = "The Wayfarer's Guild",
        existing_party: Optional[list[str]] = None,
        existing_profile: Optional[DeckProfile] = None,
        is_rerun: bool = False,
        on_complete: Optional[
            Callable[[str, list[str], DeckProfile, CollectionCalibration, int, bool, bool], None]
        ] = None,
        on_skip: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeWizard")
        self.setWindowTitle("Guild Crusade — Campaign Charter & World Generation")
        self.resize(880, 650)
        self.setStyleSheet(WIZARD_QSS)

        self._col = col
        self._config = config
        self._is_rerun = is_rerun
        self._on_complete = on_complete
        self._on_skip = on_skip

        self._deck_summaries: list[DeckSummary] = list_deck_summaries(col)
        self._existing_profile = existing_profile
        self._scanned_profile: DeckProfile = existing_profile or DeckProfile()
        self._scanned_calibration: CollectionCalibration = CollectionCalibration()

        initial_party = [c for c in (existing_party or []) if c in CORE_STARTER_IDS][:3]
        if len(initial_party) < 3:
            initial_party = ["vanguard", "archivist", "cartographer"]
        self._selected_heroes: list[str] = list(initial_party)
        self._hero_cards: dict[str, tuple[QFrame, QPushButton]] = {}

        self._build_ui(existing_guild_name)
        self._go_to_step(0)

    def _build_ui(self, existing_guild_name: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Top illustrated banner
        banner = QFrame()
        banner.setProperty("class", "panel")
        b_lay = QHBoxLayout(banner)
        b_lay.setContentsMargins(14, 10, 14, 10)
        b_lay.setSpacing(14)

        crest = QLabel()
        crest.setPixmap(load_pixmap("emblems", "atlas_monument", 54, 54, border_radius=8, border_hex="#F6C85F"))
        b_lay.addWidget(crest)

        b_text = QVBoxLayout()
        b_text.setSpacing(2)
        title = QLabel("GUILD CRUSADE — CAMPAIGN CHARTER")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #F6C85F; letter-spacing: 1px;")
        self._step_subtitle = QLabel("Step 1 of 3 • Choose Decks for Historical Import & FSRS Calibration")
        self._step_subtitle.setStyleSheet("font-size: 12px; color: #94A3B8;")
        b_text.addWidget(title)
        b_text.addWidget(self._step_subtitle)
        b_lay.addLayout(b_text, 1)
        root.addWidget(banner)

        # Stacked wizard pages
        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        self._stack.addWidget(self._build_step1_decks())
        self._stack.addWidget(self._build_step2_survey())
        self._stack.addWidget(self._build_step3_party(existing_guild_name))

        # Bottom Navigation Bar
        nav = QHBoxLayout()
        self._skip_btn = QPushButton("Skip for now" if not self._is_rerun else "Cancel")
        self._skip_btn.clicked.connect(self._handle_skip)
        nav.addWidget(self._skip_btn)

        nav.addStretch(1)

        self._back_btn = QPushButton("← Back")
        self._back_btn.clicked.connect(self._handle_back)
        nav.addWidget(self._back_btn)

        self._next_btn = QPushButton("Survey Selected Decks →")
        self._next_btn.setObjectName("goldBtn")
        self._next_btn.clicked.connect(self._handle_next)
        nav.addWidget(self._next_btn)
        root.addLayout(nav)

    # --- Step 1: Select Decks ---

    def _build_step1_decks(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        info = QLabel(
            "Select which Anki decks should shape your Ancient Foundation and FSRS difficulty world calibration.\n"
            "Selecting a parent deck automatically includes all of its subdecks. Leave all checked to scan your full collection."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #CBD5E1; font-size: 12px;")
        lay.addWidget(info)

        btn_row = QHBoxLayout()
        sel_all = QPushButton("Select All")
        sel_all.clicked.connect(lambda _c=False: self._set_all_decks_checked(True))
        sel_none = QPushButton("Clear Selection")
        sel_none.clicked.connect(lambda _c=False: self._set_all_decks_checked(False))
        btn_row.addWidget(sel_all)
        btn_row.addWidget(sel_none)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

        self._deck_list = QListWidget()
        prev_selected = set(self._existing_profile.selected_deck_ids) if self._existing_profile else set()
        for ds in self._deck_summaries:
            label = (
                f"{ds.name}   —   {ds.review_count:,} reviews  •  "
                f"{ds.overdue_count:,} overdue  •  {ds.card_count:,} cards"
            )
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(Qt.ItemDataRole.UserRole, ds.deck_id)
            checked = (ds.deck_id in prev_selected) if prev_selected else True
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self._deck_list.addItem(item)

        if not self._deck_summaries:
            empty_item = QListWidgetItem("No decks found yet — will initialize Uncharted Frontier mode.")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self._deck_list.addItem(empty_item)

        lay.addWidget(self._deck_list, 1)

        self._restrict_live_cb = QCheckBox(
            "Also restrict live campaign tracking strictly to selected decks (optional — ignore unselected side/test decks)"
        )
        self._restrict_live_cb.setChecked(
            bool(self._existing_profile.restrict_live_tracking) if self._existing_profile else False
        )
        self._restrict_live_cb.setStyleSheet("color: #CBD5E1; font-size: 12px; padding: 4px 2px;")
        lay.addWidget(self._restrict_live_cb)
        return page

    def _set_all_decks_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self._deck_list.count()):
            item = self._deck_list.item(i)
            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                item.setCheckState(state)

    def _selected_deck_ids(self) -> list[int]:
        ids: list[int] = []
        total_checkable = 0
        for i in range(self._deck_list.count()):
            item = self._deck_list.item(i)
            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                total_checkable += 1
                if item.checkState() == Qt.CheckState.Checked:
                    ids.append(int(item.data(Qt.ItemDataRole.UserRole)))
        # If all decks are checked, pass empty list to represent whole-collection scan cleanly
        if total_checkable > 0 and len(ids) == total_checkable:
            return []
        return ids

    # --- Step 2: Cartographer's FSRS & History Survey ---

    def _build_step2_survey(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Illustrated World Preview Card
        preview_card = QFrame()
        preview_card.setProperty("class", "panel")
        pl = QHBoxLayout(preview_card)
        pl.setContentsMargins(14, 12, 14, 12)
        pl.setSpacing(14)

        self._world_art_lbl = QLabel()
        self._world_art_lbl.setPixmap(load_pixmap("biomes", "ashen_steppe", 240, 135, border_radius=8, border_hex="#E5B94C"))
        pl.addWidget(self._world_art_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(6)
        self._world_title_lbl = QLabel("Continent I: Analyzing Frontier...")
        self._world_title_lbl.setStyleSheet("font-size: 17px; font-weight: 800; color: #F6C85F;")
        self._world_summary_lbl = QLabel("")
        self._world_summary_lbl.setWordWrap(True)
        self._world_summary_lbl.setStyleSheet("color: #CBD5E1; font-size: 12px;")
        self._foundation_lbl = QLabel("")
        self._foundation_lbl.setStyleSheet(
            "color: #FFE8A3; background: #2D2415; border: 1px solid #C99B3B; border-radius: 6px; padding: 5px 10px; font-weight: 700;"
        )
        text_col.addWidget(self._world_title_lbl)
        text_col.addWidget(self._world_summary_lbl)
        text_col.addWidget(self._foundation_lbl)
        text_col.addStretch(1)
        pl.addLayout(text_col, 1)
        lay.addWidget(preview_card)

        # 4 FSRS Telemetry Stat Cards
        stat_grid = QGridLayout()
        stat_grid.setSpacing(10)
        self._survey_cards: dict[str, tuple[QLabel, QLabel]] = {}
        card_defs = [
            ("reviews", "HISTORICAL REVIEWS", "#F6C85F", "res_gold"),
            ("overdue", "BACKLOG OVERDUE", "#C084FC", "res_salvage"),
            ("fsrs", "FSRS DIFFICULTY PROFILE", "#56D4E0", "res_insight"),
            ("tuning", "GENERATED WORLD TUNING", "#E06C75", "res_grit"),
        ]
        for idx, (key, heading, accent, emblem) in enumerate(card_defs):
            box = QFrame()
            box.setProperty("class", "panel")
            bl = QHBoxLayout(box)
            bl.setContentsMargins(12, 10, 12, 10)
            bl.setSpacing(10)

            ic = QLabel()
            ic.setPixmap(load_pixmap("emblems", emblem, 44, 44, border_radius=8, border_hex=accent))
            bl.addWidget(ic)

            vc = QVBoxLayout()
            vc.setSpacing(2)
            hl = QLabel(heading)
            hl.setStyleSheet("font-size: 10px; font-weight: 700; color: #94A3B8; letter-spacing: 0.8px;")
            val_lbl = QLabel("—")
            val_lbl.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {accent};")
            sub_lbl = QLabel("")
            sub_lbl.setWordWrap(True)
            sub_lbl.setStyleSheet("font-size: 11px; color: #CBD5E1;")
            vc.addWidget(hl)
            vc.addWidget(val_lbl)
            vc.addWidget(sub_lbl)
            bl.addLayout(vc, 1)
            self._survey_cards[key] = (val_lbl, sub_lbl)
            stat_grid.addWidget(box, idx // 2, idx % 2)

        lay.addLayout(stat_grid)
        lay.addStretch(1)
        return page

    def _run_deck_survey(self) -> None:
        selected_ids = self._selected_deck_ids()
        restrict = self._restrict_live_cb.isChecked()
        profile, cal = analyze_selected_decks(self._col, selected_ids, restrict_live_tracking=restrict)
        self._scanned_profile = profile
        self._scanned_calibration = cal

        self._world_title_lbl.setText(f"Continent I: {profile.world_archetype_title}")
        self._world_summary_lbl.setText(profile.world_archetype_summary)

        tier, ftitle = resolve_foundation_tier(profile.total_historical_reviews)
        self._foundation_lbl.setText(
            f"Ancient Foundation: Tier {tier} — {ftitle}  "
            f"({'Zero-History Uncharted Adaptation' if not profile.has_history else f'{profile.total_historical_reviews:,} reviews honored'})"
        )

        # Populate 4 stat cards
        rv_val, rv_sub = self._survey_cards["reviews"]
        rv_val.setText(f"{profile.total_historical_reviews:,}")
        scope_note = (
            f"{len(profile.selected_deck_names)} selected deck(s)"
            if profile.selected_deck_names
            else "Full collection scanned"
        )
        rv_sub.setText(scope_note + (" • Live filter ON" if restrict else " • All decks tracked live"))

        od_val, od_sub = self._survey_cards["overdue"]
        od_val.setText(f"{profile.overdue_backlog_count:,}")
        od_sub.setText(
            f"Timeworn Titan threshold: ≥{cal.titan_min_overdue_days}d overdue"
            if profile.overdue_backlog_count > 0
            else "Clean slate! Overdue Salvage scales dynamically if debt builds."
        )

        fs_val, fs_sub = self._survey_cards["fsrs"]
        if profile.has_fsrs_data:
            fs_val.setText(f"Mean D {profile.mean_fsrs_difficulty:.1f} / 10")
            fs_sub.setText(
                f"FSRS active • ≤1% Nemesis ≥ D {cal.nemesis_min_difficulty:.1f} • "
                f"Median stability {int(profile.median_stability_days)}d"
            )
        elif profile.has_history:
            fs_val.setText(f"Est. D {profile.mean_fsrs_difficulty:.1f} / 10")
            fs_sub.setText(
                f"SM-2 history calibrated • ≤1% Nemesis ≥ {cal.nemesis_min_lapses} lapses"
            )
        else:
            fs_val.setText("Uncharted Baseline")
            fs_sub.setText("No review history yet — self-calibrates automatically after 200 live reviews.")

        tu_val, tu_sub = self._survey_cards["tuning"]
        tu_val.setText(
            f"Boss {int(round(profile.boss_intensity_mult * 100))}% • Yield +{int(round((profile.difficulty_yield_mult - 1.0) * 100))}%"
        )
        tu_sub.setText("Harder decks scale Boss intensity AND reward extra Grit & Insight.")

    # --- Step 3: Assemble Starting 3-Hero Party + Options ---

    def _build_step3_party(self, existing_guild_name: str) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Guild Name & Turn Pace Row
        opts_card = QFrame()
        opts_card.setProperty("class", "panel")
        ol = QHBoxLayout(opts_card)
        ol.setContentsMargins(12, 8, 12, 8)
        ol.setSpacing(12)

        ol.addWidget(QLabel("Guild Name:"))
        self._guild_name_edit = QLineEdit(existing_guild_name)
        self._guild_name_edit.setMaximumWidth(230)
        ol.addWidget(self._guild_name_edit)

        ol.addWidget(QLabel("Cards / Turn:"))
        self._pace_spin = QSpinBox()
        self._pace_spin.setRange(10, 300)
        self._pace_spin.setSingleStep(5)
        self._pace_spin.setValue(self._config.cards_per_turn)
        ol.addWidget(self._pace_spin)

        self._dynamic_cb = QCheckBox("Dynamic Stride")
        self._dynamic_cb.setChecked(self._config.dynamic_stride)
        ol.addWidget(self._dynamic_cb)

        self._reset_cb = QCheckBox("Reset existing campaign progress")
        self._reset_cb.setVisible(self._is_rerun)
        self._reset_cb.setChecked(False)
        ol.addWidget(self._reset_cb)
        ol.addStretch(1)
        lay.addWidget(opts_card)

        self._party_count_lbl = QLabel("Select 3 Core Starter Heroes (3 / 3 Selected)  •  3 Prestige Classes await in the Citadel")
        self._party_count_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #F6C85F;")
        lay.addWidget(self._party_count_lbl)

        # 5 Core Starter Hero Portrait Cards
        grid = QGridLayout()
        grid.setSpacing(10)
        for idx, cid in enumerate(CORE_STARTER_IDS):
            cdef = GUILD_CLASSES[cid]
            card = QFrame()
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(6)

            top_row = QHBoxLayout()
            portrait = QLabel()
            portrait.setPixmap(load_pixmap("heroes", cid, 72, 72, border_radius=8, border_hex="#E5B94C"))
            top_row.addWidget(portrait)

            meta = QVBoxLayout()
            meta.setSpacing(2)
            nl = QLabel(cdef.name)
            nl.setStyleSheet("font-weight: 800; font-size: 13px; color: #F8FAFC;")
            rl = QLabel(cdef.role)
            rl.setStyleSheet("font-size: 11px; color: #E5B94C; font-weight: 600;")
            meta.addWidget(nl)
            meta.addWidget(rl)
            tags = QLabel("  •  ".join(cdef.stat_tags))
            tags.setWordWrap(True)
            tags.setStyleSheet("font-size: 10px; color: #6BBF7A; font-weight: 700;")
            meta.addWidget(tags)
            top_row.addLayout(meta, 1)
            cl.addLayout(top_row)

            btn = QPushButton("Selected")
            btn.clicked.connect(lambda _c=False, k=cid: self._toggle_starter_hero(k))
            cl.addWidget(btn)

            self._hero_cards[cid] = (card, btn)
            grid.addWidget(card, idx // 3, idx % 3)

        # 6th slot: Prestige Teaser Card
        teaser = QFrame()
        teaser.setProperty("class", "panel")
        tl = QVBoxLayout(teaser)
        tl.setContentsMargins(12, 10, 12, 10)
        tl.setSpacing(6)
        th = QLabel("🔒 3 Prestige Citadel Classes")
        th.setStyleSheet("font-weight: 800; font-size: 13px; color: #C084FC;")
        tl.addWidget(th)
        prow = QHBoxLayout()
        for pid in PRESTIGE_CLASS_IDS:
            pdef = GUILD_CLASSES[pid]
            p_lbl = QLabel()
            p_lbl.setPixmap(load_pixmap("heroes", pid, 54, 54, border_radius=8, border_hex="#C084FC"))
            p_lbl.setToolTip(
                build_rich_tooltip_html(
                    pdef.name,
                    subtitle=f"Prestige Class • {pdef.role}",
                    bullets=[(t, "") for t in pdef.stat_tags],
                    description=pdef.description,
                    footer=f"Recruit in Citadel: {pdef.unlock_gold} Gold • {pdef.unlock_insight} Insight",
                    accent_hex="#C084FC",
                )
            )
            prow.addWidget(p_lbl)
        tl.addLayout(prow)
        tsub = QLabel("Chronomancer • Obsidian Siegebreaker • Astral Warden\nRecruit via Citadel Insight & Gold.")
        tsub.setWordWrap(True)
        tsub.setStyleSheet("font-size: 11px; color: #94A3B8;")
        tl.addWidget(tsub)
        grid.addWidget(teaser, 1, 2)

        lay.addLayout(grid)
        lay.addStretch(1)
        self._refresh_hero_cards()
        return page

    def _toggle_starter_hero(self, class_id: str) -> None:
        if class_id in self._selected_heroes:
            self._selected_heroes.remove(class_id)
        elif len(self._selected_heroes) < 3:
            self._selected_heroes.append(class_id)
        self._refresh_hero_cards()

    def _refresh_hero_cards(self) -> None:
        count = len(self._selected_heroes)
        self._party_count_lbl.setText(
            f"Select 3 Core Starter Heroes ({count} / 3 Selected)  •  3 Prestige Classes await in the Citadel"
        )
        for cid, (card, btn) in self._hero_cards.items():
            selected = cid in self._selected_heroes
            card.setProperty("class", "heroCardSelected" if selected else "heroCard")
            card.style().unpolish(card)
            card.style().polish(card)
            btn.setText("✓ In Starting Party" if selected else "Select Hero")
            btn.setEnabled(selected or count < 3)
        if self._stack.currentIndex() == 2:
            self._next_btn.setEnabled(count == 3)

    # --- Navigation ---

    def _go_to_step(self, idx: int) -> None:
        self._stack.setCurrentIndex(idx)
        subtitles = [
            "Step 1 of 3 • Choose Decks for Historical Import & FSRS Calibration",
            "Step 2 of 3 • Cartographer's FSRS Survey & World Generation Preview",
            "Step 3 of 3 • Assemble Your 3-Hero Starting Party & Launch Expedition",
        ]
        self._step_subtitle.setText(subtitles[idx])
        self._back_btn.setVisible(idx > 0)
        if idx == 0:
            self._next_btn.setText("Survey Selected Decks →")
            self._next_btn.setEnabled(True)
        elif idx == 1:
            self._run_deck_survey()
            self._next_btn.setText("Assemble Starting Party →")
            self._next_btn.setEnabled(True)
        else:
            self._next_btn.setText("⚔ Embark on Crusade")
            self._next_btn.setEnabled(len(self._selected_heroes) == 3)

    def _handle_back(self) -> None:
        cur = self._stack.currentIndex()
        if cur > 0:
            self._go_to_step(cur - 1)

    def _handle_next(self) -> None:
        cur = self._stack.currentIndex()
        if cur < 2:
            self._go_to_step(cur + 1)
            return
        if len(self._selected_heroes) != 3:
            return
        if self._on_complete is not None:
            self._on_complete(
                self._guild_name_edit.text().strip() or "The Wayfarer's Guild",
                list(self._selected_heroes),
                self._scanned_profile,
                self._scanned_calibration,
                self._pace_spin.value(),
                self._dynamic_cb.isChecked(),
                self._reset_cb.isChecked() if self._is_rerun else False,
            )
        self.accept()

    def _handle_skip(self) -> None:
        if self._on_skip is not None and not self._is_rerun:
            self._on_skip()
        self.reject()
