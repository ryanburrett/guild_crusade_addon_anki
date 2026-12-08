"""Generate cohesive Dark Painted Fantasy Atlas SVG illustrations for Guild Crusade.

Every asset uses the unified Darkest Dungeon / Banner Saga palette (#141821 obsidian-slate,
#F6C85F warm lantern amber, bold dark ink contours, layered atmospheric gradients).
Raster painted assets (.webp/.jpg/.png) in guild_crusade/assets/ or user_files/art/
automatically take precedence over SVGs whenever present.
"""

from __future__ import annotations

from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "guild_crusade" / "assets"


def _write_svg(rel_path: str, content: str) -> None:
    target = ASSETS_DIR / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content.strip() + "\n", encoding="utf-8")


def _framed_icon_svg(body: str, glow_hex: str, bg_hex: str = "#161B26", accent_hex: str = "#F6C85F") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <defs>
    <radialGradient id="bg" cx="50%" cy="44%" r="62%">
      <stop offset="0%" stop-color="{glow_hex}" stop-opacity="0.34"/>
      <stop offset="58%" stop-color="{bg_hex}" stop-opacity="1"/>
      <stop offset="100%" stop-color="#0D1017" stop-opacity="1"/>
    </radialGradient>
    <radialGradient id="aura" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{accent_hex}" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="{accent_hex}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FFE69B"/>
      <stop offset="50%" stop-color="#D9A441"/>
      <stop offset="100%" stop-color="#8A6120"/>
    </linearGradient>
    <linearGradient id="iron" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#94A3B8"/>
      <stop offset="50%" stop-color="#475569"/>
      <stop offset="100%" stop-color="#1E293B"/>
    </linearGradient>
  </defs>
  <rect width="256" height="256" fill="url(#bg)"/>
  <circle cx="128" cy="128" r="102" fill="url(#aura)"/>
  <circle cx="128" cy="128" r="110" fill="none" stroke="{accent_hex}" stroke-opacity="0.24" stroke-width="2"/>
  {body}
  <rect x="4" y="4" width="248" height="248" rx="14" fill="none" stroke="#0B0E14" stroke-width="6"/>
