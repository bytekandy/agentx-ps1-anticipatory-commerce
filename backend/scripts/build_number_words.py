"""Build `anticipatory/data/number_words.tsv`: the number words the reader understands.

    cd backend && python scripts/build_number_words.py [DAKSHINA_DIR]

One line per word: `word<TAB>value<TAB>kind<TAB>language`. The kinds are the atoms `numbers.py`
combines:
    unit      1 to 9                       ("seven", "saat")
    teen      10 to 19, and every Hindi number from 10 to 99, which is one word ("satrah", "pachaas")
    tens      English 20 to 90             ("forty"; "forty five" and "forty-five" are composed)
    half      1.5 and 2.5                  ("dedh", "dhai")
    hundred   100                          ("hundred", "sau")
    thousand  1000                         ("thousand", "hazaar")
    plus_half the word that adds a half to the next number ("saadhe teen hazaar" is 3,500)

English 1 to 100 are the atoms above plus the rule in `numbers.py` that joins them. Hinglish 1 to 100
are listed in full because Hindi numbers 11 to 99 are irregular, each one is a word of its own. Where
Dakshina (Google, CC BY-SA 4.0) shows other Roman spellings people use for the same Devanagari
word, they are added too, unless the spelling is an ordinary English word, belongs to two numbers,
or is not a near spelling of the canonical word (one edit away, or the same romanisation key): "chai" is tea,
not a spelling of "chhe".
Without a Dakshina folder only the canonical spellings are written.
"""
import collections
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from anticipatory.tokens import english_words  # noqa: E402

OUT = BACKEND / "anticipatory" / "data" / "number_words.tsv"

ENGLISH_UNITS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
ENGLISH_TEENS = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
                 "eighteen", "nineteen"]
ENGLISH_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]

# Hinglish 1 to 100: the usual Roman spellings of each Hindi number word, most common first.
# "tees" (30) and "saath" (60) are left out on purpose: they are also the plural of "tee" and "with".
HINDI = {
    1: ["ek"], 2: ["do"], 3: ["teen"], 4: ["chaar", "char"], 5: ["paanch", "panch"],
    6: ["chhe", "chhah", "chheh"], 7: ["saat"], 8: ["aath"], 9: ["nau"], 10: ["das"],
    11: ["gyarah", "gyaarah"], 12: ["barah", "baarah"], 13: ["terah"], 14: ["chaudah"],
    15: ["pandrah"], 16: ["solah"], 17: ["satrah"], 18: ["atharah"], 19: ["unnis", "unnees"],
    20: ["bees"], 21: ["ikkis"], 22: ["baais", "baees"], 23: ["teis"], 24: ["chaubis", "chaubees"],
    25: ["pachees", "pachchis", "pachis"], 26: ["chhabbis", "chhabis"], 27: ["sattais"], 28: ["atthais"],
    29: ["unatis", "untees"], 30: [], 31: ["ikatis"], 32: ["battis"], 33: ["taintis"], 34: ["chauntis"],
    35: ["paintees", "paintis"], 36: ["chhattis"], 37: ["saintis"], 38: ["adtis"], 39: ["unchalis"],
    40: ["chalis", "chalees"], 41: ["iktalis"], 42: ["bayalis"], 43: ["taintalis"], 44: ["chauvalis"],
    45: ["paintalis"], 46: ["chhiyalis"], 47: ["saintalis"], 48: ["adtalis"], 49: ["unchas"],
    50: ["pachaas", "pachas"], 51: ["ikyavan"], 52: ["baavan"], 53: ["tirpan"], 54: ["chauvan"],
    55: ["pachpan"], 56: ["chhappan"], 57: ["sattavan"], 58: ["atthavan"], 59: ["unsath"],
    60: [], 61: ["iksath"], 62: ["baasath"], 63: ["tirsath"], 64: ["chaunsath"], 65: ["painsath"],
    66: ["chhiyasath"], 67: ["sadsath"], 68: ["adsath"], 69: ["unhattar"], 70: ["sattar"], 71: ["ikhattar"],
    72: ["bahattar"], 73: ["tihattar"], 74: ["chauhattar"], 75: ["pachhattar"], 76: ["chhihattar"],
    77: ["satattar"], 78: ["athattar"], 79: ["unyasi"], 80: ["assi"], 81: ["ikyasi"], 82: ["bayasi"],
    83: ["tirasi"], 84: ["chaurasi"], 85: ["pachasi"], 86: ["chhiyasi"], 87: ["sattasi"], 88: ["athasi"],
    89: ["navasi"], 90: ["nabbe"], 91: ["ikyanave"], 92: ["banave"], 93: ["tiranave"], 94: ["chauranave"],
    95: ["panchanave"], 96: ["chhiyanave"], 97: ["sattanave"], 98: ["athanave"], 99: ["ninyanave"],
}
HALVES = {"dedh": 1.5, "dhai": 2.5}
MULTIPLIERS = {"hundred": (100, "hundred", "en"), "sau": (100, "hundred", "hi"),
               "thousand": (1000, "thousand", "en"), "hazaar": (1000, "thousand", "hi")}
