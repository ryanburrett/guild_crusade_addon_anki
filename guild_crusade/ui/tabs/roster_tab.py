"""Hall of Heroes roster tab: Hero character sheet (stat strip + equipment slots).

Extracted from ``campfire_dialog.py``. Pulls every stat from ``engine.stats``.
"""

from __future__ import annotations

from typing import Any

from aqt.qt import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ...engine.content import GUILD_CLASSES, HERO_MAX_RANK, hero_promotion_cost
from ...engine.stats import compute_hero_stats
from ...engine.world import promote_guild_class, unlock_guild_class
from ..assets import load_pixmap


_ROW_TIPS: dict[str, str] = {
    "Max Vitality (HP)": "max_hp",
    "Attack (ATK)": "atk",
    "Armor (DEF)": "defense",
    "Crit Chance": "crit",
    "Dodge Chance": "dodge",
    "Skill Power": "skill_power_mult",
}
_PCT_STATS = {"crit", "dodge", "skill_power_mult"}
_STAT_TITLES = {
    "max_hp": "Max Vitality",
    "atk": "Attack",
    "defense": "Armor",
    "crit": "Crit Chance",
    "dodge": "Dodge Chance",
    "skill_power_mult": "Skill Power",
}


def _fmt(stat: str, v: float, signed: bool = False) -> str:
    sign = "+" if signed and v >= 0 else ""
    if stat in _PCT_STATS:
        return f"{sign}{v * 100:.1f}%"
    return f"{sign}{int(round(v))}"


def breakdown_tooltip_html(bd: Any, stat: str) -> str:
    """Itemized per-source tooltip; every line sums to the displayed (combat) value."""
    rows = "".join(
        f"<tr><td>{label}</td><td align='right'>&nbsp;&nbsp;<b>{_fmt(stat, v, signed=(label != 'Class Base'))}</b></td></tr>"
        for label, v in bd.source_lines(stat)
        if "Tonic" not in label
    )
    tonic = bd.sources.get(stat, {}).get("tonics", 0.0)
    tonic_html = (
        f"<tr><td colspan='2'><i>Next battle: {_fmt(stat, tonic, signed=True)} from War Tonics</i></td></tr>"
        if abs(tonic) > 1e-9 else ""
    )
    return (
        f"<b>{_STAT_TITLES.get(stat, stat)}: {_fmt(stat, bd.final[stat])}</b>"
        f"<table>{rows}{tonic_html}</table>"
    )


def build_equipment_slots(bd: Any) -> QFrame:
    """Weapon / Armor / Helm slot strip. Armor & Helm arrive with Permanent Hero Gear (Phase 6)."""
    box = QFrame()
    box.setProperty("class", "gameCard")
    lay = QHBoxLayout(box)
    lay.setContentsMargins(10, 8, 10, 8)
    lay.setSpacing(8)
    cdef = GUILD_CLASSES[bd.class_id]
    specs = (
        ("weapon", "Weapon / Wand", "\u2694"),
        ("armor", "Chest / Armor", "\U0001F6E1"),
        ("helm", "Helm", "\u26D1"),
    )
    for slot, title, icon in specs:
        item = bd.loadout.get(slot)
        cell = QFrame()
        cl = QVBoxLayout(cell)
        cl.setContentsMargins(8, 6, 8, 6)
        cl.setSpacing(2)
        t = QLabel(f"{icon} {title}")
        t.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8; border: none; background: transparent;")
        n = QLabel(item or "Empty")
        n.setWordWrap(True)
        if item:
            cell.setStyleSheet("QFrame { background: #261213; border: 1px solid #FF5A36; border-radius: 8px; }")
            n.setStyleSheet("font-size: 11px; font-weight: 800; color: #FFE4D6; border: none; background: transparent;")
            n.setToolTip(f"{item} \u2014 {cdef.mythic_weapon_desc}")
        else:
            cell.setStyleSheet("QFrame { background: #0F172A; border: 1px dashed #334155; border-radius: 8px; }")
            n.setStyleSheet("font-size: 11px; color: #64748B; border: none; background: transparent;")
            if slot == "weapon":
                n.setToolTip(f"Locked: {cdef.mythic_weapon_name} (ultra-rare world discovery)")
            else:
                n.setToolTip("Permanent Hero Gear is coming in a later update.")
        cl.addWidget(t)
        cl.addWidget(n)
        lay.addWidget(cell, 1)
    return box


