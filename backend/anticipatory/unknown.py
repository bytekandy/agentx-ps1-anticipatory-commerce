"""Constraints the shopper stated that we cannot represent: unknown brand, size, colour or style.

Our vocabulary comes from the catalogue, so "black running shoes from Nike, size 14, in purple"
holds three constraints nothing in the shop answers to. If the agent simply ignores them it may
commit to a pair of black running shoes from another brand: the shopper asked for something we
do not sell and the agent pretends not to have noticed. This module finds such words, so the
agent holds back and can say what it did not understand.

No list of brands, colours or sizes is used. A word is flagged from STRUCTURE plus two kinds of
data we already have:

  * what the shop knows: every word in the catalogue (titles and descriptions) and every word
    the lexicon understands is "explained" and never flagged ("casual", "linen", "court");
  * what English knows: the word-frequency list (`tokens.py`, from `english_words.tsv`) separates function words ("my",
    "the", "for": never flagged) from names and content words.

Three patterns, each needing an unexplained word:

  brand     after "from", "by" or "brand" (when it is capitalised or not an English word at all),
            before "brand", "ka", "wala", or any capitalised word in the middle of a sentence
            ("I want Nike shoes"). Not after "for", "on", "this" ("for Diwali", "by Friday").
  size      after a size cue ("size", "UK", "waist") when it reads as a number that is no
            catalogue size ("size 14") as an extra-large or extra-small size ("size 4XL") or as a half size ("size 10.5");
            also a size that exists but not for the category ("size 32 sandals", "size M cap").
  colour, style or brand
            a word right before a category, colour or brand word that nothing explains
            ("purple shirt", "nike sneakers", "purple Mehrin dress", "neon blue"), a word after "in" that nothing explains ("sneakers in purple"),
            or a word next to "colour" ("purple colour").

Every pattern is cautious on purpose: a false flag only costs a little earliness (the agent
waits), while a miss means committing to something the shopper did not ask for.
"""
import re
from dataclasses import dataclass
from typing import List, Optional, Set

from .config import DEFAULT_CONFIG, Config
from .grammar import (BRAND_FOLLOWERS, BRAND_INTRODUCERS, FILTER_NAME_WORDS, SIZE_CUES,
                      WORDS_BEFORE_A_NON_BRAND_NAME)
from .lexicon import Lexicon
from .numbers import read_number
from .slots import Reading
from .tokens import EnglishWords, english_words

_EXTRA_SIZE = re.compile(r"^(\d*x+[sl]|\d+x[sl])$")        # xxxl, xxs, 4xl, 3xs
_HALF_SIZE = re.compile(r"^\d{1,2}\.\d$")                # 10.5, 7.5: the shop has no half sizes
_COLOUR_WORDS = frozenset(word for word, name in FILTER_NAME_WORDS.items() if name == "colour")


@dataclass(frozen=True)
class Unresolved:
    kind: str        # "brand", "size" or "colour or style"
    text: str        # the word as understood (lower-cased)
    start: int       # token index
    end: int
    reason: str

    def label(self) -> str:
        return f"{self.kind}: {self.text}"


