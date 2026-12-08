"""Generate cohesive Dark Painted Fantasy Atlas SVG portraits for Enemy Archetypes & Swarm Relics.

Raster painted assets (.webp/.jpg/.png) placed in guild_crusade/assets/ or user_files/art/
automatically take precedence over these SVGs whenever present.
"""

from __future__ import annotations

from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "guild_crusade" / "assets"


def _write_svg(rel_path: str, content: str) -> None:
    target = ASSETS_DIR / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content.strip() + "\n", encoding="utf-8")


def _framed_icon_svg(
    body: str,
    glow_hex: str,
    bg_hex: str = "#161B26",
    accent_hex: str = "#F6C85F",
) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <defs>
    <radialGradient id="bg" cx="50%" cy="42%" r="64%">
      <stop offset="0%" stop-color="{glow_hex}" stop-opacity="0.42"/>
      <stop offset="56%" stop-color="{bg_hex}" stop-opacity="1"/>
      <stop offset="100%" stop-color="#0B0E14" stop-opacity="1"/>
    </radialGradient>
    <radialGradient id="aura" cx="50%" cy="48%" r="48%">
      <stop offset="0%" stop-color="{accent_hex}" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="{accent_hex}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FFE69B"/>
      <stop offset="50%" stop-color="#D9A441"/>
      <stop offset="100%" stop-color="#7D5618"/>
    </linearGradient>
    <linearGradient id="iron" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#94A3B8"/>
      <stop offset="50%" stop-color="#475569"/>
      <stop offset="100%" stop-color="#1E293B"/>
    </linearGradient>
    <linearGradient id="crimson" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FF8A4C"/>
      <stop offset="50%" stop-color="#E05260"/>
      <stop offset="100%" stop-color="#6B1B24"/>
    </linearGradient>
    <linearGradient id="venom" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#A7F3D0"/>
      <stop offset="48%" stop-color="#6BBF7A"/>
      <stop offset="100%" stop-color="#22543D"/>
    </linearGradient>
  </defs>
  <rect width="256" height="256" fill="url(#bg)"/>
  <circle cx="128" cy="124" r="100" fill="url(#aura)"/>
  <circle cx="128" cy="128" r="112" fill="none" stroke="{accent_hex}" stroke-opacity="0.22" stroke-width="2"/>
  {body}
  <rect x="4" y="4" width="248" height="248" rx="14" fill="none" stroke="#0B0E14" stroke-width="6"/>
