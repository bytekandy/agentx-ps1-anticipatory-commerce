"""Say, in plain words, what the agent made of each word it heard.

The reader keeps no diary of its decisions: it re-reads all the words each time. This module reads the
same words once more, with the same functions, and turns the findings into one `WordNote` per word:

  understood       the word (or phrase) filled a filter: "colour = navy"
  corrected        a misspelt word was read as the nearest word the shop knows
  translated       a Hindi word was glossed to English
  guessed          a reading with no cue behind it (a bare number): used at the end, never for an early commit
  cue              "size", "under", "above": a word that says what the next number is
  correction cue   a word such as "oops" or "no wait": the next value replaces the last one
  not in the shop  the shopper asked for something nothing in the shop answers to (an unknown brand)
  ignored          a word that names no filter ("I", "want", "please")

Nothing here changes what the agent does; it only explains it.
"""
from dataclasses import dataclass
from typing import Iterable, List, Mapping, Optional, Sequence

from .config import Config, DEFAULT_CONFIG
from .correction import correct_words
from .grammar import PRICE_CEILING_CUES, PRICE_FLOOR_CUES, SIZE_CUES
from .lexicon import Lexicon
from .slots import SlotMention, read_words
from .state import Snapshot
from .tokens import Token

_SLOT_NAMES = {"category": "category", "colour": "colour", "size": "size", "brand": "brand",
               "max_price": "budget (at most)", "min_price": "price (at least)"}
_CUE_WORDS = frozenset(SIZE_CUES) | {w for cue in PRICE_CEILING_CUES | PRICE_FLOOR_CUES for w in cue}


@dataclass(frozen=True)
class WordNote:
    word: str           # the word as it arrived
    verdict: str        # one of the labels in the module docstring
    detail: str         # a short sentence about it ("colour = navy")


def _value(mention: SlotMention) -> str:
    slot = _SLOT_NAMES.get(mention.slot, mention.slot)
    if mention.slot in ("max_price", "min_price"):
        return f"{slot} = Rs. {mention.value}"
    return f"{slot} = {mention.value}"


def _mention_note(token: Token, corrected: Token, mention: SlotMention, glossed, spelt, first: bool):
    """The note for one word inside a mention."""
    if not first:
        return "understood", "part of the same phrase"
    said = corrected.text
    if mention.kind in ("translated", "translated_firm") or any(i in glossed for i in range(mention.start, mention.end)):
        return "translated", f"{token.text!r} taken to mean {said!r}: {_value(mention)} (a guess, so no early commit)" \
            if mention.kind == "translated" else f"{token.text!r} means {said!r}: {_value(mention)}"
    if mention.kind == "fuzzy" or any(i in spelt for i in range(mention.start, mention.end)):
        return "corrected", f"{token.text!r} read as {said!r}: {_value(mention)} (a guess, so no early commit)"
    if mention.kind == "generated":
        return "guessed", f"{_value(mention)} (from a general dictionary, so no early commit)"
    if mention.via == "bare":
        return "guessed", f"{_value(mention)} (a number with no cue beside it, so no early commit)"
    extra = f" ({said!r} is another name for it)" if mention.kind == "synonym" else ""
    if not mention.complete:
        extra += " - the number may still grow"
    return "understood", _value(mention) + extra


