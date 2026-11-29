"""All tunable numbers in one place.

Every setting lives in a frozen dataclass grouped by area, so each stage adds its own block and
logic modules contain no magic numbers. Later stages append blocks (slots, state, policy) to
`Config`; they do not edit existing ones.
"""
from dataclasses import dataclass, field
from typing import Optional


COMMON_NAME_RANK = 2000
"""English frequency rank (60,000-word list) below which a word is an ordinary word, not a name: days and
months (friday 914, december 384) are under it, brand names are over it (nike 5380, adidas 7266, puma 12123).
One number for both uses: the spelling of a misspelt brand (`SpellingConfig.brand_min_english_rank`) and
the unknown-name detector (`UnknownConfig.name_min_rank`). Re-checked on the six test sets of Stage 20 (the old sets, archived in
`data/archive/`): any value from 500 to 8000 changed no score, so it cannot be fitted to them."""


@dataclass(frozen=True)
class VocabConfig:
    """Vocabulary and number reading (Stage 2)."""

    # How much we trust a phrase match, by how it was found.
    confidence_exact: float = 0.95      # a word taken straight from the catalogue
    confidence_variant: float = 0.90    # plural, hyphen or spacing variant of such a word
    confidence_synonym: float = 0.85    # a synonym we listed ("slides" for sandals)
    confidence_generated: float = 0.75  # a synonym taken from WordNet, not listed by hand
    confidence_translated: float = 0.70 # a word read through its English meaning (correction.py)
    confidence_translated_firm: float = 0.80  # the same, when the word has only one usable meaning
    confidence_fuzzy: float = 0.60      # a word that had to be spell-corrected (Stage 7)
    confidence_learned: float = 0.60    # a word taught by earlier requests (learned_lexicon.json)
    learned_min_count: int = 2          # evidence needed before a learned word is used

    # A number below this is not a price; above the maximum it is not a price either.
    min_price: int = 100
    max_price: int = 200_000


@dataclass(frozen=True)
class SlotConfig:
    """Slot extraction (Stage 3): how much we trust a number, by the clue that classified it."""

    # A size: a letter or number right beside a size cue ("size M", "UK 9", "waist 32").
    confidence_size_cued: float = 0.97
    confidence_size_postfix: float = 0.90       # the cue comes after the number ("9 UK", "32 waist")
    confidence_size_bare_number: float = 0.45   # a lone 6 to 11 or 28 to 36 with no clue at all

    # A price: a number after a price cue ("under 1500", "budget of 800", "max 1k").
    confidence_price_cued: float = 0.95
    confidence_price_postfix: float = 0.90      # the cue comes after ("1500 tak", "1500 or less")
    confidence_price_bare_digits: float = 0.75  # "Rs.1500" or "1500" with no cue word
    confidence_price_bare_words: float = 0.65   # "fifteen hundred" with no cue word

    # `latest_filters` (the naive last-mention-wins reading) ignores anything below this.
    min_trusted_confidence: float = 0.5


