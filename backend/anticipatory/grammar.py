"""The closed classes of words the reader treats as grammar, in one place, each with what it does.

These are not vocabulary about products (that comes from the catalogue, WordNet, Wikidata and the
Hinglish dictionary). They are the small fixed sets of little words that decide what a number or a
phrase MEANS: whether "2000" is a budget or a size, whether "oops" cancels the last value, whether
"in" announces another value. A language has few of them and nothing public lists them for this
task, so they are written down here, once, and named for what they do.

Every set holds lowercase words; a set of tuples holds phrases, one tuple per phrase.
"""
from typing import Dict, FrozenSet, Tuple

# ---------------------------------------------------------------------------------- prices

PRICE_CEILING_CUES: FrozenSet[Tuple[str, ...]] = frozenset({
    ("under",), ("below",), ("within",), ("max",), ("maximum",), ("upto",), ("up", "to"),
    ("less", "than"), ("not", "more", "than"), ("no", "more", "than"), ("cheaper", "than"),
    ("budget",), ("tak",), ("se", "kam"), ("ke", "andar"), ("se", "zyada", "nahi"), ("se", "jyada", "nahi"), ("rs",), ("rupees",), ("rupee",),
    ("inr",),
    # "cap" is also a category: these cues claim it ("price cap 2000" is a budget, not a cap)
    ("price", "cap"), ("budget", "cap"), ("spending", "cap"),
})
"""Words around a number that say "this is the most I will pay": "under 1500", "1500 tak",
"within Rs. 1500". Currency marks (rs, rupees, inr) are here because "Rs. 1500" is a budget."""

PRICE_CEILING_CUES_AFTER_NUMBER: FrozenSet[Tuple[str, ...]] = frozenset({
    ("tak",), ("se", "kam"), ("ke", "andar"), ("se", "zyada", "nahi"), ("se", "jyada", "nahi"),
    ("rupees",), ("rupee",), ("rs",), ("inr",),
    ("max",), ("maximum",), ("or", "less"), ("or", "below"), ("or", "under"),
    ("and", "below"), ("and", "under"),
})
"""The ceiling cues that may FOLLOW the number: "1500 tak", "1500 or less". The ones that only
precede a number ("under", "budget") are left out on purpose, or "size 9 under 1500" would make 9 a
price."""

PRICE_CUES_ONLY_AFTER_A_NUMBER: FrozenSet[Tuple[str, ...]] = frozenset({
    ("tak",), ("se", "kam"), ("ke", "andar"), ("se", "zyada", "nahi"), ("se", "jyada", "nahi")})
"""Hindi cues that never come before the number ("tak 1500" is not a sentence)."""

CURRENCY_MARKS: FrozenSet[str] = frozenset({"rs", "inr"})
"""Written in front of an amount, sometimes glued to it: "Rs.1500", "INR1500". The rupee sign is handled
as punctuation (`tokens.py`). The longer words ("rupees") are price cues above."""

PRICE_FLOOR_CUES: FrozenSet[Tuple[str, ...]] = frozenset({
    ("above",), ("over",), ("atleast",), ("at", "least"), ("minimum",), ("min",),
    ("more", "than"), ("starting", "at"), ("starting", "from"),
})
"""Cues that make the number after them a lower bound: "above 2000", "at least 500". "not more
than" must beat "more than", so the longest cue wins."""

NEGATIONS_THAT_TURN_A_FLOOR_INTO_A_CEILING: FrozenSet[str] = frozenset({
    "nothing", "not", "never", "cannot", "cant", "can't", "wont", "won't", "shouldnt", "shouldn't",
    "dont", "don't", "doesnt", "doesn't", "couldnt", "couldn't", "wouldnt", "wouldn't", "mustnt", "mustn't"})
"""Shortly before a floor cue they reverse it: "nothing above 2000", "not over 1500", "can't pay more than
1500", "I do not want to spend more than 800" are budgets. Kept out of the cue sets, or "nothing" alone
would announce a number ("nothing too flashy"). "no" and "nahi" are left out: they are correction markers
("black, no, above 2000")."""

WORDS_BETWEEN_A_NEGATION_AND_A_FLOOR_CUE = 5
"""How many words may sit between the negation and the floor cue: "do not want to spend more than" has four."""

WORDS_BETWEEN_A_PRICE_CUE_AND_ITS_NUMBER: FrozenSet[str] = frozenset({"of", "is", "around", "about", "approx"})
"""Little words that may sit between a cue and its number: "budget of 800", "under about 1500"."""

# ---------------------------------------------------------------------------------- sizes

SIZE_CUES: FrozenSet[str] = frozenset({"size", "sz", "uk", "number", "waist", "saiz", "siz"})
"""Words that mark the next or previous number as a size: "size 9", "UK 10", "32 waist", "nau number".
"saiz" and "siz" are how "size" is often spelt in Hinglish; a typo correction cannot reach them."""

