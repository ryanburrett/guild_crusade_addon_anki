"""Instant-opening native Qt6 30-Second Campfire Modal for Guild Crusade."""

from __future__ import annotations

import datetime
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Optional

from aqt.qt import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..engine.content import (
    CITADEL_DISTRICTS,
    GREAT_WONDERS,
    GUILD_CLASSES,
    RELICS,
    aggregate_party_and_citadel_mods,
    district_upgrade_cost,
)
from ..engine.economy import get_flow_tier
from ..engine.models import AddonConfig, CampaignState, CollectionCalibration
from ..engine.storage import CrusadeStorage
from ..engine.world import (
    adjust_cards_per_turn,
    contribute_to_wonder,
    enter_map_node,
    promote_guild_class,
    resolve_node_choice,
    toggle_party_member,
    unlock_guild_class,
    upgrade_district,
)
from .map_canvas import RegionMapCanvas

DIALOG_QSS = """
QDialog#GuildCrusadeCampfire {
    background-color: #141821;
    color: #E2E8F0;
    font-family: "Segoe UI", sans-serif;
}
QLabel {
    color: #E2E8F0;
}
QTabWidget::pane {
    border: 1px solid #2A3244;
    background-color: #181D28;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #1D2331;
    color: #94A3B8;
    padding: 8px 18px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #273045;
    color: #F6C85F;
    border-bottom: 2px solid #F6C85F;
}
QFrame.cardBox {
    background-color: #1F2636;
    border: 1px solid #2E384E;
    border-radius: 8px;
}
QPushButton {
    background-color: #283247;
    color: #E2E8F0;
    border: 1px solid #3B4966;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #34415C;
    border-color: #F6C85F;
}
QPushButton:disabled {
    background-color: #1B202C;
    color: #64748B;
    border-color: #262E3E;
}
QPushButton#primaryBtn {
    background-color: #3C311B;
    color: #FFE8A3;
    border: 1px solid #E5B94C;
}
QPushButton#primaryBtn:hover {
    background-color: #524221;
}
QSpinBox {
    background-color: #1F2636;
    color: #F8FAFC;
    border: 1px solid #3B4966;
    border-radius: 4px;
    padding: 2px 6px;
}
QProgressBar {
    background-color: #141821;
    border: 1px solid #2E384E;
    border-radius: 4px;
    text-align: center;
    color: #E2E8F0;
    height: 16px;
}
QProgressBar::chunk {
    background-color: #E5B94C;
    border-radius: 3px;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
"""

RARITY_COLORS: dict[str, str] = {
    "common": "#CBD5E1",
    "uncommon": "#6BBF7A",
    "rare": "#56B6C2",
    "mythic": "#F6C85F",
}


def _clear_layout(layout: Any) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


def _format_ts(ts: float) -> str:
    if ts <= 0:
        return "—"
    try:
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception:
        return "—"


