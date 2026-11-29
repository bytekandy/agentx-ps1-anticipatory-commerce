# History: how the project got here

This page is the **record**: the assumptions, the evidence, the experiments (including the ones that failed) and the decisions, in the order they happened. **Do not read it for the current state of the project.** Many numbers here were true at the time and have since changed (for example, 43.3 on the kit's dev set before the hand-written synonym lists were removed; 40.4 now). For the current state, read:

| You want | Read |
|---|---|
| how to run it | [run-it.md](run-it.md) |
| how it works, and why | [how-it-works.md](how-it-works.md) |
| one request traced through every stage | [worked-example.md](worked-example.md) |
| the datasets, the five test sets, the scores now, the tests | [data-and-benchmarks.md](data-and-benchmarks.md) |

## How to read this page

* **Sections 1 to 8** were written up to the final test of Stage 19 (before the vocabulary rebuild). Their tables of data, test sets and scores describe a project that **had** hand-written synonym lists and different test sets. Section 2's reasoning (assumptions, how each constant was set) is still useful; the figures are not current.
* **The "Stage 20" sections** record, in order, the audit that removed the hand-written word lists, the experiments that were tried and dropped (Model2Vec word vectors, using Dakshina as a word list), and the decisions taken. Their final numbers were taken on the **six older test sets**, which have since been retired (they are archived, with their scores, in `backend/data/archive/`).
* **Stage 21 and 22** (the stretch goals, the code and test cleanup, the four new test sets, the page, voice and upload work) are summarised at the end of this page.
* **File names are those of the time.** What has moved since: `translate.py`, `romanisation.py` and `keyboard.py` are now parts of `correction.py` and `spelling.py`; `scripts/build_dev_extra.py`, `scripts/measure_gaps.py`, `dictionary_gaps.json` and the old test sets `dev_blind`, `dev_brutal`, `dev_hn`, `dev_hb` no longer exist (the sets are archived); the seed synonym lists are gone; `grammar.py` holds every closed word class.

Kept up to date through the final test (Stage 19). It answers four questions: what data is used besides the
catalogue, what we assumed, which numbers are optimistic because dev influenced a choice, and what
was verified. Every figure below was measured; where something is a guess, it says so.

## 1. Data: what is real and what is synthetic

| Item | What it is | Where it comes from | Used for | In the repo? |
|---|---|---|---|---|
| `catalogue.csv`, `dev.jsonl`, `search.py`, `evaluate.py` | The organisers' starter kit | Given | The product catalogue, the scorer, the public dev set | Yes, unchanged (checked byte for byte against the base commit) |
| Training requests for the risk model | **Synthetic.** 30,000 shopper requests, plus 5,000 for validation, built from random catalogue products and hand-written phrasing pools. Since Stage 20, 30% of category and colour phrases come from pools written independently of the reader's synonym tables (`CATEGORY_WORDS`, `COLOUR_WORDS`, `SIZE_WORDS` in the generator): many words the reader cannot place ("trainers", "kicks", "mocha", "onyx"), so the model sees how often such words lead to a wrong early commit. The earlier generator reused the reader's own tables and could not | `scripts/make_training_data.py`, seeded | Training the 22-weight logistic regression and choosing its safety multiplier | Only the generator; the requests are regenerated on demand |
| `anticipatory/data/risk_model.json` | The trained weights | Output of `scripts/train_risk.py` | Runtime risk estimate | Yes (0.8 KB) |
| `data/dev_extra.jsonl` | **Hand-written** test requests (87), filled from real catalogue products | `scripts/build_dev_extra.py` | A test set with phrasing dev does not contain | Yes |
| Blind set (44 requests) | Hand-written, new phrasings, evaluated once | Written during the Stage 9 review | Estimating generalisation | No (scratch). Its one bug was fixed, so it is no longer unseen |
| `data/dev_blind.jsonl` (200), `data/dev_brutal.jsonl` (97) | Hand-written from an outside-author prompt, deliberately hard wording | `scripts/build_blind.py` | Development sets: their failures were studied and rules were added for them | Yes. **Not blind any more** |
| `anticipatory/data/english_words.tsv` | **External.** The 60,000 most frequent English words with counts | Peter Norvig's `count_1w.txt` (Google web corpus counts via the LDC; educational and research use; user accepted for a hackathon) | Telling real words from typos and names | Yes (912 KB) |
| `anticipatory/data/hinglish_dictionary.tsv` | **External, built offline.** 31,652 romanised Hindi spellings with up to 5 English meanings (965 KB): Dakshina (Google, CC BY-SA 4.0: how Hindi is typed in Roman letters), MUSE hi-en (Facebook, CC BY-NC 4.0: Hindi to English pairs) and Wiktionary through kaikki.org (CC BY-SA: glosses and inflected forms) | `scripts/build_hinglish_dictionary.py`. The file is a derivative of those three: attribution and share-alike apply, and MUSE is non-commercial | Reading Hinglish words no list explains, through their English meaning (`translate.py`) | Yes |
| `anticipatory/data/generated_lexicon.json` | **External, built offline.** 189 synonyms for the 16 categories and colours taken from Princeton WordNet 3.0 (through `nltk`), one named meaning per value, with sense and dedupe rules | `scripts/build_wordnet_lexicon.py` (checked with `--check`; needs `requirements-build.txt`, never imported by the agent). WordNet 3.0 Copyright 2006 by Princeton University, used under the WordNet licence (use and redistribution allowed with this notice) | English synonyms and shades of catalogue values, read at confidence 0.75 and never an early commit | Yes (about 12 KB) |
| Seed synonyms, cue words, number words, fillers | **Hand-written** language knowledge: about 90 synonyms, price and size cues, English and Hindi number words, Hindi and English fillers, correction markers | Me; part read off dev, part guessed (marked in the code) | The reader | Yes (`lexicon.py`, `numbers.py`) |

So besides the catalogue and dev, there is exactly one external dataset (the word list), one
synthetic training set (for 22 numbers), and two hand-written test sets. **No dev request is used
to fit anything.** The `dev.jsonl` file is read only by scripts and tests, never by the agent
(audited at run time: see section 5).

## 2. Assumptions

### About the task and the scoring
- The scorer is `evaluate.py`, and its formula is the truth: 0.4 for a right final answer, plus
  0.6 times the share of the request still to come at the first right commit, minus 1.0 per wrong
  commit, minus 0.02 per search after the first.
- The hidden set has about 300 requests of the same kinds as dev (plain, correction, late
  constraint, code-mixed), the same catalogue, and "some wording not in dev".
- Every hidden request has a target product that matches everything the shopper says. Requests
  for something the shop does not sell do not appear in the score (but are handled: see
  "unresolved constraints").
- A correction replaces an earlier value and comes 1 to 3 words after its marker (measured on dev:
  55 corrections, all within 3 words).
- Words arrive whitespace-split with punctuation still attached, as in dev ("size M," "UK.").
- One agent object is reused for every request, with `start()` called before each.

### About the language of requests
- English and Hinglish in Latin script. Devanagari words are tolerated (no crash) but not understood.
- Prices are rupees, as digits ("1500", "1,500", "Rs. 1500", "1500/-"), "k" amounts ("1.5k"), or
  English and Hindi number words. Sizes are catalogue sizes (UK shoe sizes, letter sizes, waists).
- A comma or period ends a clause, and **a multi-word phrase is not split by punctuation** ("navy
  blue", "extra large", "t shirt"). Inserting commas inside phrases breaks them (measured below).
- Typing slips follow a QWERTY keyboard: a neighbouring key, two letters swapped, a doubled letter.
- Colour, brand and category words either name something in the catalogue, are in the seed synonym
  list, or are not understood. There is no semantic fallback yet.

### About the environment
- The harness imports `agent.py` from its folder with the `anticipatory/` package next to it, and
  `catalogue.csv` where the kit puts it. The package reads its own data files relative to itself.
- Python 3.14, the only version run, tested and supported (decision: the team uses the version installed on its machine).
- No network, no writes, no randomness: same input, same output (5,000 of 5,000 requests identical
  on a replay). The optional stream server (`python -m server`) is a demo interface that
  is not part of what the harness runs. It uses third-party packages (`backend/requirements-server.txt`,
  Python 3.11 or newer); the agent does not. It listens on localhost by default and refuses another
  address without an API key; there is no TLS.

### Design constants, and how each was set
| Constant | Value | How it was set | Depends on dev? |
|---|---|---|---|
| Break-even risk (words saved, average length, forfeited share) | 1 word, 13.3, 0.2, giving 3.9% | Derived from the score formula and dev's average length | Weakly (13.3 is dev's mean) |
| `hold_words`, `clause_end_penalty` | 1 word, 0.5 | Chosen so no dev correction is committed wrongly (Stage 5) | **Yes, tuned on dev** |
| `base_risk`, `confidence_weight`, `fresh_penalty` | 0.01, 0.2, 0.5 | Reasoned, not fitted | No (guesses) |
| `correction_window` | 6 words | Dev showed 1 to 3; 6 is a margin | Weakly |
| `restate_confidence`, `unmarked_revision_confidence` | 0.85, 0.6 | Reasoned | No (guesses) |
| Learned safety multiplier | 2.5 | Smallest value whose wrong-commit rate on synthetic validation requests is no higher than the rules-only policy's and under an absolute cap of 0.15% (`train_risk.py --max-wrong-rate`) | No (synthetic), but the synthetic world mimics dev |
| Synthetic correction rate, delayed share, slot mix, pause rates | 18.3%, 42%, size 23 / colour 18 / brand 13 / category 1, 64% vs 16% | **Measured on dev** | **Yes** |
| Confidence by source (exact 0.95, synonym 0.85, fuzzy 0.60, bare number 0.45...) | as listed | Reasoned | No (guesses) |
| Spelling costs and limits, real-word ratio 100 | see `config.py` | Reasoned, then checked on synthetic typos and a protected-word list | No |
| `name_min_rank` 2000, `stopword_rank` 300 | 2000, 300 | Chosen from a handful of ranks (friday 914, nike 5380) | No |
| `max_live_words` | 200 | Reasoned: 8 times the longest dev request | No |

## 3. What dev influenced (so dev scores are optimistic)
- About half of the seed synonyms were met while reading dev ("slides", "floaters", "joggers"...).
- The marker words, the Hindi cue words and the filler pools came from reading dev.
- `hold_words` and `clause_end_penalty` were tuned until dev had no wrong commit.
- The synthetic generator copies dev's rates and phrasing patterns.
- `dev_extra` was written after reading dev, and bugs found on it were fixed, so it is no longer unseen.

Nothing is fitted to dev's answers, but dev is **not** an unbiased estimate. `dev_blind` and
`dev_brutal` are development sets too (their failures shaped the shade names, Hindi colour and size
words, contrast and negation words, "not a size after" words, brand spelling mode and the denim
rule). The only evidence nobody tuned against is the synthetic runs below (which mimic dev) and the
hidden set itself.

**Provenance and ablation** (`python scripts/provenance.py --ablate`, output in
`outputs/provenance.md`): every group of hand-written words is counted per test set, and each group
is switched off in turn. Result: switching off any group changes nothing on dev or dev_extra; the
changes appear only on dev_blind and dev_brutal (up to -0.8 points and -0.021 accuracy on
dev_brutal), the sets the groups were written from. Two groups change no set at all (footwear
qualifiers, "not a size after" words). Most entries of the larger lists occur in no test set (for
example 116 of 120 footwear phrases and 49 of 50 "colour word" shades): they are guesses about the
hidden set. The connector wait is the one group that costs earliness (+0.5 on dev_extra without
it) and buys safety (2 wrong early commits on dev_brutal without it).

## 4. The evidence and its limits
| Test set | Size | Accuracy | Wrong early commits | Score | Kit baseline | Tuned on it? |
|---|---|---|---|---|---|---|
| dev | 300 | 1.000 | 0 | 43.3 | 20.0 (0.527) | Partly (section 3) |
| dev_extra | 87 | 0.989 | 0 | 40.1 | 31.3 (0.793) | Bugs fixed on it |
| dev_blind | 200 | 0.995 | 0 | 46.9 | 28.5 (0.720) | Failures studied, rules generalised from them |
| dev_brutal | 97 | 1.000 | 0 | 40.2 | 24.3 (0.619) | Failures studied, rules generalised from them |
| Blind set (44), before any fix | 44 | 0.977 | 0 | 42.6 | 29.3 (0.750) | **No** (the only unseen test, run once) |
| Blind set after fixing the one bug it found ("price cap") | 44 | 1.000 | 0 | 43.8 | | Now yes |
| Synthetic, 4 seeds, typo rates 0 / 0 / 5% / 15% | 20,000 | 0.9993 | 50 requests (**0.25%**) | n/a | | Model trained on the same world |
| Random word-soup fuzz | 20,000 | n/a | n/a | n/a | | n/a |

What to expect on the hidden set (an estimate, not a promise): accuracy 0.98 to 1.00, between 0
and 2 wrong early commits in 300 requests (0.25% per request gives 0.75 on average; each costs
about 0.4 points of the final score), and a score between about 40.5 (phrasing as foreign as
`dev_extra`) and 44 (phrasing like dev). The score floor for a perfect reader that never commits
early is 40.0, and the cut-off is 60% of the baseline, 12.0.

## 5. Verification
### Final test (Stage 19), on a fresh clone of `main`
- **Tests:** 467 pass with the server extras installed; 395 pass and 6 skip without them (the agent's own tests need only Python).
- **Scores (official `evaluate.py`):** `agent.py` 43.3 on dev (43.6 before the risk model was retrained in Stage 20), 0 wrong commits; `agent_heuristic.py` 41.7; `agent_learned.py` 44.1 but 2 wrong commits (why the hybrid is the default); `agent.py` on `dev_extra` 40.1, 0 wrong commits; kit baseline 20.0 and 31.3.
- **Reproducible:** `scripts/report.py` regenerates `results.jsonl` and `results_dev_extra.jsonl` byte for byte.
- **Kit files untouched:** `catalogue.csv`, `dev.jsonl`, `evaluate.py`, `search.py` and `README.md` in `backend/` are identical to the first commit.
- **Determinism and causality:** 80 random requests run twice give identical outputs, and every proper prefix (939) replayed in a fresh run matches the full run exactly: no lookahead.
- **Hostile input:** Devanagari, emoji, control characters, a 20,000-letter word, a 400-digit number, SQL-looking text and empty words cause no error; 3,000 random word-soup requests cause no exception.
- **Server and page:** the live server answers health checks; the page passes its 15-step jsdom end-to-end check against the real agent; the WebSocket client gets the right final answer; `scripts/ask.py` works in a terminal.

### Earlier review (Stage 9). Not repeated after the later reader fixes, so treat as historical
- **Independent scorer:** a re-implementation of the formula, written from the README and not from `evaluate.py`, reproduced every per-request score in both committed logs exactly.
- **Runtime rules (audit hook and spy):** the shipped package never reads dev files and never imports the kit's `search`. During 387 requests the only file opened after construction was `catalogue.csv`, opened by the kit's own `search.py`. All 460 searches went through the counted tool, asked for at most 50 results and used only valid filters.
- **Pin point:** `finish()` on only the words up to the oracle pin returned the target in 386 of 387 requests.
- **Metamorphic tests (the final answer must not change):** uppercasing, lowercasing, appending "please thanks", prepending "hey, do you have" or "yo bro", doubling "size": 0 changes, 0 wrong commits. A comma after every third word changed 34 of 383 answers (1 wrong commit) then; after Stages 13 and 16 it changes 7 (0 wrong commits), and typos in size, price and correction words changed 17 answers (5 wrong commits) then and 0 now.
- **Scale:** 20,000 synthetic requests with 0 exceptions and accuracy 0.9993; 20,000 word-soup requests with 0 exceptions, never more than one commit.

### Bugs found by reviews, now fixed
1. "price cap 2000" read "cap" as the category caps (blind set). The cues "price cap", "budget cap" and "spending cap" now claim the word.
2. A size glued to its cue ("size9", "UK10", "sz10", "w32") was not read. The tokenizer now splits it.
3. A comma inside a phrase ("navy, blue", "t, shirt") split it, and a comma after a cue detached its number (Stages 13 and 16).
4. Typos in size, price and correction words were ignored, and the filter state read uncorrected words (Stage 13).
5. A half size ("size 10.5") was silently dropped; it is now an unresolved size (Stage 14).

## 6. Known limitations
Resolved or decided; the open ones come first.

- **Synonyms outside the seed list are not understood** ("clogs", "lowers"). The agent notices a
  word it cannot place and does not commit early on it; the final answer is the best match
  without it. Stage 15 added a learning lexicon instead of pretrained vectors (below): words are
  taught by earlier requests, in a separate optional file.
- **Commas near numbers** (Stage 16): a cue keeps its number across a comma ("size, nine",
  "under, 1500"). Still open on purpose: a comma inside a spoken number ("one thousand, five
  hundred") ends the number, because merging would also turn "two thousand, nine UK" into 2009.
  Commas after every third word now change 7 of 383 final answers (34 before Stage 13), 0 wrong commits.
- **Half sizes** ("10.5"): fixed in Stage 14. The shop has none, so the size is reported as
  unresolved: no early commit, and the final answer is the best match without it.
- **A shopper who contradicts themselves without a marker** ("size 9 size 10", "red black"):
  decision, not a bug. The last value wins at lower confidence (0.6) and the agent does not commit
  early on it. There is no better reading without a marker.
- **Long-delayed corrections** (an old slot corrected long after, with nothing in front of it) are
  the one case no signal predicts. They are why the agent pays about 3 earliness points for
  safety, and why 0.25% of synthetic requests still end in a wrong early commit. Inherent, accepted.
- **Earliness is modest:** 6.4% of a request on dev, against 16.3% possible. A decision: every
  faster setting tried added wrong commits (Stage 8). Accepted.
- **Unresolved-constraint false flags** cost earliness (the agent waits) but never cause a wrong
  commit. None occurred on dev or on 3,000 clean synthetic requests. Accepted.
- **Python:** only 3.14 is supported (decision above).
- **Web page and server** (Devanagari words, Python 3.11+ for the server, no TLS): out of scope.
  The page is an optional extra and is not evaluated.

## 7. The learned lexicon (Stage 15)
No pretrained word-vector file was used (too large to ship; user decision). Instead the agent can
be taught words by use. This needs no external data.

- **Separate, optional file:** `backend/anticipatory/data/learned_lexicon.json` (git-ignored). The
  agent only reads it, at start. **When the file is absent, a word the lexicon cannot place is
  dropped, exactly as before** (Round 1 and the harness run without it; dev 43.3 is measured
  without it).
- **Evidence:** (1) a correction in a request ("clogs, I mean sandals" teaches clogs = sandals);
  (2) an accepted product (the "This is what I wanted" button, `POST /api/feedback`): if exactly one
  unknown word was said and exactly one of category, colour and brand was not, they are linked;
  (3) repeat evidence: a word is used only after 2 agreeing observations and is switched off when
  evidence against it (an accepted product that disagrees) reaches half of the support.
- **Safety:** learned words never override a catalogue or seed word, can only name values that exist
  in the shop, and read at confidence 0.60 (like a spell-corrected word), so the agent does not
  commit early on them lightly.
- **Teaching:** `python scripts/learn_lexicon.py log.jsonl` (offline) or the server endpoint; a
  change is used the next time the agent starts. The agent itself never writes, so a harness run
  stays read-only and deterministic.
- **Limits:** one word maps to one meaning; slots are category, colour and brand (not size or
  price); it only learns a word that appears in a correction or an accepted request; the server
  has to be restarted to use new words. A shared learned file could be poisoned by bad feedback;
  there is no per-user separation.

## 8. What the dev set shows (`scripts/analyze_dev.py` reproduces these)
- **The score is mostly reading correctly.** The baseline's 20.0 comes from accuracy 0.527. Reading every request correctly and never committing early scores 40.0 (the floor); early commits add at most about 10 points, and every wrong commit takes back 1.0.
- **The ceiling is low and uneven.** A perfect early committer would save 16.3% of each request (plain 19.0%, correction 12.2%, late constraint 9.3%, code-mixed 20.0%); for 34% of requests the target is only pinned by the last word. Size completes the pin in 37% of requests (price 19%, colour 14%, brand 11%, category 2%).
- **Only corrections endanger an early commit.** Every stated value is consistent with the target, so a unique match from correctly read values can only be overturned by a correction or a misread. 55 requests (18%) correct a slot (size 23, colour 18, brand 13, category 1), and the replacement comes 1 to 3 words after the marker.
- **Searching before the size is known is wasted.** Mean candidates as slots are added (category, colour, brand, size, price): 80, 17, 7.9, 1.5, 1.0. The agent therefore searches only when the size is known or the category has none.
- **Number words are ambiguous word by word.** "eight" may be size 8 or the start of "eight hundred"; price phrases run up to four words, so a number word is never acted on until it is settled.
- **The vocabulary is small but the hidden set has unseen wording:** 300 requests use only 283 distinct tokens, which is why plurals, spelling variants, number words and Hindi forms are generalised in the lexicon rather than copied from dev.
- **Reference agents (kit scorer):** no early commit with perfect reading 40.0; commit at the first unique product 32.7 (22 wrong commits); marker-aware with a one-word hold 39.6 (8 wrong commits). Our hybrid reaches 43.6 with none.

## Stage 20 note: the training world is no longer the reader's own vocabulary
- Before: `make_training_data.py` rendered phrases from the reader's synonym tables, so every training request was fully understood by the reader. The risk model could never learn the cost of a word the reader cannot place, and its wrong-commit estimates were optimistic.
- Now: independent pools (30% of phrases); the unknown words make the heuristic itself less safe on the synthetic world (0.38% wrong on validation, was about 0.29%). The safety multiplier is chosen under an absolute cap of 0.15% instead of only "no worse than the heuristic" (that rule let the model get bolder exactly when the world got harder: x1.0 with 2 wrong commits on dev). Result: multiplier 2.5 (was 4.0), `conf_gap` kept non-negative, dev 43.3 (was 43.6), dev_blind 46.9 (was 48.3), 0 wrong commits on all four sets. The learned model is also more cautious on a clean request without a budget.
- Known limit exposed (not fixed): a shade modifier ("dark blue" for navy, "dark red" for maroon, "light brown" for tan) is read as the bare colour at full confidence, so the reader can commit to the wrong colour. These three phrases are kept OUT of the training pools; handling modifiers belongs in the reader.
- Also fixed on the way: a cue that closes a size already read ("S size ek aur...") no longer makes the next word an unknown size (`unknown.py`).

## Stage 20 note: synonyms from WordNet instead of only from memory (finding 1)
- Before: every synonym the reader knew was typed by us (88 entries; about half read off dev, the rest guessed), plus the leader's later lists fitted to two test sets. A word nobody listed was unknown.
- Now: the long tail of English synonyms and shades comes from WordNet by rule (`generated_lexicon.json`, 189 words, rebuilt reproducibly). Sense rule (the word's commonest meaning must be ours), dedupe across values, no catalogue colour inside a category word, no "-ness" nouns, no "dark red" style intensity phrases, and a three-word `NOT_SOLD` list (sari, saree...) so something the shop does not sell stays unknown. Such a word reads at 0.75 and is a guess: never an early commit, but it can give the right final answer.
- Five hand-typed guesses that WordNet confirms were removed from the tables ("tee shirt", "sweatpants", "back pack", "earphones", "windcheater").
- Measured: independent 150-term probe (`scripts/coverage_probe.py`, written before WordNet, never tuned against) 45% to 53% understood; dev, dev_blind, dev_brutal unchanged (they hardly contain such words); dev_extra loses 0.5 points and 1.1% accuracy when the generated words are switched off (the file fixes one request it was not written from); 0 wrong early commits everywhere.
- Still hand-typed and still a memory of ours: Hindi and Hinglish words (WordNet is English), informal words ("kicks", "trainers", "airpods"), the dev-evidenced seed synonyms, and every cue, filler and marker list.

## Stage 20 experiment: word-vector meaning for unknown words (Model2Vec), measured, not shipped
- Tried: `potion-base-8M` (MIT, 30 MB static word vectors) as a last-resort reader for a word no list explains: nearest catalogue category or colour name, only for a slot nothing else filled, a guess (never an early commit), threshold 0.40 chosen on probe 1 and judged on the held-out probe (`coverage_probe.py --held-out`, written before the model was tried). Code kept on the local branch `exp/semantic-model2vec`.
- Result: the 4 request sets are unchanged (dev 43.31, dev_extra 40.07, dev_blind 46.9, dev_brutal 40.16; 0 wrong commits); synthetic accuracy with a third of phrases from outside pools unchanged (0.9197 to 0.9197); probe 1 +3 words (92 to 95 right of 145), held-out +7 (63 to 70), 0 new wrong readings, 5 of 295 non-product words claimed. Lower thresholds add right words but also wrong ones and more claimed junk (0.35: 14 claimed, 2 to 3 more wrong). Product-title and template prototypes did not beat plain value names. The 128M multilingual model was no better on this probe and is about 500 MB.
- Cost: peak memory 33 MB to 162 MB, start-up +0.35 s, per-word latency unchanged (0.004 ms per lookup), a new optional dependency (`model2vec`, numpy), 30 MB of weights in the repository. 525 tests pass either way; without the package the agent behaves as before.
- Where it fails: colour shades and modifiers ("midnight blue" for navy is the largest single error source in the synthetic world: 64 of 241 wrong requests; "onyx", "army green", "nude", "mint"), Hindi and Hinglish, compounds. A static word-vector table cannot place these.
- Reading: it works and is safe, but its measured benefit is a few words in a hundred and nothing on the real sets, so it does not remove the hand-written memory problem.

## Stage 20 experiment: Google Dakshina (romanised Hindi), checked, not added
- Size: the dataset is one 2.0 GB tar (12 languages), CC BY-SA 4.0, no per-language download. `scripts/dakshina_probe.py` reads the tar by byte range and fetches only the Hindi lexicons (train 1.33 MB, dev 125 KB, test 128 KB) and the 10,000 romanised sentences (3.5 MB): about 5 MB. A derived word list (count at least 2) would be 11,054 words, about 100 KB.
- Content: Wikipedia-style Hindi. Common words are covered well ("liye" 921, "tak" 368, "chahiye" 68); shopping words are thin or absent ("joota", "kurti", "peela", "sunehri", "dikhao", "milega" have no or one sentence).
- Check 1, the respelling key behind `Lexicon.respell` (`romanisation_key`): it merges 31.9% of the 30,222 attested spelling variants of one Hindi word, but of the 11 real Hindi words it respells onto our listed words, 6 are the same word, 0 are a different word and 5 cannot be told. Widening the key (ai/e, au/o, ph/f, z/j, sh/s, y/i, a trailing "a" dropped) merges up to 37% of variants but respells wrong words ("haar" to "hara", "kaal" to "kaala", "harry" to "hari"). Kept unchanged: the data confirms its precision.
- Check 2, a "known Hindi word" list for the unknown-word detector: it would hide real unknown brands. "Gucci" is in the sentences 9 times and "Tata" 8 times, more than the Hindi shopping words it would be meant to free ("saste" 4, "garmi" 5, "chamde" 5), so no frequency threshold separates Hindi words from brand names, and the capitalisation test cannot either for lowercase or spoken requests. The false flags it would fix are 4 of 297 requests (saste, sardi, chamde, garmi, all lowercase Hindi words wrongly read as brands by structure). Not added. Those false flags are better fixed by their cause: the "before ka, ki, ke, wala" brand pattern treats every word missing from the English list as name-like, which includes all romanised Hindi (finding 3).

## Stage 20 note: Hinglish read through English meanings, not through more word lists
- Problem: a Hindi word nobody listed was unknown, and every fix so far was one more hand-typed word. A context-free sub-agent wrote two Hinglish sets from the catalogue alone (`data/dev_hn.jsonl`, 120 normal; `data/dev_hb.jsonl`, 80 brutal; sources `hn_requests.jsonl`, `hb_requests.jsonl`, built with `scripts/build_blind.py`). Before: hn 42.4 (accuracy 0.983), hb 38.0 (0.850, below the 40 floor of a never-early reader).
- Data (`scripts/build_hinglish_dictionary.py`): Dakshina says which Devanagari words a Roman spelling stands for and how often; MUSE and Wiktionary give each Devanagari word's English meanings. Chained: `roman -> English meanings`, the most attested Hindi word first ("kala": black before art). Dakshina alone has no meaning; it was the bridge.
- Rules (`correction.py`, `gloss_hindi`): a word the lexicon, the catalogue and the number reader do not know is replaced by the first of its meanings that the English reader can use (colour, category or number word; a size word only beside a size cue; a correction or afterthought word only if it is the first meaning). An unseen spelling ("baarah") goes through the romanisation key to the most-used attested spelling ("barah"). A word that is also common English ("hare") counts only right before a category word. Capitalised mid-sentence words (brands) are never touched. Everything built from a translated word is a guess (confidence 0.70, never an early commit), and a translated category never replaces one already named ("dekhe", saw, means "watch"). The existing English rules then do the stitching.
- Result: hn 43.1 (accuracy 1.000), hb 40.2 (0.900); kit baselines 27.8 and 16.8. dev, dev_extra, dev_blind, dev_brutal are unchanged to the last digit, 0 of 3,000 synthetic English requests change, unsold-brand early commits are unchanged, 0 wrong early commits everywhere, 541 tests pass, load adds about 100 ms.
- Left in hb (8 of 80): "dark blue" and "gehre neele" for navy (3, colour modifiers: finding 6), "mehendi" read as green, "cream" and "khaki" labelled beige (3, ambiguous labels), and one label whose filters contradict its own text.
- Not used from Dakshina: a Hindi word list for the unknown-word detector (it would hide brands such as Gucci and Tata) and widened respelling rules (they add wrong matches).

## Stage 20 inventory: every hand-written word collection in the agent, and what could go
Counted from the code (the same list is imported by several modules; each is counted once).

| Kind | Collections | Entries | Verdict |
|---|---|---|---|
| A. Hindi-specific lists | Hindi colour words and colour stems and endings, footwear phrases (running wale joote...), Hindi size words, Hindi category words (chappal, ghadi, kurti, topi), Hindi number words, Hindi fillers | about 130 | **Removed where the dictionary replaces them** (below); the rest stays |
| B. Closed grammar classes | English number words, price and size cues, correction and afterthought markers, connectors, articles, negation words | about 200 | Keep: small closed classes of English and Hindi function words; nothing public lists them for this task |
| C. Fitted to our test sets | shade names (27), colour-word shades (10), not-a-size-after words (19), contrast words (8), slot words (10), negation words, the denim rule | about 80 | Open: findings 5 and 6 |
| D. Facts and plumbing | keyboard neighbours, romanisation key rules, slot names, priorities, feature names | about 200 | Keep: facts, not vocabulary |

Removed (all four on every set: dev, dev_extra, dev_blind, dev_brutal, hn, hb give the same or better scores): 17 of the 25 hand-typed Hindi colour words (8 stay, see below), the 9 colour stems with their 3 endings (24 generated forms), the footwear qualifiers, links and nouns (15 entries, 120 phrases) and the 10 Hindi size words (32 phrases): 54 hand-typed entries and 176 generated phrases, replaced by the translation layer.

How it was decided, and one trap: switching off each group alone showed no loss for colour words, colour stems, footwear and sizes, but the colour words and the stems covered each other; removing them together lost accuracy on blind, brutal and hn. Testing every former Hindi colour form found 7 the dictionary cannot read (kaali, kali, safaid, peela, pila, sunehri and "hari", whose meanings list brown, yellow and green) so those 8 spellings stay listed, with a comment. Not removable yet: Hindi category words ("chappal" translates as "chapel"; categories also stay guesses on purpose), Hindi number words ("hazaar", "dedh" and "dhai" are not in the dictionary; removing the list cost accuracy on dev: 1.000 to 0.993) and Hindi fillers (-0.3 points).

Two rules made removal possible: a translation that has only one usable meaning and is a colour or a number may commit early ("translated_firm", 0.80, as a listed synonym would); and a word whose usable meanings point to different values is left unread ("hari"). Result: hb 40.2 to 40.9, every other set unchanged, 3,000 synthetic requests unchanged, 543 tests pass. With the dictionary switched off the synthetic accuracy would now be 0.8897 instead of 0.9093.

## Stage 20 note: colour modifiers from WordNet definitions (finding 6)
- Problem: "dark blue", "gehre neele" (deep blue) and "dark red" were read as the bare colour at full confidence, so the reader could commit to blue when the shopper meant navy. It was the largest error source in the synthetic world and 3 of the 8 remaining Hinglish brutal failures. Closing it with a typed table ("dark blue" is navy, "dark red" is maroon) would be one more hand list.
- Rule from data (`build_wordnet_lexicon.py`, `shade_phrases`): WordNet defines navy as "a dark shade of blue", maroon as "a dark purplish-red", pink as "a light shade of red". For each catalogue colour, if its definition holds an intensity word and another catalogue colour name, "<intensity word> <colour>" means that colour. The intensity adjectives come from WordNet's own colour senses of "dark" and "light" and the adjectives it lists as similar (darkish, pale, palish, pastel, powdery). A phrase two colours claim is dropped: tan and beige are both "a light brown", so "light brown" stays plain brown. Result in `generated_lexicon.json`: dark blue to navy, dark red to maroon, light red (and pale red...) to pink.
- At run time these are WordNet-built phrases like any other: confidence 0.75, a guess, never an early commit. The Hindi side needed one rule: a word that is a shade modifier in one of its meanings ("gehre" lists deep, close, intimate, secret, dark) is read when the word after it, already translated, makes a known phrase with it ("dark blue"). "Deep blue" and "light brown" are unchanged.
- Result: hb 40.9 to 42.5 and accuracy 0.900 to 0.938; dev, dev_extra, dev_blind, dev_brutal, hn unchanged; 0 of 3,000 synthetic requests changed; unsold-brand early commits unchanged; 549 tests pass.
- Honest limits: "deep blue" is not tied to "dark" by WordNet; whether "light red" means pink or a pale red is a judgement WordNet's definition makes for us; the shade phrases only change a final answer, never an early commit. Hand-typed in this finding: nothing but the two WordNet sense names for "dark" and "light".

## Stage 20 note: fewer false "not understood" flags (finding 3)
- Problem: 30 words across the six test sets were flagged as unknown constraints, and 21 of them were ordinary Hindi words ("saste", "sardi", "chamde", "garmi", "shaadi", "ghar", "subah", "behen", "woh"...). Cause: a structural rule treats any word that is not English and stands before ka, ki, ke, wala or wali as a possible brand, and every romanised Hindi word is "not English". The fix was a hand list of fillers; the hand list had to grow with every new Hindi word.
- Rule (`unknown.find_unresolved`, `means_something`): a word is explained if it is lowercase as typed, is not an English word at all, and the Hinglish dictionary's first meaning for it is a real English word of another spelling (saste: cheap, shaadi: wedding, ghar: home). Brand names are protected by the same test: they are in the English frequency list (nike 5380, tata 18967, zara 37600, sony 921), so they never qualify, and a capitalised word in mid-sentence never qualifies.
- Result: flags 30 to 12 (left: lumsy, a real misspelt brand; khaki, a real unknown colour; Pune, Himachal and Goa, place names that look like brands; pehenne, pitaji and mehendi, Hindi words the dictionary lacks; and four English words, wants, forget, frm, lowers). Scores unchanged (hb 42.5 to 42.6, all others identical); capitalised unsold brands (Nike, Adidas, Puma, Gucci, Tata, Zara, Reebok) are still flagged; unsold-brand early commits unchanged; 0 of 3,000 synthetic requests changed.
- Hand list removed: 18 Hindi fillers (aapka, aapke, baat, bhai, chahie, chahiye, dikha, dikhana, dikhao, hii, kuch, kya, liye, milega, milegi, mujhe, paas, yaar). Removing them changes no score on any of the six sets. 'bhaiya', 'wali' and the short or English-looking words stay.
- Left open on purpose: the English false flags need a way to tell a verb from a brand, and brand names such as Nike are ordinary English nouns (WordNet lists nike and puma), so no list or frequency threshold separates them; place names cannot be told from brands either.

## Stage 20 note: the hand-written synonym tables are gone
- Removed from `lexicon.py`: `CATEGORY_SYNONYMS`, `COLOUR_SYNONYMS`, `SIZE_SYNONYMS`, `SHADE_SYNONYMS`, `COLOUR_WORD_SHADES` and the generator that expanded them (about 110 typed words and 27 shade names).
- Replaced by sources, all rebuilt by scripts: WordNet (`generated_lexicon.json`, 200 words, now with "navy blue" read off WordNet's lemma and a head rule: a phrase "V W" names V when WordNet says V is a kind of W), Wikidata (`wikidata_lexicon.json`, 350 words, CC0: "chappal", "slides", "sliders", "slippers", "rucksack", "knapsack", "school bag", "hooded sweatshirt", "sweatpants", "purse", "billfold"...), the Hinglish dictionary for Hindi, and a size RULE in code (`sizes.py`: it counts the X in "extra large", "x large", "xxl", "2xl", "double xl"; "3xl" is not a catalogue size and stays unread).
- Wikidata needed filters, and two of them were found by the tests: its label "waist" (a size cue; it listed it as a shirt) turned jeans requests into shirts and "running shoes" landed under sneakers, so a label is dropped when it contains a cue word or already reads as a catalogue category, colour or brand in any form. A word two sources give to different values is dropped. Guessed words are never targets of the spell-corrector (they made "jackt" ambiguous).
- Measured without any hand word (884 requests of the six sets): score 40.28, accuracy 0.9468, 3,751 filters read right. The public sources do not supply everything the reader needs, so `dictionary_gaps.json` keeps the 25 old hand words whose single addition changed a final answer or made one more filter right (`scripts/measure_gaps.py`, with the gain of each recorded): running sneakers, jogging shoes, runners, casual shoes, floaters, tee, joggers, trackies, bag pack, bag, bagpack, headset, smartwatch, charcoal, slate, navy blue, olive green, kaali, blk, hari, peela, golden, sunehri, wine coloured, cream colour. With them: score 42.84, accuracy 0.9910, 3,865 filters right.
- Per set after the change: dev 42.6 (was 43.3), dev_extra 40.1, dev_blind 46.3 (46.9), dev_brutal 40.0 (40.2), hn 42.7 (43.1), hb 41.6 (42.6); accuracy unchanged except dev_blind 0.995 to 0.990; 0 wrong early commits. The loss is earliness only: a word from a source is a guess and never commits early.
- Honest reading: about 110 hand words became 25 measured gaps (a 77% cut), plus rules and sources. The remaining 25 are still our memory, and they were chosen by looking at our own test sets, so they are exactly the words most likely to be missing from the hidden set in other forms.

## Stage 20 note: number words, grammar words and spelling facts moved out of loose lists (user's orders of 2026-11-29)
- **Number words are data** (`anticipatory/data/number_words.tsv`, built by `scripts/build_number_words.py`): English units, teens and tens (the rule in `numbers.py` joins them: "forty five", "forty-five"), Hinglish 1 to 100 in full (Hindi numbers 11 to 99 are irregular, each is a word), the multipliers hundred, sau, thousand, hazaar, the halves dedh and dhai, and "saadhe". 19 further spellings come from Dakshina, kept only when within one edit or one romanisation key of the canonical word ("dus" for "das" yes; "chai", which is tea, no). "tees" and "saath" are left out on purpose: they are "tees" (t-shirts) and "with". 166 lines.
- **Grammar words live in one module with descriptive names** (`anticipatory/grammar.py`, 159 entries): price ceiling and floor cues, cues after a number, size cues, units that are not sizes, correction markers and phrases, afterthought words, contrast words, connectors, exclusion words, filter names, irrelevance words. Each has a docstring saying what it does; the old names (`PRICE_CUES`, `_POSTFIX_ONLY`, `NOT_A_SIZE_AFTER`, `CONNECTORS`...) are gone from every module. `UnknownConfig` fields were renamed the same way (`brand_introducers`, `brand_followers`, `words_before_a_non_brand_name`).
- **Removed:** `FILLER_WORDS` (an unknown opener such as "gimme" is flagged and dropped from the reading; scores did not move) and the denim/material rule (a category the reader only guessed, from WordNet, Wikidata or a translation, now fills an empty category slot and never replaces a named one: "denim shirt" is a shirt, "black denim size 32" is jeans as a guess).
- **Spelling facts became data and code:** the keyboard is a 26 x 26 distance table (`data/keyboard_distance.tsv`, computed from where the keys of a QWERTY keyboard are; a distance up to 1.3 key widths reproduces the old hand-built neighbour table exactly) and a slip costs more the further the key (0.5 touching, 1.0 from 3.3 on); the romanisation key is four named rules in code (`romanisation.py`: aspirated "ch", long vowels written doubled, "w" is "v", repeated letters and a repeated "ch" count once), each with the fact it encodes. The code form exposed a gap the table form hid ("pachchis" and "pachis" did not share a key); fixed, and the real-data check still finds 0 different Hindi words merged.
- **Scores after all of this** (0 wrong early commits on every set): dev 42.6, dev_extra 40.1, dev_blind 46.6, dev_brutal 40.0, hn 42.7, hb 41.5; 588 tests. Against the start of this session (43.3, 40.1, 46.9, 40.2, 43.1, 42.6) the loss is earliness on guessed words only.
- **What is still hand-written** (all in code or small data, each with a reason): `grammar.py` (159 closed-class words), the three name-detection lists in `UnknownConfig` (22), the 25-word measured gap file, the build-time choices in the three builder scripts (32 WordNet meanings, 16 Wikidata items, 7 `NOT_SOLD` garments, the "dark" and "light" sense names), and the test-time generator and probe lists.

## Stage 20 note: the last two small gaps
- The three name-detection lists (`BRAND_INTRODUCERS`, `BRAND_FOLLOWERS`, `WORDS_BEFORE_A_NON_BRAND_NAME`, 22 words) moved from `config.py` into `grammar.py`, so every closed word class is in one module.
- The spelling steps are one module, `anticipatory/correction.py`, with five named steps run in order by `correct_words`: drop possessives, respell a romanised Hindi word, gloss a Hindi word through its English meaning, correct typos, correct a misspelt brand. `slots.py` now only reads slots from the corrected words. Pure move: all six sets score the same, 589 tests pass.

## Stage 20 note: the last 25 hand-written synonyms are removed (user's decision, 2026-11-29)
- Decision: remove them and accept that the reader does not generalise to synonyms no public source supplies. `dictionary_gaps.json`, its loader and `scripts/measure_gaps.py` are deleted; the Hindi respelling step, which only worked on hand-listed Hindi words, is deleted with them (the Hinglish dictionary's romanisation key already finds "neelaa").
- Measured before removing them (884 requests): dev 42.6 / accuracy 1.000, with 0 wrong answers; without: 38.6 / 0.943, 17 wrong answers and 1 wrong early commit; blind 1 to 5 wrong, brutal 0 to 5, hn 0 to 6, hb 5 to 11. The cause: "running sneakers" (8 dev requests) was read as plain "sneakers", so the answer was the wrong category; also "bag", "tee", "joggers", "floaters", "jogging shoes", "casual shoes", "headset".
- One rule from the catalogue recovers part of it with no typed word (`Lexicon._qualified_category`): a word of a multi-word category name other than its last ("running" in "running shoes"), used by one category only, before a word that reads as another category with the SAME sizes ("sneakers": both have shoe sizes) means the first category. "running sneakers" and "running sandals" are "running shoes"; "track sneakers" is not "track pants" (letter sizes). It reads as a guess (never an early commit). Effect: dev accuracy 0.943 to 0.977, the wrong early commit is gone.
- After all of it, per set (0 wrong early commits everywhere): see the table in the README. Dev-wide tests are now FLOORS at the measured values (55 gold values not found, 37 plain requests read wrong, 21 requests with a false unknown-word flag...) so any further loss fails the suite: the reader no longer pretends to know the words only dev uses.
- Words from dev that stay unknown on purpose: floaters, jogging shoes, runners (WordNet reads it as sneakers), casual shoes, tee, joggers, headset, bag pack, golden, olive green.

## Stage 20 note: findings 4 and 5, the constants and special cases checked on the sets nobody tuned against
- **Finding 4, constants first tuned on dev** (grid over all six sets, `scripts` scratch run, 0 wrong commits unless stated):
  - `hold_words`: 0 scores about 0.3 higher but makes 2 wrong early commits on the five other sets; 1 makes none; 2 loses about 1 point. **1 is confirmed**, not just fitted to dev.
  - `clause_end_penalty` (0 to 0.75) and `correction_window` (3 to 8): no change on any set. They are inert, not overfit.
  - `avg_request_words`: dev's mean is 13.3, the mean over all six sets is 11.4. 11.4 scores 0.1 to 0.2 higher on the real sets but doubles the wrong early commits on 6,000 synthetic requests (9 against 6, and 7 against 3). **13.3 is kept on purpose** and the reason is written in `config.py` (a wrong commit costs 1.0).
  - The synthetic generator's correction and pause rates still come from dev; they only shape the risk model's training world.
- **Finding 5, single-purpose special cases:** the denim rule is gone (a general rule replaced it). The brand-spelling limits (`brand_min_length`, `brand_extra_cost`, the rank cut) are inert on all six sets, and brand mode switched off changes no score either, so they cannot be fitted to our data; the two duplicate rank limits are now one constant, `COMMON_NAME_RANK`, with the evidence in its docstring. `UNITS_THAT_ARE_NOT_SIZES` stays a list on purpose: WordNet's unit words are full of traps ("s", "min", "moon", "12") and length units such as "inch" are valid sizes.
- **Headline after all of Stage 20** (dev, dev_extra, dev_blind, dev_brutal, hn, hb): 40.4, 40.1, 45.7, 38.0, 40.4, 36.9; accuracy 0.977, 0.989, 0.975, 0.948, 0.950, 0.863; 0 wrong early commits on all six; 587 tests. At the start of the session the same agent scored 43.3, 40.1, 46.9, 40.2, 43.1, 42.6 using about 110 hand-typed synonyms; the difference is the price of not memorising them.

## Stage 20 note: the two stretch goals
- **Speech to text** (`scripts/listen.py`, `requirements-voice.txt`, the page's microphone button): Vosk's small Indian-English model (Apache 2.0, 37 MB, downloaded on demand into the git-ignored `backend/models/`, never in the repository). A word is passed on only when it is stable (all but the word being said, and everything once the pause makes the result final); a revision of a word already sent is ignored. Tested with a fake recogniser (the stability rules, two requests in one recording, an early commit during speech, the limit) and with the real model on a public recording (it recognised "once zero zero zero one", a misheard "one": a small model makes mistakes, and an unusual brand name may be heard as another word). The agent does not import vosk or sounddevice. Browser speech recognition is not testable here; its word-release rule (`stableWords`) is tested in Node and the page hides the button when the browser has none.
- **Search limit** (`PolicyConfig.max_wasted_searches`, 0 to 10, default none): see the README. Measured on all six sets (score / earliness): limit 0 gives dev 38.9, extra 39.5, blind 39.0, brutal 37.9, hn 38.0, hb 34.4 with 0% earliness and 1.03 searches per request; limit 1 gives 40.3, 40.1, 44.4, 37.9, 40.3, 36.8; limits 2 and above equal no limit (40.4, 40.1, 45.7, 38.0, 40.4, 36.9) at 1.11 searches per request. No limit ever causes a wrong early commit.
- **First live test of the microphone (the user, 2026-11-29)** found three things, all fixed on the stretch branch: (1) the recogniser's own half-second pauses were treated as the end of a request, so "size ten" and "four thousand" became separate requests without their "under"; a request now ends after 2 seconds of real silence (`--pause`); (2) garbage ("carrot") was answered with a random product; the terminal now says it understood nothing; (3) the recogniser is limited to the shop's vocabulary (only words the model knows, checked with `Model.vosk_model_find_word`). Not fixable here: the model has no pronunciation for any of the 18 brand names, so a spoken brand is never understood (checked: all 18 are missing, plus "hoodies" and "kurtas"); colours, categories, numbers and cue words are known.
- **Brand names by ear** (`anticipatory/phonetic.py`, `BrandStream` in `listen.py`): the model cannot say the 18 brands, so heard words are matched to a brand by their consonant skeleton ("looms see" and "lumsy" are "lms", Loomsy). A match needs the same skeleton, or one edit for skeletons of four or more consonants with the same first sound; two brands matching is no match; shop words never become a brand; a match waits one word in case a longer one follows. Checked offline on 15 plausible mishearings I wrote (all matched, so this proves the rule, not live speech: the live test is the user's). Known false positive: any unfamiliar word with the same skeleton ("limes" reads as Loomsy); known misses: Audora and Horavo (two consonants) and mishearings that add a consonant. Every substitution is printed.


## Stage 21 and 22: the stretch goals, the cleanup, the new test sets (2026-11-29)

* **Stretch goals merged** (GitHub #27): speech to text (`speech.py`, `phonetic.py`, `scripts/listen.py`, the page's microphone) and the limit on wasted searches (`max_wasted_searches`). Voice was tested live by the user twice: first the recogniser's half-second pauses split requests, garbage got an answer, brands were not heard; all three were fixed (a request now ends only on a long silence, the terminal says it understood nothing, the recogniser is limited to the shop's words, brands are put back by sound). The silence that ends a request was later raised from 2 to 10 seconds, with a second click pausing without answering.
* **Verbose output.** Every word gets a verdict and a reason (`explain.py`): in the terminal (`ask.py`), in the trace (`trace.notes`, `trace.holding_back`) and on the page. The final event says what the answer gave up (`not_matched`).
* **Cleanup.** Unused imports and helpers removed; `keyboard.py`, `translate.py` and `romanisation.py` folded into the modules that use them; the duplicate cue words kept only in `grammar.py` (the glued "w32" form was dropped); tests cut from 629 to 617 (a class that ran its tests twice, tests that only asserted old names were gone, duplicates, timing and string-matching tests) and small files merged.
* **New test sets.** The five old sets were retired (archived with their scores). Four new sets of 150 requests were written from scratch by writers who saw only the catalogue (two per set, 75 each, by hand, no templates, labels by hand, every request checked to match exactly one product). First results: dev_extra 42.5, dev_extra_brutal 20.9, dev_hinglish 37.6, dev_hinglish_brutal 23.5. The brutal sets scored far below the old brutal sets (accuracy 0.53 and 0.61 against 0.95 and 0.86), which shows how much the old ones had been studied.
* **One general fix from the new failures.** Budget phrasings the agent did not know ("can't pay more than 2000", "shouldn't cost more than", Hindi "se zyada nahi") left the price unread. A negation within five words before "more than", "above" or "over" now turns it into a budget; "se zyada nahi" is a ceiling. dev_extra 42.5 to 43.3, dev_extra_brutal 20.9 to 22.3, the others unchanged. The remaining misses are rare colour names (chocolate, wheatish, charcoal, khaki) and Hinglish colour forms, which would need word lists: not tuned.
* **Page.** The page gained the per-word notes, a Gemini-style input bar with a microphone, a dropdown of the five test files and an upload of a test file (scored with the organisers' scorer), a catalogue browser with search as you type, results for an uploaded file, and one dialog style. The server gained `/api/voice`, `/api/upload`, `/api/catalogue`.
* **`run.sh`** became the one front door: it takes the options of the server and of each tool (`evaluate`, `search`, `ask`, `trace`, `listen`, `report`, `test`), and `--voice` installs the speech model.
* **The fresh-clone end-to-end test** (a clean clone, its own virtual environment, `run.sh` used for real): 611 tests then passed (617 now), all five sets reproduced byte for byte, the agent ran on the standard library alone, the server, the page (in a DOM simulator) and the voice endpoint with the real model passed their checks. It found that the committed risk model is slightly older than the last reader changes (retraining is deterministic but gives a close, not identical, model; compared on all five sets and 12,000 synthetic requests, no difference in wrong commits), and that the hybrid agent is the most cautious of the three, not the highest scoring: both facts are in [data-and-benchmarks.md](data-and-benchmarks.md).