def render_hero_inspector(self) -> None:
    """Render the selected Hero character sheet into ``self._citadel_inspector_layout``."""
    from ..campfire_dialog import _ParticleAuraFrame, _build_material_cost_panel

    st = self._state
    cit = st.citadel
    cid = self._selected_hero_id if self._selected_hero_id in GUILD_CLASSES else "vanguard"
    cdef = GUILD_CLASSES[cid]
    unlocked = cid in cit.unlocked_classes
    active = cid in cit.active_party
    rank = cit.class_ranks.get(cid, 1)
    cur_bd = compute_hero_stats(st, cid, rank_override=rank)
    cur = cur_bd.final
    nxt = compute_hero_stats(st, cid, rank_override=min(HERO_MAX_RANK, rank + 1)).final

    # Hero Banner
    top = QHBoxLayout()
    port = QLabel()
    port.setPixmap(load_pixmap("heroes", cid, 82, 82, border_radius=10, border_hex="#F6C85F" if active else "#56D4E0"))
    top.addWidget(port)
    hc = QVBoxLayout()
    hc.setSpacing(2)
    hl = QLabel(cdef.name)
    hl.setStyleSheet("font-size: 16px; font-weight: 800; color: #F6C85F;")
    sub = QLabel(f"{cdef.tier.title()} Class • {cdef.role}" + (f" • Rank {rank}/{HERO_MAX_RANK}" if unlocked else " • Locked"))
    sub.setStyleSheet("font-size: 11px; color: #CBD5E1; font-weight: 600;")
    desc = QLabel(cdef.description)
    desc.setWordWrap(True)
    desc.setStyleSheet("font-size: 11px; color: #94A3B8;")
    hc.addWidget(hl)
    hc.addWidget(sub)
    hc.addWidget(desc)
    top.addLayout(hc, 1)
    self._citadel_inspector_layout.addLayout(top)

    # Signature Skill & Ultra-Mythic Heirloom Box (Fiery Red-Orange particle aura when unlocked!)
    has_ultra_heirloom = bool(cur["awakened"] or cur["has_weapon"])
    sk_box: QFrame
    if has_ultra_heirloom:
        sk_box = _ParticleAuraFrame("ultra_mythic", active=True, radius=9)
        sk_box.setStyleSheet(
            "QFrame { background-color: #261213; border: 2px solid #FF5A36; border-radius: 9px; }"
        )
    else:
        sk_box = QFrame()
        sk_box.setProperty("class", "gameCard")
    sl = QVBoxLayout(sk_box)
    sl.setContentsMargins(10, 8, 10, 8)
    sl.setSpacing(4)
    stitle = QLabel(f"Signature Skill: {cur['skill_name']}" + ("  🔥 AWAKENED" if cur["awakened"] else ""))
    stitle.setStyleSheet(
        f"font-weight: 800; font-size: 12px; color: {'#FF8A4C' if cur['awakened'] else '#56D4E0'}; "
        "border: none; background: transparent;"
    )
    sdesc = QLabel(cur["skill_desc"])
    sdesc.setWordWrap(True)
    sdesc.setStyleSheet("font-size: 11px; color: #CBD5E1; border: none; background: transparent;")
    sl.addWidget(stitle)
    sl.addWidget(sdesc)

    if cur["has_weapon"]:
        w_lbl = QLabel(f"🔥 Ultra-Mythic Weapon: {cdef.mythic_weapon_name} — {cdef.mythic_weapon_desc}")
        w_lbl.setWordWrap(True)
        w_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #FFE4D6; border: none; background: transparent;")
    else:
        w_lbl = QLabel(f"🔒 Ultra-Mythic Weapon ({cdef.mythic_weapon_name}): Ultra-rare world discovery")
        w_lbl.setWordWrap(True)
        w_lbl.setStyleSheet("font-size: 10px; color: #64748B; border: none; background: transparent;")
    sl.addWidget(w_lbl)
    self._citadel_inspector_layout.addWidget(sk_box)
    self._citadel_inspector_layout.addWidget(build_equipment_slots(cur_bd))

    # Explicit Current -> Next Rank Stat Comparison Table!
    tbl_hdr = QLabel(
        f"Promotion Preview: Rank {rank} → Rank {rank + 1}" if (unlocked and rank < HERO_MAX_RANK) else "Combat & Campaign Stats"
    )
    tbl_hdr.setStyleSheet("font-size: 12px; font-weight: 800; color: #F6C85F; margin-top: 4px;")
    self._citadel_inspector_layout.addWidget(tbl_hdr)

    stat_box = QFrame()
    stat_box.setProperty("class", "gameCard")
    gl = QGridLayout(stat_box)
    gl.setContentsMargins(10, 8, 10, 8)
    gl.setSpacing(5)

    rows = [
        ("Max Vitality (HP)", f"{cur['max_hp']}", f"{nxt['max_hp']}", f"+{nxt['max_hp'] - cur['max_hp']}"),
        ("Attack (ATK)", f"{cur['atk']}", f"{nxt['atk']}", f"+{nxt['atk'] - cur['atk']}"),
        ("Armor (DEF)", f"{cur['defense']}", f"{nxt['defense']}", f"+{nxt['defense'] - cur['defense']}"),
        ("Crit Chance", f"{cur['crit']*100:.1f}%", f"{nxt['crit']*100:.1f}%", f"+{(nxt['crit']-cur['crit'])*100:.1f}%"),
        ("Dodge Chance", f"{cur['dodge']*100:.0f}%", f"{nxt['dodge']*100:.0f}%", "—"),
        ("Skill Power", f"{int(round(cur['skill_power_mult']*100))}%", f"{int(round(nxt['skill_power_mult']*100))}%", f"+{int(round((nxt['skill_power_mult']-cur['skill_power_mult'])*100))}%"),
        ("Anki Passive", f"{cur['passive_scale_pct']}%", f"{nxt['passive_scale_pct']}%", f"+{nxt['passive_scale_pct'] - cur['passive_scale_pct']}%"),
    ]
    for r_i, (name, cur_s, nxt_s, delta_s) in enumerate(rows):
        n_l = QLabel(name)
        n_l.setStyleSheet("font-size: 11px; color: #94A3B8; font-weight: 600;")
        tip = _ROW_TIPS.get(name)
        if tip is not None:
            html = breakdown_tooltip_html(cur_bd, tip)
            n_l.setToolTip(html)
        c_l = QLabel(cur_s)
        c_l.setStyleSheet("font-size: 11px; color: #F8FAFC; font-weight: 700;")
        if tip is not None:
            c_l.setToolTip(html)
        gl.addWidget(n_l, r_i, 0)
        gl.addWidget(c_l, r_i, 1)
        if unlocked and rank < HERO_MAX_RANK:
            arr = QLabel(f"→  {nxt_s}  ({delta_s})")
            arr.setStyleSheet("font-size: 11px; color: #6BBF7A; font-weight: 700;")
            gl.addWidget(arr, r_i, 2)
    self._citadel_inspector_layout.addWidget(stat_box)

    # Action Buttons with Clear Affordability Costs
    if not unlocked:
        cost_panel, can_rec = _build_material_cost_panel(
            st.resources,
            {"gold": cdef.unlock_gold, "insight": cdef.unlock_insight},
            title="RECRUIT COST",
            columns=2,
        )
        self._citadel_inspector_layout.addWidget(cost_panel)

        rec_btn = QPushButton(f"Recruit {cdef.name}")
        rec_btn.setObjectName("primaryBtn")
        rec_btn.setEnabled(can_rec)
        rec_btn.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(unlock_guild_class, k))
        self._citadel_inspector_layout.addWidget(rec_btn)
    else:
        if rank < HERO_MAX_RANK:
            rc = hero_promotion_cost(rank)
            cost_panel, can_pro = _build_material_cost_panel(
                st.resources,
                rc,
                title=f"PROMOTION COST (RANK {rank + 1})",
                columns=2,
            )
            self._citadel_inspector_layout.addWidget(cost_panel)

            pro_btn = QPushButton(f"⬆ Promote {cdef.name} to Rank {rank + 1}")
            pro_btn.setObjectName("primaryBtn")
            pro_btn.setEnabled(can_pro)
            pro_btn.clicked.connect(lambda _c=False, k=cid: self._handle_citadel(promote_guild_class, k))
            self._citadel_inspector_layout.addWidget(pro_btn)

        tog_btn = QPushButton("Move to Reserve (Bench)" if active else "⚔ Add to Active Squad")
        tog_btn.clicked.connect(lambda _c=False, k=cid: self._on_toggle_or_swap_party_member(k))
        self._citadel_inspector_layout.addWidget(tog_btn)

    self._citadel_inspector_layout.addStretch(1)
