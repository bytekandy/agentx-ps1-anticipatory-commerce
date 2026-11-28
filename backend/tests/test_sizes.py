"""Letter sizes said in words are read by rule (sizes.py), not from a list."""
import unittest

from anticipatory import lexicon as lexicon_module
from anticipatory.lexicon import Lexicon, load_gaps, load_generated, load_rows
from anticipatory.sizes import read_size
from anticipatory.tokens import tokenize_text

SIZES = frozenset({"XS", "S", "M", "L", "XL", "XXL"})


def read(text):
    return read_size(tokenize_text(text), 0, SIZES)


class SizeRuleTest(unittest.TestCase):
    def test_a_base_alone(self):
        self.assertEqual(read("small"), ("S", 1))
        self.assertEqual(read("medium"), ("M", 1))
        self.assertEqual(read("med"), ("M", 1))
        self.assertEqual(read("large"), ("L", 1))

    def test_the_x_is_counted_however_it_is_said(self):
        for text, size, used in (("extra large", "XL", 2), ("extra small", "XS", 2), ("x large", "XL", 2),
                                 ("xx large", "XXL", 2), ("xlarge", "XL", 1), ("xsmall", "XS", 1),
                                 ("xxlarge", "XXL", 1), ("2xl", "XXL", 1), ("x-large", "XL", 1),
                                 ("extra-large", "XL", 1), ("extra extra large", "XXL", 3)):
            with self.subTest(text=text):
                self.assertEqual(read(text), (size, used))

    def test_double_doubles_what_follows(self):
        self.assertEqual(read("double xl"), ("XXL", 2))
        self.assertEqual(read("double extra large"), ("XXL", 3))

    def test_a_size_the_shop_does_not_have_is_not_read(self):
        for text in ("3xl", "4xl", "extra medium", "xxs", "triple xl"):
            with self.subTest(text=text):
                self.assertIsNone(read(text))

    def test_catalogue_values_and_other_words_are_left_to_the_lexicon(self):
        for text in ("s", "m", "l", "xl", "xxl", "xs", "extra", "shirt", "blue"):
            with self.subTest(text=text):
                self.assertIsNone(read(text))

    def test_the_lexicon_uses_it_with_the_synonym_confidence(self):
        lex = Lexicon(load_rows())
        match = lex.lookup(tokenize_text("extra large shirt"), 0)
        self.assertEqual((match.slot, match.value, match.length, match.kind), ("size", "XL", 2, "synonym"))


class NoHandTablesTest(unittest.TestCase):
    def test_the_synonym_tables_are_gone(self):
        for name in ("CATEGORY_SYNONYMS", "COLOUR_SYNONYMS", "SIZE_SYNONYMS", "SHADE_SYNONYMS", "COLOUR_WORD_SHADES"):
            self.assertFalse(hasattr(lexicon_module, name), name)

    def test_the_gap_file_holds_only_measured_words(self):
        import json
        from pathlib import Path
        raw = json.loads((Path(lexicon_module.DEFAULT_GAPS_PATH)).read_text(encoding="utf-8"))
        listed = {w for slot in ("category", "colour") for ws in raw[slot].values() for w in ws}
        self.assertEqual(listed, set(raw["measured"]))
        self.assertLess(len(listed), 40)

    def test_gap_words_are_read_as_synonyms(self):
        lex = Lexicon(load_rows())
        self.assertEqual(lex.lookup(tokenize_text("floaters"), 0).kind, "synonym")
        self.assertEqual(lex.lookup(tokenize_text("navy blue"), 0).value, "navy")

    def test_a_word_two_sources_give_to_different_values_is_dropped(self):
        words = [w for slot in load_generated().values() for ws in slot.values() for w in ws]
        for slot in load_generated().values():
            seen = {}
            for value, ws in slot.items():
                for w in ws:
                    self.assertNotIn(w, seen, f"{w}: {seen.get(w)} and {value}")
                    seen[w] = value
        self.assertTrue(words)


if __name__ == "__main__":
    unittest.main()