</svg>"""


def generate_heroes() -> None:
    # 4 painted JPEGs already exist (vanguard, archivist, cartographer, alchemist).
    # Create cohesive inked dark-fantasy SVG portraits for sentinel + 3 Prestige classes.
    heroes = {
        "sentinel": (
            "#F6C85F",
            "#1B202C",
            """
            <path d="M52 256 C56 196 80 162 128 162 C176 162 200 196 204 256 Z" fill="#232B3A" stroke="#0B0E14" stroke-width="5"/>
            <path d="M76 164 L128 210 L180 164 L168 122 L88 122 Z" fill="#1A2230" stroke="#0B0E14" stroke-width="4"/>
            <path d="M84 134 C84 74 102 42 128 42 C154 42 172 74 172 134 L158 158 L98 158 Z" fill="#293244" stroke="#0B0E14" stroke-width="5"/>
            <ellipse cx="128" cy="108" rx="28" ry="30" fill="#121620"/>
            <path d="M108 106 L122 110 M134 110 L148 106" stroke="#FFE69B" stroke-width="3.5" stroke-linecap="round"/>
            <line x1="186" y1="36" x2="186" y2="252" stroke="url(#iron)" stroke-width="8"/>
            <polygon points="186,44 214,68 206,120 166,120 158,68" fill="#2A2216" stroke="url(#gold)" stroke-width="4"/>
            <ellipse cx="186" cy="90" rx="14" ry="20" fill="#FFE69B"/>
            <circle cx="186" cy="90" r="34" fill="#F6C85F" fill-opacity="0.22"/>
            """,
        ),
        "chronomancer": (
            "#56D4E0",
            "#181B30",
            """
            <circle cx="128" cy="112" r="76" fill="none" stroke="url(#gold)" stroke-width="3.5" stroke-dasharray="14 6"/>
            <circle cx="128" cy="112" r="58" fill="none" stroke="#56D4E0" stroke-width="2" stroke-opacity="0.7"/>
            <path d="M48 256 C56 188 86 156 128 156 C170 156 200 188 208 256 Z" fill="#1E2340" stroke="#0B0E14" stroke-width="5"/>
            <path d="M82 146 C84 70 104 42 128 42 C152 42 172 70 174 146 Z" fill="#252C52" stroke="#0B0E14" stroke-width="5"/>
            <ellipse cx="128" cy="106" rx="25" ry="28" fill="#111424"/>
            <circle cx="118" cy="104" r="4" fill="#56D4E0"/><circle cx="138" cy="104" r="4" fill="#56D4E0"/>
            <polygon points="178,136 218,136 198,176 218,216 178,216 198,176" fill="url(#gold)" fill-opacity="0.32" stroke="url(#gold)" stroke-width="4"/>
            <polygon points="187,146 209,146 198,169" fill="#56D4E0"/>
            <polygon points="188,208 208,208 198,192" fill="#F6C85F"/>
            """,
        ),
        "siegebreaker": (
            "#E06C75",
            "#24161A",
            """
            <path d="M36 256 C44 176 74 148 128 148 C182 148 212 176 220 256 Z" fill="#242730" stroke="#0B0E14" stroke-width="5"/>
            <path d="M46 178 L86 144 L96 196 L52 216 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M210 178 L170 144 L160 196 L204 216 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="94,70 128,46 162,70 156,144 128,158 100,144" fill="#2B303D" stroke="#0B0E14" stroke-width="5"/>
            <path d="M106 102 L124 108 L132 108 L150 102" stroke="#FF8A4C" stroke-width="5" stroke-linecap="round"/>
            <path d="M114 134 L128 126 L142 134" stroke="#E06C75" stroke-width="3" fill="none"/>
            <rect x="176" y="40" width="54" height="36" rx="5" fill="#1C1F26" stroke="#FF8A4C" stroke-width="3.5"/>
            <line x1="203" y1="76" x2="188" y2="244" stroke="#475569" stroke-width="9"/>
            <path d="M188 58 L218 58" stroke="#FFE69B" stroke-width="4"/>
            """,
        ),
        "astral_warden": (
            "#C084FC",
            "#1C172B",
            """
            <circle cx="128" cy="96" r="64" fill="none" stroke="#E9D5FF" stroke-width="2.5" stroke-opacity="0.7"/>
            <polygon points="128,18 134,42 158,48 134,54 128,78 122,54 98,48 122,42" fill="#FFE69B"/>
            <path d="M48 256 C56 184 82 154 128 154 C174 154 200 184 208 256 Z" fill="#2B2142" stroke="#0B0E14" stroke-width="5"/>
            <path d="M74 166 L128 214 L182 166" fill="none" stroke="url(#gold)" stroke-width="5"/>
            <polygon points="94,76 128,54 162,76 156,144 128,160 100,144" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <path d="M108 106 L148 106" stroke="#C084FC" stroke-width="5" stroke-linecap="round"/>
            <circle cx="62" cy="72" r="4" fill="#FFE69B"/><circle cx="196" cy="84" r="3.5" fill="#C084FC"/>
            <circle cx="184" cy="46" r="3" fill="#FFE69B"/>
            """,
        ),
    }
    for cid, (glow, bg, body) in heroes.items():
        _write_svg(f"heroes/{cid}.svg", _framed_icon_svg(body, glow, bg, glow))


def generate_bosses() -> None:
    # 4 painted JPEGs already exist (ashen_steppe, sunken_archives, ironreach_peaks, verdant_bastion).
    bosses = {
        "obsidian_spire": (
            "#B07CE8",
            "#1B1426",
            """
            <circle cx="128" cy="100" r="66" fill="#0B0912" stroke="#C084FC" stroke-width="5"/>
            <path d="M24 140 L92 108 L76 196 Z M232 140 L164 108 L180 196 Z" fill="#1F182D" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="92,72 128,42 164,72 154,162 128,182 102,162" fill="#222534" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="104,54 114,22 128,48 142,22 152,54" fill="url(#gold)" stroke="#0B0E14" stroke-width="3"/>
            <path d="M106 106 L124 112 M132 112 L150 106" stroke="#E9D5FF" stroke-width="5" stroke-linecap="round"/>
            <path d="M58 256 L86 174 L170 174 L198 256 Z" fill="#1B1E2B" stroke="#0B0E14" stroke-width="5"/>
            """,
        ),
        "amber_dunes": (
            "#E5C07B",
            "#261E14",
            """
            <polygon points="50,152 84,56 172,56 206,152 178,224 78,224" fill="url(#gold)" stroke="#0B0E14" stroke-width="5"/>
            <path d="M72 96 L184 96 M64 126 L192 126 M72 156 L184 156" stroke="#2D2212" stroke-width="6"/>
            <polygon points="94,76 162,76 154,174 128,196 102,174" fill="#3B2E1A" stroke="url(#gold)" stroke-width="4"/>
            <polygon points="128,36 142,64 114,64" fill="#FFE69B"/>
            <ellipse cx="114" cy="116" rx="9" ry="5" fill="#FFE69B"/>
            <ellipse cx="142" cy="116" rx="9" ry="5" fill="#FFE69B"/>
            <rect x="116" y="196" width="24" height="36" rx="4" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            """,
        ),
        "frostveil_tundra": (
            "#7EC8E3",
            "#14202C",
            """
            <polygon points="64,74 92,26 112,68 128,18 144,68 164,26 192,74 176,130 80,130" fill="#A5E3FA" stroke="#0B0E14" stroke-width="4"/>
            <path d="M44 256 L68 150 L188 150 L212 256 Z" fill="#2A4259" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="88,78 168,78 158,166 128,184 98,166" fill="#4E7899" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="104,114 122,120 104,126" fill="#E0F7FF"/>
            <polygon points="152,114 134,120 152,126" fill="#E0F7FF"/>
            <path d="M96 196 L128 228 L160 196" fill="none" stroke="#A5E3FA" stroke-width="5"/>
            """,
        ),
        "gilded_marsh": (
            "#C9B063",
            "#1B2016",
            """
            <path d="M42 256 C56 184 82 146 128 146 C174 146 200 184 214 256 Z" fill="#253022" stroke="#0B0E14" stroke-width="5"/>
            <path d="M88 166 C66 126 52 96 64 68 C80 56 96 74 98 104" fill="#32442D" stroke="#0B0E14" stroke-width="5"/>
            <path d="M168 166 C190 126 204 96 192 68 C176 56 160 74 158 104" fill="#32442D" stroke="#0B0E14" stroke-width="5"/>
            <path d="M106 166 C102 108 110 54 128 46 C146 54 154 108 150 166 Z" fill="#3C5236" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="112,50 120,28 128,44 136,28 144,50" fill="url(#gold)" stroke="#0B0E14" stroke-width="3"/>
            <circle cx="72" cy="84" r="4" fill="#FFE69B"/><circle cx="122" cy="84" r="5" fill="#FFE69B"/>
            <circle cx="134" cy="84" r="5" fill="#FFE69B"/><circle cx="184" cy="84" r="4" fill="#FFE69B"/>
            """,
        ),
    }
    for bid, (glow, bg, body) in bosses.items():
        _write_svg(f"bosses/{bid}.svg", _framed_icon_svg(body, glow, bg, glow))


def generate_biomes() -> None:
    # ashen_steppe.jpg is already a full painted 16:9 vista!
    specs = {
        "sunken_archives": ("#132028", "#1F3640", "#56B6C2", "ruins_water"),
        "ironreach_peaks": ("#161B22", "#26303D", "#94A3B8", "peaks"),
        "verdant_bastion": ("#131E18", "#1F3226", "#6BBF7A", "forest"),
        "obsidian_spire": ("#171324", "#281F3D", "#B07CE8", "spires"),
        "amber_dunes": ("#211A12", "#382A1A", "#E5C07B", "dunes"),
        "frostveil_tundra": ("#131D28", "#203347", "#7EC8E3", "glacier"),
        "gilded_marsh": ("#1A1E15", "#2B3020", "#C9B063", "marsh"),
    }
    for bid, (dark, mid, accent, motif) in specs.items():
        if motif == "ruins_water":
            terrain = f"""
            <rect x="0" y="310" width="960" height="230" fill="{dark}" opacity="0.9"/>
            <path d="M0 320 Q240 295 480 322 T960 312 L960 540 L0 540 Z" fill="#0E181E"/>
            <path d="M60 320 L60 190 L110 190 L110 320 M140 320 L140 230 L175 230 L175 320 M760 320 L760 175 L830 175 L830 320 M855 320 L855 215 L910 215 L910 320" fill="#182730" stroke="#0A1015" stroke-width="4"/>
            <circle cx="158" cy="212" r="8" fill="{accent}"/><circle cx="795" cy="158" r="9" fill="#F6C85F"/>
            """
        elif motif == "peaks":
            terrain = f"""
            <polygon points="0,390 140,140 290,340 430,175 610,360 790,120 960,350 960,540 0,540" fill="#19212B" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="0,440 210,235 410,410 670,220 960,420 960,540 0,540" fill="#12171F"/>
            <path d="M210 235 L430 270 L670 220" stroke="#0B0E14" stroke-width="5" fill="none"/>
            <circle cx="140" cy="148" r="6" fill="#F6C85F"/><circle cx="790" cy="128" r="7" fill="#F6C85F"/>
            """
        elif motif == "forest":
            terrain = f"""
            <path d="M0 370 Q240 310 480 355 T960 335 L960 540 L0 540 Z" fill="#101A14"/>
            <polygon points="50,400 95,150 140,400" fill="#19291E" stroke="#0A110C" stroke-width="4"/>
            <polygon points="130,420 190,190 250,420" fill="#15231A"/>
            <polygon points="720,410 785,165 850,410" fill="#19291E" stroke="#0A110C" stroke-width="4"/>
            <polygon points="820,430 890,140 955,430" fill="#15231A"/>
            <circle cx="290" cy="310" r="4" fill="#F6C85F"/><circle cx="670" cy="295" r="4" fill="{accent}"/>
            """
        elif motif == "spires":
            terrain = f"""
            <circle cx="480" cy="140" r="66" fill="#0B0812" stroke="{accent}" stroke-width="3" stroke-opacity="0.55"/>
            <polygon points="40,540 86,120 132,540" fill="#181226" stroke="#09070F" stroke-width="4"/>
            <polygon points="160,540 205,210 250,540" fill="#130E1F"/>
            <polygon points="730,540 785,160 840,540" fill="#181226" stroke="#09070F" stroke-width="4"/>
            <polygon points="845,540 895,105 945,540" fill="#130E1F"/>
            """
        elif motif == "dunes":
            terrain = f"""
            <path d="M0 340 Q260 250 540 330 T960 285 L960 540 L0 540 Z" fill="#231B12" stroke="#100C08" stroke-width="4"/>
            <path d="M0 410 Q320 340 620 415 T960 380 L960 540 L0 540 Z" fill="#18120B"/>
            <polygon points="118,320 132,160 156,160 170,320" fill="#2F2417" stroke="#0F0B07" stroke-width="4"/>
            <polygon points="802,300 822,140 848,140 868,300" fill="#2F2417" stroke="#0F0B07" stroke-width="4"/>
            """
        elif motif == "glacier":
            terrain = f"""
            <path d="M0 160 Q280 90 540 155 T960 110" fill="none" stroke="{accent}" stroke-width="18" stroke-opacity="0.14"/>
            <polygon points="0,390 175,180 340,360 510,250 740,380 885,165 960,320 960,540 0,540" fill="#1B2A3A" stroke="#0A1018" stroke-width="4"/>
            <path d="M0 420 Q340 365 640 420 T960 395 L960 540 L0 540 Z" fill="#121B26"/>
            <circle cx="480" cy="370" r="6" fill="#F6C85F"/>
            """
        else:  # marsh
            terrain = f"""
            <path d="M0 360 Q240 340 480 362 T960 350 L960 540 L0 540 Z" fill="#131610"/>
            <path d="M90 360 L90 190 M70 230 L125 205 M820 360 L820 175 M790 215 L860 190" stroke="#0E110B" stroke-width="14" stroke-linecap="round"/>
            <circle cx="128" cy="212" r="6" fill="#F6C85F"/><circle cx="858" cy="196" r="6" fill="#F6C85F"/>
            <ellipse cx="480" cy="430" rx="220" ry="26" fill="{accent}" fill-opacity="0.08"/>
            """

        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{dark}"/>
      <stop offset="55%" stop-color="{mid}"/>
      <stop offset="100%" stop-color="#0D1017"/>
    </linearGradient>
    <radialGradient id="horizon" cx="50%" cy="46%" r="55%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{dark}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="960" height="540" fill="url(#sky)"/>
  <rect width="960" height="540" fill="url(#horizon)"/>
  {terrain}
  <rect width="960" height="540" fill="#0B0E14" fill-opacity="0.24"/>
</svg>"""
        _write_svg(f"biomes/{bid}.svg", svg)


