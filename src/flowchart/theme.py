"""Visual palette, colors, and typography defaults for course flowcharts."""

# Light fills (tints of the Okabe-Ito palette) that keep black text legible.
PALETTE = (
    "#b3d5e8",  # blue
    "#fae2b3",  # orange
    "#b3e2d5",  # bluish green
    "#f0d7e5",  # reddish purple
    "#fbf7c6",  # yellow
    "#e0e0e0",  # gray
    "#f3cfb3",  # vermillion
    "#cce9f8",  # sky blue
)

# Matching dark fills for adaptive SVG rendering on dark backgrounds.
DARK_PALETTE = {
    "#b3d5e8": "#163245",  # blue
    "#fae2b3": "#422e0c",  # orange
    "#b3e2d5": "#133b31",  # bluish green
    "#f0d7e5": "#3d2134",  # reddish purple
    "#fbf7c6": "#3d380e",  # yellow
    "#e0e0e0": "#242424",  # gray
    "#f3cfb3": "#442414",  # vermillion
    "#cce9f8": "#18384a",  # sky blue
}

# Line colors by light fill, as (light mode, dark mode). Other fills use EDGE_COLOR.
LINE_PALETTE = {
    "#b3d5e8": ("#0072b2", "#6cb4e4"),  # blue
    "#fae2b3": ("#c65a00", "#ee9a4d"),  # orange
    "#b3e2d5": ("#00805f", "#4fc3a1"),  # bluish green
    "#f0d7e5": ("#a8487f", "#dd8fbd"),  # reddish purple
    "#fbf7c6": ("#7f7a35", "#c4bd72"),  # yellow
    "#e0e0e0": ("#6b6b6b", "#b0b0b0"),  # gray
    "#f3cfb3": ("#a02c1c", "#f0806a"),  # vermillion
    "#cce9f8": ("#2580b0", "#9ad4f5"),  # sky blue
}

# White fills, including the page itself, turn this color on dark backgrounds.
DARK_CANVAS = "#0e0e0e"

# The charts use a monospaced font (Iosevka, set in the Makefile) whose
# glyphs are half an em wide; JSON web layouts override this via --char-aspect.
CHAR_ASPECT = 0.5
CODE_FONT_SIZE = 13
TITLE_FONT_SIZE = 13
META_FONT_SIZE = 11
COMPACT_CODE_FONT_SIZE = 11
COMPACT_TITLE_FONT_SIZE = 11
COMPACT_META_FONT_SIZE = 10
CELL_PADDING = 4
MAX_TITLE_WIDTH = 28

TEXT_COLOR = "#111111"
MUTED_TEXT_COLOR = "#444444"
BORDER_COLOR = "#555555"
EDGE_COLOR = "#555555"
BAND_COLOR = "#f5f5f5"
DARK_BAND_COLOR = "#191919"