PLUS_HALF = "saadhe"


def edit_distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def variants(dakshina: Path) -> Dict[str, List[str]]:
    """canonical Hinglish number word -> other Roman spellings of the same Devanagari word."""
    base = dakshina / "dakshina_dataset_v1.0" / "hi" / "lexicons"
    natives, roms = collections.defaultdict(set), collections.defaultdict(set)
    for split in ("train", "dev", "test"):
        for line in (base / f"hi.translit.sampled.{split}.tsv").read_text(encoding="utf-8").splitlines():
            p = line.split("\t")
            if len(p) == 3 and p[1].isalpha() and p[1].isascii():
                natives[p[1].lower()].add(p[0])
                roms[p[0]].add(p[1].lower())
    english = english_words()
    from anticipatory.lexicon import transliteration_key

    def close_to(spelling: str, canonical: str) -> bool:
        """One edit away, or the same romanisation key: a spelling of that word, not another word."""
        return transliteration_key(spelling) == transliteration_key(canonical) or edit_distance(spelling, canonical) <= 1

    canonical = {w for ws in HINDI.values() for w in ws} | set(HALVES) | {PLUS_HALF, "sau", "hazaar"}
    claims: Dict[str, set] = collections.defaultdict(set)
    for number, words in HINDI.items():
        for word in words:
            for native in natives.get(word, ()):
                for r in roms[native]:
                    rank = english.rank(r)
                    if (r not in canonical and len(r) >= 3 and (rank is None or rank > 20_000)
                            and close_to(r, word)):
                        claims[r].add(number)
    return {r: sorted(numbers) for r, numbers in claims.items() if len(numbers) == 1}


def build(dakshina: Optional[Path]) -> List[Tuple[str, str, str, str]]:
    rows: List[Tuple[str, str, str, str]] = []
    for i, w in enumerate(ENGLISH_UNITS, 1):
        rows.append((w, str(i), "unit", "en"))
    for i, w in enumerate(ENGLISH_TEENS, 10):
        rows.append((w, str(i), "teen", "en"))
    for i, w in enumerate(ENGLISH_TENS, 2):
        rows.append((w, str(i * 10), "tens", "en"))
    extra = variants(dakshina) if dakshina else {}
    spelling_of: Dict[int, List[str]] = {n: list(ws) for n, ws in HINDI.items()}
    for word, (number,) in extra.items():
        spelling_of[number].append(word)
    for number, words in spelling_of.items():
        for w in words:
            rows.append((w, str(number), "unit" if number < 10 else "teen", "hi"))
    for w, v in HALVES.items():
        rows.append((w, str(v), "half", "hi"))
    rows.append((PLUS_HALF, "0.5", "plus_half", "hi"))
    for w, (v, kind, lang) in MULTIPLIERS.items():
        rows.append((w, str(v), kind, lang))
    return rows


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    dakshina = Path(args[0]) if args else None
    rows = build(dakshina)
    OUT.write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")
    hi = sum(1 for r in rows if r[3] == "hi" and r[2] in ("unit", "teen"))
    print(f"wrote {OUT}: {len(rows)} words ({hi} Hinglish number spellings"
          f"{', with Dakshina variants' if dakshina else ', canonical only'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