def generate_districts_and_wonders() -> None:
    districts = {
        "hall_of_heroes": (
            "#F6C85F",
            """
            <polygon points="36,220 36,118 128,48 220,118 220,220" fill="#232938" stroke="#0B0E14" stroke-width="5"/>
            <rect x="64" y="128" width="128" height="92" fill="#1B212E" stroke="#0B0E14" stroke-width="4"/>
            <path d="M104 220 L104 162 C104 146 152 146 152 162 L152 220 Z" fill="#F6C85F"/>
            <rect x="74" y="144" width="16" height="32" rx="4" fill="#F6C85F" fill-opacity="0.75"/>
            <rect x="166" y="144" width="16" height="32" rx="4" fill="#F6C85F" fill-opacity="0.75"/>
            <polygon points="128,28 136,48 120,48" fill="url(#gold)"/>
            """,
        ),
        "observatory": (
            "#56D4E0",
            """
            <rect x="70" y="130" width="116" height="96" fill="#20283A" stroke="#0B0E14" stroke-width="5"/>
            <path d="M62 134 C62 66 194 66 194 134 Z" fill="#28354D" stroke="#0B0E14" stroke-width="5"/>
            <line x1="128" y1="96" x2="206" y2="44" stroke="url(#gold)" stroke-width="14" stroke-linecap="round"/>
            <circle cx="128" cy="176" r="18" fill="#56D4E0"/>
            <circle cx="52" cy="54" r="4" fill="#FFE69B"/><circle cx="188" cy="90" r="3.5" fill="#56D4E0"/>
            """,
        ),
        "relic_forge": (
            "#E06C75",
            """
            <path d="M40 226 L40 120 C40 62 216 62 216 120 L216 226 Z" fill="#241D22" stroke="#0B0E14" stroke-width="5"/>
            <path d="M84 226 L84 148 C84 114 172 114 172 148 L172 226 Z" fill="#FF7A3D"/>
            <path d="M102 226 L102 168 C102 146 154 146 154 168 L154 226 Z" fill="#FFE69B"/>
            <path d="M74 202 L182 202 L166 228 L90 228 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            """,
        ),
        "guildhall": (
            "#C084FC",
            """
            <rect x="44" y="108" width="168" height="114" fill="#232638" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="34,112 128,48 222,112" fill="#2F334B" stroke="#0B0E14" stroke-width="5"/>
            <circle cx="128" cy="158" r="34" fill="#181C2A" stroke="url(#gold)" stroke-width="4"/>
            <ellipse cx="128" cy="158" rx="16" ry="34" fill="none" stroke="#C084FC" stroke-width="2.5"/>
            <line x1="94" y1="158" x2="162" y2="158" stroke="#C084FC" stroke-width="2.5"/>
            """,
        ),
        "wayfarer_market": (
            "#E5C07B",
            """
            <polygon points="38,128 62,74 194,74 218,128" fill="#7D322E" stroke="#0B0E14" stroke-width="5"/>
            <path d="M68 74 L68 128 M108 74 L108 128 M148 74 L148 128 M188 74 L188 128" stroke="#E5C07B" stroke-width="6"/>
            <rect x="54" y="128" width="148" height="92" fill="#222733" stroke="#0B0E14" stroke-width="5"/>
            <circle cx="96" cy="166" r="14" fill="#FFE69B"/><circle cx="160" cy="166" r="14" fill="#FFE69B"/>
            <rect x="64" y="192" width="128" height="24" fill="url(#gold)" stroke="#0B0E14" stroke-width="3"/>
            """,
        ),
        "chronicle_vault": (
            "#6BBF7A",
            """
            <rect x="72" y="64" width="112" height="160" fill="#212834" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="60,68 128,24 196,68" fill="#2D384A" stroke="#0B0E14" stroke-width="5"/>
            <rect x="92" y="92" width="72" height="22" rx="4" fill="#F6C85F" fill-opacity="0.85"/>
            <rect x="92" y="130" width="72" height="22" rx="4" fill="#56D4E0" fill-opacity="0.85"/>
            <rect x="92" y="168" width="72" height="22" rx="4" fill="#C084FC" fill-opacity="0.85"/>
            """,
        ),
    }
    for did, (glow, body) in districts.items():
        _write_svg(f"districts/{did}.svg", _framed_icon_svg(body, glow, "#181E2B", glow))

    wonders = {
        "great_library": (
            "#F6C85F",
            """
            <rect x="34" y="170" width="188" height="54" fill="#273042" stroke="#0B0E14" stroke-width="4"/>
            <rect x="56" y="120" width="144" height="50" fill="#2E384D" stroke="#0B0E14" stroke-width="4"/>
            <rect x="82" y="74" width="92" height="46" fill="#37435C" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="74,76 128,32 182,76" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <rect x="64" y="184" width="22" height="28" fill="#FFE69B"/><rect x="117" y="184" width="22" height="28" fill="#FFE69B"/>
            <rect x="170" y="184" width="22" height="28" fill="#FFE69B"/>
            <rect x="116" y="134" width="24" height="24" fill="#56D4E0"/>
            """,
        ),
        "colossus_of_grit": (
            "#E06C75",
            """
            <polygon points="72,228 96,120 160,120 184,228" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <circle cx="128" cy="86" r="24" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <line x1="160" y1="136" x2="196" y2="66" stroke="url(#iron)" stroke-width="14" stroke-linecap="round"/>
            <circle cx="198" cy="54" r="22" fill="#FF8A4C"/>
            <circle cx="198" cy="54" r="12" fill="#FFE69B"/>
            <rect x="44" y="218" width="168" height="18" fill="#2A2118" stroke="url(#gold)" stroke-width="3"/>
            """,
        ),
        "astral_orrery": (
            "#56D4E0",
            """
            <circle cx="128" cy="120" r="72" fill="none" stroke="url(#gold)" stroke-width="5"/>
            <ellipse cx="128" cy="120" rx="72" ry="26" fill="none" stroke="#56D4E0" stroke-width="4"/>
            <ellipse cx="128" cy="120" rx="28" ry="72" fill="none" stroke="#C084FC" stroke-width="3.5"/>
            <circle cx="128" cy="120" r="20" fill="#FFE69B" stroke="#0B0E14" stroke-width="3"/>
            <circle cx="188" cy="102" r="9" fill="#56D4E0"/><circle cx="74" cy="144" r="7" fill="#C084FC"/>
            <polygon points="94,226 128,186 162,226" fill="#262F42" stroke="url(#gold)" stroke-width="4"/>
            """,
        ),
        "bridge_of_continents": (
            "#C084FC",
            """
            <rect x="18" y="114" width="220" height="24" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M24 226 L24 138 L66 138 L66 226 M98 226 L98 138 L158 138 L158 226 M190 226 L190 138 L232 138 L232 226" fill="#273144" stroke="#0B0E14" stroke-width="4"/>
            <path d="M66 196 C66 154 98 154 98 196 M158 196 C158 154 190 154 190 196" fill="none" stroke="#F6C85F" stroke-width="4"/>
            <polygon points="44,114 44,72 54,72 54,114 M202,114 202,72 212,72 212,114" fill="url(#gold)"/>
            """,
        ),
    }
    for wid, (glow, body) in wonders.items():
        _write_svg(f"wonders/{wid}.svg", _framed_icon_svg(body, glow, "#181D29", glow))


