"""One key for the many ways people write the same Hindi word in Roman letters.

Hindi has no fixed Roman spelling: the colour "neela" is typed neela, nila, neelaa, neeli; the number
"chhe" is chhe, che, chhah. Two spellings of one word share a KEY: the word with the differences writers
are free to make taken out. The key is made by applying the rules below in order. Each rule is one fact
about how Hindi is written in Roman letters, and a function so it can be read, tested and changed alone.

(An earlier version kept these as a table of replacements. As rules they say WHY, and a rule can do what
a table cannot, like collapsing any run of repeated letters.)

Checked against 30,000 spelling variants of the same Hindi word from the Dakshina dataset: the key merges
about a third of them and almost never merges two different words (`scripts/dakshina_probe.py`); making
the rules more eager merges more variants but joins words that are not the same.
"""
import re
from typing import Callable, Tuple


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