def find_unresolved(reading: Reading, lexicon: Lexicon, config: Config = DEFAULT_CONFIG,
                    english: Optional[EnglishWords] = None) -> List[Unresolved]:
    """Words in the reading that state a constraint nothing in the shop answers to."""
    cfg = config.unknown
    if not cfg.enabled:
        return []
    english = english or english_words()
    tokens = reading.tokens
    covered: Set[int] = {i for m in reading.mentions for i in range(m.start, m.end)}
    size_closers = {m.end for m in reading.mentions if m.slot == "size"}   # index just after a size
    product_starts = {m.start for m in reading.mentions
                      if m.slot in ("category", "colour", "brand")}
    out: List[Unresolved] = []

    def means_something(i: int) -> bool:
        """A romanised Hindi word with an English meaning ("saste": cheap, "shaadi": wedding): a word,
        not a name. Only a lowercase word that is no English word at all (brand names are in the
        English list: nike, tata, zara) and whose first meaning is a real English word of another
        spelling. A capitalised word in mid-sentence is never explained this way."""
        dictionary = lexicon.hinglish
        token = tokens[i]
        if dictionary is None or token.raw[:1].isupper() or english.rank(token.text) is not None:
            return False
        meanings = dictionary.meanings(token.text)
        return bool(meanings) and meanings[0] != token.text and english.rank(meanings[0]) is not None

    def plain(i: int) -> bool:
        """A word nothing explains: not understood by the lexicon, not in the shop's own text,
        not a function word, not a number."""
        text = tokens[i].text
        return (i not in covered and text.isascii() and text.isalpha()
                and len(text) >= cfg.min_length and text not in lexicon.known_words
                and text not in BRAND_INTRODUCERS and text not in BRAND_FOLLOWERS
                and text not in lexicon.catalogue_words and not means_something(i)
                and not english.is_stopword(text, cfg.stopword_rank)
                and not _EXTRA_SIZE.match(text) and read_number(tokens, i) is None)

    def uncommon(i: int) -> bool:
        """Rarer than an ordinary word. "friday", "nice" and "new" are no unknown colour or
        style; "purple", "teal" and "violet" are."""
        rank = english.rank(tokens[i].text)
        return rank is None or rank >= cfg.name_min_rank

    def name_like(i: int) -> bool:
        """What a brand looks like: capitalised or not an English word at all, and rarer than an
        ordinary word (so "Friday" and "December" are not brands)."""
        rank = english.rank(tokens[i].text)
        if rank is not None and rank < cfg.name_min_rank:
            return False
        return tokens[i].raw[:1].isupper() or rank is None

    for i, token in enumerate(tokens):
        before = tokens[i - 1] if i > 0 and not tokens[i - 1].clause_end else None
        after = tokens[i + 1] if i + 1 < len(tokens) and not token.clause_end else None

        if plain(i):
            brand = None
            if before and before.text in BRAND_INTRODUCERS and name_like(i):
                brand = f"after '{before.text}'"
            elif after and after.text in BRAND_FOLLOWERS and name_like(i):
                brand = f"before '{after.text}'"
            elif (before and token.raw[:1].isupper() and name_like(i)
                  and before.text not in WORDS_BEFORE_A_NON_BRAND_NAME):
                brand = "capitalised in mid-sentence"
            if brand:
                out.append(Unresolved("brand", token.text, i, i + 1, brand))
                continue
            if before and before.text in _COLOUR_WORDS or after and after.text in _COLOUR_WORDS:
                out.append(Unresolved("colour", token.text, i, i + 1, "next to 'colour'"))
                continue
            if (i + 1) in product_starts and after is not None and uncommon(i):
                kind = "brand" if token.raw[:1].isupper() and name_like(i) else "brand, colour or style"
                out.append(Unresolved(kind, token.text, i, i + 1, "before a product word"))
                continue
            if before and before.text == "in" and uncommon(i):        # "in purple"
                out.append(Unresolved("colour or style", token.text, i, i + 1, "after 'in'"))
                continue

        # sizes: a cue next to a size nothing answers to
        # (a cue right after a size already read, "M size", closes that size: no number follows)
        cue_before = before is not None and before.text in SIZE_CUES and (i - 1) not in size_closers
        cue_after = after is not None and after.text in SIZE_CUES and (i + 1) not in size_closers
        if (cue_before or cue_after) and i not in covered:
            reading_n = read_number(tokens, i)
            if reading_n and reading_n.value < 100 and lexicon.size_from_number(reading_n.value) is None:
                out.append(Unresolved("size", token.text, i, i + 1, "no such size in the shop"))
            elif _EXTRA_SIZE.match(token.text) or _HALF_SIZE.match(token.text):
                out.append(Unresolved("size", token.text, i, i + 1, "no such size in the shop"))
    return out
