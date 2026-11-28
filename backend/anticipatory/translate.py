"""Hinglish to English, word by word: the meanings of a romanised Hindi word.

`data/hinglish_dictionary.tsv` is built by `scripts/build_hinglish_dictionary.py` from three public
sources chained together: Dakshina (how Hindi is typed in Roman letters), MUSE and Wiktionary (what
each Hindi word means in English). Each line is `roman<TAB>count<TAB>english,english,...`, the most
attested Hindi word first (so "kala" gives black before art).

The reader (`slots._gloss_hindi`) takes the first meaning its English side can use and lets the
existing English reader do the rest; nothing here knows what a colour or a category is. A spelling
Dakshina never saw ("baarah") is looked up through the romanisation key (`transliteration_key`):
the most-used attested spelling with the same key ("barah") supplies the meanings.
"""
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "hinglish_dictionary.tsv"


class HinglishDictionary:
    def __init__(self, entries: Dict[str, Tuple[int, List[str]]]):
        from .lexicon import transliteration_key
        self._entries = entries
        self._key = transliteration_key
        by_key: Dict[str, Tuple[int, str]] = {}
        for roman, (count, _) in entries.items():
            k = transliteration_key(roman)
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
