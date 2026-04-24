"""
Visual Language Palette — IS6144 Portfolio

Colour definitions grounded in drawing culture.
Each colour carries a semantic register, not just a visual one.
"""

import numpy as np

# ── Primary drawing instruments ────────────────────────────────────────────────

BLACK  = (26,  26,  26)   # Definitive. Primary structure, load-bearing lines.
GREY_D = (70,  70,  70)   # Dark grey — strong secondary structure.
GREY_M = (130, 130, 130)  # Mid grey — supporting context.
GREY_L = (185, 185, 185)  # Light grey — ambient background, distant context.
BROWN  = (139, 90,  43)   # Material and warm. Physicality implied even as a line.
NAVY   = (28,  43,  74)   # Precise and deep. Technical pen tradition.

# ── Accent ─────────────────────────────────────────────────────────────────────

RUST   = (196, 98,  45)   # Editorial. One or two uses per drawing maximum.

# ── Background ─────────────────────────────────────────────────────────────────

PAPER  = (245, 240, 232)  # Warm off-white — the drawing surface.

# ── Palette as ordered list (used for quantisation) ────────────────────────────
# Order matters: colours earlier in the list are preferred in ambiguous cases.

PALETTE = [
    BLACK,
    GREY_D,
    GREY_M,
    GREY_L,
    BROWN,
    NAVY,
    PAPER,
    # RUST is excluded from general quantisation — applied only by AI pass or manually
]

PALETTE_WITH_RUST = PALETTE + [RUST]


def nearest_palette_colour(rgb: tuple, include_rust: bool = False) -> tuple:
    """Return the nearest palette colour to the given RGB tuple."""
    pool = PALETTE_WITH_RUST if include_rust else PALETTE
    arr = np.array(pool, dtype=np.float32)
    target = np.array(rgb, dtype=np.float32)
    distances = np.linalg.norm(arr - target, axis=1)
    return pool[int(np.argmin(distances))]


def hex_to_rgb(hex_str: str) -> tuple:
    hex_str = hex_str.lstrip('#')
    return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb: tuple) -> str:
    return '#{:02x}{:02x}{:02x}'.format(*rgb)


# Hex equivalents for reference / UI use
HEX = {
    'black':   '#1a1a1a',
    'grey_d':  '#464646',
    'grey_m':  '#828282',
    'grey_l':  '#b9b9b9',
    'brown':   '#8b5a2b',
    'navy':    '#1c2b4a',
    'rust':    '#c4622d',
    'paper':   '#f5f0e8',
}