</svg>"""


def generate_enemy_archetypes() -> None:
    enemies = {
        "raider": (
            "#E06C75",
            "#22181C",
            "#FF8A4C",
            """
            <!-- Jagged Raider Blade behind shoulder -->
            <path d="M188 32 L212 48 L192 128 L174 122 L182 88 L170 76 L186 56 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4.5"/>
            <path d="M188 42 L202 52 L186 118" fill="none" stroke="#FFE69B" stroke-opacity="0.65" stroke-width="2.5"/>
            <!-- Armored Cloak & Spiked Pauldrons -->
            <path d="M40 256 C48 190 78 158 128 158 C178 158 208 190 216 256 Z" fill="#2A2026" stroke="#0B0E14" stroke-width="5"/>
            <path d="M46 196 L84 156 L104 176 L70 214 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M210 196 L172 156 L152 176 L186 214 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M90 174 L128 214 L166 174" fill="none" stroke="url(#crimson)" stroke-width="6" stroke-linecap="round"/>
            <!-- Hood & Iron Half-Mask -->
            <path d="M76 144 C76 74 96 42 128 42 C160 42 180 74 180 144 L160 168 L96 168 Z" fill="#32232B" stroke="#0B0E14" stroke-width="5"/>
            <ellipse cx="128" cy="112" rx="32" ry="34" fill="#10131C"/>
            <!-- Menacing Glowing Eyes & Scarred Visor -->
            <path d="M96 122 L128 134 L160 122 L152 156 L104 156 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="103,104 122,110 116,116 102,112" fill="#FF8A4C"/>
            <polygon points="153,104 134,110 140,116 154,112" fill="#FF8A4C"/>
            """,
        ),
        "brute": (
            "#94A3B8",
            "#1A1E26",
            "#E06C75",
            """
            <!-- Massive Spiked Tower Shield -->
            <path d="M168 62 L226 78 L220 226 L168 242 L154 206 L154 96 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <path d="M180 80 L212 90 L208 214 L180 224 Z" fill="#252E3D" stroke="url(#gold)" stroke-width="2.5"/>
            <circle cx="194" cy="150" r="14" fill="url(#crimson)" stroke="#0B0E14" stroke-width="3"/>
            <!-- Hulking Shoulders -->
            <path d="M22 256 C28 176 62 138 122 138 C178 138 206 176 210 256 Z" fill="#2B3342" stroke="#0B0E14" stroke-width="6"/>
            <path d="M36 164 L78 134 L94 170 L46 196 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4.5"/>
            <!-- Horned Iron Helm -->
            <path d="M68 96 C44 82 38 56 54 34 C58 58 72 68 88 74 Z" fill="#CBD5E1" stroke="#0B0E14" stroke-width="4"/>
            <path d="M172 96 C196 82 202 56 186 34 C182 58 168 68 152 74 Z" fill="#CBD5E1" stroke="#0B0E14" stroke-width="4"/>
            <path d="M74 148 L78 76 C84 52 102 44 120 44 C138 44 156 52 162 76 L166 148 L142 174 L98 174 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <rect x="88" y="98" width="64" height="14" rx="4" fill="#0B0E14"/>
            <circle cx="106" cy="105" r="5" fill="#FF5A67"/>
            <circle cx="134" cy="105" r="5" fill="#FF5A67"/>
            <line x1="120" y1="62" x2="120" y2="162" stroke="#0B0E14" stroke-width="4"/>
            """,
        ),
        "marksman": (
            "#F6C85F",
            "#171E26",
            "#F6C85F",
            """
            <!-- Drawn Recurve Bow & Glowing Arrow -->
            <path d="M172 34 C216 74 220 176 172 226" fill="none" stroke="#8A6120" stroke-width="8" stroke-linecap="round"/>
            <path d="M172 34 C216 74 220 176 172 226" fill="none" stroke="url(#gold)" stroke-width="3" stroke-linecap="round"/>
            <line x1="172" y1="38" x2="146" y2="130" stroke="#CBD5E1" stroke-width="2" stroke-opacity="0.75"/>
            <line x1="172" y1="222" x2="146" y2="130" stroke="#CBD5E1" stroke-width="2" stroke-opacity="0.75"/>
            <line x1="124" y1="130" x2="232" y2="130" stroke="#F8FAFC" stroke-width="3.5"/>
            <polygon points="236,130 216,120 220,130 216,140" fill="#F6C85F"/>
            <!-- Sleek Sniper Cloak & Hood -->
            <path d="M36 256 C44 190 74 156 118 156 C162 156 190 190 198 256 Z" fill="#1C2833" stroke="#0B0E14" stroke-width="5"/>
            <path d="M68 144 C68 72 90 40 118 40 C148 40 168 72 168 144 L148 164 L88 164 Z" fill="#243342" stroke="#0B0E14" stroke-width="5"/>
            <ellipse cx="118" cy="108" rx="28" ry="30" fill="#0D1119"/>
            <!-- Glowing Amber Sniper Goggles -->
            <circle cx="105" cy="104" r="10" fill="#2A2012" stroke="url(#gold)" stroke-width="3"/>
            <circle cx="105" cy="104" r="5" fill="#F6C85F"/>
            <circle cx="131" cy="104" r="10" fill="#2A2012" stroke="url(#gold)" stroke-width="3"/>
            <circle cx="131" cy="104" r="5" fill="#F6C85F"/>
            <path d="M90 128 L146 128 L138 154 L98 154 Z" fill="#19232E" stroke="#0B0E14" stroke-width="3.5"/>
            """,
        ),
        "hex_shaman": (
            "#A855F7",
            "#1B1626",
            "#6BBF7A",
            """
            <!-- Toxic Mist Swirls -->
            <circle cx="194" cy="76" r="30" fill="#6BBF7A" fill-opacity="0.22"/>
            <circle cx="194" cy="76" r="18" fill="#C084FC" fill-opacity="0.28"/>
            <!-- Totem Staff -->
            <line x1="194" y1="88" x2="194" y2="250" stroke="#4A3628" stroke-width="9" stroke-linecap="round"/>
            <path d="M172 64 C172 44 216 44 216 64 C216 84 206 94 194 94 C182 94 172 84 172 64 Z" fill="#E2E8F0" stroke="#0B0E14" stroke-width="4"/>
            <circle cx="185" cy="66" r="4.5" fill="#A855F7"/>
            <circle cx="203" cy="66" r="4.5" fill="#A855F7"/>
            <!-- Tattered Mystic Robes -->
            <path d="M40 256 C48 188 76 154 120 154 C164 154 192 188 200 256 Z" fill="#251C36" stroke="#0B0E14" stroke-width="5"/>
            <path d="M72 152 L120 202 L168 152" fill="none" stroke="url(#venom)" stroke-width="5"/>
            <!-- Antlered Ritual Mask -->
            <path d="M84 68 L62 34 M74 52 L54 54" stroke="#CBD5E1" stroke-width="5" stroke-linecap="round"/>
            <path d="M156 68 L178 34 M166 52 L186 54" stroke="#CBD5E1" stroke-width="5" stroke-linecap="round"/>
            <path d="M76 138 C76 74 94 48 120 48 C146 48 164 74 164 138 L146 164 L94 164 Z" fill="#2F2342" stroke="#0B0E14" stroke-width="5"/>
            <path d="M90 88 L120 72 L150 88 L142 146 L120 160 L98 146 Z" fill="#CBD5E1" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="100,104 115,112 103,118" fill="#6BBF7A"/>
            <polygon points="140,104 125,112 137,118" fill="#6BBF7A"/>
            <path d="M110 134 L120 126 L130 134" fill="none" stroke="#6B21A8" stroke-width="3.5"/>
            """,
        ),
        "stalker": (
            "#56D4E0",
            "#151C24",
            "#F6C85F",
            """
            <!-- Jagged Shadow Spines & Fur -->
            <path d="M44 256 C52 184 72 144 128 134 C184 144 204 184 212 256 Z" fill="#171E29" stroke="#0B0E14" stroke-width="5"/>
            <path d="M62 122 L42 66 L88 86 L98 44 L128 74 L158 44 L168 86 L214 66 L194 122 Z" fill="#1E293B" stroke="#0B0E14" stroke-width="5"/>
            <!-- Gaunt Dire Predator Head -->
            <path d="M72 114 C74 78 98 62 128 62 C158 62 182 78 184 114 L164 176 L128 198 L92 176 Z" fill="#232E40" stroke="#0B0E14" stroke-width="5"/>
            <!-- Glowing Predator Eyes -->
            <polygon points="88,108 118,120 96,126" fill="#F6C85F"/>
            <polygon points="168,108 138,120 160,126" fill="#F6C85F"/>
            <!-- Snarling Fangs -->
            <path d="M98 156 L128 170 L158 156 L146 184 L128 190 L110 184 Z" fill="#0B0E14"/>
            <polygon points="104,158 111,176 117,162" fill="#F8FAFC"/>
            <polygon points="152,158 145,176 139,162" fill="#F8FAFC"/>
            <polygon points="122,166 128,178 134,166" fill="#E2E8F0"/>
            """,
        ),
        "boss_guard": (
            "#F6C85F",
            "#221918",
            "#F6C85F",
            """
            <!-- Elite Halberd Blade -->
            <line x1="202" y1="28" x2="202" y2="250" stroke="url(#gold)" stroke-width="7"/>
            <path d="M202 44 L236 68 C234 102 222 124 202 134 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M202 68 L174 84 L202 96 Z" fill="url(#gold)" stroke="#0B0E14" stroke-width="3"/>
            <!-- Gilded Obsidian Plate -->
            <path d="M36 256 C44 180 74 146 126 146 C176 146 202 180 208 256 Z" fill="#1F2430" stroke="#0B0E14" stroke-width="5"/>
            <path d="M50 188 L90 150 L126 196 L162 150 L194 188" fill="none" stroke="url(#gold)" stroke-width="5"/>
            <!-- Crowned Furnace-Visor Greathelm -->
            <polygon points="84,72 96,38 112,62 126,30 140,62 156,38 168,72" fill="url(#gold)" stroke="#0B0E14" stroke-width="4"/>
            <path d="M80 72 L172 72 L166 154 L126 176 L86 154 Z" fill="#2A3142" stroke="#0B0E14" stroke-width="5"/>
            <!-- Glowing Furnace Visor Slit -->
            <path d="M94 104 L126 114 L158 104 L154 120 L126 128 L98 120 Z" fill="#0B0E14"/>
            <path d="M100 110 L126 118 L152 110" fill="none" stroke="#FF8A4C" stroke-width="5" stroke-linecap="round"/>
            <line x1="126" y1="124" x2="126" y2="164" stroke="url(#gold)" stroke-width="4"/>
            """,
        ),
    }
    for key, (glow, bg, accent, body) in enemies.items():
        _write_svg(f"enemies/{key}.svg", _framed_icon_svg(body, glow, bg, accent))


def generate_new_relics() -> None:
    relics = {
        "bloodfire_cleaver": (
            "#FF8A4C",
            "#241618",
            "#F6C85F",
            """
            <!-- Diagonal Heavy Molten Cleaver Axe -->
            <line x1="58" y1="204" x2="196" y2="58" stroke="#5C4033" stroke-width="14" stroke-linecap="round"/>
            <line x1="58" y1="204" x2="196" y2="58" stroke="url(#gold)" stroke-width="4" stroke-linecap="round"/>
            <!-- Sweeping Double-Bevel Cleaver Blade -->
            <path d="M132 72 C178 46 218 76 214 134 C202 162 174 176 144 166 L118 118 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="5"/>
            <path d="M188 68 C212 90 214 122 198 150" fill="none" stroke="url(#crimson)" stroke-width="9" stroke-linecap="round"/>
            <path d="M190 72 C208 92 210 120 198 146" fill="none" stroke="#FFE69B" stroke-width="3" stroke-linecap="round"/>
            <!-- Cleave Shockwave Arc -->
            <path d="M74 62 C110 30 170 28 212 58" fill="none" stroke="#FF8A4C" stroke-width="4" stroke-dasharray="10 6" stroke-linecap="round"/>
            <circle cx="58" cy="204" r="12" fill="url(#gold)" stroke="#0B0E14" stroke-width="3.5"/>
            """,
        ),
        "thornmail_sigil": (
            "#6BBF7A",
            "#15201A",
            "#F6C85F",
            """
            <!-- Armored Briar-Thorn Ring & Spiked Gauntlet Sigil -->
            <circle cx="128" cy="128" r="72" fill="none" stroke="url(#iron)" stroke-width="14"/>
            <circle cx="128" cy="128" r="72" fill="none" stroke="url(#venom)" stroke-width="4"/>
            <!-- Outer Iron Thorns -->
            <polygon points="128,24 118,56 138,56" fill="url(#iron)" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="128,232 118,200 138,200" fill="url(#iron)" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="24,128 56,118 56,138" fill="url(#iron)" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="232,128 200,118 200,138" fill="url(#iron)" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="56,56 84,70 70,84" fill="#6BBF7A" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="200,56 172,70 186,84" fill="#6BBF7A" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="56,200 84,186 70,172" fill="#6BBF7A" stroke="#0B0E14" stroke-width="3"/>
            <polygon points="200,200 172,186 186,172" fill="#6BBF7A" stroke="#0B0E14" stroke-width="3"/>
            <!-- Central Emerald Core -->
            <polygon points="128,84 162,128 128,172 94,128" fill="url(#venom)" stroke="#0B0E14" stroke-width="4"/>
            <polygon points="128,100 148,128 128,156 108,128" fill="#FFE69B" fill-opacity="0.65"/>
            """,
        ),
        "reapers_aegis": (
            "#56D4E0",
            "#141D29",
            "#56D4E0",
            """
            <!-- Dark Iron Kite Shield with Cyan Spectral Runes -->
            <path d="M56 54 L128 36 L200 54 L192 146 C188 186 162 214 128 230 C94 214 68 186 64 146 Z" fill="url(#iron)" stroke="#0B0E14" stroke-width="6"/>
            <path d="M72 68 L128 54 L184 68 L178 142 C174 174 154 196 128 210 C102 196 82 174 78 142 Z" fill="#172030" stroke="url(#gold)" stroke-width="3.5"/>
            <!-- Glowing Cyan Spectral Barrier Crest -->
            <polygon points="128,74 158,124 128,184 98,124" fill="#56D4E0" fill-opacity="0.32" stroke="#56D4E0" stroke-width="4"/>
            <circle cx="128" cy="124" r="14" fill="#E0F7FA"/>
            <path d="M90 100 L166 100 M96 148 L160 148" stroke="url(#gold)" stroke-width="3" stroke-linecap="round"/>
            """,
        ),
    }
    for key, (glow, bg, accent, body) in relics.items():
        _write_svg(f"relics/{key}.svg", _framed_icon_svg(body, glow, bg, accent))


if __name__ == "__main__":
    generate_enemy_archetypes()
    generate_new_relics()
    print("Generated 6 enemy archetype SVGs and 3 Swarm-Synergy relic SVGs.")
