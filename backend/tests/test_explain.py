"""`anticipatory/explain.py`: the plain-words account of what the agent made of each word."""
import unittest

from anticipatory.config import DEFAULT_CONFIG
from anticipatory.explain import explain_words, waiting_for
from anticipatory.lexicon import Lexicon
from anticipatory.state import FilterState


def notes_for(text):
    lexicon = Lexicon.from_catalogue()
    state = FilterState(lexicon, DEFAULT_CONFIG)
    for word in text.split():
        state.push(word)
    return {n.word: n for n in explain_words(state.tokens, state.snapshot, lexicon, DEFAULT_CONFIG)}, state


class ExplainTests(unittest.TestCase):
    def test_understood_ignored_and_cue(self):
        notes, _ = notes_for("please grey sneakers size 9")
        self.assertEqual(notes["please"].verdict, "ignored")
        self.assertEqual(notes["grey"].verdict, "understood")
        self.assertIn("colour = grey", notes["grey"].detail)
        self.assertEqual(notes["size"].verdict, "cue")
        self.assertEqual(notes["9"].verdict, "understood")

    def test_a_misspelt_word_is_called_corrected(self):
        notes, _ = notes_for("grey sneekers")
        self.assertEqual(notes["sneekers"].verdict, "corrected")
        self.assertIn("no early commit", notes["sneekers"].detail)

    def test_an_unknown_brand_is_flagged(self):
        notes, state = notes_for("beige Zorgo sneakers")
        self.assertEqual(notes["Zorgo"].verdict, "not in the shop")
        self.assertIn("not in the shop", waiting_for(state.snapshot))

    def test_a_correction_cue(self):
        notes, _ = notes_for("black oops white")
        self.assertEqual(notes["oops"].verdict, "correction cue")

    def test_one_note_per_word(self):
        notes, state = notes_for("shoes under 2k")
        self.assertEqual(len(notes), len(state.tokens))

    def test_ask_prints_a_recap(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import ask
        lines = []
        ask.ask("beige Zorgo sneakers size ten", out=lines.append)
        text = "\n".join(lines)
        self.assertIn("Asked for but not in the shop: Zorgo", text)
        self.assertIn("leaves it out", text)


class TraceNotesTest(unittest.TestCase):
    def test_each_word_event_carries_its_notes_and_the_reason_for_waiting(self):
        from anticipatory.agent import AnticipatoryAgent
        from anticipatory.policy import InMemoryCatalog
        from anticipatory.lexicon import load_rows
        agent = AnticipatoryAgent(InMemoryCatalog(load_rows()))
        agent.start("t")
        agent.observe("beige")
        agent.observe("Zorgo")
        record = agent.trace[-1].to_dict()
        self.assertEqual([n["verdict"] for n in record["notes"]], ["not in the shop"])
        self.assertIn("not in the shop", record["holding_back"])
        self.assertEqual(agent.trace[0].to_dict()["notes"][0]["verdict"], "understood")


class UnmatchedTest(unittest.TestCase):
    """What the answer gives up when nothing in the shop fits every filter."""

    PRODUCT = {"category": "shirts", "colour": "black", "size": "XS", "brand": "Loomsy", "price": 1599}

    def test_a_filter_the_answer_does_not_have_is_named(self):
        from anticipatory.explain import unmatched
        asked = {"category": "shirts", "colour": "blue", "size": "XS", "brand": "Loomsy", "max_price": 2000}
        self.assertEqual(unmatched(asked, self.PRODUCT), ["colour: asked blue, the answer is black"])

    def test_a_budget_the_answer_goes_over_is_named_and_a_perfect_answer_is_clean(self):
        from anticipatory.explain import unmatched
        self.assertEqual(unmatched({"max_price": 1000}, self.PRODUCT),
                         ["budget: asked up to Rs. 1000, the answer costs Rs. 1599"])
        self.assertEqual(unmatched({"category": "Shirts", "colour": None, "max_price": 2000}, self.PRODUCT), [])
        self.assertEqual(unmatched({"colour": "blue"}, None), [])

    def test_the_final_event_carries_it(self):
        from server.service import StreamService
        final = StreamService().run("black Pacevo sneakers size 9 under 100".split())[-1]
        self.assertTrue(any(line.startswith("budget") for line in final["not_matched"]), final["not_matched"])


class GuessWarningTest(unittest.TestCase):
    """An answer that is a guess is shown, with a warning that cannot be mistaken for a commit."""

    ROWS = [{"category": "shirts", "colour": "black", "size": "XS", "brand": "Loomsy", "price": 1599},
            {"category": "shirts", "colour": "black", "size": "M", "brand": "Loomsy", "price": 999},
            {"category": "caps", "colour": "red", "size": "", "brand": "Pacevo", "price": 350}]

    def warn(self, filters, product=0):
        from anticipatory.explain import guess_warning
        return guess_warning(filters, self.ROWS[product], self.ROWS)

    def test_the_three_kinds_of_guess_and_the_one_that_is_not(self):
        self.assertIn("placeholder", self.warn({}))
        self.assertIn("closest one", self.warn({"colour": "blue"}))
        self.assertIn("2 products fit", self.warn({"category": "shirts", "colour": "black"}))
        self.assertIsNone(self.warn({"category": "shirts", "size": "XS"}))          # exactly one fits

    def test_every_warning_starts_the_same_way_and_no_product_means_no_warning(self):
        from anticipatory.explain import GUESS, guess_warning
        self.assertTrue(self.warn({}).startswith(GUESS) and "might be wrong" in GUESS)
        self.assertIsNone(guess_warning({}, None, self.ROWS))

    def test_hey_gets_a_product_and_the_warning_through_the_interface(self):
        from server.service import StreamService
        final = StreamService().run(["hey"])[-1]
        self.assertIsNotNone(final["product"])
        self.assertIn("might be wrong", final["guess_warning"])
        sure = StreamService().run("hi, I want Loomsy navy blue casual sneakers within forty five hundred, size 7 if you have it".split())[-1]
        self.assertIsNone(sure["guess_warning"])


class TraceRequestTest(unittest.TestCase):
    def test_the_trace_shows_every_stage_and_the_commit(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import trace_request
        lines = []
        final = trace_request.trace("beige Loomsy sneakers size 10 under 3000 please do hurry", out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(final, "P0081")
        for stage in ("tokens:", "corrections:", "mentions:", "state:", "policy:", "notes:", ">>> COMMIT P0081", "FINAL: P0081"):
            self.assertIn(stage, text)
        self.assertEqual(text.count("already committed"), 2)             # "do" and "hurry"


if __name__ == "__main__":
    unittest.main()
