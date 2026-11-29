"""The romanisation key is made of named rules, each one a fact about how Hindi is written in Roman letters."""
import unittest

from anticipatory import romanisation as r


class RuleTest(unittest.TestCase):
    def test_aspirated_ch(self):
        self.assertEqual(r.aspirated_ch_is_written_with_or_without_the_h("chhota"), "chota")
        self.assertEqual(r.aspirated_ch_is_written_with_or_without_the_h("chandi"), "chandi")

    def test_long_vowels(self):
        for typed, short in (("kaala", "kala"), ("neela", "nila"), ("bhoora", "bhura"), ("niilaa", "nila"),
                             ("suuraj", "suraj")):
            with self.subTest(typed=typed):
                self.assertEqual(r.a_long_vowel_is_written_with_a_doubled_letter(typed).replace("aa", "a"), short)

    def test_v_and_w(self):
        self.assertEqual(r.v_and_w_are_one_sound("wale"), "vale")
        self.assertEqual(r.v_and_w_are_one_sound("vale"), "vale")

    def test_repeated_letters(self):
        self.assertEqual(r.a_repeated_letter_or_ch_is_written_once("pachchis"), "pachis")
        self.assertEqual(r.a_repeated_letter_or_ch_is_written_once("kaaaala"), "kala")
        self.assertEqual(r.a_repeated_letter_or_ch_is_written_once("size"), "size")

    def test_the_key_applies_the_rules_in_order(self):
        self.assertEqual(r.romanisation_key("Chhota"), "chota")
        self.assertEqual(r.romanisation_key("neelaa"), r.romanisation_key("nila"))
        self.assertEqual(r.romanisation_key("pachchis"), r.romanisation_key("pachis"))
        self.assertEqual(r.romanisation_key("wale"), r.romanisation_key("vale"))

    def test_different_words_keep_different_keys(self):
        self.assertNotEqual(r.romanisation_key("neela"), r.romanisation_key("peela"))
        self.assertNotEqual(r.romanisation_key("kala"), r.romanisation_key("kali"))

    def test_every_rule_has_a_reason_written_down(self):
        for rule in r.KEY_RULES:
            self.assertTrue(rule.__doc__ and len(rule.__doc__) > 40, rule.__name__)

    def test_it_matches_the_old_table_version_except_for_a_doubled_ch(self):
        old = (("chh", "ch"), ("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("w", "v"))
        import re

        def table_key(word):
            word = word.lower()
            for a, b in old:
                word = word.replace(a, b)
            return re.sub(r"(.)\1+", r"\1", word)
        # the same as the old replacement table, except that a doubled "ch" now counts once too
        for word in ("neelaa", "kaalaa", "chhota", "bhooraa", "wale", "jootey", "hazaar", "baarah"):
            self.assertEqual(r.romanisation_key(word), table_key(word), word)


if __name__ == "__main__":
    unittest.main()
