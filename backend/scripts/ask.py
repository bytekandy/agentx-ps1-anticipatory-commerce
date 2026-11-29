"""Ask the agent from the terminal: no server, no UI, no installs.

    cd backend
    python scripts/ask.py "beige Loomsy sneakers size 10 under 3000"
    python scripts/ask.py                        # asks you to type a request
    python scripts/ask.py "..." --agent learned  # hybrid (default), heuristic or learned

Prints one line per word (what the agent understood, how sure it is, and whether it committed to a
product early), then the final answer. Words are fed one at a time exactly as the evaluator does.
"""
import argparse
import importlib
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import evaluate  # noqa: E402  (the kit's scorer: its Tools object counts searches)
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

    def feed(self, word: str) -> None:
        reply = self.bot.observe(word)
        record = self.bot.trace[-1]
        self.words += 1
        self.heard.append(word)
        filters = ", ".join(f"{k}={v}" for k, v in record.filters.items() if v is not None) or "nothing yet"
        line = f"{word:<14} sure {record.confidence:.2f}  {filters}"
        if record.unresolved:
            line += f"   [not understood: {', '.join(record.unresolved)}]"
        if "commit" in reply and self.committed is None:
            self.committed = (record.index, reply["commit"])
            line += f"\n  >>> COMMIT after word {record.index}: {describe(self.rows[reply['commit']])}"
        self.out(line)

    def understood_something(self) -> bool:
        filters = self.bot.trace[-1].filters if self.bot.trace else {}
        return any(v is not None for v in filters.values())

    def finish(self) -> None:
        self.out("")
        if not self.understood_something():
            self.out(f"I did not understand anything I can search for (heard: {' '.join(self.heard)}).")
            return
        final = self.bot.finish()
        if self.committed:
            self.out(f"Committed early after word {self.committed[0]} of {self.words}.")
        else:
            self.out("No early commit (the agent waited until the end).")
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
