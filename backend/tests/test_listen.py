"""Speech to text in the terminal (scripts/listen.py): the word stream, with a fake recogniser."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import listen  # noqa: E402


class FakeRecognizer:
    """Plays back a script: each chunk is the next (partial_text, result_text_or_None) step."""

    def __init__(self, steps):
        self.steps, self.i, self.last = steps, -1, ("", None)

    def AcceptWaveform(self, chunk):
        self.i += 1
        self.last = self.steps[self.i]
        return self.last[1] is not None

    def PartialResult(self):
        return json.dumps({"partial": self.last[0]})

    def Result(self):
        return json.dumps({"text": self.last[1] or ""})

    def FinalResult(self):
        return json.dumps({"text": ""})


class WordStreamTest(unittest.TestCase):
    def test_the_word_being_said_is_held_back(self):
        s = listen.WordStream()
        self.assertEqual(s.update("beige", False), [])
        self.assertEqual(s.update("beige loomsy", False), ["beige"])
        self.assertEqual(s.update("beige loomsy sneakers", False), ["loomsy"])

    def test_a_final_result_releases_everything_once(self):
        s = listen.WordStream()
        s.update("beige loomsy sneakers", False)
        self.assertEqual(s.update("beige loomsy sneakers size ten", True), ["sneakers", "size", "ten"])
        self.assertEqual(s.update("beige loomsy sneakers size ten", True), [])

    def test_a_revision_of_a_word_already_sent_is_ignored(self):
        s = listen.WordStream()
        s.update("black shoe size", False)
        self.assertEqual(s.update("black shoes size nine", False), ["size"])

    def test_reset_starts_a_new_request(self):
        s = listen.WordStream()
        s.update("one two three", True)
        s.reset()
        self.assertEqual(s.update("four five", True), ["four", "five"])


QUIET = ("", None)            # a chunk of silence: nothing being said, nothing heard
PAUSE = dict(pause_seconds=0.5, block_seconds=0.25)       # two quiet chunks end a request in these tests


def words_of(steps, **kw):
    return list(listen.listen_words([b"x"] * len(steps), FakeRecognizer(steps), **{**PAUSE, **kw}))


class ListenWordsTest(unittest.TestCase):
    def test_words_arrive_before_the_recogniser_pauses_and_a_long_silence_ends_the_request(self):
        steps = [("beige", None), ("beige loomsy", None), ("beige loomsy sneakers", None),
                 ("", "beige loomsy sneakers size ten"), QUIET, QUIET]
        got = words_of(steps)
        self.assertEqual([w for w, _ in got], ["beige", "loomsy", "sneakers", "size", "ten", None])
        self.assertEqual([over for _, over in got], [False] * 5 + [True])

    def test_the_recogniser_pausing_inside_a_request_does_not_end_it(self):
        # Vosk ends an utterance after about half a second; the shopper is still going
        steps = [("", "beige loomsy sneakers"), QUIET, ("", "size ten"), QUIET, ("", "under four thousand"), QUIET, QUIET]
        got = words_of(steps)
        self.assertEqual([w for w, _ in got if w],
                         ["beige", "loomsy", "sneakers", "size", "ten", "under", "four", "thousand"])
        self.assertEqual(sum(1 for _, over in got if over), 1)

    def test_two_requests_separated_by_a_long_silence(self):
        steps = [("", "black cap"), QUIET, QUIET, QUIET, ("", "white wallet"), QUIET, QUIET]
        got = words_of(steps)
        self.assertEqual([(w, over) for w, over in got],
                         [("black", False), ("cap", False), (None, True), ("white", False), ("wallet", False), (None, True)])

    def test_silence_alone_is_never_a_request(self):
        self.assertEqual(words_of([QUIET] * 6), [])

    def test_a_request_cut_off_by_the_end_of_the_recording_still_ends(self):
        got = words_of([("", "black cap")])
        self.assertEqual([w for w, _ in got], ["black", "cap", None])


def request_steps(text):
    words = text.split()
    return [(" ".join(words[:i]), None) for i in range(1, len(words))] + [("", " ".join(words)), QUIET, QUIET]


class RunTest(unittest.TestCase):
    def drive(self, text, **kw):
        lines = []
        steps = request_steps(text)
        original = listen.listen_words
        listen.listen_words = lambda chunks, rec, pause_seconds=2.0, block_seconds=0.25: original(
            chunks, rec, 0.5, 0.25)
        try:
            answered = listen.run([b"x"] * len(steps), FakeRecognizer(steps), out=lines.append, once=True, **kw)
        finally:
            listen.listen_words = original
        return answered, "\n".join(lines)

    def test_a_spoken_request_gets_the_same_answer_as_a_typed_one(self):
        answered, out = self.drive("beige Loomsy sneakers size ten under four thousand please")
        self.assertEqual(answered, 1)
        self.assertIn("COMMIT after word", out)                  # the agent reacted before the pause
        self.assertIn("Final answer: Loomsy Street Sneakers, Beige", out)

    def test_the_search_limit_applies_to_spoken_requests(self):
        _, out = self.drive("beige Loomsy sneakers size ten under four thousand please", max_wasted_searches=0)
        self.assertNotIn("COMMIT after word", out)
        self.assertIn("(limit: 0 wasted)", out)

    def test_words_it_cannot_use_get_an_honest_answer_not_a_random_product(self):
        answered, out = self.drive("my name is and carrot")
        self.assertEqual(answered, 1)
        self.assertIn("I did not understand anything I can search for (heard: my name is and carrot)", out)
        self.assertNotIn("Final answer", out)


class VocabularyTest(unittest.TestCase):
    def test_the_recogniser_is_limited_to_the_shops_words(self):
        words = listen.shop_vocabulary()
        for expected in ("beige", "sneakers", "navy", "under", "thousand", "ten", "size", "[unk]"):
            self.assertIn(expected, words)
        self.assertNotIn("pizza", words)
        self.assertEqual(words, sorted(words[:-1]) + ["[unk]"])


class RealRecognizerTest(unittest.TestCase):
    """Only when the speech model is installed (`python scripts/listen.py --download`)."""

    def test_vosk_reads_a_recording_word_by_word(self):
        if not listen.MODEL_DIR.exists():
            self.skipTest("no speech model downloaded")
        try:
            import vosk  # noqa: F401
        except ImportError:
            self.skipTest("vosk is not installed")
        import struct
        import tempfile
        import wave
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "silence.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(listen.SAMPLE_RATE)
                w.writeframes(struct.pack("<h", 0) * listen.SAMPLE_RATE)
            recognizer = listen.load_recognizer(listen.MODEL_DIR)
            self.assertEqual(list(listen.listen_words(listen.wav_chunks(path), recognizer)), [])   # silence: nothing


if __name__ == "__main__":
    unittest.main()
