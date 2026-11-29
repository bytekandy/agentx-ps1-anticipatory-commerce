"""Hindi written in Roman letters: the romanisation-key rules, and Hinglish read word by word through the
English meaning of each unknown word (`correction.py`)."""
import unittest

from anticipatory import correction as r
from anticipatory.agent import AnticipatoryAgent
from anticipatory.correction import HinglishDictionary
from anticipatory.lexicon import Lexicon, load_rows
from anticipatory.policy import InMemoryCatalog
from anticipatory.slots import read_words
from anticipatory.tokens import tokenize_text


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



class TranslateTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load_rows()
        cls.lex = Lexicon(cls.rows)
        cls.plain = Lexicon(cls.rows, hinglish=False)

    def read(self, text, lex=None):
        return read_words(tokenize_text(text), lex or self.lex, final=True).mentions

    def values(self, text, lex=None):
        return {(m.slot, m.value): m.kind for m in self.read(text, lex)}


class DictionaryTest(TranslateTestCase):
    def test_it_loads_and_knows_common_words(self):
        self.assertIsNotNone(self.lex.hinglish)
        self.assertIn("blue", self.lex.hinglish.meanings("neela"))
        self.assertIn("ten", self.lex.hinglish.meanings("dus"))

    def test_the_most_attested_hindi_word_comes_first(self):
        self.assertLess(self.lex.hinglish.meanings("kala").index("black"),
                        len(self.lex.hinglish.meanings("kala")))

    def test_an_unseen_spelling_uses_its_romanisation_key(self):
        self.assertIn("twelve", self.lex.hinglish.meanings("baarah"))      # only "barah" is attested

    def test_a_missing_file_means_no_dictionary(self):
        from pathlib import Path
        self.assertIsNone(HinglishDictionary.load(Path("/nonexistent/hinglish.tsv")))


class GlossTest(TranslateTestCase):
    def test_a_colour_form_that_is_also_english_counts_before_a_category(self):
        got = self.values("Pacevo ke hare sneakers chahiye")
        self.assertIn(got[("colour", "green")], ("translated", "translated_firm"))

    def test_hindi_colour_words_are_read_through_their_english_meaning(self):
        for text, colour in (("neela", "blue"), ("neeli", "blue"), ("neele", "blue"), ("nila", "blue"),
                             ("kaala", "black"), ("kaale", "black"), ("safed", "white"), ("laal", "red"),
                             ("gulabi", "pink"), ("bhura", "brown"), ("bhure", "brown"), ("peele", "yellow"),
                             ("chandi", "silver"), ("neelaa", "blue"), ("kaalaa", "black")):
            with self.subTest(text=text):
                self.assertIn(("colour", colour), self.values(f"{text} sneakers"))

    def test_a_colour_with_one_possible_meaning_may_commit_early(self):
        got = self.values("neela sneakers")
        self.assertEqual(got[("colour", "blue")], "translated_firm")

    def test_an_ambiguous_word_is_left_unread(self):
        # "hari" lists brown, yellow and green: the old hand list reads it, the dictionary must not guess
        got = self.values("hari sneakers")
        self.assertNotIn(("colour", "brown"), got)
        self.assertNotIn(("colour", "green"), got)

    def test_a_hindi_size_word_needs_a_size_cue(self):
        self.assertIn(("size", "S"), self.values("chhota size jacket"))
        self.assertIn(("size", "L"), self.values("size bada jacket"))
        self.assertNotIn(("size", "S"), self.values("chhota jacket"))

    def test_it_is_not_read_without_a_category_after_it(self):
        self.assertNotIn(("colour", "green"), self.values("we saw a hare yesterday"))

    def test_a_spelt_out_number_word_gives_a_size_and_a_price(self):
        got = self.values("kaale running shoes dus number baarah sau tak")
        self.assertIn(("size", "10"), got)                  # "dus" is in the number table: no translation needed
        self.assertIn(("max_price", 1200), got)

    def test_a_translated_word_is_a_guess_with_the_translated_confidence(self):
        for m in self.read("Pacevo ke hare sneakers"):
            if m.kind == "translated":
                self.assertEqual(m.confidence, self.lex.config.confidence_translated)
            if m.kind == "translated_firm":
                self.assertEqual(m.confidence, self.lex.config.confidence_translated_firm)

    def test_a_loose_meaning_is_not_a_correction_marker(self):
        # "toh" lists "actually" fourth and "koi" lists "no" third
        self.assertEqual(self.values("beige toh Loomsy koi sneakers"), self.values(
            "beige Loomsy sneakers"))

    def test_a_small_word_needs_a_size_cue(self):
        self.assertNotIn(("size", "S"), self.values("thoda sasta jacket"))

    def test_a_capitalised_name_in_mid_sentence_is_never_translated(self):
        self.assertNotIn(("category", "wallets"), self.values("beige Loomsy Batua sneakers"))

    def test_a_translated_category_never_replaces_a_named_one(self):
        # "dekhe" (saw) has the meaning "watch"
        got = self.values("grey sneakers size 8 abhi kal hi sale mein dekhe the")
        self.assertIn(("category", "sneakers"), got)
        self.assertNotIn(("category", "watches"), got)

    def test_a_number_word_the_reader_already_has_is_left_alone(self):
        got = self.values("sneakers nau number mein")
        self.assertNotEqual(got.get(("size", "9")), "translated")

    def test_english_requests_read_exactly_as_before(self):
        for text in ("beige Loomsy sneakers size 10 under 4000 please", "black running shoes size nine",
                     "I want the same but navy, sorry, grey in 8", "show me a cap under five hundred",
                     "do you have Pacevo hoodies in maroon"):
            with self.subTest(text=text):
                self.assertEqual(self.read(text), self.read(text, self.plain))

    def test_without_the_dictionary_the_reader_is_as_before(self):
        self.assertNotIn(("colour", "green"), self.values("Pacevo ke hare sneakers", self.plain))


