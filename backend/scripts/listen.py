"""Talk to the agent from the terminal: speech to text with Vosk, words fed one at a time.

    cd backend
    pip install -r requirements-voice.txt          # vosk and sounddevice (optional, not needed by the agent)
    python scripts/listen.py --download             # once: the small Indian-English model (37 MB) into backend/models/
    python scripts/listen.py                        # speak; a 2-second silence ends the request and the answer is printed
    python scripts/listen.py --wav request.wav      # the same from a recording (16-bit mono PCM)
    python scripts/listen.py --max-wasted-searches 1 --agent hybrid

Vosk is a streaming recogniser: it reports the words heard so far while you are still speaking. A word
is passed to the agent only once it cannot change any more (`WordStream`): every word but the last one
being said, and every word once the pause makes the result final. That is what lets the agent react in
the middle of a sentence, which is the point of the challenge. The agent itself is unchanged and needs
none of these packages; this script and the page's microphone button are the only voice parts.

Brand names: the model has no pronunciation for the shop's brands, so it writes what it heard ("looms see"). Words that
sound like exactly one brand are put back as that brand and the substitution is printed (`BrandStream`, `--no-brand-ear`
turns it off); two brands, Audora and Horavo, are too short to match safely.

Limits: speech models make mistakes, and an unusual word (a brand name) may be heard as another one. The
words are printed as they are fed, so you can see what the agent was given.
"""
import argparse
import json
import queue
import sys
import urllib.request
import wave
import zipfile
from pathlib import Path
from typing import Iterable, Iterator, List, Optional

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ask import Asker  # noqa: E402
from anticipatory.phonetic import BrandEar  # noqa: E402

MODEL_NAME = "vosk-model-small-en-in-0.4"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
MODEL_DIR = BACKEND / "models" / MODEL_NAME
SAMPLE_RATE = 16000


class WordStream:
    """Turns the recogniser's growing transcript into the words that are safe to send, once each.

    `update(text, final)` is given everything heard so far in the current request. It returns the words
    that have just become stable: all but the last word of an interim result (the recogniser may still be
    revising the word it is in the middle of) and every word of a final result. A word already returned
    is never returned again, and a revision of an earlier word is ignored (it was already sent)."""

    def __init__(self) -> None:
        self.sent = 0

    def update(self, text: str, final: bool = False) -> List[str]:
        words = text.split()
        stable = words if final else words[:-1]
        new = stable[self.sent:]
        self.sent += len(new)
        return new

    def reset(self) -> None:
        self.sent = 0


def listen_words(chunks: Iterable[bytes], recognizer, pause_seconds: float = 2.0,
                 block_seconds: float = 0.25) -> Iterator[tuple]:
    """(word, False) for every word that becomes stable, and (None, True) when the request is over.

    A request is over after `pause_seconds` of real silence, not at the recogniser's own short pauses
    (about half a second): "beige Loomsy sneakers ... size ten ... under four thousand" with breaths
    between the parts is one request. `recognizer` has Vosk's methods: AcceptWaveform(bytes) -> bool,
    PartialResult(), Result(), FinalResult(). `block_seconds` is the length of one audio chunk."""
    stream, quiet, open_request = WordStream(), 0.0, False
    for chunk in chunks:
        if recognizer.AcceptWaveform(chunk):
            words = stream.update(json.loads(recognizer.Result()).get("text", ""), final=True)
            stream.reset()
            speaking = False
        else:
            partial = json.loads(recognizer.PartialResult()).get("partial", "")
            words, speaking = stream.update(partial, final=False), bool(partial.strip())
        for word in words:
            yield word, False
        open_request = open_request or bool(words) or speaking
        quiet = 0.0 if (words or speaking) else quiet + block_seconds
        if open_request and quiet >= pause_seconds:
            yield None, True
            open_request, quiet = False, 0.0
    tail = json.loads(recognizer.FinalResult()).get("text", "") if hasattr(recognizer, "FinalResult") else ""
    for word in stream.update(tail, final=True):
        yield word, False
        open_request = True
    if open_request:
        yield None, True


def wav_chunks(path: Path, block: int = 4000) -> Iterator[bytes]:
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise SystemExit("the recording must be mono, 16-bit PCM")
        while True:
            data = wav.readframes(block)
            if not data:
                return
            yield data