@dataclass(frozen=True)
class StateConfig:
    """Filter state and corrections (Stage 4)."""

    # A mention below this confidence is a weak guess and never becomes part of the reading.
    min_belief_confidence: float = 0.5

    # After a correction marker ("oops", "make that") the replacement normally follows within
    # 1 to 3 words in dev. For this many words the state reports `correction_pending`. The same
    # window decides whether a revision counts as announced by a marker.
    correction_window: int = 6

    # A bare number straight after a marker, for a slot that already has a value ("size eight,
    # actually six"), is read as a restatement and trusted this much.
    restate_confidence: float = 0.85

    # A number with no cue that is a real size of the request's category ("give me 10 in the
    # white sneakers", "so 34, blue jeans"): above the belief floor, so the final answer uses it,
    # while `Snapshot.guessed` keeps it from ever making an early commit.
    bare_size_fit_confidence: float = 0.65

    # A new value for a slot that already had one, with no marker to explain it, still wins
    # (the last word is usually right) but is trusted less.
    unmarked_revision_confidence: float = 0.60

    # An afterthought word ("and", "also", "oh", "aur") this close before a mention marks the
    # mention as a late constraint.
    late_window: int = 3

    # A connector ("in", "and", "but") announces another value. Until a value follows, a pause
    # closes the clause, or this many words pass, the state is not settled ("...XXL, and I'd
    # rather it be beige": the agent must not commit on "and" or "I'd").
    connector_window: int = 2

    # Reading the whole request again after every word is cheap for real requests (6 to 25
    # words) but grows with the square of the length. Past this many words the state stops
    # updating per word: the agent cannot commit any more (it just waits), and `finish()` still
    # reads the whole request once.
    max_live_words: int = 200

    # The overall confidence reported to the evaluator is scaled by this while the reading is
    # unsettled (a correction is pending or a number may still grow).
    unsettled_factor: float = 0.5


@dataclass(frozen=True)
class PolicyConfig:
    """Search scheduling and the commit rule (Stage 5)."""

    # Candidate searches ask for this many results. Cost is per call, not per result, and a
    # long list lets the risk model see how many products are still in play.
    candidate_k: int = 50
    final_k: int = 10                 # the verification search in `finish()`

    # A belief weaker than this is not used as a search filter.
    min_search_confidence: float = 0.5

    # The commit rule is an expected-value comparison built from the score formula: a commit is
    # worth it when P(wrong) is below `break_even_risk(words_saved)`. These are the formula's
    # numbers: 0.6 points for a whole request of earliness, 13.3 words on average (dev's mean). On the six
    # old test sets (Stage 20) the mean was 11.4, and using it scored 0.1 to 0.2 higher but doubled the wrong
    # early commits on 6,000 synthetic requests (9 against 6, and 7 against 3). On the current five sets the
    # mean is 15.4 (the brutal sets are long). Kept at dev's 13.3 on purpose: a wrong commit costs 1.0. And the
    # share of earliness a wrong commit typically forfeits on top of its -1.0.
    earliness_weight: float = 0.6
    avg_request_words: float = 13.3
    forfeit_share: float = 0.2
    words_saved_assumed: int = 1

    # The stretch goal "a tunable limit on wasted searches per request". Searches are scored like this:
    # the first is free and every one after it costs 0.02 (at most 10 counted). This caps the
    # candidate searches the agent makes WHILE the request is still arriving: with a limit of N it makes
    # at most N such searches, so the whole request uses at most N + 1 searches, counting the one
    # `finish()` makes to check the answer. 0 means "never search early": the agent then never commits
    # early and the request costs one search. None (the default) means no limit. `finish()` may still
    # relax a failing search to find an answer: an answer is never given up for the budget.
    max_wasted_searches: Optional[int] = None


@dataclass(frozen=True)
class RiskConfig:
    """The hand-coded risk estimate used until a learned model replaces it (Stage 5)."""

    base_risk: float = 0.01           # even a perfect-looking unique match can be overturned
    confidence_weight: float = 0.2    # added risk per unit of missing confidence
    hold_words: int = 1               # a correction usually follows its value within 1 to 3 words
    fresh_penalty: float = 0.5        # added risk while the last mention is younger than that
    # A pause (comma or period) right after the last word is where corrections start: in dev
    # every correction after a pause follows a value that ended with one.
    clause_end_penalty: float = 0.5
    unsettled_risk: float = 1.0       # a correction is pending or a number is still growing


@dataclass(frozen=True)
class LearnedRiskConfig:
    """The learned risk model (Stage 6)."""

    # Multiplies the model's probability. Above 1 makes the agent more cautious than the model
    # says; it is the safety margin for the gap between synthetic training data and real requests.
    # None means "use the multiplier the trainer chose and stored in the model file".
    safety_multiplier: Optional[float] = None


