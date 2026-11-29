"""Build `anticipatory/data/keyboard_distance.tsv`: how far apart every pair of letters is on a keyboard.

    cd backend && python scripts/build_keyboard_distances.py

A 26 x 26 table (header row and first column are the letters). The distance between two keys is the
straight-line distance between their centres on a QWERTY keyboard, in key widths. The three letter rows
are staggered the way a real keyboard is: the second row starts a quarter key to the right of the first,
the third row three quarters. The spelling corrector turns this distance into the cost of a typing slip:
a key right next to the intended one (a distance up to 1.3) is the cheapest slip, a far key costs as much
as any other wrong letter.
"""
import math
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
OUT = BACKEND / "anticipatory" / "data" / "keyboard_distance.tsv"

ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
ROW_OFFSET = (0.0, 0.25, 0.75)      # how far each row starts to the right of the first, in key widths


def centres():
    return {ch: (ROW_OFFSET[r] + c, float(r)) for r, row in enumerate(ROWS) for c, ch in enumerate(row)}


def main() -> int:
    where = centres()
    letters = sorted(where)
    lines = ["\t".join([""] + letters)]
    for a in letters:
        lines.append("\t".join([a] + [f"{math.dist(where[a], where[b]):.2f}" for b in letters]))
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(letters)} x {len(letters)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