class CampfireDialog(QDialog):
    """Native Qt6 Campfire / Citadel / Atlas / Chronicle dialog."""

    def __init__(
        self,
        parent: Optional[QWidget],
        state: CampaignState,
        storage: CrusadeStorage,
        config: AddonConfig,
        calibration: CollectionCalibration,
        on_state_changed: Callable[[], None],
        on_config_updated: Callable[[int, bool], None],
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GuildCrusadeCampfire")
        self.setWindowTitle("Guild Crusade — Campfire & Grand Atlas")
        self.resize(1020, 680)
        self.setStyleSheet(DIALOG_QSS)

        self._state = state
        self._storage = storage
        self._config = config
        self._calibration = calibration
        self._on_state_changed = on_state_changed
        self._on_config_updated = on_config_updated
        self._status_message = "Click a glowing frontier node to spend a Banked Turn."

        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # --- Top Header Bar ---
        header = QFrame()
        header.setProperty("class", "cardBox")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(12, 8, 12, 8)
        h_lay.setSpacing(14)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self._continent_lbl = QLabel("Continent I")
        self._continent_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #F6C85F;")
        self._region_lbl = QLabel("Region 1/5")
        self._region_lbl.setStyleSheet("font-size: 11px; color: #94A3B8;")
        title_col.addWidget(self._continent_lbl)
        title_col.addWidget(self._region_lbl)
        h_lay.addLayout(title_col, 1)

        self._res_gold = QLabel("Gold: 0")
        self._res_grit = QLabel("Grit: 0")
        self._res_insight = QLabel("Insight: 0")
        self._res_salvage = QLabel("Salvage: 0")
        for lbl, col in (
            (self._res_gold, "#F6C85F"),
            (self._res_grit, "#E06C75"),
            (self._res_insight, "#56D4E0"),
            (self._res_salvage, "#C084FC"),
        ):
            lbl.setStyleSheet(f"font-weight: 700; color: {col}; padding: 3px 8px; background: #141821; border-radius: 5px;")
            h_lay.addWidget(lbl)

        self._flow_lbl = QLabel("Flow: 0%")
        self._flow_lbl.setStyleSheet("font-weight: 600; color: #94A3B8; padding: 3px 8px;")
        h_lay.addWidget(self._flow_lbl)

        self._turns_lbl = QLabel("Turns Ready: 0")
        self._turns_lbl.setStyleSheet("font-weight: 700; color: #FFE8A3; background: #3C311B; border: 1px solid #E5B94C; border-radius: 5px; padding: 4px 10px;")
        h_lay.addWidget(self._turns_lbl)

        root.addWidget(header)

        # --- Main Tabs ---
        self._tabs = QTabWidget()
        root.addWidget(self._tabs, 1)

        # Tab 1: Expedition (30-Second Turn Screen)
        exp_tab = QWidget()
        exp_lay = QVBoxLayout(exp_tab)
        exp_lay.setContentsMargins(10, 10, 10, 10)
        exp_lay.setSpacing(8)

        # Ledger + Turn Pace bar
        top_strip = QHBoxLayout()
        self._ledger_lbl = QLabel("")
        self._ledger_lbl.setStyleSheet("color: #CBD5E1; font-size: 12px;")
        top_strip.addWidget(self._ledger_lbl, 1)

        pace_lbl = QLabel("Cards/Turn:")
        pace_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        top_strip.addWidget(pace_lbl)

        self._pace_spin = QSpinBox()
        self._pace_spin.setRange(10, 300)
        self._pace_spin.setSingleStep(5)
        self._pace_spin.setValue(self._config.cards_per_turn)
        self._pace_spin.valueChanged.connect(self._on_pace_changed)
        top_strip.addWidget(self._pace_spin)

        self._dynamic_cb = QCheckBox("Dynamic Stride")
        self._dynamic_cb.setToolTip("Outposts/Convoys take 0.75x cards, Bosses take 1.4x cards.")
        self._dynamic_cb.setChecked(self._config.dynamic_stride)
        self._dynamic_cb.toggled.connect(self._on_dynamic_toggled)
        top_strip.addWidget(self._dynamic_cb)
        exp_lay.addLayout(top_strip)

        # Split: Map Canvas (Left) + Decision Panel (Right)
        body = QHBoxLayout()
        body.setSpacing(10)

        map_frame = QFrame()
        map_frame.setProperty("class", "cardBox")
        mf_lay = QVBoxLayout(map_frame)
        mf_lay.setContentsMargins(6, 6, 6, 6)
        self._map_canvas = RegionMapCanvas(map_frame, on_node_clicked=self._on_map_node_clicked)
        mf_lay.addWidget(self._map_canvas, 1)
        legend = QLabel("Legend:  ⛺ Outpost Shop   ⚔ Skirmish   ✦ Shrine Event   ◈ Supply Convoy   ♛ Region Boss")
        legend.setStyleSheet("color: #94A3B8; font-size: 11px; padding: 2px 4px;")
        mf_lay.addWidget(legend)
        body.addWidget(map_frame, 3)

        right_frame = QFrame()
        right_frame.setProperty("class", "cardBox")
        right_frame.setMinimumWidth(330)
        self._decision_layout = QVBoxLayout(right_frame)
        self._decision_layout.setContentsMargins(12, 10, 12, 10)
        self._decision_layout.setSpacing(8)
        body.addWidget(right_frame, 2)

        exp_lay.addLayout(body, 1)
        self._tabs.addTab(exp_tab, "⚔ Expedition (30s Turn)")

        # Tab 2: Citadel
        citadel_scroll = QScrollArea()
        citadel_scroll.setWidgetResizable(True)
        citadel_inner = QWidget()
        self._citadel_layout = QVBoxLayout(citadel_inner)
        self._citadel_layout.setContentsMargins(12, 12, 12, 12)
        self._citadel_layout.setSpacing(12)
        citadel_scroll.setWidget(citadel_inner)
        self._tabs.addTab(citadel_scroll, "🏰 Citadel & Guild")

        # Tab 3: Grand Atlas
        atlas_scroll = QScrollArea()
        atlas_scroll.setWidgetResizable(True)
        atlas_inner = QWidget()
        self._atlas_layout = QVBoxLayout(atlas_inner)
        self._atlas_layout.setContentsMargins(12, 12, 12, 12)
        self._atlas_layout.setSpacing(12)
        atlas_scroll.setWidget(atlas_inner)
        self._tabs.addTab(atlas_scroll, "🗺 Grand Atlas")

        # Tab 4: Chronicle
        chron_scroll = QScrollArea()
        chron_scroll.setWidgetResizable(True)
        chron_inner = QWidget()
        self._chronicle_layout = QVBoxLayout(chron_inner)
        self._chronicle_layout.setContentsMargins(12, 12, 12, 12)
        self._chronicle_layout.setSpacing(10)
        chron_scroll.setWidget(chron_inner)
        self._tabs.addTab(chron_scroll, "📜 Chronicle (≤1% Bestiary)")

        # --- Footer ---
        footer = QHBoxLayout()
        self._status_lbl = QLabel(self._status_message)
        self._status_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        footer.addWidget(self._status_lbl, 1)

        back_btn = QPushButton("Back to Reviews  (Esc)")
        back_btn.setObjectName("primaryBtn")
        back_btn.clicked.connect(self.accept)
        footer.addWidget(back_btn)
        root.addLayout(footer)

    # --- Event Handlers ---

    def _persist_and_refresh(self, status_msg: Optional[str] = None) -> None:
        if status_msg:
            self._status_message = status_msg
        self._storage.save_state(self._state)
        self._on_state_changed()
        self.refresh_all()

    def _on_pace_changed(self, value: int) -> None:
        dynamic = self._dynamic_cb.isChecked()
        self._config = replace(self._config, cards_per_turn=value, dynamic_stride=dynamic)
        banked = adjust_cards_per_turn(self._state, value, dynamic_stride=dynamic)
        self._on_config_updated(value, dynamic)
        msg = f"Turn pace set to {value} cards/turn."
        if banked > 0:
            msg += f" Immediately banked +{banked} Turn!"
        self._persist_and_refresh(msg)

    def _on_dynamic_toggled(self, checked: bool) -> None:
        val = self._pace_spin.value()
        self._config = replace(self._config, cards_per_turn=val, dynamic_stride=checked)
        adjust_cards_per_turn(self._state, val, dynamic_stride=checked)
        self._on_config_updated(val, checked)
        self._persist_and_refresh(f"Dynamic Stride {'enabled' if checked else 'disabled'}.")

    def _on_map_node_clicked(self, node_id: str) -> None:
        ok, msg = enter_map_node(self._state, node_id, self._config, self._calibration)
        self._persist_and_refresh(msg)

    def _on_node_action(self, action_id: str) -> None:
        cont_num = self._state.continent.number if self._state.continent else 1
        region_name = self._state.continent.region.name if self._state.continent else ""
        offer_kind = str((self._state.active_node_offer or {}).get("kind", ""))
        offer_title = str((self._state.active_node_offer or {}).get("title", ""))

        ok, msg = resolve_node_choice(self._state, action_id, self._config, self._calibration)
        if ok and self._state.active_node_offer is None and offer_kind:
            self._storage.append_turn_history(cont_num, region_name, offer_kind, offer_title, msg)
        self._persist_and_refresh(msg)

    def _on_export_backup(self) -> None:
        default_path = str(self._storage.db_path.parent / "guild_crusade_backup.json")
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Export Guild Crusade Save Backup", default_path, "JSON Files (*.json)"
        )
        if chosen:
            self._storage.export_backup_json(Path(chosen))
            self._status_message = f"Exported backup to {chosen}"
            self._status_lbl.setText(self._status_message)

    # --- UI Rendering ---

    def refresh_all(self) -> None:
        st = self._state
        cont = st.continent
        if cont is not None:
            self._continent_lbl.setText(f"Continent {cont.number}: {cont.name}")
            self._region_lbl.setText(
                f"Region {cont.region_index + 1}/{cont.total_regions}: {cont.region.name}  •  "
                f"Ascension {cont.ascension}  •  Boss: {cont.region.boss_name}"
            )
            self._map_canvas.set_region(
                cont.region,
                cont.number,
                can_spend_turn=(st.banked_turns > 0 and st.active_node_offer is None),
            )

        self._res_gold.setText(f"Gold: {int(st.resources.gold):,}")
        self._res_grit.setText(f"Grit: {int(st.resources.grit):,}")
        self._res_insight.setText(f"Insight: {int(st.resources.insight):,}")
        self._res_salvage.setText(f"Salvage: {int(st.resources.salvage):,}")

        tier_name, flow_mult, tier_col = get_flow_tier(st.flow.value)
        self._flow_lbl.setText(f"{tier_name} {int(st.flow.value)}% ({flow_mult:.2f}×)")
        self._flow_lbl.setStyleSheet(f"font-weight: 700; color: {tier_col}; padding: 3px 8px;")

        if st.banked_turns > 0:
            self._turns_lbl.setText(f"⚔ Turns Ready: {st.banked_turns}")
        else:
            self._turns_lbl.setText(f"Next Turn: {st.cards_toward_next_turn}/{st.current_turn_target}")

        # Ledger summary line
        shown_ledger = st.pending_ledgers[0] if st.pending_ledgers else st.active_ledger
        prefix = "Next Banked Turn Ledger" if st.pending_ledgers else "Current Turn In-Progress"
        self._ledger_lbl.setText(
            f"{prefix}: {shown_ledger.cards_reviewed} cards  |  "
            f"Overdue: {shown_ledger.overdue_cards}  |  "
            f"Again/Hard/Good/Easy: {shown_ledger.again_count}/{shown_ledger.hard_count}/"
            f"{shown_ledger.good_count}/{shown_ledger.easy_count}"
        )

        self._status_lbl.setText(self._status_message)
        self._render_decision_panel()
        self._render_citadel_tab()
        self._render_atlas_tab()
        self._render_chronicle_tab()

    def _render_decision_panel(self) -> None:
        _clear_layout(self._decision_layout)
        st = self._state
        offer = st.active_node_offer

        if offer is None:
            title = QLabel("Expedition Command")
            title.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F;")
            self._decision_layout.addWidget(title)

            if st.banked_turns > 0:
                hint = QLabel(
                    f"You have {st.banked_turns} banked turn(s) ready!\n\n"
                    "Click any glowing frontier node on the map to march forward and resolve a quick 30-second Campfire decision."
                )
            else:
                remaining = max(0, st.current_turn_target - st.cards_toward_next_turn)
                hint = QLabel(
                    f"Review {remaining} more card(s) to bank your next Expedition Turn.\n\n"
                    "You can also manage your Citadel, Hero Party, and Great Wonders anytime."
                )
            hint.setWordWrap(True)
            hint.setStyleSheet("color: #CBD5E1; font-size: 12px;")
            self._decision_layout.addWidget(hint)

            mods = aggregate_party_and_citadel_mods(st)
            power_lbl = QLabel(
                f"Party Siege Power: {int(mods['boss_power'])}  •  "
                f"Shop Discount: {int(mods['shop_discount'] * 100)}%  •  "
                f"Free Rerolls: {st.free_shop_rerolls}"
            )
            power_lbl.setWordWrap(True)
            power_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; margin-top: 6px;")
            self._decision_layout.addWidget(power_lbl)

            # Active Continent Relics
            relics_hdr = QLabel(
                f"Expedition Relics ({len(st.continent.expedition_relics) if st.continent else 0})"
            )
            relics_hdr.setStyleSheet("font-weight: 700; color: #E2E8F0; margin-top: 8px;")
            self._decision_layout.addWidget(relics_hdr)

            if st.continent and st.continent.expedition_relics:
                for rid in st.continent.expedition_relics[-8:]:
                    rdef = RELICS.get(rid)
                    if rdef:
                        col = RARITY_COLORS.get(rdef.rarity, "#CBD5E1")
                        rl = QLabel(f"• {rdef.name}: {rdef.description}")
                        rl.setWordWrap(True)
                        rl.setStyleSheet(f"color: {col}; font-size: 11px;")
                        self._decision_layout.addWidget(rl)
            else:
                none_lbl = QLabel("No Expedition Relics yet — visit Outposts or clear Skirmishes!")
                none_lbl.setWordWrap(True)
                none_lbl.setStyleSheet("color: #64748B; font-size: 11px;")
                self._decision_layout.addWidget(none_lbl)

            self._decision_layout.addStretch(1)
            return

        # Active Node Decision!
        title = QLabel(str(offer.get("title", "Campfire Decision")))
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F;")
        self._decision_layout.addWidget(title)

        sub = QLabel(str(offer.get("subtitle", "")))
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #CBD5E1; font-size: 12px;")
        self._decision_layout.addWidget(sub)

        kind = offer.get("kind")

        if kind == "outpost":
            for item in offer.get("items", []):
                rid = item["relic_id"]
                rdef = RELICS[rid]
                price = int(item["price_gold"])
                bought = bool(item["bought"])
                btn = QPushButton(
                    f"{'✓ Purchased — ' if bought else ''}{rdef.name} [{rdef.rarity.title()}] — {price} Gold\n{rdef.description}"
                )
                btn.setEnabled((not bought) and st.resources.gold + 1e-6 >= price)
                btn.clicked.connect(lambda _c=False, r=rid: self._on_node_action(f"buy:{r}"))
                self._decision_layout.addWidget(btn)

            reroll_row = QHBoxLayout()
            if st.free_shop_rerolls > 0:
                rr_text = f"Reroll (Free — {st.free_shop_rerolls} left)"
                rr_enabled = True
            else:
                rr_cost = int(offer.get("reroll_cost", 25))
                rr_text = f"Reroll ({rr_cost} Gold)"
                rr_enabled = st.resources.gold + 1e-6 >= rr_cost
            rr_btn = QPushButton(rr_text)
            rr_btn.setEnabled(rr_enabled)
            rr_btn.clicked.connect(lambda _c=False: self._on_node_action("reroll"))
            reroll_row.addWidget(rr_btn)

            leave_btn = QPushButton("Depart Outpost →")
            leave_btn.setObjectName("primaryBtn")
            leave_btn.clicked.connect(lambda _c=False: self._on_node_action("leave"))
            reroll_row.addWidget(leave_btn)
            self._decision_layout.addLayout(reroll_row)

        elif kind in ("skirmish", "boss_victory"):
            for rid in offer.get("draft_relics", []):
                rdef = RELICS[rid]
                btn = QPushButton(f"Claim {rdef.name} [{rdef.rarity.title()}]\n{rdef.description}")
                btn.setObjectName("primaryBtn")
                btn.clicked.connect(lambda _c=False, r=rid: self._on_node_action(f"draft:{r}"))
                self._decision_layout.addWidget(btn)

            if kind == "skirmish":
                skip_amt = int(offer.get("skip_salvage_bonus", 35))
                skip_btn = QPushButton(f"Skip Relic → Claim +{skip_amt} Salvage")
                skip_btn.clicked.connect(lambda _c=False: self._on_node_action("skip"))
                self._decision_layout.addWidget(skip_btn)

        elif kind == "shrine":
            for ch in offer.get("choices", []):
                cid = ch["choice_id"]
                btn = QPushButton(f"{ch['label']}\n{ch['description']}")
                cost = ch.get("cost", {})
                can_pay = (
                    st.resources.gold + 1e-6 >= cost.get("gold", 0)
                    and st.resources.grit + 1e-6 >= cost.get("grit", 0)
                    and st.resources.insight + 1e-6 >= cost.get("insight", 0)
                    and st.resources.salvage + 1e-6 >= cost.get("salvage", 0)
                )
                btn.setEnabled(can_pay)
                btn.setObjectName("primaryBtn")
                btn.clicked.connect(lambda _c=False, c=cid: self._on_node_action(c))
                self._decision_layout.addWidget(btn)

        elif kind == "convoy":
            for crate in offer.get("crates", []):
                cid = crate["crate_id"]
                btn = QPushButton(f"{crate['label']}\n{crate['description']}")
                btn.setObjectName("primaryBtn")
                btn.clicked.connect(lambda _c=False, c=cid: self._on_node_action(c))
                self._decision_layout.addWidget(btn)

        elif kind == "boss_siege":
            cont_btn = QPushButton("Save Siege Progress & Continue →")
            cont_btn.setObjectName("primaryBtn")
            cont_btn.clicked.connect(lambda _c=False: self._on_node_action("continue"))
            self._decision_layout.addWidget(cont_btn)

        self._decision_layout.addStretch(1)

    def _render_citadel_tab(self) -> None:
        _clear_layout(self._citadel_layout)
        st = self._state
        cit = st.citadel

        # Section 1: Hero Party & Guild Roster
        hdr1 = QLabel(f"Expedition Party ({len(cit.active_party)}/3 Active Heroes)")
        hdr1.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F;")
        self._citadel_layout.addWidget(hdr1)

        party_grid = QGridLayout()
        party_grid.setSpacing(8)
        for idx, (cid, cdef) in enumerate(GUILD_CLASSES.items()):
            card = QFrame()
            card.setProperty("class", "cardBox")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            unlocked = cid in cit.unlocked_classes
            active = cid in cit.active_party
            rank = cit.class_ranks.get(cid, 1)

            name_txt = f"{cdef.name}  (Rank {rank})" if unlocked else f"🔒 {cdef.name}"
            nl = QLabel(name_txt)
            nl.setStyleSheet(f"font-weight: 700; color: {'#6BBF7A' if active else '#E2E8F0'};")
            cl.addWidget(nl)

            dl = QLabel(f"{cdef.role} — {cdef.description}")
            dl.setWordWrap(True)
            dl.setStyleSheet("color: #94A3B8; font-size: 11px;")
            cl.addWidget(dl)

            btn_row = QHBoxLayout()
            if not unlocked:
                ub = QPushButton(f"Recruit ({cdef.unlock_gold}G, {cdef.unlock_insight}I)")
                ub.setEnabled(
                    st.resources.gold + 1e-6 >= cdef.unlock_gold
                    and st.resources.insight + 1e-6 >= cdef.unlock_insight
                )
                ub.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(unlock_guild_class, k))
                btn_row.addWidget(ub)
            else:
                tb = QPushButton("Bench" if active else "Add to Party")
                tb.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(toggle_party_member, k))
                btn_row.addWidget(tb)

                pb = QPushButton(f"Promote → R{rank + 1}")
                pb.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(promote_guild_class, k))
                btn_row.addWidget(pb)
            cl.addLayout(btn_row)
            party_grid.addWidget(card, idx // 3, idx % 3)

        self._citadel_layout.addLayout(party_grid)

        # Section 2: 6 Upgradeable Citadel Districts
        hdr2 = QLabel("Citadel Districts (Permanent Multi-Year Upgrades)")
        hdr2.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F; margin-top: 6px;")
        self._citadel_layout.addWidget(hdr2)

        dist_grid = QGridLayout()
        dist_grid.setSpacing(8)
        for idx, (did, ddef) in enumerate(CITADEL_DISTRICTS.items()):
            card = QFrame()
            card.setProperty("class", "cardBox")
            dl = QVBoxLayout(card)
            dl.setContentsMargins(10, 8, 10, 8)
            lvl = cit.districts.get(did, 1)
            cost_dict = district_upgrade_cost(did, lvl)
            cost_str = ", ".join(f"{int(v)} {k.title()}" for k, v in cost_dict.items())

            t = QLabel(f"{ddef.name}  —  Lv {lvl}/{ddef.max_level}")
            t.setStyleSheet("font-weight: 700; color: #E2E8F0;")
            dl.addWidget(t)

            eff = QLabel(f"{ddef.effect_summary}\n{ddef.subtitle}")
            eff.setWordWrap(True)
            eff.setStyleSheet("color: #94A3B8; font-size: 11px;")
            dl.addWidget(eff)

            up_btn = QPushButton("Max Level" if lvl >= ddef.max_level else f"Upgrade ({cost_str})")
            can_pay = lvl < ddef.max_level and all(
                getattr(st.resources, rk, 0.0) + 1e-6 >= rv for rk, rv in cost_dict.items()
            )
            up_btn.setEnabled(can_pay)
            up_btn.clicked.connect(lambda _c=False, k=did: self._handle_citadel(upgrade_district, k))
            dl.addWidget(up_btn)
            dist_grid.addWidget(card, idx // 3, idx % 3)

        self._citadel_layout.addLayout(dist_grid)

        # Section 3: Great Wonders (Multi-Thousand-Card Salvage Mega-Projects)
        hdr3 = QLabel("Great Wonders (Multi-Month Salvage Projects)")
        hdr3.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F; margin-top: 6px;")
        self._citadel_layout.addWidget(hdr3)

        for wdef in GREAT_WONDERS:
            card = QFrame()
            card.setProperty("class", "cardBox")
            wl = QVBoxLayout(card)
            wl.setContentsMargins(10, 8, 10, 8)
            prog = cit.wonders_progress.get(wdef.wonder_id, 0)
            done = wdef.wonder_id in cit.completed_wonders

            top = QHBoxLayout()
            wt = QLabel(f"{'★ ' if done else ''}{wdef.name}")
            wt.setStyleSheet(f"font-weight: 700; color: {'#F6C85F' if done else '#E2E8F0'};")
            top.addWidget(wt, 1)
            wp = QLabel(wdef.passive_summary)
            wp.setStyleSheet("color: #6BBF7A; font-size: 11px;")
            top.addWidget(wp)
            wl.addLayout(top)

            bar = QProgressBar()
            bar.setMaximum(wdef.total_salvage_required)
            bar.setValue(min(wdef.total_salvage_required, prog))
            bar.setFormat(f"{prog:,} / {wdef.total_salvage_required:,} Salvage")
            wl.addWidget(bar)

            if not done:
                brow = QHBoxLayout()
                b100 = QPushButton("Invest +100 Salvage")
                b100.setEnabled(st.resources.salvage >= 1.0)
                b100.clicked.connect(
                    lambda _c=False, wid=wdef.wonder_id: self._handle_wonder(wid, 100)
                )
                bmax = QPushButton("Invest All Salvage")
                bmax.setEnabled(st.resources.salvage >= 1.0)
                bmax.clicked.connect(
                    lambda _c=False, wid=wdef.wonder_id: self._handle_wonder(wid, 999999)
                )
                brow.addWidget(b100)
                brow.addWidget(bmax)
                brow.addStretch(1)
                wl.addLayout(brow)

            self._citadel_layout.addWidget(card)

        self._citadel_layout.addStretch(1)

    def _handle_citadel(self, fn: Callable[[CampaignState, str], tuple[bool, str]], key: str) -> None:
        _, msg = fn(self._state, key)
        self._persist_and_refresh(msg)

    def _handle_wonder(self, wonder_id: str, amount: int) -> None:
        _, msg = contribute_to_wonder(self._state, wonder_id, max_salvage=amount)
        self._persist_and_refresh(msg)

    def _render_atlas_tab(self) -> None:
        _clear_layout(self._atlas_layout)
        st = self._state
        cit = st.citadel

        # Ancient Foundation Card (120k Legacy Import)
        legacy_card = QFrame()
        legacy_card.setProperty("class", "cardBox")
        ll = QVBoxLayout(legacy_card)
        ll.setContentsMargins(14, 10, 14, 10)
        lt = QLabel(
            f"🏛 Ancient Foundation — Tier {cit.legacy_foundation_tier}: {cit.legacy_foundation_title}"
        )
        lt.setStyleSheet("font-size: 15px; font-weight: 700; color: #F6C85F;")
        ll.addWidget(lt)
        ld = QLabel(
            f"Historical Anki Reviews Imported: {cit.legacy_reviews:,}  •  "
            f"Campaign Reviews Tracked: {st.total_cards_reviewed:,}  •  "
            f"Backlog Overdue Cleared: {st.total_overdue_cleared:,}  •  "
            f"Turns Resolved: {st.total_turns_resolved:,}"
        )
        ld.setWordWrap(True)
        ld.setStyleSheet("color: #CBD5E1; font-size: 12px;")
        ll.addWidget(ld)
        self._atlas_layout.addWidget(legacy_card)

        # Current Continent Progress
        if st.continent is not None:
            c = st.continent
            curr = QFrame()
            curr.setProperty("class", "cardBox")
            cl = QVBoxLayout(curr)
            cl.setContentsMargins(14, 10, 14, 10)
            ct = QLabel(f"Active Expedition: Continent {c.number} — {c.name} (Ascension {c.ascension})")
            ct.setStyleSheet("font-size: 14px; font-weight: 700; color: #56D4E0;")
            cl.addWidget(ct)
            cd = QLabel(
                f"Region {c.region_index + 1} of {c.total_regions}  •  "
                f"Cards in Continent: {c.cards_in_continent:,}  •  "
                f"Overdue Reclaimed: {c.overdue_in_continent:,}  •  "
                f"Turns Spent: {c.turns_in_continent}"
            )
            cd.setStyleSheet("color: #CBD5E1; font-size: 12px;")
            cl.addWidget(cd)
            self._atlas_layout.addWidget(curr)

        # Completed Continent Monuments
        mh = QLabel(f"Reclaimed Continent Monuments ({len(st.monuments)})")
        mh.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F;")
        self._atlas_layout.addWidget(mh)

        if not st.monuments:
            empty = QLabel(
                "Defeat all 5 Region Bosses on your current Continent to erect your first permanent Monument and launch Continent II!"
            )
            empty.setWordWrap(True)
            empty.setStyleSheet("color: #94A3B8; font-size: 12px;")
            self._atlas_layout.addWidget(empty)
        else:
            for mon in reversed(st.monuments):
                mc = QFrame()
                mc.setProperty("class", "cardBox")
                ml = QVBoxLayout(mc)
                ml.setContentsMargins(12, 8, 12, 8)
                mt = QLabel(f"🏛 {mon.monument_name}  (Continent {mon.continent_number}: {mon.continent_name})")
                mt.setStyleSheet("font-weight: 700; color: #F6C85F;")
                ml.addWidget(mt)
                md = QLabel(
                    f"Completed {_format_ts(mon.completed_ts)}  •  {mon.cards_reviewed:,} cards  •  "
                    f"{mon.overdue_cleared:,} overdue reclaimed  •  {mon.passive_summary}"
                )
                md.setWordWrap(True)
                md.setStyleSheet("color: #CBD5E1; font-size: 11px;")
                ml.addWidget(md)
                self._atlas_layout.addWidget(mc)

        self._atlas_layout.addStretch(1)

    def _render_chronicle_tab(self) -> None:
        _clear_layout(self._chronicle_layout)
        st = self._state

        top = QHBoxLayout()
        rate = (
            (st.total_comets_triggered / st.total_cards_reviewed) * 100.0
            if st.total_cards_reviewed > 0
            else 0.0
        )
        ch_hdr = QLabel(
            f"≤ 1% Comet Encounter Bestiary  ({st.total_comets_triggered} encounters • {rate:.2f}% lifetime rate)"
        )
        ch_hdr.setStyleSheet("font-size: 14px; font-weight: 700; color: #F6C85F;")
        top.addWidget(ch_hdr, 1)

        backup_btn = QPushButton("Export Save Backup (JSON)")
        backup_btn.clicked.connect(self._on_export_backup)
        top.addWidget(backup_btn)
        self._chronicle_layout.addLayout(top)

        entries = self._storage.list_chronicle_entries(limit=80)
        if not entries:
            empty = QLabel(
                "No Comet Encounters logged yet. Only the rarest ~1% of cards (Dread Nemeses, deep overdue Timeworn Titans, "
                "and multi-year Ancient Relics) trigger an entrance crest and appear here across years."
            )
            empty.setWordWrap(True)
            empty.setStyleSheet("color: #94A3B8; font-size: 12px;")
            self._chronicle_layout.addWidget(empty)
        else:
            for e in entries:
                card = QFrame()
                card.setProperty("class", "cardBox")
                el = QVBoxLayout(card)
                el.setContentsMargins(10, 7, 10, 7)
                accent = {
                    "dread_nemesis": "#E06C75",
                    "timeworn_titan": "#E5A54B",
                    "ancient_relic": "#F6C85F",
                }.get(e["archetype"], "#CBD5E1")
                t = QLabel(f"{e['title']}  (Card #{e['card_id']} • Seen {e['encounter_count']}×)")
                t.setStyleSheet(f"font-weight: 700; color: {accent};")
                el.addWidget(t)
                details = QLabel(
                    f"Deck: {e['deck_name'] or 'Unknown'}  •  Peak D: {e['peak_difficulty']:.1f}  •  "
                    f"Peak Overdue: {e['peak_overdue_days']}d  •  Peak Interval: {e['peak_ivl_days']}d  •  "
                    f"First: {_format_ts(e['first_seen_ts'])}  •  Last: {_format_ts(e['last_seen_ts'])}"
                )
                details.setWordWrap(True)
                details.setStyleSheet("color: #CBD5E1; font-size: 11px;")
                el.addWidget(details)
                self._chronicle_layout.addWidget(card)

        hist_hdr = QLabel("Recent Expedition Turn Log")
        hist_hdr.setStyleSheet("font-size: 13px; font-weight: 700; color: #56D4E0; margin-top: 8px;")
        self._chronicle_layout.addWidget(hist_hdr)

        history = self._storage.list_turn_history(limit=25)
        if not history:
            nh = QLabel("Complete your first Campfire turn to start your Campaign Log.")
            nh.setStyleSheet("color: #64748B; font-size: 11px;")
            self._chronicle_layout.addWidget(nh)
        else:
            for h in history:
                hl = QLabel(
                    f"[{_format_ts(h['resolved_ts'])}] C{h['continent_num']} · {h['region_name']} — {h['summary']}"
                )
                hl.setWordWrap(True)
                hl.setStyleSheet("color: #CBD5E1; font-size: 11px;")
                self._chronicle_layout.addWidget(hl)

        self._chronicle_layout.addStretch(1)
