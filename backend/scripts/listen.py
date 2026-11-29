"""Talk to the agent from the terminal: speech to text with Vosk, words fed one at a time.

    cd backend
    pip install -r requirements-voice.txt          # vosk and sounddevice (optional, not needed by the agent)
    python scripts/listen.py --download             # once: the small Indian-English model (37 MB) into backend/models/
    python scripts/listen.py                        # speak; ten seconds of silence end the request and the answer is printed; ten seconds of nothing stops it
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
import queue
import sys
import urllib.request
import wave
import zipfile
from pathlib import Path
from typing import Iterable, Iterator, Optional

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ask import Asker  # noqa: E402
from anticipatory import speech  # noqa: E402
from anticipatory.speech import (MODEL_DIR, MODEL_NAME, MODEL_URL, SAMPLE_RATE, BrandStream, VoiceUnavailable,  # noqa: E402,F401
                                 WordStream, listen_words, shop_vocabulary)
from anticipatory.speech import PAUSE_SECONDS  # noqa: E402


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


def load_recognizer(model_dir: Path, limit_vocabulary: bool = True):
    try:
        return speech.load_recognizer(model_dir, limit_vocabulary)
    except VoiceUnavailable as err:
        raise SystemExit(str(err))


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


def run(chunks: Iterable[bytes], recognizer, agent: str = "hybrid", out=print, max_wasted_searches: Optional[int] = None,
        once: bool = False, pause_seconds: float = PAUSE_SECONDS, brand_ear: bool = True) -> int:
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
        if over == "idle":
            out("(heard nothing, stopped listening)")
            return answered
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
    parser.add_argument("--pause", type=float, default=PAUSE_SECONDS, metavar="SECONDS",
                        help="silence that ends a request (default 10); shorter pauses inside it are ignored")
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
        print("Listening... say a request, e.g. 'beige Loomsy sneakers size ten under four thousand', then stay quiet for ten seconds.")
    try:
        run(chunks, recognizer, args.agent, print, args.max_wasted_searches, args.once, args.pause, not args.no_brand_ear)
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
