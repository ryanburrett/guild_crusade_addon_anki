"""Fullscreen Forged-Slate scenic encounter views for Forgotten Cavern & Abandoned Town POIs."""

from __future__ import annotations

from typing import Any, Callable, Optional

from aqt.qt import (
    QColor,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLinearGradient,
    QPainter,
    QPointF,
    QPushButton,
    QRectF,
    Qt,
    QVBoxLayout,
    QWidget,
)

from ...engine.content import (
    GUILD_CLASSES,
    MAX_ACTIVE_REGION_BLESSINGS,
    RARITY_COLORS,
    REGION_BLESSINGS,
    build_rich_tooltip_html,
    compute_hero_combat_stats,
)
from ...engine.models import CampaignState
from ..assets import load_pixmap


class _PoiScenicFrame(QFrame):
    """Pure QPainter widescreen scenic backdrop with subtle obsidian vignette for POI encounters."""

    def __init__(self, scene_key: str, accent_hex: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._scene_key = scene_key
        self._accent_hex = accent_hex
        self.setObjectName("poiScenicFrame")
        self.setStyleSheet("QFrame#poiScenicFrame { background: #0E131F; border: none; }")

    def paintEvent(self, event: object) -> None:
        w, h = max(1, self.width()), max(1, self.height())
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            bg = load_pixmap("scenes", self._scene_key, w, h)
            if not bg.isNull():
                painter.drawPixmap(0, 0, bg)
            else:
                painter.fillRect(0, 0, w, h, QColor("#0E131F"))

            # Soft top/bottom Forged-Slate vignette so cards & header text pop cleanly
            vg = QLinearGradient(QPointF(0.0, 0.0), QPointF(0.0, float(h)))
            vg.setColorAt(0.0, QColor(9, 13, 22, 205))
            vg.setColorAt(0.32, QColor(9, 13, 22, 92))
            vg.setColorAt(0.72, QColor(9, 13, 22, 138))
            vg.setColorAt(1.0, QColor(9, 13, 22, 225))
            painter.fillRect(QRectF(0.0, 0.0, float(w), float(h)), vg)
        finally:
            painter.end()


def _pill(text: str, fg: str, bg: str = "#121824", bdr: str = "#2A354D") -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color: {fg}; background: {bg}; border: 1px solid {bdr}; "
        "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 800;"
    )
    return lbl


def _build_squad_hp_strip(state: CampaignState) -> QFrame:
    bar = QFrame()
    bar.setStyleSheet(
        "QFrame { background: rgba(12, 17, 28, 220); border: 1px solid #2A354D; border-radius: 9px; }"
    )
    lay = QHBoxLayout(bar)
    lay.setContentsMargins(12, 6, 12, 6)
    lay.setSpacing(10)
    lbl = QLabel("♥ SQUAD VITALITY")
    lbl.setStyleSheet("color: #94A3B8; font-size: 9.5px; font-weight: 800; border: none; background: transparent;")
    lay.addWidget(lbl)

    cont = state.continent
    for cid in state.citadel.active_party[:3]:
        cdef = GUILD_CLASSES.get(cid)
        if cdef is None:
            continue
        mhp = max(1, int(compute_hero_combat_stats(state, cid)["max_hp"]))
        chp = int(cont.hero_hp.get(cid, mhp)) if cont is not None else mhp
        pct = int(round((chp / float(mhp)) * 100))
        col = "#6BBF7A" if pct > 55 else ("#F6C85F" if pct > 25 else "#E06C75")
        chip = _pill(f"{cdef.name.split()[-1]}  {chp}/{mhp} ({pct}%)", col, "#101622", col)
        lay.addWidget(chip)
    lay.addStretch(1)
    return bar


