"""Build `anticipatory/data/wikidata_lexicon.json`: other names for our product categories, from Wikidata.

    cd backend && python scripts/build_wikidata_lexicon.py [--check]

Wikidata (CC0) lists, for a product type, the names people also use ("also known as") and its
sub-types ("sandal" has chappal, flip-flop, slide, thong; "backpack" has rucksack, knapsack, school
bag). For each of our 16 categories one Wikidata item is named below (16 small, checkable choices).
The labels of that item and of its sub-types (two levels down) become candidate synonyms, and the
rules below throw out the noise:

  * only plain lowercase English labels of one to three words (no brand models like "Nike Dunk", no
    capitalised names, no digits, no words in brackets);
  * a label the reader already understands as a catalogue category, colour or brand in any form
    ("dress", "running shoes", "strappy sandals" with its "sandals") adds nothing or would hide
    that value, and a label that holds a cue word ("waist" is a size cue, "under" a price cue)
    would break a request, so all of these are dropped;
  * a single word that is an ordinary common English word (rank under 2000 in the frequency list:
    "pack", "case", "light") is dropped, because in a request it means something else;
  * a label two categories both claim is dropped.

At run time the words are read like the WordNet ones: a guess (confidence 0.75), never an early
commit, and never replacing a category the request already names.

`--check` rebuilds in memory and fails if the committed file differs.
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Set

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from anticipatory.grammar import (AFTERTHOUGHT_WORDS, CORRECTION_MARKER_WORDS, PRICE_CEILING_CUES,  # noqa: E402
                                  SIZE_CUES)
from anticipatory.lexicon import Lexicon, load_rows  # noqa: E402
from anticipatory.tokens import tokenize_text  # noqa: E402
from anticipatory.tokens import english_words  # noqa: E402

OUT = BACKEND / "anticipatory" / "data" / "wikidata_lexicon.json"
ENDPOINT = "https://query.wikidata.org/sparql"
AGENT = "agentx-hackathon-lexicon/1.0 (student project; builds a static word list)"

# category value -> Wikidata items (checked against their descriptions: "open type of footwear",
# "sweatshirt with a hood", "bag carried on one's back"...)
CATEGORY_ITEMS = {
    "running shoes": ["Q33612712"],            # shoe made for running
    "sneakers": ["Q1929383", "Q815554"],       # footwear with a flexible rubber sole; type of shoe
    "sandals": ["Q131704"],                    # open type of footwear
    "t-shirts": ["Q131151"],                   # piece of clothing with short sleeves
    "shirts": ["Q76768"],                      # fabric garment worn on the upper part of the body
    "jeans": ["Q83363"],                       # trousers often made from denim
    "dresses": ["Q200539"],                    # garment for adults, children, or infants
    "kurtas": ["Q855915"],                     # any of various forms of tunic
    "hoodies": ["Q920929"],                    # sweatshirt with a hood
    "jackets": ["Q849964"],                    # clothing for the upper body
    "track pants": ["Q2426768"],               # soft trousers made for athletic or leisure use
    "backpacks": ["Q5843"],                    # bag carried on one's back
    "caps": ["Q639686"],                       # baseball cap, a type of hat
    "headphones": ["Q186819"],                 # small loudspeakers worn on the head
    "watches": ["Q26965868"],                  # watch designed to be worn on a wrist
    "wallets": ["Q131740"],                    # small, flat case used to carry money
}
LABEL = re.compile(r"^[a-z]+(?:[ -][a-z]+){0,2}$")


def query(qid: str) -> List[str]:
    sparql = f"""SELECT DISTINCT ?lab ?alias WHERE {{
      {{ ?item wdt:P279 wd:{qid} }} UNION {{ ?item wdt:P279/wdt:P279 wd:{qid} }} UNION {{ BIND(wd:{qid} AS ?item) }}
      OPTIONAL {{ ?item rdfs:label ?lab FILTER(LANG(?lab) = "en") }}
      OPTIONAL {{ ?item skos:altLabel ?alias FILTER(LANG(?alias) = "en") }} }} LIMIT 600"""
    url = ENDPOINT + "?format=json&query=" + urllib.parse.quote(sparql)
    for attempt in range(5):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": AGENT})
            rows = json.load(urllib.request.urlopen(request, timeout=90))["results"]["bindings"]
            return [b[k]["value"] for b in rows for k in ("lab", "alias") if k in b]
        except Exception:
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Wikidata did not answer for {qid}")


def build() -> dict:
    rows = load_rows()
    english = english_words()
    reader = Lexicon(rows, generated={}, hinglish=False)          # what the reader already understands
    cues = ({w for cue in PRICE_CEILING_CUES for w in cue} | SIZE_CUES | CORRECTION_MARKER_WORDS | AFTERTHOUGHT_WORDS)
    candidates: Dict[str, Set[str]] = {}
    for value, items in CATEGORY_ITEMS.items():
        labels: Set[str] = set()
        for qid in items:
            labels.update(query(qid))
            time.sleep(3)
        keep = set()
        for label in labels:
            if not LABEL.match(label):
                continue
            tokens = tokenize_text(label.replace("-", " "))
            if any(t.text in cues for t in tokens):
                continue
            if any((m := reader.lookup(tokens, i)) and m.kind in ("exact", "variant") for i in range(len(tokens))):
                continue
            rank = english.rank(label) if " " not in label and "-" not in label else None
            if rank is not None and rank < 2000:
                continue
            keep.add(label.replace("-", " "))
        candidates[value] = keep
    claims: Dict[str, List[str]] = {}
    for value, labels in candidates.items():
        for label in labels:
            claims.setdefault(label, []).append(value)
    category = {value: sorted(l for l in labels if len(claims[l]) == 1) for value, labels in candidates.items()}
    return {"source": "Wikidata (CC0), built by scripts/build_wikidata_lexicon.py", "items": CATEGORY_ITEMS,
            "category": category}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if the committed file differs")
    args = parser.parse_args()
    data = build()
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("wikidata lexicon is up to date" if same else "wikidata lexicon DIFFERS")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({sum(len(v) for v in data['category'].values())} words)")
    for value, words in data["category"].items():
        print(f"  {value:14} {len(words):3}  {', '.join(words[:14])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
