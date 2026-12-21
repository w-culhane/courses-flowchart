"""Shared text measurement, title wrapping, and timeline layout helpers."""

from collections.abc import Sequence
import textwrap

from .models import Term
from .theme import (
    CELL_PADDING,
    CHAR_ASPECT,
    CODE_FONT_SIZE,
    COMPACT_CODE_FONT_SIZE,
    COMPACT_META_FONT_SIZE,
    COMPACT_TITLE_FONT_SIZE,
    MAX_TITLE_WIDTH,
    META_FONT_SIZE,
    TITLE_FONT_SIZE,
)


def font_sizes(compact: bool = False) -> tuple[int, int, int]:
    """Return (code, title, meta) point sizes for standard or compact cards."""
    if compact:
        return COMPACT_CODE_FONT_SIZE, COMPACT_TITLE_FONT_SIZE, COMPACT_META_FONT_SIZE
    return CODE_FONT_SIZE, TITLE_FONT_SIZE, META_FONT_SIZE


def char_width(point_size: float, char_aspect: float = CHAR_ASPECT) -> float:
    return point_size * char_aspect


def text_cell_width(
    text: str,
    point_size: float,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
) -> float:
    return char_width(point_size, char_aspect) * len(text) + 2 * cell_padding + 1


def wrap_title(title: str, max_width: int) -> list[str]:
    """Wrap long course titles into balanced lines."""
    if len(title) <= max_width:
        return [title]
    initial = textwrap.wrap(title, width=max_width, break_long_words=False)
    target_lines = len(initial)
    if target_lines <= 1:
        return initial
    # Narrow the wrap width as far as possible without adding another line so
    # multi-line titles look visually balanced rather than ragged.
    longest_word = max(len(word) for word in title.split())
    for width in range(max(longest_word, len(title) // target_lines), max_width):
        wrapped = textwrap.wrap(title, width=width, break_long_words=False)
        if len(wrapped) <= target_lines:
            return wrapped
    return initial


def course_title_lines(
    header: tuple[str, str, str],
    title: str,
    *,
    wrap: bool = True,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    code_font_size: int = CODE_FONT_SIZE,
    title_font_size: int = TITLE_FONT_SIZE,
    meta_font_size: int = META_FONT_SIZE,
) -> tuple[list[str], float, float]:
    """Compute wrapped title lines, instructor width, and extra title width."""
    code, instructor, credits_text = header
    code_w = text_cell_width(code, code_font_size, char_aspect, cell_padding)
    instr_w = (
        text_cell_width(instructor, meta_font_size, char_aspect, cell_padding)
        if instructor
        else 0.0
    )
    credits_w = text_cell_width(credits_text, meta_font_size, char_aspect, cell_padding)
    header_w = code_w + instr_w + credits_w

    # Don't wrap a title that already fits within the header's natural width.
    header_title_chars = int(
        (header_w - 2 * cell_padding - 1)
        / char_width(title_font_size, char_aspect)
    )
    wrap_limit = max(max_title_width, header_title_chars)
    title_lines = wrap_title(title, wrap_limit) if wrap else [title]

    title_w = max(
        text_cell_width(line, title_font_size, char_aspect, cell_padding)
        for line in title_lines
    )
    return title_lines, instr_w, title_w - header_w


def term_label_id(term: Term, position: str) -> str:
    return f"{term.name} ({position})"


def use_dual_timeline(terms: Sequence[Term]) -> bool:
    """Repeat term labels at top and bottom when a chart is tall or wide."""
    return len(terms) >= 6 or any(len(term.courses) >= 5 for term in terms)
