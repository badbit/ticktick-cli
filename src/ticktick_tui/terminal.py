"""Display-only compatibility for terminals with inconsistent emoji widths."""
from functools import lru_cache
import re

from rich.cells import cell_len, set_cell_size
from rich.segment import Segment
from textual.filter import LineFilter


# Include joiners, variation selectors, modifiers and emoji tag sequences.
# Keep accents, CJK, box drawing and ordinary punctuation intact.
_ICONS = re.compile(
    "[\u200d\u20e3\u2300-\u23ff\u2600-\u27ff\ufe0e\ufe0f"
    "\U0001f000-\U0001faff\U000e0020-\U000e007f]+"
)


@lru_cache(maxsize=2048)
def plain_icons(text: str) -> str:
    def replace(match):
        width = cell_len(match.group())
        return "*" + " " * (width - 1) if width else ""

    result = _ICONS.sub(replace, text)
    # Selectors may modify an ASCII character just outside a matched run (keycaps).
    return set_cell_size(result, cell_len(text)) if result != text else text


class PlainIconsFilter(LineFilter):
    """Replace rendered icons at the same cell width, never source/editor values."""

    def apply(self, segments, background):
        return [
            segment if segment.control else Segment(plain_icons(segment.text), segment.style)
            for segment in segments
        ]
