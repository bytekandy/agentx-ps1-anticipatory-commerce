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


if __name__ == "__main__":
    unittest.main()