UNITS_THAT_ARE_NOT_SIZES: FrozenSet[str] = frozenset({
    "year", "years", "yr", "yrs", "old", "pair", "pairs", "pcs", "pieces", "th", "st", "nd", "rd",
    "days", "day", "baje", "saal", "kg", "percent"})
"""A number followed by one of these counts something else: "my 8 year old", "2 pairs", "10th".
Kept as a list on purpose. WordNet's units of time and mass hold more traps than words (a unit called "s",
the price cue "min", "moon", even "12"), and length units such as "inch" are valid sizes ("32 inch waist"),
so a derived list would need more rules than this one has words. Nothing in the six test sets depends on it.
"""

# ---------------------------------------------------------------------------------- corrections

CORRECTION_MARKER_WORDS: FrozenSet[str] = frozenset({
    "oops", "whoops", "sorry", "actually", "wait", "meant", "mean", "rather", "matlab",
    "nahi", "nahin", "instead", "change", "scratch", "no", "correction", "ignore", "disregard",
})
"""Words that announce a correction ("black, no wait, white"): the value that follows replaces the
last one. The reader then holds back any early commit until the replacement arrives."""

CORRECTION_MARKER_PHRASES: FrozenSet[Tuple[str, ...]] = frozenset({("make", "that"), ("make", "it")})
"""Two-word markers the single-word set cannot express ("make that XXL"). "make sure" is not one,
which is why "make" alone is not a marker word."""

CORRECTION_PHRASE_STARTERS: FrozenSet[str] = frozenset({"make"})
"""A word that, said last, almost always opens a two-word marker: wait one word to see."""

AFTERTHOUGHT_WORDS: FrozenSet[str] = frozenset({"and", "also", "aur", "plus", "oh", "additionally"})
"""Words that open an afterthought ("and in navy", "oh, and size M"): the value after them is a late
constraint."""

VALUE_CONTRAST_WORDS: FrozenSet[str] = frozenset({
    "but", "so", "instead", "same", "rather", "now", "lekin", "par"})
"""Words that set a new value against an earlier one: "the same but grey in 8", "so 34". Only after
one of these may a bare number replace a size already said."""

ANNOUNCING_CONNECTORS: FrozenSet[str] = frozenset({
    "in", "and", "also", "but", "plus", "or", "with", "of", "aur", "mein", "same"})
"""A connector said last announces another value ("...grey in", "...XXL, and"): wait a word or two to
see it. A connector that ends a clause ("in.", "and,") announces nothing."""

# ---------------------------------------------------------------------------------- exclusions

EXCLUSION_WORDS: FrozenSet[str] = frozenset({"not", "except", "excluding", "without"})
EXCLUSION_PHRASES: FrozenSet[Tuple[str, ...]] = frozenset({
    ("anything", "but"), ("don't", "want"), ("dont", "want")})
"""Words that exclude the value after them: "not a t-shirt", "anything but Pacevo". "no" and "nahi"
are correction markers ("black, no, white"), so they are left out on purpose."""

ARTICLES: FrozenSet[str] = frozenset({"a", "an", "the", "any"})
"""May stand between an exclusion word and what it excludes: "not a t-shirt"."""

FILTER_NAME_WORDS: Dict[str, str] = {
    "colour": "colour", "color": "colour", "colours": "colour", "colors": "colour", "rang": "colour",
    "brand": "brand", "company": "brand", "size": "size", "budget": "max_price", "price": "max_price"}
"""Words that name a filter. With "doesn't matter" after them, or "any" / "koi bhi" before them, they
clear it ("colour doesn't really matter", "any brand"). Said after that filter's value, they announce
something about it, so the reader waits a few words."""

IRRELEVANCE_NEGATIONS: FrozenSet[str] = frozenset({"doesn't", "doesnt", "don't", "dont", "not", "no", "never"})
IRRELEVANCE_WORDS: FrozenSet[str] = frozenset({"matter", "matters", "important"})
"""Together they say a filter does not count: "colour doesn't matter", "brand not important"."""

# ---------------------------------------------------------------------------------- names

BRAND_INTRODUCERS: FrozenSet[str] = frozenset({"from", "by", "brand", "only"})
"""A word right after one of these that nothing explains and that looks like a name is an unknown brand:
"from Nike", "only Zara". Used by the unknown-word detector (`unknown.py`)."""

BRAND_FOLLOWERS: FrozenSet[str] = frozenset({"brand", "ka", "ki", "ke", "wala", "wali"})
"""A word right before one of these that nothing explains and that looks like a name is an unknown
brand: "Nike ka", "Zara wali"."""

WORDS_BEFORE_A_NON_BRAND_NAME: FrozenSet[str] = frozenset({
    "for", "on", "this", "next", "at", "till", "until", "before", "after", "every", "each", "during"})
"""A capitalised word after one of these is a day, an event or a place, not a brand: "for Diwali", "on
Friday"."""
