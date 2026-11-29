"""Putting brand names back by sound (anticipatory/phonetic.py and listen.BrandStream)."""
import sys
import unittest
from pathlib import Path

from anticipatory.lexicon import load_rows
from anticipatory.phonetic import BrandEar, sound_key

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import listen  # noqa: E402

BRANDS = {r["brand"] for r in load_rows()}
EAR = BrandEar(BRANDS)


class SoundKeyTest(unittest.TestCase):
    def test_spellings_that_sound_alike_share_a_key(self):
        self.assertEqual(sound_key("Loomsy"), sound_key("looms see"))
        self.assertEqual(sound_key("Loomsy"), sound_key("lumsy"))
        self.assertEqual(sound_key("Pacevo"), sound_key("pay see vo"))
        self.assertEqual(sound_key("Strydo"), sound_key("stride o"))

    def test_digraphs_and_silent_letters(self):
        self.assertEqual(sound_key("phone"), sound_key("fone"))
        self.assertEqual(sound_key("knight"), sound_key("nite"))
        self.assertEqual(sound_key("Ledgerly"), "ljrl")

    def test_nothing_to_hear(self):
        self.assertEqual(sound_key(""), "")
        self.assertEqual(sound_key("123 ..."), "")


class BrandEarTest(unittest.TestCase):
    def test_what_a_recogniser_plausibly_writes_for_a_brand(self):
        for heard, brand in ((["looms", "see"], "Loomsy"), (["lumsy"], "Loomsy"), (["pay", "see", "vo"], "Pacevo"),
                             (["stride", "o"], "Strydo"), (["sent", "trail"], "Zentrail"), (["tick", "ra"], "Tikkra"),
                             (["tan", "are", "oh"], "Tanaro"), (["son", "quill"], "Sonquil"), (["ledger", "lee"], "Ledgerly"),
                             (["carry", "fell"], "Carrafel"), (["pack", "wise"], "Packwise"), (["urban", "ix"], "Urbanyx"),
                             (["kay", "sar", "loom"], "Kesar Loom"), (["mary", "in"], "Mehrin"), (["north", "left"], "Northweft")):
            with self.subTest(heard=heard):
                self.assertEqual(EAR.match(heard), brand)

    def test_a_shop_word_or_a_short_sound_is_never_a_brand(self):
        for heard in (["black"], ["size"], ["tan"], ["blue"], ["under"], ["a"], ["ten"]):
            with self.subTest(heard=heard):
                self.assertIsNone(EAR.match(heard))

    def test_two_brands_are_too_short_to_match_safely(self):
        self.assertIsNone(EAR.match(["a", "dora"]))          # Audora: two consonants
        self.assertIsNone(EAR.match(["hora", "vo"]))         # Horavo: two consonants

    def test_an_ambiguous_sound_is_not_guessed(self):
        two = BrandEar(["Tanaro", "Tenero"])
        self.assertIsNone(two.match(["tan", "are", "oh"]))

    def test_the_longest_window_wins(self):
        self.assertEqual(EAR.longest(["i", "want", "looms", "see"]), ("Loomsy", 2))


KNOWN = [w for w in listen.shop_vocabulary() if w != "[unk]"]


def feed(words):
    stream, out = listen.BrandStream(BRANDS, KNOWN), []
    for w in words:
        out += stream.push(w)
    return out + stream.flush()


class BrandStreamTest(unittest.TestCase):
    def test_a_brand_said_as_two_words_is_put_back_with_a_note(self):
        out = feed("beige looms see sneakers size ten".split())
        self.assertEqual([w for w, _ in out], ["beige", "Loomsy", "sneakers", "size", "ten"])
        self.assertEqual([n for _, n in out if n], ['heard "looms see", read as Loomsy'])

    def test_words_the_shop_knows_pass_at_once(self):
        stream = listen.BrandStream(BRANDS, KNOWN)
        self.assertEqual(stream.push("beige"), [("beige", None)])
        self.assertEqual(stream.push("size"), [("size", None)])

    def test_an_unfamiliar_word_is_held_one_word_then_released(self):
        stream = listen.BrandStream(BRANDS, KNOWN)
        self.assertEqual(stream.push("zebra"), [])
        self.assertEqual(stream.push("shoes"), [("zebra", None), ("shoes", None)])

    def test_nothing_is_lost_at_the_end(self):
        self.assertEqual([w for w, _ in feed(["zebra"])], ["zebra"])

    def test_a_two_word_brand_is_fed_as_two_words(self):
        out = feed("kay sar loom kurta".split())
        self.assertEqual([w for w, _ in out], ["Kesar", "Loom", "kurta"])

    def test_a_request_with_no_brand_is_unchanged(self):
        words = "black running shoes size nine under two thousand rupees".split()
        self.assertEqual([w for w, _ in feed(words)], words)

    def test_a_request_said_without_a_brand_never_gets_one(self):
        # words that are all shop words are never read as a brand, whatever they sound like
        words = "tan ten under black".split()
        self.assertEqual([w for w, _ in feed(words)], words)


class SpokenBrandEndToEndTest(unittest.TestCase):
    def test_a_misheard_brand_still_finds_the_product(self):
        from tests.test_listen import FakeRecognizer, request_steps
        steps = request_steps("beige looms see sneakers size ten under four thousand please")
        lines = []
        original = listen.listen_words
        listen.listen_words = lambda c, r, pause_seconds=2.0, block_seconds=0.25: original(c, r, 0.5, 0.25)
        try:
            listen.run([b"x"] * len(steps), FakeRecognizer(steps), out=lines.append, once=True)
        finally:
            listen.listen_words = original
        out = "\n".join(lines)
        self.assertIn('[heard "looms see", read as Loomsy]', out)
        self.assertIn("Final answer: Loomsy Street Sneakers, Beige", out)

    def test_it_can_be_turned_off(self):
        from tests.test_listen import FakeRecognizer, request_steps
        steps = request_steps("beige looms see sneakers size ten")
        lines = []
        original = listen.listen_words
        listen.listen_words = lambda c, r, pause_seconds=2.0, block_seconds=0.25: original(c, r, 0.5, 0.25)
        try:
            listen.run([b"x"] * len(steps), FakeRecognizer(steps), out=lines.append, once=True, brand_ear=False)
        finally:
            listen.listen_words = original
        self.assertNotIn("read as", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
