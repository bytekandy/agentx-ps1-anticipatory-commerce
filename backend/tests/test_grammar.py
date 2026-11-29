"""The closed word classes live in grammar.py under descriptive names; nothing else lists them."""
import unittest

from anticipatory import grammar, lexicon, slots, state, unknown
from anticipatory.lexicon import Lexicon, load_rows
from anticipatory.state import FilterState


class GrammarModuleTest(unittest.TestCase):
    def test_every_class_is_lowercase_words(self):
        for name in dir(grammar):
            value = getattr(grammar, name)
            if name.startswith("_") or not isinstance(value, (frozenset, dict)):
                continue
            words = value.keys() if isinstance(value, dict) else value
            for entry in words:
                for word in ((entry,) if isinstance(entry, str) else entry):
                    self.assertEqual(word, word.lower(), f"{name}: {word}")

    def test_the_old_names_are_gone_from_the_modules(self):
        for module, names in ((lexicon, ("PRICE_CUES", "CORRECTION_WORDS", "LATE_WORDS", "FILLER_WORDS")),
                              (slots, ("NOT_A_SIZE_AFTER", "_MIN_PRICE_CUES", "_POSTFIX_ONLY", "_POSTFIX_PRICE_CUES")),
                              (state, ("MARKER_PHRASES", "CONTRAST_WORDS", "CONNECTORS", "SLOT_WORDS",
                                       "NEGATION_WORDS", "MATERIAL_CATEGORY_WORDS"))):
            for name in names:
                self.assertFalse(hasattr(module, name), f"{module.__name__}.{name}")

    def test_the_names_say_what_the_class_does(self):
        self.assertIn(("under",), grammar.PRICE_CEILING_CUES)
        self.assertIn(("above",), grammar.PRICE_FLOOR_CUES)
        self.assertIn("year", grammar.UNITS_THAT_ARE_NOT_SIZES)
        self.assertIn("oops", grammar.CORRECTION_MARKER_WORDS)
        self.assertIn("aur", grammar.AFTERTHOUGHT_WORDS)
        self.assertIn("in", grammar.ANNOUNCING_CONNECTORS)
        self.assertEqual(grammar.FILTER_NAME_WORDS["rang"], "colour")
        self.assertIn("from", grammar.BRAND_INTRODUCERS)
        self.assertIn("ka", grammar.BRAND_FOLLOWERS)
        self.assertIn("for", grammar.WORDS_BEFORE_A_NON_BRAND_NAME)

    def test_the_name_lists_are_no_longer_in_the_config(self):
        from anticipatory.config import UnknownConfig
        for name in ("brand_introducers", "brand_followers", "words_before_a_non_brand_name"):
            self.assertFalse(hasattr(UnknownConfig(), name), name)


class NoFillerListTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lex = Lexicon(load_rows())

    def snap(self, text):
        state_ = FilterState(self.lex)
        for word in text.split():
            snapshot = state_.push(word)
        return snapshot

    def test_there_is_no_filler_list(self):
        self.assertFalse(hasattr(lexicon, "FILLER_WORDS"))

    def test_an_unknown_opener_is_flagged_and_dropped_from_the_reading(self):
        snapshot = self.snap("gimme navy Urbanyx hoodies size M thanks")
        self.assertEqual(snapshot.filters["category"], "hoodies")
        self.assertEqual(snapshot.filters["colour"], "navy")
        self.assertEqual([u.text for u in snapshot.unresolved], ["gimme"])


class GuessedCategoryTest(unittest.TestCase):
    """The denim rule is gone: a guessed category fills an empty slot and never replaces a named one."""

    @classmethod
    def setUpClass(cls):
        cls.lex = Lexicon(load_rows())

    def category(self, text):
        state_ = FilterState(self.lex)
        for word in text.split():
            snapshot = state_.push(word)
        return snapshot.filters["category"], snapshot.guessed

    def test_denim_beside_a_named_category_is_not_jeans(self):
        self.assertEqual(self.category("denim shirt navy size M")[0], "shirts")
        self.assertEqual(self.category("navy Urbanyx shirt size M denim is fine")[0], "shirts")

    def test_denim_alone_is_jeans_but_a_guess(self):
        category, guessed = self.category("black denim size 32")
        self.assertEqual(category, "jeans")
        self.assertIn("category: jeans", guessed)


if __name__ == "__main__":
    unittest.main()


class OneRankForNamesTest(unittest.TestCase):
    def test_the_two_brand_rank_limits_are_one_number(self):
        from anticipatory.config import COMMON_NAME_RANK, DEFAULT_CONFIG
        self.assertEqual(DEFAULT_CONFIG.spelling.brand_min_english_rank, COMMON_NAME_RANK)
        self.assertEqual(DEFAULT_CONFIG.unknown.name_min_rank, COMMON_NAME_RANK)