def microphone_chunks(block: int = 4000) -> Iterator[bytes]:
    try:
        import sounddevice
    except (ImportError, OSError) as err:
        raise SystemExit(f"the microphone needs `pip install sounddevice` and PortAudio: {err}")
    audio: "queue.Queue[bytes]" = queue.Queue()
    with sounddevice.RawInputStream(samplerate=SAMPLE_RATE, blocksize=block, dtype="int16", channels=1,
                                    callback=lambda data, frames, time, status: audio.put(bytes(data))):
        while True:
            yield audio.get()


def download_model() -> None:
    MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
    archive = MODEL_DIR.parent / f"{MODEL_NAME}.zip"
    print(f"downloading {MODEL_URL} (37 MB) ...")
    urllib.request.urlretrieve(MODEL_URL, archive)
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():                   # refuse paths that leave the folder
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise SystemExit(f"unsafe path in the archive: {name}")
        bundle.extractall(MODEL_DIR.parent)
    archive.unlink()
    print(f"model ready in {MODEL_DIR}")


def shop_vocabulary() -> List[str]:
    """The words the recogniser is limited to: the shop's own (categories, colours, brands), the number
    words, the cue and marker words of `grammar.py`, and the little words of a request. "[unk]" absorbs
    everything else. The small model has no pronunciation for the 18 brand names, so Vosk ignores those
    words; the colours, categories, numbers and cues are the gain."""
    import re
    from anticipatory.grammar import (AFTERTHOUGHT_WORDS, ANNOUNCING_CONNECTORS, CORRECTION_MARKER_WORDS,
                                      PRICE_CEILING_CUES, PRICE_FLOOR_CUES, SIZE_CUES)
    from anticipatory.lexicon import load_rows
    from anticipatory.numbers import _WORDS
    words = set()
    for row in load_rows():
        for column in ("brand", "category", "colour"):
            words.update(re.split(r"[\s-]+", row[column].lower()))
    words |= {w for w, (_, _, language) in _WORDS.items() if language == "en"}
    words |= {w for cue in PRICE_CEILING_CUES | PRICE_FLOOR_CUES for w in cue} | SIZE_CUES
    words |= CORRECTION_MARKER_WORDS | AFTERTHOUGHT_WORDS | ANNOUNCING_CONNECTORS
    words |= {"i", "want", "need", "show", "me", "a", "an", "the", "for", "get", "find", "looking", "please",
              "small", "medium", "large", "extra", "double", "make", "that", "to", "of", "from", "under",
              "size", "nine", "ten", "eleven", "twelve", "rupees", "thousand", "hundred", "k"}
    return sorted(w for w in words if w.isalpha()) + ["[unk]"]


def load_recognizer(model_dir: Path, limit_vocabulary: bool = True):
    try:
        import vosk
    except ImportError:
        raise SystemExit("speech input needs `pip install -r requirements-voice.txt` (vosk)")
    if not model_dir.exists():
        raise SystemExit(f"no speech model in {model_dir}; run `python scripts/listen.py --download` once")
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(model_dir))
    if limit_vocabulary:
        # only words the model can pronounce: it has none of the shop's brand names, and asking for them
        # would only make Vosk print a warning for each
        known = [w for w in shop_vocabulary() if w == "[unk]" or model.vosk_model_find_word(w) >= 0]
        return vosk.KaldiRecognizer(model, SAMPLE_RATE, json.dumps(known))
    return vosk.KaldiRecognizer(model, SAMPLE_RATE)


