"""Show, word by word, what every stage of the agent does with a request (for learning and debugging).

    cd backend
    python scripts/trace_request.py "beige Loomsy sneakers size 10 under 3000 please"
    python scripts/trace_request.py "hi, mere liye Loomsy ki safed shrt chahiye, size XL... nahi nahi, M mein, do hazaar tak please"

For each word it prints, in the order the request meets them (see docs/worked-example.md):
  tokens       the word normalised (`tokens.py`): lower case, punctuation removed, a pause marked
  corrections  words rewritten before reading (`correction.py`): Hindi glossed, typos fixed
  mentions     what the reader found (`slots.py`): slot, value, how it was found, how sure, whether a number may still grow
  state        the running reading (`state.py`): filters, confidence, whether it is settled, what is pending or guessed
  policy       what the commit policy did (`policy.py`, `risk.py`): wait or commit, the risk, the reason
  notes        the plain-words account (`explain.py`)
and at the end the final answer. `ask.py` shows the short version; this shows everything.
"""
import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from anticipatory.agent import AnticipatoryAgent  # noqa: E402
from anticipatory.config import DEFAULT_CONFIG  # noqa: E402
from anticipatory.correction import correct_words  # noqa: E402
from anticipatory.lexicon import Lexicon, load_rows  # noqa: E402
from anticipatory.policy import InMemoryCatalog, break_even_risk  # noqa: E402
from anticipatory.risk import HybridRisk, LearnedRisk  # noqa: E402
from anticipatory.slots import read_words  # noqa: E402
from anticipatory.tokens import make_tokens  # noqa: E402


def trace(text: str, out=print) -> str:
    """Print the trace of `text` and return the final product id (None if nothing matched)."""
    rows = load_rows()
    lexicon, catalogue = Lexicon(rows), InMemoryCatalog(rows)
    agent = AnticipatoryAgent(catalogue, DEFAULT_CONFIG, risk_model=HybridRisk(LearnedRisk.from_file()), lexicon=lexicon)
    agent.start("trace")
    out(f"break-even risk when one word is saved: {break_even_risk(1):.4f} (a commit is searched only below this)")
    tokens = []
    for number, word in enumerate(text.split(), start=1):
        new = make_tokens(word)
        tokens += new
        agent.observe(word)
        record, snapshot = agent.trace[-1], agent.state.snapshot
        fixed = correct_words(tokens, lexicon)
        changed = [(tokens[i].text, fixed.tokens[i].text) for i in range(len(tokens)) if tokens[i].text != fixed.tokens[i].text]
        mentions = read_words(tokens, lexicon, DEFAULT_CONFIG).mentions
        out(f"\n#{number} word={word!r}")
        out(f"  tokens:      {[(t.raw, t.text, 'pause' if t.clause_end else '') for t in new]}")
        out(f"  corrections: {changed or 'none'}  (spelling fixed at {sorted(fixed.spelling_corrected)}, Hindi glossed at {fixed.glossed})")
        out("  mentions:    " + "; ".join(f"{m.slot}={m.value} [{m.kind}, {m.via}, {m.confidence:.2f}, "
                                          f"{'complete' if m.complete else 'may still grow'}, tokens {m.start}-{m.end}]" for m in mentions))
        known = {k: v for k, v in snapshot.filters.items() if v is not None}
        out(f"  state:       {known} | sure {snapshot.confidence:.2f} | settled {snapshot.settled} | correction pending "
            f"{snapshot.correction_pending} | number growing {list(snapshot.pending_slots)} | cue waiting {snapshot.cue_pending} "
            f"| guessed {list(snapshot.guessed)} | not in the shop {[u.label() for u in snapshot.unresolved]}")
        for slot, belief in snapshot.slots.items():
            if belief.revisions:
                out(f"               {slot} was revised {belief.revisions} time(s), marked={belief.marked}, earlier values {list(belief.history)}")
        risk = "" if record.risk is None else f" | risk {record.risk:.4f}"
        out(f"  policy:      {record.action} | searched {record.searched}"
            + (f" ({record.n_candidates} match)" if record.searched else "") + f"{risk} | {record.reason}")
        out(f"  notes:       {[(n.word, n.verdict, n.detail) for n in record.notes]}"
            + (f" | holding back: {record.holding_back}" if record.holding_back else ""))
        if record.action == "commit":
            out(f"  >>> COMMIT {record.product_id}")
    final = agent.finish()
    product = next((r for r in rows if r["product_id"] == final), None)
    out(f"\nFINAL: {final} ({product['title']}, size {product['size'] or 'none'}, Rs. {product['price']})" if product else "\nFINAL: nothing matched")
    out(f"searches used: {catalogue.searches}")
    return final


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("text", help="the request, in quotes")
    trace(parser.parse_args(argv).text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