def generate_emblems_comets_and_nodes() -> None:
    emblems = {
        "res_gold": (
            "#F6C85F",
            """
            <ellipse cx="114" cy="166" rx="52" ry="18" fill="#B58025" stroke="#0B0E14" stroke-width="4"/>
            <ellipse cx="114" cy="146" rx="52" ry="18" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <ellipse cx="144" cy="124" rx="46" ry="16" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="88,108 100,66 128,88 156,66 168,108" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            """,
        ),
        "res_grit": (
            "#E06C75",
            """
            <path d="M68 58 L188 58 L182 146 C178 184 128 214 128 214 C128 214 78 184 74 146 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <path d="M128 74 L128 192 M88 118 L168 118" stroke="#E06C75" stroke-width="8" stroke-linecap="round"/>
            <circle cx="128" cy="118" r="14" fill="#FFE69B" stroke="#0B0E14" stroke-width="3"/>
            """,
        ),
        "res_insight": (
            "#56D4E0",
            """
            <polygon points="128,36 176,120 128,214 80,120" fill="#56D4E0" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="128,36 154,120 128,214 102,120" fill="#BFF6FC" fill-opacity="0.72"/>
            <circle cx="128" cy="120" r="46" fill="none" stroke="#56D4E0" stroke-width="3" stroke-dasharray="10 8"/>
            """,
        ),
        "res_salvage": (
            "#C084FC",
            """
            <circle cx="128" cy="128" r="64" fill="none" stroke="url(#gold)" stroke-width="10" stroke-dasharray="22 10"/>
            <polygon points="128,54 164,116 128,196 92,116" fill="#C084FC" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="164,148 194,174 166,204 142,178" fill="#F6C85F" stroke="#0B0E14" stroke-width="4"/>
            """,
        ),
        "comet_dread_nemesis": (
            "#E06C75",
            """
            <path d="M62 64 C52 104 72 132 90 124 M194 64 C204 104 184 132 166 124" fill="none" stroke="url(#iron)" stroke-width="14" stroke-linecap="round"/>
            <path d="M84 102 C84 64 172 64 172 102 L166 164 L148 188 L108 188 L90 164 Z" fill="#2A2D38" stroke="#0B0E14" stroke-width="5"/>
            <ellipse cx="108" cy="124" rx="12" ry="9" fill="#FF5A67"/><ellipse cx="148" cy="124" rx="12" ry="9" fill="#FF5A67"/>
            <polygon points="128,136 136,156 120,156" fill="#0B0E14"/>
            """,
        ),
        "comet_timeworn_titan": (
            "#E5A54B",
            """
            <rect x="72" y="42" width="112" height="16" rx="4" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <rect x="72" y="198" width="112" height="16" rx="4" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="84,58 172,58 134,128 172,198 84,198 122,128" fill="#1F2533" stroke="url(#gold)" stroke-width="5"/>
            <polygon points="98,74 158,74 128,120" fill="#F6C85F"/>
            <polygon points="96,192 160,192 128,156" fill="#E5A54B"/>
            """,
        ),
        "comet_ancient_relic": (
            "#F6C85F",
            """
            <polygon points="128,24 146,96 220,128 146,160 128,232 110,160 36,128 110,96" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <circle cx="128" cy="128" r="32" fill="#FFE69B" stroke="#0B0E14" stroke-width="4"/>
            <circle cx="128" cy="128" r="14" fill="#56D4E0"/>
            """,
        ),
        "node_start": (
            "#94A3B8",
            """
            <polygon points="128,54 156,118 128,154 100,118" fill="#FF8A4C" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="128,82 144,122 128,148 112,122" fill="#FFE69B"/>
            <line x1="76" y1="184" x2="180" y2="152" stroke="#7C5332" stroke-width="14" stroke-linecap="round"/>
            <line x1="76" y1="152" x2="180" y2="184" stroke="#5E3D23" stroke-width="14" stroke-linecap="round"/>
            """,
        ),
        "node_outpost": (
            "#E5C07B",
            """
            <polygon points="128,48 212,186 44,186" fill="#7D3B2B" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="128,96 156,186 100,186" fill="#181C26" stroke="url(#gold)" stroke-width="4"/>
            <circle cx="128" cy="132" r="14" fill="#FFE69B"/>
            """,
        ),
        "node_skirmish": (
            "#E06C75",
            """
            <line x1="60" y1="196" x2="196" y2="60" stroke="url(#iron)" stroke-width="16" stroke-linecap="round"/>
            <line x1="196" y1="196" x2="60" y2="60" stroke="url(#iron)" stroke-width="16" stroke-linecap="round"/>
            <line x1="58" y1="164" x2="92" y2="198" stroke="url(#gold)" stroke-width="10"/>
            <line x1="198" y1="164" x2="164" y2="198" stroke="url(#gold)" stroke-width="10"/>
            """,
        ),
        "node_shrine": (
            "#B07CE8",
            """
            <polygon points="94,208 106,66 128,36 150,66 162,208" fill="#2A243B" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="128,74 142,106 128,138 114,106" fill="#C084FC"/>
            <line x1="128" y1="146" x2="128" y2="186" stroke="#E9D5FF" stroke-width="5"/>
            """,
        ),
        "node_convoy": (
            "#56B6C2",
            """
            <rect x="52" y="84" width="152" height="84" rx="10" fill="#263B45" stroke="url(#gold)" stroke-width="5"/>
            <line x1="52" y1="126" x2="204" y2="126" stroke="url(#gold)" stroke-width="5"/>
            <rect x="114" y="112" width="28" height="28" rx="4" fill="#FFE69B" stroke="#0B0E14" stroke-width="3"/>
            <circle cx="84" cy="186" r="20" fill="#181D26" stroke="url(#gold)" stroke-width="5"/>
            <circle cx="172" cy="186" r="20" fill="#181D26" stroke="url(#gold)" stroke-width="5"/>
            """,
        ),
        "node_boss": (
            "#F6C85F",
            """
            <polygon points="78,78 96,42 128,66 160,42 178,78" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M78 96 C78 66 178 66 178 96 L170 166 L150 194 L106 194 L86 166 Z" fill="#2A2624" stroke="url(#gold)" stroke-width="4"/>
            <ellipse cx="106" cy="126" rx="12" ry="9" fill="#FF6B6B"/><ellipse cx="150" cy="126" rx="12" ry="9" fill="#FF6B6B"/>
            """,
        ),
        "defeat_banner": (
            "#E06C75",
            """
            <line x1="74" y1="42" x2="74" y2="218" stroke="url(#iron)" stroke-width="10" stroke-linecap="round"/>
            <polygon points="78,52 196,74 166,112 188,154 78,166" fill="#5A2229" stroke="#0B0E14" stroke-width="5"/>
            <line x1="112" y1="68" x2="156" y2="148" stroke="#0B0E14" stroke-width="6"/>
            <circle cx="142" cy="176" r="6" fill="#FF8A4C"/><circle cx="168" cy="192" r="4" fill="#FFE69B"/>
            """,
        ),
        "atlas_monument": (
            "#F6C85F",
            """
            <rect x="46" y="198" width="164" height="22" fill="#2B3140" stroke="#0B0E14" stroke-width="4"/>
            <path d="M62 198 L62 72 L194 72 L194 198 L158 198 L158 134 C158 112 98 112 98 134 L98 198 Z" fill="url(#gold)" stroke="#0B0E14" stroke-width="5"/>
            <polygon points="128,36 144,68 112,68" fill="#FFE69B"/>
            """,
        ),
    }
    for eid, (glow, body) in emblems.items():
        _write_svg(f"emblems/{eid}.svg", _framed_icon_svg(body, glow, "#151923", glow))


