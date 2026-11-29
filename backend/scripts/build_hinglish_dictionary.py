"""Build `anticipatory/data/hinglish_dictionary.tsv`: romanised Hindi word -> English meanings.

    python scripts/build_hinglish_dictionary.py DAKSHINA_DIR MUSE_HI_EN_TXT [KAIKKI_HINDI_JSONL]

Three public sources are chained (none of them is a list we wrote):
  * Dakshina (Google, CC BY-SA 4.0): Hindi word in Devanagari with the Roman spellings people use
    and how often each was seen. It says how Hindi is TYPED, it has no meaning.
  * MUSE hi-en (Facebook, CC BY-NC 4.0): Hindi word -> English word pairs.
  * kaikki.org (Wiktionary, CC BY-SA): Hindi word -> English glosses, and which Devanagari forms
    are inflections of which word. Fills what MUSE does not have.
For each Roman spelling the file keeps the English meanings of the Hindi words it can stand for,
the most attested Hindi word first ("kala" is black first, art after). One line per spelling:
`roman<TAB>count<TAB>english1,english2,...` (at most 5; count = how often Dakshina saw the spelling). Nothing here knows what a colour or a category is.
"""
import collections
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
OUT = BACKEND / "anticipatory" / "data" / "hinglish_dictionary.tsv"
WORD = re.compile(r"^[a-z]+(?: [a-z]+)?$")


def read_dakshina(root: Path):
    base = root / "dakshina_dataset_v1.0" / "hi" / "lexicons"
    weight = collections.defaultdict(collections.Counter)      # roman -> {native: count}
    for split in ("train", "dev", "test"):
        for line in (base / f"hi.translit.sampled.{split}.tsv").read_text(encoding="utf-8").splitlines():
            p = line.split("\t")
            if len(p) == 3 and p[1].isalpha() and p[1].isascii():
                weight[p[1].lower()][p[0]] += int(p[2])
    return weight


def read_muse(path: Path):
    meanings = collections.defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        p = line.split("\t")
        if len(p) == 2 and WORD.match(p[1].lower()) and p[1].lower() not in meanings[p[0]]:
            meanings[p[0]].append(p[1].lower())
    return meanings


def clean_gloss(gloss: str):
    """A short English word or two from a Wiktionary gloss, or None."""
    g = re.sub(r"\([^)]*\)", "", gloss).strip().lower()
    if re.search(r"(inflection|form|plural|singular|oblique|vocative|genitive|alternative|misspelling|"
                 r"abbreviation|synonym|spelling|diminutive|obsolete)\b", g):
        return None
    g = re.sub(r"^(to|a|an|the) ", "", g).strip(" .;")
    return g if WORD.match(g) else None


def read_kaikki(path: Path):
    meanings, forms = collections.defaultdict(list), {}
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        word = entry.get("word", "")
        for sense in entry.get("senses", []):
            for gloss in sense.get("glosses", [])[:1]:
                for part in re.split(r"[;,]", gloss):
                    g = clean_gloss(part)
                    if g and g not in meanings[word]:
                        meanings[word].append(g)
        for form in entry.get("forms", []):
            f = form.get("form", "")
            if f and f != word and any("ऀ" <= c <= "ॿ" for c in f):
                forms.setdefault(f, word)                       # inflected form -> its word
    return meanings, forms


def main() -> int:
    weight = read_dakshina(Path(sys.argv[1]))
    muse = read_muse(Path(sys.argv[2]))
    kaikki, forms = read_kaikki(Path(sys.argv[3])) if len(sys.argv) > 3 else ({}, {})
    rows, from_muse, from_kaikki = {}, 0, 0
    for roman, natives in weight.items():
        english = []
        for native, _ in natives.most_common():
            sources = [muse.get(native, [])]
            sources.append(kaikki.get(native, []) or kaikki.get(forms.get(native, ""), []))
            for src_i, src in enumerate(sources):
                for e in src:
                    if e not in english:
                        english.append(e)
                        from_muse += src_i == 0
                        from_kaikki += src_i == 1
        if english:
            rows[roman] = (sum(natives.values()), english[:5])
    OUT.write_text("".join(f"{r}\t{c}\t{','.join(e)}\n" for r, (c, e) in sorted(rows.items())),
                   encoding="utf-8")
    print(f"{len(rows)} of {len(weight)} Roman spellings have an English meaning "
          f"({from_muse} meanings from MUSE, {from_kaikki} from kaikki); {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