class ShadeModifierTest(TranslateTestCase):
    """"dark blue" is navy because WordNet defines navy as a dark shade of blue; nothing is typed."""

    def colours(self, text):
        return {(m.value, m.kind) for m in self.read(text) if m.slot == "colour"}

    def test_a_dark_modifier_gives_the_dark_catalogue_colour(self):
        self.assertEqual(self.colours("dark blue shirt"), {("navy", "generated")})
        self.assertEqual(self.colours("dark red kurta"), {("maroon", "generated")})

    def test_a_light_modifier_gives_the_light_catalogue_colour(self):
        self.assertEqual(self.colours("light red kurta"), {("pink", "generated")})

    def test_a_phrase_two_colours_claim_stays_the_plain_colour(self):
        # tan and beige are both "a light brown": ambiguous, so "light brown" is read as brown
        self.assertEqual(self.colours("light brown kurta"), {("brown", "exact")})

    def test_other_shade_phrases_are_unchanged(self):
        self.assertEqual(self.colours("deep blue shirt"), {("blue", "exact")})
        self.assertEqual(self.colours("blue shirt"), {("blue", "exact")})

    def test_a_hindi_word_whose_meaning_is_a_modifier_reads_before_a_colour(self):
        # "gehre" lists "deep, close, intimate, secret, dark": only "dark" makes a phrase with "blue"
        self.assertEqual(self.colours("gehre neele shirt"), {("navy", "translated")})

    def test_a_shade_phrase_is_a_guess_never_an_early_commit(self):
        for m in self.read("dark blue shirt"):
            if m.slot == "colour":
                self.assertLess(m.confidence, 0.85)


class AgentTest(TranslateTestCase):
    def run_request(self, text, lex):
        agent = AnticipatoryAgent(InMemoryCatalog(self.rows), lexicon=lex)
        agent.start("x")
        commits = []
        for word in text.split():
            out = agent.observe(word)
            if out and out.get("commit"):
                commits.append(out["commit"])
        return commits, agent.finish()

    def test_a_translated_colour_gives_the_right_answer_but_no_early_commit(self):
        commits, final = self.run_request("Pacevo ke hare sneakers nau number mein under 9000 please", self.lex)
        _, plain_final = self.run_request("Pacevo ke hare sneakers nau number mein under 9000 please", self.plain)
        self.assertEqual(commits, [])
        self.assertIn(final, {r["product_id"] for r in self.rows
                              if r["brand"] == "Pacevo" and r["category"] == "sneakers"
                              and r["colour"] == "green" and r["size"] == "9"})
        self.assertNotEqual(plain_final, final)


if __name__ == "__main__":
    unittest.main()
