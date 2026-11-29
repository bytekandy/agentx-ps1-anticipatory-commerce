"""Correcting the words before they are read: five named steps, in this order.

A shopper types "Pacevo's", "neelaa", "snekers", "Northwest", or says "dus number" and "hare sneakers".
Before any slot is read, the words go through the steps below. Each step is one function that takes the
tokens and returns tokens; none of them knows what a colour or a category is.

  1. `drop_possessives`      "Pacevo's"  -> "Pacevo"
  2. `respell_romanised`     "neelaa"    -> "neela"   (another Roman spelling of a listed Hindi word)
  3. `gloss_hindi`           "neela"     -> "blue"    (a Hindi word read through its English meaning)
  4. `correct_typos`         "snekers"   -> "sneakers" (noisy-channel spelling correction, `spelling.py`)
  5. `correct_misspelt_brands` "Northwest" -> "Northweft" (a capitalised unexplained word near a brand)

`correct_words` returns the corrected tokens and two records: which words a spelling fix changed (their
mentions are guesses) and which a translation changed (also guesses; `firm` when the word has one
possible meaning).
"""
from dataclasses import dataclass, replace
from typing import Dict, FrozenSet, List, Sequence, Tuple

from .grammar import AFTERTHOUGHT_WORDS, CORRECTION_MARKER_WORDS, SIZE_CUES
from .lexicon import Lexicon
from .numbers import read_number
from .tokens import Token, english_words, tokenize_text


@dataclass(frozen=True)
class CorrectedWords:
    tokens: List[Token]
    spelling_corrected: FrozenSet[int]      # indexes a spelling fix changed
    glossed: Dict[int, bool]                # indexes a translation changed -> is the translation firm


def drop_possessives(tokens: Sequence[Token], lexicon: Lexicon) -> List[Token]:
    """"Pacevo's black shoes": drop the 's when what is left is a word the lexicon knows.
    ("it's" stays as it is: "it" names nothing.)"""
    out = []
    for token in tokens:
        stem = token.text[:-2] if token.text.endswith(("'s", "\u2019s")) else None
        out.append(replace(token, text=stem) if stem and stem in lexicon.known_words else token)
    return out


def respell_romanised(tokens: List[Token], lexicon: Lexicon) -> List[Token]:
    """Another romanised spelling of a listed Hindi word ("neelaa", "kaalaa", "chota") becomes the
    listed spelling, before the spell-corrector can take it for a typo (which would cost
    confidence): the two spellings are one word, not a guess."""
    out = list(tokens)
    for i, token in enumerate(tokens):
        listed = lexicon.respell(token.text)
        if listed:
            out[i] = replace(token, text=listed)
    return out


def _usable(meanings: List[str], rank: int, tokens: Sequence[Token], i: int, lexicon: Lexicon) -> bool:
    """Can the English reader use this meaning (the `rank`-th of the word's meanings) here?

    A colour, category or number word: any of the word's first meanings. A letter size ("small")
    only beside a size cue, as in English ("thoda" is "a little", not a size). A correction or
    afterthought word ("wait") only as the word's FIRST meaning: "toh" lists "actually" fourth, and
    a wrong marker holds back a right commit."""
    word = meanings[rank]
    word_tokens = tokenize_text(word)
    if len(word_tokens) != 1:
        return False
    if word in CORRECTION_MARKER_WORDS or word in AFTERTHOUGHT_WORDS:
        return rank == 0
    if read_number(word_tokens, 0) is not None:
        return True
    match = lexicon.lookup(word_tokens, 0)
    if not (match and match.length == 1):
        return False
    if match.slot == "size":
        near = [tokens[j].text for j in (i - 1, i + 1) if 0 <= j < len(tokens)]
        return any(t in SIZE_CUES for t in near)
    return True


def _firm(meanings: List[str], usable: List[int], lexicon: Lexicon) -> bool:
    """Is the translation as trustworthy as a listed synonym? Only for a colour or a number word, and
    only when the word has ONE usable meaning among its first ones: nothing else it could mean. A
    category word is never firm: category words are the ones that double as verbs and nouns."""
    if len(usable) != 1:
        return False
    word_tokens = tokenize_text(meanings[usable[0]])
    if read_number(word_tokens, 0) is not None:
        return True
    match = lexicon.lookup(word_tokens, 0)
    return bool(match and match.slot == "colour")


