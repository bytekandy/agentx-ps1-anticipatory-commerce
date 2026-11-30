"""Speech to words, shared by the terminal (`scripts/listen.py`) and the server's `/api/voice`.

Vosk is a streaming recogniser: it reports the words heard so far while the shopper is still speaking. A
word is passed on only once it cannot change any more (`WordStream`): every word but the last one being
said, and every word once the pause makes the result final. A request is over after ten seconds of real
silence, and listening stops after ten seconds in which nothing was said at all (`listen_words`). The small speech model has no pronunciation for the shop's brand names, so it writes
what it heard ("looms see"); words that sound like exactly one brand are put back as that brand and every
substitution is reported (`BrandStream`, by sound: `phonetic.py`).

Nothing here is needed by the agent. `vosk` is imported only when a recogniser is made, so the package
stays standard-library only until someone asks for speech.
"""
import functools
import json
from pathlib import Path
from typing import Iterable, Iterator, List, Optional

from .phonetic import BrandEar

MODEL_NAME = "vosk-model-small-en-in-0.4"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / MODEL_NAME
SAMPLE_RATE = 16000
PAUSE_SECONDS = 10.0        # silence that ends a request, and the time to wait for a first word before giving up


class VoiceUnavailable(RuntimeError):
    """Speech input cannot start: the vosk package or the speech model is missing."""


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


def listen_words(chunks: Iterable[bytes], recognizer, pause_seconds: float = PAUSE_SECONDS,
                 block_seconds: float = 0.25, on_partial=None) -> Iterator[tuple]:
    """(word, False) for every word that becomes stable, (None, True) when the request is over, and
    (None, "idle") when nothing at all was said for `pause_seconds` (the listener should stop).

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
            if on_partial:
                on_partial(partial)
            words, speaking = stream.update(partial, final=False), bool(partial.strip())
        for word in words:
            yield word, False
        open_request = open_request or bool(words) or speaking
        quiet = 0.0 if (words or speaking) else quiet + block_seconds
        if open_request and quiet >= pause_seconds:
            yield None, True
            open_request, quiet = False, 0.0
        elif not open_request and quiet >= pause_seconds:
            yield None, "idle"
            quiet = 0.0
    tail = json.loads(recognizer.FinalResult()).get("text", "") if hasattr(recognizer, "FinalResult") else ""
    for word in stream.update(tail, final=True):
        yield word, False
        open_request = True
    if open_request:
        yield None, True


@functools.lru_cache(maxsize=1)
def shop_vocabulary() -> tuple:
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
    return tuple(sorted(w for w in words if w.isalpha())) + ("[unk]",)

@functools.lru_cache(maxsize=2)
def _model(model_dir: str):
    try:
        import vosk
    except ImportError:
        raise VoiceUnavailable("speech input needs the speech package: start with `./run.sh` (it installs the speech package), or `pip install -r requirements-voice.txt`")
    if not Path(model_dir).exists():
        raise VoiceUnavailable(f"no speech model in {model_dir}; start with `./run.sh` (it downloads the model), or run `python scripts/listen.py --download` once")
    vosk.SetLogLevel(-1)
    return vosk.Model(model_dir)


def load_recognizer(model_dir: Path = MODEL_DIR, limit_vocabulary: bool = True):
    """A new recogniser for one speaker. The model (about a second to load) is loaded once and shared."""
    model = _model(str(model_dir))                     # raises VoiceUnavailable when vosk or the model is missing
    import vosk
    if limit_vocabulary:
        # only words the model can pronounce: it has none of the shop's brand names, and asking for them
        # would only make Vosk print a warning for each
        known = [w for w in shop_vocabulary() if w == "[unk]" or model.vosk_model_find_word(w) >= 0]
        return vosk.KaldiRecognizer(model, SAMPLE_RATE, json.dumps(known))
    return vosk.KaldiRecognizer(model, SAMPLE_RATE)


def spoken_words(chunks: Iterable[bytes], recognizer, brand_ear: bool = True, pause_seconds: float = PAUSE_SECONDS,
                 on_partial=None) -> Iterator[tuple]:
    """(word, note, over): `word` is a word to feed the agent (None when `over`), `note` says a brand was put
    back ("heard \"looms see\", read as Loomsy"), `over` is True when `pause_seconds` of silence end the request, and "idle" when nothing was said at all."""
    from .lexicon import load_rows
    stream = BrandStream({r["brand"] for r in load_rows()}, [w for w in shop_vocabulary() if w != "[unk]"]) \
        if brand_ear else None
    for word, over in listen_words(chunks, recognizer, pause_seconds, on_partial=on_partial):
        if word:
            for out, note in (stream.push(word) if stream else [(word, None)]):
                yield out, note, False
        if over:
            if stream and over is True:
                for out, note in stream.flush():
                    yield out, note, False
            yield None, None, over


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
