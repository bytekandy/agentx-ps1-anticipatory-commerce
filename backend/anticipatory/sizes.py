"""Letter sizes said in words, read by rule: "small", "extra large", "double xl", "2xl", "x large".

A size is a base (small, medium, large) with a number of X in front. The X can be said as the letter
("x large", "xl"), as "extra" ("extra large"), as several ("xx large", "extra extra large") or as a
count ("2xl"); "double" doubles what follows ("double xl" is XXL, "double extra large" is XXL).
The catalogue has XS, S, M, L, XL and XXL, so a medium has no X, S and L take at most one or two, and
anything else ("4xl") is a size the shop does not have: this reader returns nothing for it and the
unknown-word detector (`unknown.py`) flags it.

Nothing here lists a phrase: `read_size` counts the X.
"""
import re
from typing import Optional, Sequence, Tuple

from .tokens import Token

_BASES = {"small": "s", "s": "s", "medium": "m", "med": "m", "m": "m", "large": "l", "l": "l"}
_GLUED = re.compile(r"^(\d*)(x*)(small|medium|med|large|s|m|l)$")     # xl, xxl, 2xl, xlarge, xsmall
_X_ONLY = re.compile(r"^x+$")                                       # x, xx
_WORD_X = {"extra": 1, "double": 2, "triple": 3}
_MAX_TOKENS = 4

# The words this reader uses, so the rest of the agent knows they are explained.
SIZE_WORDS = frozenset(_BASES) | frozenset(_WORD_X) | {"x", "xx", "xlarge", "xsmall", "xxlarge", "xxsmall"}


def _catalogue_size(base: str, x_count: int, sizes: Sequence[str]) -> Optional[str]:
    """The catalogue size for `x_count` X in front of `base` ("s", "m" or "l"), or None."""
    if base == "m":
        return "M" if x_count == 0 else None
    size = ("X" * x_count + base.upper()) if x_count else base.upper()
    return size if size in sizes else None


def read_size(tokens: Sequence[Token], start: int, sizes: Sequence[str]) -> Optional[Tuple[str, int]]:
    """A letter size spoken in words starting at tokens[start]: (catalogue size, tokens used) or None.

    `sizes` are the letter sizes of the shop. A bare "s", "m", "l" or "xl" is not read here: those
    are catalogue values, found by the lexicon itself. A hyphenated word ("x-large") counts as its
    parts."""
    multiplier, x_count, base, used = 1, 0, None, 0
    for token in tokens[start:start + _MAX_TOKENS]:
        used += 1
        for part in token.text.split("-"):
            if part in _WORD_X:
                if part == "extra":
                    x_count += multiplier
                else:
                    multiplier = _WORD_X[part]
            elif _X_ONLY.match(part):
                x_count += multiplier * len(part)
            else:
                glued = _GLUED.match(part)
                if not glued:
                    return None
                digits, xs, base_word = glued.groups()
                count = int(digits) * len(xs) if digits and xs else len(xs)          # "2xl": two X
                x_count += multiplier * count
                base = _BASES[base_word]
                break
        if base is not None:
            break
    if base is None:
        return None
    # a bare "s", "m", "l", "xs", "xl" or "xxl" is a catalogue value, not a spoken size
    if used == 1 and tokens[start].text in ("s", "m", "l", "xs", "xl", "xxl"):
        return None
    size = _catalogue_size(base, x_count, sizes)
    return (size, used) if size else None
