"""Correcting the words before they are read: four named steps, in this order.

A shopper types "Pacevo's", "neelaa", "snekers", "Northwest", or says "dus number" and "hare sneakers".
Before any slot is read, the words go through the steps below. Each step is one function that takes the
tokens and returns tokens; none of them knows what a colour or a category is.

  1. `drop_possessives`      "Pacevo's"  -> "Pacevo"
  2. `gloss_hindi`           "neelaa"    -> "blue"    (a Hindi word read through its English meaning;
                             another Roman spelling is found through the romanisation key)
  3. `correct_typos`         "snekers"   -> "sneakers" (noisy-channel spelling correction, `spelling.py`)
  4. `correct_misspelt_brands` "Northwest" -> "Northweft" (a capitalised unexplained word near a brand)

`correct_words` returns the corrected tokens and two records: which words a spelling fix changed (their
mentions are guesses) and which a translation changed (also guesses; `firm` when the word has one
possible meaning).
"""
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Dict, FrozenSet, List, Optional, Sequence, Tuple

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
    tokens, glossed = gloss_hindi(tokens, lexicon)
    tokens, corrected = correct_typos(tokens, lexicon)
    tokens, corrected = correct_misspelt_brands(tokens, corrected, lexicon)
    return CorrectedWords(tokens, corrected, glossed)


def correct_typos(tokens: List[Token], lexicon: Lexicon) -> Tuple[List[Token], FrozenSet[int]]:
    """Noisy-channel spelling correction of the words that name a product (`spelling.py`)."""
    return lexicon.corrector.correct_tokens(tokens)


# ----------------------------------------------------------------------------- romanisation key
# One key for the many ways people write the same Hindi word in Roman letters. Hindi has no fixed Roman
# spelling: the colour "neela" is typed neela, nila, neelaa, neeli; the number "chhe" is chhe, che, chhah.
# Two spellings of one word share a KEY: the word with the differences writers are free to make taken out.
# Each rule below is one fact about how Hindi is written in Roman letters, and a function so it can be
# read, tested and changed alone. Checked against 30,000 spelling variants from the Dakshina dataset: the
# key merges about a third of them and almost never merges two different words (`scripts/dakshina_probe.py`).

def aspirated_ch_is_written_with_or_without_the_h(word: str) -> str:
    """Hindi has a plain "ch" and an aspirated "chh"; many writers use one for both ("chhota", "chota")."""
    return word.replace("chh", "ch")


def a_long_vowel_is_written_with_a_doubled_letter(word: str) -> str:
    """A long vowel is often written doubled: "aa" is a long "a", "ii" and "ee" a long "i", "uu" and "oo" a
    long "u" ("kaala"/"kala", "neela"/"nila", "bhoora"/"bhura"). The length is not part of the word's
    identity for matching, so the doubled form becomes the short one."""
    for long_form, short_form in (("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u")):
        word = word.replace(long_form, short_form)
    return word


def v_and_w_are_one_sound(word: str) -> str:
    """Hindi has one sound where English has "v" and "w": "paanch hazaar" has neither contrast, "vale" and
    "wale" are the same word."""
    return word.replace("w", "v")


def a_repeated_letter_or_ch_is_written_once(word: str) -> str:
    """Hindi spelling doubles consonants for length ("chhabbis"/"chhabis", "pachchis"/"pachis"): a run of
    one letter, or of the two-letter "ch", counts once."""
    return re.sub(r"(ch)\1+", r"\1", re.sub(r"(.)\1+", r"\1", word))


KEY_RULES: Tuple[Callable[[str], str], ...] = (
    aspirated_ch_is_written_with_or_without_the_h,
    a_long_vowel_is_written_with_a_doubled_letter,
    v_and_w_are_one_sound,
    a_repeated_letter_or_ch_is_written_once,
)


def romanisation_key(word: str) -> str:
    """The key of `word`: two spellings of one Hindi word have the same key."""
    word = word.lower()
    for rule in KEY_RULES:
        word = rule(word)
    return word


# ----------------------------------------------------------------------------- Hinglish dictionary
# `data/hinglish_dictionary.tsv` is built by `scripts/build_hinglish_dictionary.py` from three public
# sources chained together: Dakshina (how Hindi is typed in Roman letters), MUSE and Wiktionary (what
# each Hindi word means in English). Each line is `roman<TAB>count<TAB>english,english,...`, the most
# attested Hindi word first (so "kala" gives black before art). `gloss_hindi` takes the first meaning its
# English side can use; a spelling Dakshina never saw ("baarah") is found through the romanisation key.

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "hinglish_dictionary.tsv"


class HinglishDictionary:
    def __init__(self, entries: Dict[str, Tuple[int, List[str]]]):
        self._entries = entries
        self._key = romanisation_key
        by_key: Dict[str, Tuple[int, str]] = {}
        for roman, (count, _) in entries.items():
            k = romanisation_key(roman)
            if k not in by_key or count > by_key[k][0]:
                by_key[k] = (count, roman)
        self._by_key = {k: roman for k, (_, roman) in by_key.items()}

    @classmethod
    def load(cls, path: Optional[Path] = None) -> Optional["HinglishDictionary"]:
        """The dictionary, or None when the file is missing (the agent then reads as before)."""
        try:
            entries = {}
            for line in (path or DEFAULT_PATH).read_text(encoding="utf-8").splitlines():
                roman, count, english = line.split("\t")
                entries[roman] = (int(count), english.split(","))
            return cls(entries)
        except (OSError, ValueError):
            return None

    def meanings(self, roman: str) -> List[str]:
        """English meanings of the spelling, or of the most-used attested spelling that shares its
        romanisation key. Empty if there are none."""
        if roman in self._entries:
            return self._entries[roman][1]
        similar = self._by_key.get(self._key(roman))
        return self._entries[similar][1] if similar else []
