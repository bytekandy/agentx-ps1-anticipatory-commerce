"""How a word sounds, roughly: a key that two spellings of one sound share, and brand matching by ear.

A speech recogniser that has never heard "Loomsy" writes what it heard: "looms see", "lumsy", "loom see".
`sound_key` keeps the consonant skeleton of a word, which is what survives such mishearings:

    loomsy -> lms      looms see -> lms      lumsy -> lms
    pacevo -> psv      pay see vo -> psv     pasivo -> psv

It is a coarse, English-leaning approximation (no dictionary, no model). `BrandEar` uses it to say which
catalogue brand, if exactly one, a run of heard words sounds like. That is a GUESS: callers must show it.
"""
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def sound_key(text: str) -> str:
    """The consonant skeleton of `text` (letters only), e.g. "Looms see" -> "lms"."""
    word = re.sub(r"[^a-z]", "", text.lower())
    for old, new in (("ph", "f"), ("ck", "k"), ("dg", "j"), ("gh", ""), ("kn", "n"), ("wr", "r"), ("wh", "w"),
                     ("qu", "kw"), ("x", "ks"), ("q", "k"), ("sh", "x"), ("ch", "x"), ("th", "t"), ("z", "s")):
        word = word.replace(old, new)
    word = re.sub(r"c(?=[eiy])", "s", word).replace("c", "k")
    word = re.sub(r"[aeiouyh]", "", word)
    return re.sub(r"(.)\1+", r"\1", word)


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


class BrandEar:
    """Which brand does a run of heard words sound like?

    A brand matches when its sound key equals the key of the words, or, for keys of four or more
    consonants, differs by one and starts with the same sound. If more than one brand matches the
    answer is None: an ambiguous sound is not guessed."""

    MAX_WORDS = 3                   # "looms see" is two heard words; three is the most considered

    def __init__(self, brands: Iterable[str]):
        self.brands = sorted(set(brands))
        self.keys: Dict[str, str] = {b: sound_key(b) for b in self.brands}

    def match(self, words: Sequence[str]) -> Optional[str]:
        key = sound_key(" ".join(words))
        if len(key) < 3:
            return None
        found = [brand for brand, k in self.keys.items()
                 if k == key or (len(k) >= 4 and len(key) >= 4 and k[0] == key[0] and _distance(k, key) == 1)]
        exact = [b for b in found if self.keys[b] == key]
        found = exact or found
        return found[0] if len(found) == 1 else None

    def longest(self, words: Sequence[str]) -> Optional[Tuple[str, int]]:
        """The brand the LAST 1 to MAX_WORDS of `words` sound like, with how many words it takes: the
        longest window wins."""
        for size in range(min(self.MAX_WORDS, len(words)), 0, -1):
            brand = self.match(words[-size:])
            if brand:
                return brand, size
        return None