@dataclass(frozen=True)
class SpellingConfig:
    """Noisy-channel spelling correction (Stage 7)."""

    enabled: bool = True
    min_length: int = 4               # three letters or fewer are never corrected ("tan", "red")
    same_first_letter: bool = True    # people rarely mistype the first letter

    # Edit costs: the channel model. Cheap edits are the common slips.
    cost_neighbour_key: float = 0.5   # pressed the key next to the right one
    key_neighbour_distance: float = 1.3   # keys up to this far apart (in key widths) count as touching
    key_far_distance: float = 3.3     # keys this far apart or more cost as much as any wrong letter
    cost_transposition: float = 0.6   # two letters swapped
    cost_doubled: float = 0.6         # a doubled letter typed once or three times
    cost_indel: float = 1.0           # any other letter added or left out
    cost_substitution: float = 1.0    # any other letter changed

    # The most an edit may cost, by word length: short words are the easiest to confuse.
    max_cost_short: float = 0.7       # four letters: only the cheapest single slip
    max_cost_medium: float = 1.0      # five or six letters: one ordinary slip
    max_cost_long: float = 1.7        # seven or more: one ordinary slip plus a cheap one

    # A real English word (one in the frequency list) is treated as a typo only when the shop
    # word it resembles is this many times more common. Shop words missing from the list
    # (brand names) count as `shop_floor_count` corpus uses.
    real_word_ratio: float = 100.0
    shop_floor_count: int = 5_000_000

    channel_weight: float = 2.0       # how strongly the channel outweighs the word prior
    min_margin: float = 0.5           # the best candidate must beat the runner-up by this

    # Brand mode: a capitalised word nothing explains is compared with the brand names alone,
    # without the real-word guard ("Northwest" for Northweft) and with one more edit allowed for
    # long words ("Zentrale" for Zentrail). Its mention is fuzzy, so never an early commit.
    brand_mode: bool = True
    brand_min_length: int = 6
    brand_extra_cost: float = 1.0
    brand_min_english_rank: int = COMMON_NAME_RANK   # "Strong", "Looking" are words, never misspelt brands


@dataclass(frozen=True)
class UnknownConfig:
    """Constraints we cannot represent: unknown brand, size, colour or style (Stage 7b)."""

    enabled: bool = True
    min_length: int = 3                # shorter words are never flagged ("uk", "xl", "rs")
    stopword_rank: int = 300           # words among the 300 most common English words are function words

    # The word lists that tell a name from a word (BRAND_INTRODUCERS, BRAND_FOLLOWERS and
    # WORDS_BEFORE_A_NON_BRAND_NAME) are in `grammar.py` with the other closed classes.
    # A name more common than this in English text is an ordinary word (days, months, cities:
    # friday is rank 914, december 384), not a brand (nike 5380, adidas 7266, puma 12123).
    name_min_rank: int = COMMON_NAME_RANK


@dataclass(frozen=True)
class Config:
    vocab: VocabConfig = field(default_factory=VocabConfig)
    slots: SlotConfig = field(default_factory=SlotConfig)
    state: StateConfig = field(default_factory=StateConfig)
    policy: PolicyConfig = field(default_factory=PolicyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    learned: LearnedRiskConfig = field(default_factory=LearnedRiskConfig)
    spelling: SpellingConfig = field(default_factory=SpellingConfig)
    unknown: UnknownConfig = field(default_factory=UnknownConfig)


DEFAULT_CONFIG = Config()


def with_search_limit(config: "Config", max_wasted_searches: Optional[int]) -> "Config":
    """`config` with the wasted-search limit set (None for no limit, 0 to 10 otherwise)."""
    import dataclasses
    if max_wasted_searches is not None and not 0 <= max_wasted_searches <= 10:
        raise ValueError("max_wasted_searches must be between 0 and 10 (the scorer counts at most 10)")
    return dataclasses.replace(config, policy=dataclasses.replace(
        config.policy, max_wasted_searches=max_wasted_searches))