def _agree(meanings: List[str], usable: List[int], lexicon: Lexicon) -> bool:
    """Do all usable meanings point to the same colour or category? "hari" lists brown, yellow and
    green, so reading the first would be a coin toss: leave such a word unread."""
    pointed = set()
    for r in usable:
        word_tokens = tokenize_text(meanings[r])
        match = lexicon.lookup(word_tokens, 0)
        if match and match.length == 1 and match.slot in ("colour", "category"):
            pointed.add((match.slot, match.value))
    return len(pointed) <= 1


def gloss_hindi(tokens: List[Token], lexicon: Lexicon) -> Tuple[List[Token], Dict[int, bool]]:
    """Replace a romanised Hindi word nothing explains by the first English meaning the English
    reader can use ("neela" blue, "dus" ten); the reader then stitches the meanings as usual.

    Only a word the lexicon and the catalogue do not know, not a capitalised name in mid-sentence
    (a brand). A word that is also common English ("hare", "pile") counts only right before a
    category word ("hare sneakers"), where the English sense makes no sense."""
    dictionary = lexicon.hinglish
    if dictionary is None:
        return tokens, {}
    english = english_words()
    out, glossed = list(tokens), {}
    candidates = []                                    # words a meaning may still be found for
    for i, token in enumerate(tokens):
        text = token.text
        if (len(text) < 3 or not (text.isascii() and text.isalpha()) or text in lexicon.known_words
                or text in lexicon.catalogue_words or (i > 0 and token.raw[:1].isupper())
                or read_number([token], 0) is not None):         # a number word the reader has
            continue
        rank = english.rank(text)
        if rank is not None and rank <= 20_000:
            following = lexicon.lookup(tokens, i + 1) if i + 1 < len(tokens) else None
            if not (following and following.slot == "category"):
                continue
        candidates.append(i)
        meanings = dictionary.meanings(text)
        usable = [r for r in range(len(meanings)) if _usable(meanings, r, tokens, i, lexicon)]
        if usable and _agree(meanings, usable, lexicon):
            out[i] = replace(token, text=meanings[usable[0]])
            glossed[i] = _firm(meanings, usable, lexicon)
    # A word that is a shade modifier in one of its meanings ("gehre" can be "dark"): read it when the
    # word after it, already translated, makes a known phrase with it ("dark blue" is navy).
    for i in candidates:
        if i in glossed or i + 1 >= len(out):
            continue
        for meaning in dictionary.meanings(tokens[i].text):
            phrase = lexicon.lookup([replace(tokens[i], text=meaning), out[i + 1]], 0)
            if phrase and phrase.length == 2 and phrase.slot == "colour":
                out[i] = replace(tokens[i], text=meaning)
                glossed[i] = False
                break
    return out, glossed


def correct_misspelt_brands(tokens: List[Token], corrected: FrozenSet[int],
                    lexicon: Lexicon) -> Tuple[List[Token], FrozenSet[int]]:
    """Brand mode: a capitalised word the lexicon cannot place, long enough and not a common
    English word, may be a misspelt brand ("Northwest beige shirt" for Northweft)."""
    cfg = lexicon.corrector.cfg
    if not cfg.brand_mode:
        return tokens, corrected
    english = english_words()
    out, changed = list(tokens), set(corrected)
    for i, token in enumerate(tokens):
        text = token.text
        if (i in corrected or not token.raw[:1].isupper() or len(text) < cfg.brand_min_length
                or text in lexicon.known_words):
            continue
        rank = english.rank(text)
        if rank is not None and rank < cfg.brand_min_english_rank:
            continue
        fixed = lexicon.brand_corrector.correct(text)
        if fixed:
            out[i] = replace(token, text=fixed)
            changed.add(i)
    return out, frozenset(changed)


def correct_words(tokens: Sequence[Token], lexicon: Lexicon) -> CorrectedWords:
    """Run the five steps in order (see the module docstring)."""
    tokens = drop_possessives(tokens, lexicon)
    tokens = respell_romanised(tokens, lexicon)
    tokens, glossed = gloss_hindi(tokens, lexicon)
    tokens, corrected = correct_typos(tokens, lexicon)
    tokens, corrected = correct_misspelt_brands(tokens, corrected, lexicon)
    return CorrectedWords(tokens, corrected, glossed)


def correct_typos(tokens: List[Token], lexicon: Lexicon) -> Tuple[List[Token], FrozenSet[int]]:
    """Noisy-channel spelling correction of the words that name a product (`spelling.py`)."""
    return lexicon.corrector.correct_tokens(tokens)