def generate_relics() -> None:
    rarity_glow = {
        "common": "#94A3B8",
        "uncommon": "#6BBF7A",
        "rare": "#56D4E0",
        "mythic": "#F6C85F",
    }
    relic_shapes: dict[str, tuple[str, str]] = {
        "brass_compass": ("common", '<circle cx="128" cy="128" r="64" fill="#2A241A" stroke="url(#gold)" stroke-width="8"/><polygon points="128,74 142,128 128,182 114,128" fill="#FFE69B"/><circle cx="128" cy="128" r="10" fill="#E06C75"/>'),
        "whetstone_charm": ("common", '<polygon points="56,164 166,68 202,102 92,198" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/><path d="M98 148 L154 98" stroke="#FF8A4C" stroke-width="6" stroke-linecap="round"/><circle cx="176" cy="138" r="5" fill="#FFE69B"/>'),
        "ink_stained_quill": ("common", '<path d="M66 196 C88 126 138 64 202 44 C188 104 148 158 84 196 Z" fill="#2A3347" stroke="#0B0E14" stroke-width="5"/><path d="M66 196 L186 58" stroke="#56D4E0" stroke-width="4"/><circle cx="64" cy="202" r="12" fill="#56D4E0"/>'),
        "merchant_seal": ("common", '<circle cx="128" cy="132" r="58" fill="#8C2630" stroke="#0B0E14" stroke-width="5"/><circle cx="128" cy="132" r="40" fill="none" stroke="url(#gold)" stroke-width="5"/><polygon points="128,104 148,144 108,144" fill="url(#gold)"/>'),
        "campfire_kettle": ("common", '<ellipse cx="128" cy="154" rx="56" ry="44" fill="#242A36" stroke="#0B0E14" stroke-width="5"/><path d="M84 122 C84 74 172 74 172 122" fill="none" stroke="url(#gold)" stroke-width="7"/><path d="M114 90 Q128 62 142 90" stroke="#FFE69B" stroke-width="5" fill="none"/>'),
        "iron_pauldron": ("common", '<path d="M54 176 C54 88 112 62 184 74 L204 148 C156 186 98 194 54 176 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/><path d="M74 134 C112 108 154 106 188 122" stroke="url(#gold)" stroke-width="5" fill="none"/>'),
        "lantern_oil": ("common", '<rect x="112" y="54" width="32" height="24" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/><path d="M108 78 L148 78 L182 148 C186 184 162 204 128 204 C94 204 70 184 74 148 Z" fill="#232B3A" stroke="#0B0E14" stroke-width="5"/><path d="M86 154 C88 184 168 184 170 154 Z" fill="#F6C85F"/>'),
        "salvager_hook": ("common", '<path d="M128 52 L128 154 C128 194 184 194 184 152 L166 142" fill="none" stroke="url(#iron)" stroke-width="14" stroke-linecap="round"/><circle cx="128" cy="56" r="14" fill="none" stroke="url(#gold)" stroke-width="6"/>'),
        "silver_astrolabe": ("uncommon", '<circle cx="128" cy="128" r="68" fill="none" stroke="#CBD5E1" stroke-width="7"/><circle cx="128" cy="128" r="44" fill="none" stroke="#6BBF7A" stroke-width="4"/><line x1="72" y1="168" x2="184" y2="88" stroke="url(#gold)" stroke-width="6"/>'),
        "scholars_monocle": ("uncommon", '<circle cx="118" cy="118" r="52" fill="#56D4E0" fill-opacity="0.28" stroke="url(#gold)" stroke-width="9"/><path d="M158 154 C178 176 186 196 196 218" fill="none" stroke="url(#gold)" stroke-width="6" stroke-dasharray="8 6"/>'),
        "tempered_buckler": ("uncommon", '<circle cx="128" cy="128" r="66" fill="url(#iron)" stroke="url(#gold)" stroke-width="8"/><circle cx="128" cy="128" r="24" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>'),
        "wayfarer_cloak": ("uncommon", '<path d="M128 48 C96 48 74 88 52 206 L204 206 C182 88 160 48 128 48 Z" fill="#23362B" stroke="#0B0E14" stroke-width="5"/><circle cx="128" cy="108" r="12" fill="url(#gold)"/>'),
        "hourglass_vial": ("uncommon", '<polygon points="84,56 172,56 134,128 172,200 84,200 122,128" fill="#1F2B28" stroke="url(#gold)" stroke-width="6"/><polygon points="98,70 158,70 128,118" fill="#6BBF7A"/><polygon points="98,192 158,192 128,158" fill="#F6C85F"/>'),
        "guild_banner": ("uncommon", '<line x1="78" y1="40" x2="78" y2="216" stroke="url(#gold)" stroke-width="8"/><polygon points="84,52 198,84 176,128 198,166 84,178" fill="#8C2630" stroke="#0B0E14" stroke-width="5"/><polygon points="128,88 144,120 112,120" fill="#FFE69B"/>'),
        "obsidian_codex": ("rare", '<rect x="66" y="48" width="124" height="160" rx="10" fill="#1B1E2B" stroke="#56D4E0" stroke-width="5"/><polygon points="128,84 154,128 128,172 102,128" fill="#C084FC"/>'),
        "aether_furnace": ("rare", '<rect x="74" y="64" width="108" height="136" rx="18" fill="#252B3B" stroke="url(#iron)" stroke-width="6"/><circle cx="128" cy="132" r="34" fill="#56D4E0"/><circle cx="128" cy="132" r="18" fill="#FFE69B"/>'),
        "chronicle_prism": ("rare", '<polygon points="128,38 202,188 54,188" fill="#56D4E0" fill-opacity="0.45" stroke="#BFF6FC" stroke-width="5"/><line x1="36" y1="126" x2="96" y2="126" stroke="#FFE69B" stroke-width="6"/><line x1="164" y1="126" x2="220" y2="104" stroke="#56D4E0" stroke-width="5"/><line x1="164" y1="138" x2="220" y2="158" stroke="#C084FC" stroke-width="5"/>'),
        "reclaimers_crown": ("rare", '<polygon points="56,174 68,86 106,122 128,66 150,122 188,86 200,174" fill="url(#gold)" stroke="#0B0E14" stroke-width="5"/><circle cx="128" cy="138" r="12" fill="#56D4E0"/>'),
        "vault_ledger": ("rare", '<rect x="62" y="54" width="132" height="150" rx="8" fill="#4A2E1B" stroke="url(#gold)" stroke-width="6"/><rect x="164" y="112" width="36" height="32" rx="4" fill="url(#gold)" stroke="#0B0E14" stroke-width="3"/>'),
        "starforged_sextant": ("mythic", '<path d="M64 176 A86 86 0 0 0 192 176 L128 62 Z" fill="none" stroke="url(#gold)" stroke-width="9"/><circle cx="128" cy="62" r="14" fill="#FFE69B"/><circle cx="128" cy="144" r="16" fill="#C084FC"/>'),
        "heart_of_the_atlas": ("mythic", '<circle cx="128" cy="128" r="66" fill="none" stroke="url(#gold)" stroke-width="6"/><circle cx="128" cy="128" r="44" fill="#F6C85F" stroke="#0B0E14" stroke-width="4"/><ellipse cx="128" cy="128" rx="44" ry="18" fill="none" stroke="#FFE69B" stroke-width="4"/>'),
        "crown_of_endurance": ("mythic", '<polygon points="48,180 64,74 102,120 128,48 154,120 192,74 208,180" fill="#222534" stroke="url(#gold)" stroke-width="6"/><circle cx="128" cy="128" r="16" fill="#FF7A3D"/><circle cx="128" cy="128" r="8" fill="#FFE69B"/>'),
    }
    for rid, (rarity, body) in relic_shapes.items():
        glow = rarity_glow[rarity]
        _write_svg(f"relics/{rid}.svg", _framed_icon_svg(body, glow, "#161B26", glow))


def main() -> None:
    generate_heroes()
    generate_bosses()
    generate_biomes()
    generate_districts_and_wonders()
    generate_emblems_comets_and_nodes()
    generate_relics()
    svgs = list(ASSETS_DIR.rglob("*.svg"))
    jpgs = list(ASSETS_DIR.rglob("*.jpg"))
    print(f"Art suite ready in {ASSETS_DIR}: {len(jpgs)} painted JPEGs + {len(svgs)} Dark Painted Fantasy SVGs = {len(jpgs) + len(svgs)} total assets.")


if __name__ == "__main__":
    main()