def explain_words(tokens: Sequence[Token], snapshot: Snapshot, lexicon: Lexicon,
                  config: Config = DEFAULT_CONFIG) -> List[WordNote]:
    """One note per token, in order, for the words heard so far (`snapshot` is the reader's view of them)."""
    words = correct_words(tokens, lexicon)
    reading = read_words(tokens, lexicon, config)
    corrected_tokens = words.tokens
    by_index = {}
    for mention in sorted(reading.mentions, key=lambda m: m.start):
        for i in range(mention.start, mention.end):
            by_index.setdefault(i, (mention, i == mention.start))
    flagged = {i: u for u in snapshot.unresolved for i in range(u.start, u.end)}
    marked = {i for m in snapshot.markers for i in range(m.start, m.end)}
    notes: List[WordNote] = []
    for i, token in enumerate(tokens):
        fixed = corrected_tokens[i] if i < len(corrected_tokens) else token
        if i in flagged:
            u = flagged[i]
            notes.append(WordNote(token.raw, "not in the shop", f"{u.kind}: {u.text} ({u.reason})"))
        elif i in by_index:
            mention, first = by_index[i]
            verdict, detail = _mention_note(token, fixed, mention, words.glossed, words.spelling_corrected, first)
            notes.append(WordNote(token.raw, verdict, detail))
        elif i in marked:
            notes.append(WordNote(token.raw, "correction cue", "the next value replaces the last one"))
        elif token.text in _CUE_WORDS:
            notes.append(WordNote(token.raw, "cue", "tells what the next number is"))
        else:
            notes.append(WordNote(token.raw, "ignored", "names no filter"))
    return notes


def unmatched(filters: Mapping[str, object], product: Optional[Mapping[str, object]]) -> List[str]:
    """What was asked for that the answer does not have, one phrase each: the search relaxes a filter when nothing
    in the shop fits all of them, and the shopper should be told which one was given up."""
    if not product:
        return []
    out = []
    for slot in ("category", "colour", "brand", "size"):
        asked, got = filters.get(slot), product.get(slot)
        if asked is not None and str(asked).lower() != str(got or "").lower():
            out.append(f"{slot}: asked {asked}, the answer is {got or 'not sized'}")
    if filters.get("max_price") is not None and int(product["price"]) > int(filters["max_price"]):
        out.append(f"budget: asked up to Rs. {filters['max_price']}, the answer costs Rs. {product['price']}")
    if filters.get("min_price") is not None and int(product["price"]) < int(filters["min_price"]):
        out.append(f"price: asked at least Rs. {filters['min_price']}, the answer costs Rs. {product['price']}")
    return out


GUESS = "Guess, might be wrong: "


def fitting(filters: Mapping[str, object], rows: Iterable[Mapping[str, object]]) -> int:
    """How many catalogue products fit every filter (the kit's own rule: exact and case-insensitive,
    prices as bounds)."""
    n = 0
    for row in rows:
        ok = all(filters.get(k) is None or str(row.get(k) or "").lower() == str(filters[k]).lower()
                 for k in ("category", "colour", "brand", "size"))
        price = int(row["price"])
        ok = ok and (filters.get("max_price") is None or price <= int(filters["max_price"]))
        ok = ok and (filters.get("min_price") is None or price >= int(filters["min_price"]))
        n += ok
    return n


def guess_warning(filters: Mapping[str, object], product: Optional[Mapping[str, object]],
                  rows: Iterable[Mapping[str, object]]) -> Optional[str]:
    """A warning when the answer is a guess, worded so it cannot be mistaken for a commit: nothing in the request
    could be searched for, nothing in the shop fits everything asked (the answer is the closest), or several
    products fit and the answer is one of them. Exactly one fitting product is not a guess. It only ever
    accompanies the answer: the agent's output, and so the score, does not depend on it."""
    if not product:
        return None
    if not any(filters.get(k) is not None for k in ("category", "colour", "brand", "size", "min_price", "max_price")):
        return GUESS + "nothing in your words could be searched for, so this product is a placeholder, not a match."
    n = fitting(filters, rows)
    if n == 0:
        return GUESS + "nothing in the shop fits everything you asked, so this is the closest one."
    if n > 1:
        return GUESS + f"{n} products fit what you said, and this is one of them."
    return None


def waiting_for(snapshot: Snapshot) -> Optional[str]:
    """What the reader is holding back for, if anything: why it is not ready to commit yet."""
    if snapshot.correction_pending:
        return "a correction is on its way"
    if snapshot.pending_slots:
        return "a number that may still grow (" + ", ".join(snapshot.pending_slots) + ")"
    if snapshot.cue_pending:
        return "a cue was heard and its value has not come"
    if snapshot.unresolved:
        return "something asked for is not in the shop"
    return None