class BrandStream:
    """Puts the shop's brand names back into what the recogniser heard.

    The speech model has no pronunciation for "Loomsy", so it writes "looms see" or "lumsy". Words the
    shop does not use are held for a moment (at most two), and when they, with the next word, sound like
    exactly one brand (`BrandEar`), they are replaced by it. A match waits one more word to see whether a
    longer one follows ("looms" already sounds like Loomsy, "looms see" does too and takes both words).
    Words the shop knows pass at once, so only an unfamiliar word costs a word of delay. Each replacement
    comes with a note to print: it is a GUESS."""

    def __init__(self, brands: Iterable[str], known: Iterable[str]):
        self.ear = BrandEar(brands)
        self.known = set(known)
        self.held: List[str] = []
        self.pending: Optional[str] = None            # the brand the held words sound like, not yet emitted

    def _plain(self, words: List[str]) -> List[tuple]:
        return [(w, None) for w in words]

    def _hit(self, words: List[str]):
        hit = self.ear.longest(words)
        if hit and not all(w in self.known for w in words[-hit[1]:]):     # never from shop words alone
            return hit
        return None

    def _emit_pending(self) -> List[tuple]:
        heard, brand = self.held, self.pending
        self.held, self.pending = [], None
        note = f"heard \"{' '.join(heard)}\", read as {brand}"
        return [(part, note if i == 0 else None) for i, part in enumerate(brand.split())]

    def push(self, word: str) -> List[tuple]:
        """[(word, note)] ready to feed after hearing `word`; note is None unless a brand was put back."""
        candidate = self.held + [word]
        hit = self._hit(candidate)
        if hit:
            brand, size = hit
            out = self._plain(candidate[:-size])
            self.held, self.pending = candidate[-size:], brand
            return out
        out = self._emit_pending() if self.pending else []
        candidate = self.held + [word]                 # whatever is still held, plus the new word
        hit = self._hit(candidate)
        if hit:
            brand, size = hit
            out += self._plain(candidate[:-size])
            self.held, self.pending = candidate[-size:], brand
            return out
        if word in self.known:
            out += self._plain(self.held) + [(word, None)]
            self.held = []
            return out
        self.held.append(word)
        while len(self.held) > BrandEar.MAX_WORDS - 1:
            out.append((self.held.pop(0), None))
        return out

    def flush(self) -> List[tuple]:
        if self.pending:
            return self._emit_pending()
        out, self.held = self._plain(self.held), []
        return out


def run(chunks: Iterable[bytes], recognizer, agent: str = "hybrid", out=print, max_wasted_searches: Optional[int] = None,
        once: bool = False, pause_seconds: float = 2.0, brand_ear: bool = True) -> int:
    """Feed the heard words to the agent; print the answer after each long pause. Returns requests answered."""
    from anticipatory.lexicon import load_rows
    asker, answered = Asker(agent, out, max_wasted_searches), 0
    stream = BrandStream({r["brand"] for r in load_rows()}, [w for w in shop_vocabulary() if w != "[unk]"]) \
        if brand_ear else None

    def feed(items):
        for word, note in items:
            if note:
                out(f"  [{note}]")
            asker.feed(word)

    for word, over in listen_words(chunks, recognizer, pause_seconds):
        if word:
            feed(stream.push(word) if stream else [(word, None)])
        if over:
            if stream:
                feed(stream.flush())
            if asker.words:
                asker.finish()
                answered += 1
                if once:
                    return answered
                asker.start()
                out("\n(listening for the next request, Ctrl-C to stop)")
    return answered


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--download", action="store_true", help="download the speech model (37 MB), then exit")
    parser.add_argument("--model", default=str(MODEL_DIR), help="folder of a Vosk model")
    parser.add_argument("--wav", help="a recording to read instead of the microphone")
    parser.add_argument("--agent", choices=("hybrid", "heuristic", "learned"), default="hybrid")
    parser.add_argument("--max-wasted-searches", type=int, metavar="N", choices=range(0, 11))
    parser.add_argument("--once", action="store_true", help="stop after the first request")
    parser.add_argument("--pause", type=float, default=2.0, metavar="SECONDS",
                        help="silence that ends a request (default 2); shorter pauses inside it are ignored")
    parser.add_argument("--no-brand-ear", action="store_true",
                        help="do not put brand names back by sound (\"looms see\" -> Loomsy)")
    parser.add_argument("--open-vocabulary", action="store_true",
                        help="do not limit the recogniser to the shop's words")
    args = parser.parse_args(argv)
    if args.download:
        download_model()
        return 0
    recognizer = load_recognizer(Path(args.model), not args.open_vocabulary)
    chunks = wav_chunks(Path(args.wav)) if args.wav else microphone_chunks()
    if not args.wav:
        print("Listening... say a request, e.g. 'beige Loomsy sneakers size ten under four thousand', then stay quiet for two seconds.")
    try:
        run(chunks, recognizer, args.agent, print, args.max_wasted_searches, args.once, args.pause, not args.no_brand_ear)
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