def build_poi_fullscreen_widget(
    state: CampaignState,
    offer: dict[str, Any],
    on_action: Callable[[str], None],
    on_blessing_choice: Optional[Callable[[str, str], None]] = None,
) -> QWidget:
    """Build a Forged-Slate scenic fullscreen view for `cavern` or `ruins` offers."""
    kind = str(offer.get("kind", "cavern"))
    is_cavern = kind == "cavern"
    scene_key = "cavern_delve" if is_cavern else "abandoned_town"
    accent = "#56D4E0" if is_cavern else "#E5C07B"
    eyebrow_txt = "◈ SUBTERRANEAN DELVE  •  FORGOTTEN CAVERN" if is_cavern else "🏛 FRONTIER EXPLORATION  •  ABANDONED TOWN"

    outer = _PoiScenicFrame(scene_key, accent)
    root = QVBoxLayout(outer)
    root.setContentsMargins(20, 16, 20, 16)
    root.setSpacing(12)

    # 1. Header Banner + Live Wallet
    hdr = QFrame()
    hdr.setStyleSheet(
        f"QFrame {{ background: rgba(14, 19, 31, 228); border: 1.5px solid {accent}; border-radius: 11px; }}"
    )
    hl = QHBoxLayout(hdr)
    hl.setContentsMargins(16, 10, 16, 10)
    hl.setSpacing(12)

    tcol = QVBoxLayout()
    tcol.setSpacing(2)
    eb = QLabel(eyebrow_txt)
    eb.setStyleSheet(f"font-size: 9.5px; font-weight: 900; color: {accent}; letter-spacing: 1px; border: none; background: transparent;")
    tl = QLabel(str(offer.get("title", "Frontier Discovery")))
    tl.setStyleSheet("font-size: 17px; font-weight: 900; color: #F8FAFC; border: none; background: transparent;")
    sl = QLabel(str(offer.get("subtitle", "")))
    sl.setWordWrap(True)
    sl.setStyleSheet("font-size: 11.5px; color: #CBD5E1; border: none; background: transparent;")
    tcol.addWidget(eb)
    tcol.addWidget(tl)
    tcol.addWidget(sl)
    hl.addLayout(tcol, 1)

    wallet = QHBoxLayout()
    wallet.setSpacing(6)
    wallet.addWidget(_pill(f"🪙 {int(state.resources.gold):,} Gold", "#F6C85F", "#2D2414", "#6B5424"))
    wallet.addWidget(_pill(f"🔥 {int(state.resources.grit):,} Grit", "#E06C75"))
    wallet.addWidget(_pill(f"✦ {int(state.resources.insight):,} Insight", "#56D4E0"))
    wallet.addWidget(_pill(f"◈ {int(state.resources.salvage):,} Salvage", "#C084FC"))
    hl.addLayout(wallet)
    root.addWidget(hdr)

    # Optional Ultra-Mythic Heirloom discovery ribbon
    heirloom = offer.get("heirloom_found")
    if isinstance(heirloom, dict) and heirloom.get("title"):
        hb = QFrame()
        hb.setStyleSheet(
            "QFrame { background: rgba(42, 22, 62, 232); border: 1.5px solid #C084FC; border-radius: 9px; }"
        )
        hbl = QHBoxLayout(hb)
        hbl.setContentsMargins(14, 7, 14, 7)
        h_lbl = QLabel(f"★ ULTRA-MYTHIC FIND: {heirloom['title']} — {heirloom.get('detail', '')}")
        h_lbl.setWordWrap(True)
        h_lbl.setStyleSheet("color: #F3E8FF; font-size: 11.5px; font-weight: 800; border: none; background: transparent;")
        hbl.addWidget(h_lbl)
        root.addWidget(hb)

    root.addStretch(1)

    # 2. Choice Cards Row
    cards_row = QHBoxLayout()
    cards_row.setSpacing(18 if is_cavern else 14)
    cards_row.addStretch(1)
    all_btns: list[QPushButton] = []

    def _fire(act_id: str) -> None:
        for b in all_btns:
            b.setEnabled(False)
        on_action(act_id)

    if is_cavern:
        exc = offer.get("excavate_payload") or {}
        exc_tags = [str(t) for t in exc.get("stat_tags", [])]
        is_rich = bool(exc.get("is_rich_haul", False))
        exc_bdr = "#D4A853" if is_rich else "#56D4E0"

        cards_spec = [
            (
                "cavern_excavate",
                "⛏ SAFE VEIN EXCAVATION",
                "Excavate Crystal Seam",
                "caravan",
                "salvage_wagon",
                exc_bdr,
                exc_tags,
                "Harvest rich Salvage and Gold from the outer crystal seam with a guaranteed tactical bonus (zero combat risk).",
                "Excavate Seam (Safe)",
                False,
            ),
            (
                "cavern_deep_delve",
                "⚔ HIGH-RISK DELVE • RARE+ CHASE",
                "Descend into Deep Chasm",
                "emblems",
                "node_cavern",
                "#FF5A67",
                [str(t) for t in offer.get("deep_delve_tags", [])],
                "Face a subterranean ambush (Bone Colossus, Sapper Breaker & Shadow Wraith) to claim 2 Rare+ Relic choices & elevated Pity!",
                "Descend && Fight Ambush",
                True,
            ),
        ]
        for act_id, cat_lbl, title_txt, art_cat, art_key, col, tags, desc, btn_txt, is_primary in cards_spec:
            card = QFrame()
            card.setFixedWidth(330)
            card.setStyleSheet(
                f"QFrame {{ background: rgba(16, 22, 36, 226); border: 1.6px solid {col}; border-radius: 12px; }}"
            )
            card.setToolTip(
                build_rich_tooltip_html(
                    title_txt,
                    subtitle=cat_lbl,
                    bullets=[(t, "") for t in tags],
                    description=desc,
                    accent_hex=col,
                )
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 13, 16, 13)
            cl.setSpacing(8)
            cl.addWidget(_pill(cat_lbl, col), alignment=Qt.AlignmentFlag.AlignCenter)

            art = QLabel()
            art.setStyleSheet("border: none; background: transparent;")
            art.setPixmap(load_pixmap(art_cat, art_key, 72, 72, border_radius=10, border_hex=col))
            cl.addWidget(art, alignment=Qt.AlignmentFlag.AlignCenter)

            nm = QLabel(title_txt)
            nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            nm.setStyleSheet(f"font-size: 14.5px; font-weight: 900; color: {col}; border: none; background: transparent;")
            cl.addWidget(nm)

            trow = QHBoxLayout()
            trow.setSpacing(5)
            trow.addStretch(1)
            for t_txt in tags[:3]:
                trow.addWidget(_pill(t_txt, "#E2E8F0", "#111622", "#2E3A52"))
            trow.addStretch(1)
            cl.addLayout(trow)

            dl = QLabel(desc)
            dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dl.setWordWrap(True)
            dl.setStyleSheet("font-size: 10.5px; color: #CBD5E1; border: none; background: transparent;")
            cl.addWidget(dl)
            cl.addStretch(1)

            btn = QPushButton(btn_txt)
            btn.setObjectName("primaryBtn" if is_primary else "shopBuyBtn")
            btn.setMinimumHeight(38)
            btn.clicked.connect(lambda _c=False, a=act_id: _fire(a))
            cl.addWidget(btn)
            all_btns.append(btn)
            cards_row.addWidget(card)
    else:
        # Abandoned Town — 3 Scavengeable Districts
        cont = state.continent
        districts = list(offer.get("districts") or [])
        dist_art = {
            "ruins_armory": ("items", "relic_tempering_kit", "⚔ RUINED ARMORY"),
            "ruins_apothecary": ("items", "triage_field_kit", "♥ OVERGROWN APOTHECARY"),
            "ruins_vault": ("items", "war_chest", "🪙 MAYOR'S VAULT"),
        }
        for d in districts:
            did = str(d.get("district_id", ""))
            rar = str(d.get("rarity", "common"))
            col = RARITY_COLORS.get(rar, "#E5C07B") if rar != "fixed" else ("#D4A853" if d.get("is_rich_haul") else "#64748B")
            art_cat, art_key, cat_lbl = dist_art.get(did, ("emblems", "node_ruins", "🏛 DISTRICT"))
            if did == "ruins_armory" and d.get("grants_rare_crate"):
                art_cat, art_key = "items", "sealed_relic_crate"
            elif did == "ruins_apothecary" and d.get("blessing_id"):
                art_cat, art_key = "blessings", str(d["blessing_id"])
            elif did == "ruins_vault" and d.get("grants_banish"):
                art_cat, art_key = "items", "wheel_banish_seal"

            tags = [str(t) for t in d.get("stat_tags", [])]
            desc = str(d.get("description", ""))
            title_txt = str(d.get("label", did))

            card = QFrame()
            card.setFixedWidth(265)
            card.setStyleSheet(
                f"QFrame {{ background: rgba(16, 22, 36, 226); border: 1.6px solid {col}; border-radius: 12px; }}"
            )
            card.setToolTip(
                build_rich_tooltip_html(
                    title_txt,
                    subtitle=cat_lbl,
                    bullets=[(t, "") for t in tags],
                    description=desc,
                    accent_hex=col,
                )
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(13, 11, 13, 11)
            cl.setSpacing(7)
            cl.addWidget(_pill(cat_lbl, col), alignment=Qt.AlignmentFlag.AlignCenter)

            art = QLabel()
            art.setStyleSheet("border: none; background: transparent;")
            art.setPixmap(load_pixmap(art_cat, art_key, 66, 66, border_radius=10, border_hex=col))
            cl.addWidget(art, alignment=Qt.AlignmentFlag.AlignCenter)

            nm = QLabel(title_txt)
            nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            nm.setStyleSheet(f"font-size: 13.5px; font-weight: 900; color: {col}; border: none; background: transparent;")
            cl.addWidget(nm)

            for t_txt in tags[:3]:
                cl.addWidget(_pill(t_txt, "#E2E8F0", "#111622", "#2E3A52"), alignment=Qt.AlignmentFlag.AlignCenter)

            dl = QLabel(desc)
            dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dl.setWordWrap(True)
            dl.setStyleSheet("font-size: 10px; color: #CBD5E1; border: none; background: transparent;")
            cl.addWidget(dl)
            cl.addStretch(1)

            bid = str(d.get("blessing_id") or "")
            needs_swap = (
                did == "ruins_apothecary"
                and bool(bid)
                and cont is not None
                and len(cont.active_region_blessings) >= MAX_ACTIVE_REGION_BLESSINGS
                and bid not in cont.active_region_blessings
                and on_blessing_choice is not None
            )
            btn_lbl = "Swap Blessing && Heal" if needs_swap else f"Scavenge {title_txt.split()[-1]}"
            btn = QPushButton(btn_lbl)
            btn.setObjectName("primaryBtn" if rar == "rare" else "shopBuyBtn")
            btn.setMinimumHeight(36)
            if needs_swap and on_blessing_choice is not None:
                btn.clicked.connect(lambda _c=False, a=did, b_id=bid: on_blessing_choice(a, b_id))
            else:
                btn.clicked.connect(lambda _c=False, a=did: _fire(a))
            cl.addWidget(btn)
            all_btns.append(btn)
            cards_row.addWidget(card)

    cards_row.addStretch(1)
    root.addLayout(cards_row)
    root.addStretch(1)

    # 3. Live Squad Vitality Dock at bottom
    root.addWidget(_build_squad_hp_strip(state))
    return outer
