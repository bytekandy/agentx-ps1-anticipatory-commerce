"""Ask the agent from the terminal: no server, no UI, no installs.

    cd backend
    python scripts/ask.py "beige Loomsy sneakers size 10 under 3000"
    python scripts/ask.py                        # asks you to type a request
    python scripts/ask.py "..." --agent learned  # hybrid (default), heuristic or learned

Prints, for each word, what the agent made of it (understood, corrected, translated, guessed, ignored,
a correction cue, or not in the shop), what it knows so far and how sure it is, and whether it committed to
a product early. At the end: a recap of what was heard, understood, missed and flagged, then the final
answer. Words are fed one at a time exactly as the evaluator does.
"""
import argparse
import importlib
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import evaluate  # noqa: E402  (the kit's scorer: its Tools object counts searches)
from anticipatory.explain import explain_words, guess_warning, unmatched  # noqa: E402
from anticipatory.lexicon import load_rows  # noqa: E402

AGENTS = {"hybrid": "agent", "heuristic": "agent_heuristic", "learned": "agent_learned"}


def describe(row) -> str:
    size = f", size {row['size']}" if row["size"] else ""
    return f"{row['title']} ({row['product_id']}, {row['brand']}, {row['colour']}{size}, Rs. {row['price']})"


class Asker:
    """One request, one word at a time: prints what the agent understood after each word, and the answer.

    `ask` (typed text) and `listen.py` (spoken words) both drive it, so they print the same lines."""

    def __init__(self, agent: str = "hybrid", out=print, max_wasted_searches=None):
        self.out = out
        self.max_wasted_searches = max_wasted_searches
        self.rows = {r["product_id"]: r for r in load_rows()}
        self.agent_name = agent
        self.start()

    def start(self) -> None:
        self.tools = evaluate.Tools()
        self.bot = importlib.import_module(AGENTS[self.agent_name]).Agent(self.tools, self.max_wasted_searches)
        self.bot.start("ask")
        self.committed = None
        self.words = 0
        self.heard = []
        self.notes = []
        self.last_shown = None

    def feed(self, word: str) -> None:
        reply = self.bot.observe(word)
        record = self.bot.trace[-1]
        self.words += 1
        self.heard.append(word)
        state = self.bot.state
        for note in record.notes:
            self.out(f"{note.word:<14} {note.verdict:<15} {note.detail}")
        filters = ", ".join(f"{k}={v}" for k, v in record.filters.items() if v is not None) or "nothing yet"
        waiting = record.holding_back
        line = f"{'':<14} so far: {filters}  (sure {record.confidence:.2f})"
        if waiting:
            line += f"  [holding back: {waiting}]"
        if (filters, waiting) != self.last_shown:
            self.out(line)
        self.last_shown = (filters, waiting)
        if "commit" in reply and self.committed is None:
            self.committed = (record.index, reply["commit"])
            self.out(f"  >>> COMMIT after word {record.index}: {describe(self.rows[reply['commit']])}")

    def recap(self) -> None:
        """What was heard, understood, corrected, guessed, missed and flagged, in a few lines."""
        groups = {}
        state = self.bot.state
        self.notes = explain_words(state.tokens, state.snapshot, state.lexicon, self.bot.config)   # as read at the end
        for note in self.notes:
            groups.setdefault(note.verdict, []).append(note.word)
        self.out(f"Heard {self.words} words: {' '.join(self.heard)}")
        labels = (("understood", "Understood"), ("corrected", "Spelling corrected"),
                  ("translated", "Translated from Hindi"), ("guessed", "Guessed (no early commit)"),
                  ("cue", "Cues (said what the next number is)"), ("correction cue", "Correction cues"), ("not in the shop", "Asked for but not in the shop"),
                  ("ignored", "Ignored (named no filter)"))
        for key, label in labels:
            if key in groups:
                self.out(f"  {label}: {', '.join(groups[key])}")

    def understood_something(self) -> bool:
        filters = self.bot.trace[-1].filters if self.bot.trace else {}
        return any(v is not None for v in filters.values())

    def finish(self) -> None:
        self.out("")
        if not self.understood_something():
            self.out(f"I did not understand anything I can search for (heard: {' '.join(self.heard)}).")
        self.recap()
        final = self.bot.finish()
        if self.committed:
            self.out(f"Committed early after word {self.committed[0]} of {self.words}.")
        else:
            self.out("No early commit (the agent waited until the end).")
        missing = [n.detail.split(" (")[0] for n in self.notes if n.verdict == "not in the shop"]
        if missing:
            self.out(f"Note: the shop has nothing for {'; '.join(missing)}, so the answer below leaves it out.")
        answer = self.rows.get(final)
        gave_up = unmatched(self.bot.state.snapshot.filters, answer)
        if gave_up:
            self.out("Note: nothing in the shop fits everything asked, so the answer gives up: " + "; ".join(gave_up) + ".")
        warning = guess_warning(self.bot.state.snapshot.filters, answer, self.rows.values())
        if warning:
            self.out("Warning: " + warning)
        self.out("Final answer: " + (describe(self.rows[final]) if final in self.rows else "no product matched"))
        limit = "" if self.max_wasted_searches is None else f" (limit: {self.max_wasted_searches} wasted)"
        self.out(f"Searches used: {self.tools.searches}{limit}")


def ask(text: str, agent: str = "hybrid", out=print, max_wasted_searches=None) -> None:
    words = text.split()
    if not words:
        out("Nothing to ask.")
        return
    asker = Asker(agent, out, max_wasted_searches)
    for word in words:
        asker.feed(word)
    asker.finish()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("text", nargs="?", help="the request; leave out to be asked")
    parser.add_argument("--agent", choices=sorted(AGENTS), default="hybrid")
    parser.add_argument("--max-wasted-searches", type=int, metavar="N", choices=range(0, 11),
                        help="cap the searches made while the request arrives (0 = never search early)")
    args = parser.parse_args(argv)
    ask(args.text if args.text is not None else input("What do you want? "), args.agent,
        max_wasted_searches=args.max_wasted_searches)
    return 0


if __name__ == "__main__":
    sys.exit(main())
