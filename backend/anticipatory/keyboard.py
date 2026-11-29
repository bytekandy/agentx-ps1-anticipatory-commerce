"""How far apart two letters are on a keyboard, from `data/keyboard_distance.tsv` (26 x 26).

`scripts/build_keyboard_distances.py` computes the table from where the keys of a QWERTY keyboard are.
The spelling corrector (`spelling.py`) turns a distance into the cost of a typing slip: a key right next
to the intended one is a cheap slip, a far key is as costly as any wrong letter, and in between the cost
grows with the distance.
"""
import csv
from pathlib import Path
from typing import Dict, FrozenSet

from .config import SpellingConfig

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "keyboard_distance.tsv"


def load_distances(path: Path = DEFAULT_PATH) -> Dict[str, Dict[str, float]]:
    """letter -> letter -> distance in key widths. A missing file means no letter is near another."""
    try:
        with open(path, encoding="utf-8") as fh:
            rows = list(csv.reader(fh, delimiter="\t"))
    except OSError:
        return {}
    letters = rows[0][1:]
    return {row[0]: dict(zip(letters, (float(x) for x in row[1:]))) for row in rows[1:]}


KEY_DISTANCE = load_distances()


def neighbours(config: SpellingConfig) -> Dict[str, FrozenSet[str]]:
    """letter -> the letters whose key touches it (distance up to `key_neighbour_distance`)."""
    return {a: frozenset(b for b, d in row.items() if b != a and d <= config.key_neighbour_distance)
            for a, row in KEY_DISTANCE.items()}


def slip_cost(typed: str, intended: str, config: SpellingConfig) -> float:
    """The cost of typing `typed` where `intended` was meant: `cost_neighbour_key` for a key next to it,
    `cost_substitution` for a key `key_far_distance` or more away, growing in a straight line between."""
    distance = KEY_DISTANCE.get(intended, {}).get(typed)
    if distance is None:
        return config.cost_substitution
    near, far = config.key_neighbour_distance, config.key_far_distance
    if distance <= near:
        return config.cost_neighbour_key
    if distance >= far:
        return config.cost_substitution
    share = (distance - near) / (far - near)
    return config.cost_neighbour_key + share * (config.cost_substitution - config.cost_neighbour_key)
