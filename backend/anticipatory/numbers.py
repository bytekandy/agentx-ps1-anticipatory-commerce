"""Reading numbers from tokens: digits, "3.5k", and English or Hindi number words.

`read_number(tokens, start)` answers one question: does a number begin at `start`, what is its
value, how many tokens does it use, and is it *complete*?

Completeness matters because words arrive one at a time. "eight" may be a shoe size or the
start of "eight hundred"; "9" may be a size or the start of "9 hundred". A reading is
`complete` only when the next word (or a clause-ending punctuation mark) shows it cannot grow.
Whether a number is a price or a size is decided later, from context words; this module only
reads the value.

Grammar notes (kept deliberately small):
  * "twenty five hundred" = 2500, "four thousand five hundred" = 4500, "one thousand seven
    hundred" = 1700, "five hundred fifty" = 550.
  * A bare unit directly after "hundred" is not merged ("five hundred seven" stops after
    "hundred"), so "seven hundred size seven" and "five hundred. one more thing" stay apart.
  * Hindi: "satrah sau" = 1700, "paanch hazaar" = 5000, "dhai hazaar" = 2500,
    "saadhe teen hazaar" = 3500. "tees" is left out: it is also the plural of "tee".
  * "and" inside a number ("five hundred and fifty") is not supported.
"""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

from .tokens import Token

# The number words are data, not code: `data/number_words.tsv`, built by `scripts/build_number_words.py`
# (English units, teens and tens; Hinglish 1 to 100 with their Roman spellings; the multipliers
# hundred, sau, thousand, hazaar; the halves dedh and dhai; "saadhe", which adds a half).
_DATA_PATH = Path(__file__).resolve().parent / "data" / "number_words.tsv"


def _load_number_words(path: Path = _DATA_PATH) -> Dict[str, Tuple[str, float, str]]:
    """word -> (kind, value, language). A missing file leaves only digits readable."""
    words: Dict[str, Tuple[str, float, str]] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            word, value, kind, language = line.split("\t")
            words[word] = (kind, float(value), language)
    except (OSError, ValueError):
        pass
    return words


_WORDS = _load_number_words()
_ENGLISH_TENS = {w: v for w, (k, v, lang) in _WORDS.items() if k == "tens"}
_ENGLISH_UNITS = {w: v for w, (k, v, lang) in _WORDS.items() if k == "unit" and lang == "en"}
MULTIPLIER_WORDS = frozenset(w for w, (k, v, lang) in _WORDS.items() if k in ("hundred", "thousand"))

_K_FORM = re.compile(r"(\d+(?:\.\d+)?)k")
_DECIMAL = re.compile(r"\d+(?:\.\d+)?")
_PLAIN_DIGITS = re.compile(r"\d+")

# Which kind of atom may directly precede each kind. `None` means "start of the number".
_MAY_FOLLOW = {
    "unit": (None, "tens", "thousand"),
    "teen": (None, "thousand"),
    "tens": (None, "hundred", "thousand"),
    "half": (None, "thousand"),
    "hundred": (None, "unit", "teen", "tens", "half"),
    "thousand": (None, "unit", "teen", "tens", "half"),
}


@dataclass(frozen=True)
class NumberReading:
    value: int          # the number, rounded to a whole number
    length: int         # how many tokens it used
    form: str           # "digits", "k" or "words"
    complete: bool      # False while the next word could still extend it


def read_number(tokens: Sequence[Token], start: int) -> Optional[NumberReading]:
    """Read a number that begins at `tokens[start]`, or return None."""
    text = tokens[start].text
    following = tokens[start + 1].text if start + 1 < len(tokens) else None

    match = _K_FORM.fullmatch(text)
    if match:
        return NumberReading(_whole(float(match.group(1)) * 1000), 1, "k", True)

    if _DECIMAL.fullmatch(text):
        if following == "k":
            return NumberReading(_whole(float(text) * 1000), 2, "k", True)
        if following not in MULTIPLIER_WORDS:
            if not _PLAIN_DIGITS.fullmatch(text):
                return None                      # "3.5" with no unit is not a number we trust
            value = int(text)
            at_end = following is None
            # A small number at the end of the text could still become "9 hundred" or "2 k".
            complete = not (at_end and value < 100 and not tokens[start].clause_end)
            return NumberReading(value, 1, "digits", complete)

    return _read_words(tokens, start)


def _read_words(tokens: Sequence[Token], start: int) -> Optional[NumberReading]:
    total = 0.0         # thousands banked so far
    current = 0.0       # the group below one thousand being built
    last = None         # kind of the previous atom
    half_pending = False
    end = start         # index after the last fully consumed atom
    i = start
    closed = False      # a clause end or a word that cannot continue the number

    while i < len(tokens):
        following = tokens[i + 1].text if i + 1 < len(tokens) else None
        atom = _atom(tokens[i].text, following)
        if atom is None:
            closed = True
            break
        kind, value = atom

        if kind == "saadhe":                     # "saadhe teen hazaar": the next atom plus a half
            if half_pending or last not in (None, "thousand"):
                closed = True
                break
            half_pending = True
            i += 1
            continue
        if half_pending:
            if kind not in ("unit", "teen"):
                closed = True
                break
            value, kind, half_pending = value + 0.5, "half", False
        if last not in _MAY_FOLLOW[kind]:
            closed = True
            break

        if kind == "hundred":
            current = max(current, 1) * 100
        elif kind == "thousand":
            total += max(current, 1) * 1000
            current = 0.0
        else:
            current += value
        last = kind
        end = i + 1
        i += 1
        if tokens[end - 1].clause_end:
            closed = True
            break

    if end == start:
        return None
    complete = closed or i < len(tokens)
    return NumberReading(_whole(total + current), end - start, "words", complete)


def _atom(text: str, following: Optional[str]) -> Optional[Tuple[str, float]]:
    """Classify one word as a number atom: (kind, value), or None."""
    entry = _WORDS.get(text)
    if entry:
        kind, value, _ = entry
        return ("saadhe", 0) if kind == "plus_half" else (kind, value)
    if "-" in text:                              # "twenty-five"
        head, _, tail = text.partition("-")
        if head in _ENGLISH_TENS and tail in _ENGLISH_UNITS:
            return "teen", _ENGLISH_TENS[head] + _ENGLISH_UNITS[tail]
    if _DECIMAL.fullmatch(text) and following in MULTIPLIER_WORDS:   # "15 hundred", "2 thousand"
        return "unit", float(text)
    return None


def _whole(x: float) -> int:
    return int(round(x))
