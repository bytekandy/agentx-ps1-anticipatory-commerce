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


class ListenWordsTest(unittest.TestCase):
    def test_words_arrive_before_the_pause_and_the_last_word_ends_the_request(self):
        steps = [("beige", None), ("beige loomsy", None), ("beige loomsy sneakers", None),
                 ("", "beige loomsy sneakers size ten")]
        got = list(listen.listen_words([b"x"] * len(steps), FakeRecognizer(steps)))
        self.assertEqual([w for w, _ in got], ["beige", "loomsy", "sneakers", "size", "ten"])
        self.assertEqual([over for _, over in got], [False, False, False, False, True])

    def test_two_requests_in_one_recording(self):
        steps = [("", "black cap"), ("white", None), ("", "white wallet")]
        got = list(listen.listen_words([b"x"] * 3, FakeRecognizer(steps)))
        self.assertEqual([w for w, _ in got], ["black", "cap", "white", "wallet"])
        self.assertEqual([over for _, over in got], [False, True, False, True])


class RunTest(unittest.TestCase):
    def test_a_spoken_request_gets_the_same_answer_as_a_typed_one(self):
        text = "beige Loomsy sneakers size ten under four thousand please".split()
        steps = [(" ".join(text[:i]), None) for i in range(1, len(text))] + [("", " ".join(text))]
        lines = []
        answered = listen.run([b"x"] * len(steps), FakeRecognizer(steps), out=lines.append, once=True)
        out = "\n".join(lines)
        self.assertEqual(answered, 1)
        self.assertIn("COMMIT after word", out)                  # the agent reacted before the pause
        self.assertIn("Final answer: Loomsy Street Sneakers, Beige", out)

    def test_the_search_limit_applies_to_spoken_requests(self):
        text = "beige Loomsy sneakers size ten under four thousand please".split()
        steps = [(" ".join(text[:i]), None) for i in range(1, len(text))] + [("", " ".join(text))]
        lines = []
        listen.run([b"x"] * len(steps), FakeRecognizer(steps), out=lines.append, max_wasted_searches=0, once=True)
        out = "\n".join(lines)
        self.assertNotIn("COMMIT after word", out)
        self.assertIn("(limit: 0 wasted)", out)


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
            self.assertEqual(list(listen.listen_words(listen.wav_chunks(path), recognizer)), [])   # silence: no words


if __name__ == "__main__":
    unittest.main()
