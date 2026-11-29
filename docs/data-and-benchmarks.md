# Data, test sets, benchmarks and tests

This page answers four questions: **what data does the project use** (every external dataset and every file we made, with where it came from and what it is for); **what are the test sets**; **how are the scores calculated and what are the latest numbers**; and **what do the tests check**. The ideas behind each file are in [how-it-works.md](how-it-works.md); how to run everything is in [run-it.md](run-it.md).

Every number was measured on a fresh clone of the repository (Python 3.14.10, Linux), through the organisers' own scorer.

## 1. All data at a glance

| File or source | What it is | Where it comes from | Size | Used by (see [how-it-works.md](how-it-works.md)) |
|---|---|---|---|---|
| `catalogue.csv`, `dev.jsonl`, `search.py`, `evaluate.py`, `backend/README.md` | The organisers' starter kit: 1,074 products, the scorer, 300 public requests with answers | The organisers. Never edited (checked byte for byte against the first commit that has them) | 152 KB catalogue | everything |
| [`english_words.tsv`](#english-word-frequencies) | The 60,000 most frequent English words with counts | Peter Norvig's `count_1w.txt` (Google web corpus counts) | 912 KB | typo and name detection (sections 7, 10) |
| [`generated_lexicon.json`](#wordnet) | 199 synonyms and shade phrases for the 16 categories and 16 colours | Princeton WordNet 3.0, built by `scripts/build_wordnet_lexicon.py` | 5 KB | the lexicon (section 4) |
| [`wikidata_lexicon.json`](#wikidata) | 350 more names for the 16 product types | Wikidata (CC0), built by `scripts/build_wikidata_lexicon.py` | 7 KB | the lexicon (section 4) |
| [`hinglish_dictionary.tsv`](#hinglish-dictionary) | 31,652 romanised Hindi spellings, each with up to 5 English meanings | Dakshina, MUSE and Wiktionary, chained by `scripts/build_hinglish_dictionary.py` | 965 KB | Hinglish (section 8) |
| [`number_words.tsv`](#number-words) | English and Hinglish number words, 1 to 100 and the multipliers | `scripts/build_number_words.py` (a table written by us, extended from Dakshina) | 3 KB, 166 lines | numbers (section 5) |
| [`keyboard_distance.tsv`](#keyboard-distances) | A 26 by 26 table of how far apart two keys are | Computed from the QWERTY layout by `scripts/build_keyboard_distances.py` | 3 KB | typos (section 7) |
| [`risk_model.json`](#risk-model-and-synthetic-training-data) | The learned risk model: 22 weights and a safety factor | `scripts/train_risk.py` on synthetic requests | 0.8 KB | the commit policy (section 11) |
| [The five test sets](#4-the-test-sets) | 900 requests with answers | The kit (300) and four sets written from scratch (600) | 0.3 MB | testing only; **the agent never reads them** |
| `vosk-model-small-en-in-0.4` | Speech recognition model | Alpha Cephei, Apache 2.0, downloaded on demand | 37 MB (55 MB on disk) | speech (section 14); not in the repository |
| Geist fonts | The page's typeface | Vercel, SIL Open Font License 1.1 (`frontend/fonts/LICENSE-Geist.txt`) | 4 files | the page |

The agent reads exactly these data files: the catalogue, `english_words.tsv`, `generated_lexicon.json`, `wikidata_lexicon.json`, `hinglish_dictionary.tsv`, `number_words.tsv`, `keyboard_distance.tsv` and `risk_model.json`. It never opens a test set. Four of the seven data files in `anticipatory/data` are derived from public sources (word frequencies, WordNet, Wikidata, the Hinglish dictionary); the other three we made (number words, keyboard distances, the risk model).

Besides these, the **words in `grammar.py`** (about 160 little function words such as "under", "oops", "tak", "size") are written by us: nothing public lists them for this task. They are the only vocabulary left that we typed, and each class is named for what it does.

## English word frequencies

**What:** the 60,000 most frequent English words, one `word<TAB>count` per line.
**Source:** Peter Norvig, `count_1w.txt`, derived from the Google Web Trillion Word Corpus (educational and research use).
**File:** `backend/anticipatory/data/english_words.tsv`, 912 KB. Loaded in about 20 ms by `tokens.py`.
**Used for:** telling a real word ("short", "skirt") from a typo ("snekers") or a name, and how common it is. The spelling corrector corrects a real English word only if the shop word is at least 100 times more common; the unknown-word detector separates function words from names (nike has rank 5380, friday 914); a capitalised brand-like word needs a rank above 2000 to count as a name.

## WordNet

**What:** English synonyms and shades of the catalogue's 16 categories and 16 colours. 199 words (111 for categories, 88 for colours), plus the intensity words used for shade phrases ("dark", "darkish"; "light", "pale", "palish", "pastel", "powdery") and the 31 named WordNet meanings the build starts from.
**Source:** Princeton WordNet 3.0 (through the `nltk` package), copyright 2006 Princeton University, used under the WordNet licence (use and redistribution allowed with the notice).
**Built by:** `scripts/build_wordnet_lexicon.py` (needs `requirements-build.txt`; never imported by the agent; `--check` verifies the file). Each category and colour is mapped to a named WordNet meaning (for example backpacks to `backpack.n.01`).
**Rules** (so the file stays clean): the word's commonest meaning must be ours; a word two values claim is dropped; no catalogue colour word inside a category word; no "-ness" nouns; a short `NOT_SOLD` list (sari, saree, caftan, kaftan, muumuu, polonaise, dirndl) keeps something the shop does not sell unknown. **Shade phrases** are read from WordNet's own definitions: navy is "a dark shade of blue", maroon "a dark purplish-red", pink "a light shade of red", so "dark blue" means navy; a phrase two colours claim is dropped ("light brown": tan and beige).
**Read at:** confidence 0.75, as a guess: it can give the right final answer but never an early commit.
**File:** `generated_lexicon.json`, 5 KB.

## Wikidata

**What:** other labels for the 16 product types ("chappal", "slides", "sliders", "slippers", "rucksack", "knapsack", "school bag", "hooded sweatshirt", "sweatpants", "purse", "billfold"...). 350 labels from 17 Wikidata items (one per product type, two for sneakers).
**Source:** Wikidata, CC0 (public domain).
**Built by:** `scripts/build_wikidata_lexicon.py` (a SPARQL query; the item for each category is chosen in the script).
**Filters** (two of them were found by the tests): a label is dropped if it contains a cue word (Wikidata's "waist" would have turned jeans into shirts) or already reads as a catalogue category, colour or brand ("running shoes" landed under sneakers); a word two sources give to different values is dropped.
**Read at:** the same guess confidence as WordNet.
**File:** `wikidata_lexicon.json`, 7 KB.

## Hinglish dictionary

**What:** romanised Hindi to English. 31,652 Roman spellings, each with up to 5 English meanings, the most attested Hindi word first ("kala" gives black before art).
**Sources, chained:**

| Source | Licence | What it gives |
|---|---|---|
| **Dakshina** (Google) | CC BY-SA 4.0 | how Hindi is typed in Roman letters, and which Devanagari word each spelling stands for, with counts. By itself it has no meanings; it is the bridge |
| **MUSE** hi-en (Facebook) | CC BY-NC 4.0 | Hindi to English word pairs |
| **Wiktionary**, through kaikki.org | CC BY-SA | glosses and inflected forms |

**Built by:** `scripts/build_hinglish_dictionary.py`. The file is a derivative of the three: **attribution and share-alike apply, and MUSE is non-commercial**; this matters if the project is ever used outside a competition.
**Used for:** reading a Hindi word through its English meaning (`correction.gloss_hindi`), and deciding that an ordinary Hindi word before "ka" is not an unknown brand (`unknown.means_something`).
**File:** `hinglish_dictionary.tsv`, 965 KB, one line `roman<TAB>count<TAB>english,english,...`.
**What we checked in Dakshina and did not use:** a Hindi word list for the unknown-word detector (it would hide real brands: "Gucci" appears 9 times and "Tata" 8 times in its Hindi sentences) and wider respelling rules (they merge different words). See [how-it-works.md, section 15](how-it-works.md#15-what-we-tried-and-dropped-negative-results-kept-on-purpose).

## Number words

**What:** English and Hinglish number words: English units, teens and tens (the rule in `numbers.py` joins them: "forty five", "forty-five"); Hinglish 1 to 100 in full, because Hindi 11 to 99 are irregular; the multipliers hundred, sau, thousand, hazaar; the halves "dedh" (1.5) and "dhai" (2.5); and "saadhe" (add a half: "saadhe teen hazaar" is 3,500).
**Source:** written by us from the language, extended with 19 further Roman spellings from Dakshina, kept only when within one edit or one romanisation key of the canonical word ("dus" for "das" yes; "chai", which is tea, no). "tees" and "saath" are left out on purpose ("tees" is t-shirts, "saath" is "with").
**Built by:** `scripts/build_number_words.py`. **File:** `number_words.tsv`, 166 lines.

## Keyboard distances

**What:** for every pair of letters, how far apart the keys are on a QWERTY keyboard, in key widths. A slip to a touching key is a cheap mistake (0.5); a far key costs a full unit (1.0, from 3.3 key widths on); in between the cost grows with the distance.
**Source:** computed from where the keys are (rows and offsets), by `scripts/build_keyboard_distances.py`. A distance up to 1.3 key widths reproduces the older hand-made neighbour table exactly.
**File:** `keyboard_distance.tsv`, 26 by 26. **Used by:** `spelling.py`.

## Risk model and synthetic training data

**What:** the commit policy needs a probability that a commit now would be wrong. The learned part is a logistic regression with **22 weights** over 22 plain features (how many words are quiet since the last value, whether the last word ended in a pause, how weak the weakest reading is, how many corrections were heard, which filters are present, which slot was said last, and so on), stored in `risk_model.json` (0.8 KB) with a **safety factor of 2.5**.
**Training data is synthetic.** `scripts/make_training_data.py` builds shopper requests from random catalogue products: it picks the filters that identify a product, renders each as a phrase (number words, "Rs.", sizes as "UK 9" or "M size", Hindi words), adds an opener and a tail, and optionally injects a correction (about 18 percent of requests) or a late constraint ("oh, and from Pacevo"). **30,000 requests train the model and 5,000 validate it.** Thirty percent of category and colour phrases come from pools written independently of the reader's vocabulary ("trainers", "kicks", "mocha", "onyx"), so the model sees how often a word the reader cannot place leads to a wrong early commit.
**How it is trained:** `scripts/train_risk.py` replays each request word by word through the real state and policy gates, labels every prefix where exactly one product matches (1 if it is not the target), fits the regression, then refits **on-policy** three times (the agent commits at the first prefix that looks safe, which is the riskiest one). The safety factor is the smallest whose wrong-commit rate on fresh synthetic requests is no higher than the rules-only policy's and under an absolute cap of 0.15 percent. The kit's `dev.jsonl` is used only as a held-out check.
**Honest caveats:** the generator's *rates* (how often a request has a correction, how delayed it is, which slot is corrected) were read off the kit's dev set, so the synthetic world mimics dev. The committed model was trained before the final reader changes. Retraining today (125 seconds, deterministic) gives a close but not identical model; we compared them head to head ([section 6](#risk-model-committed-against-retrained)) and kept the committed one.

## 2. The organisers' kit

`catalogue.csv` (1,074 products: 16 categories, 16 colours, 18 brands, sizes by category), `search.py` (the counted keyword search the agent must use), `evaluate.py` (the scorer and a baseline agent that waits for the whole request), `dev.jsonl` (300 requests with answers) and `backend/README.md`. The kit says the hidden test set is about 300 different requests of the same kind over the same catalogue, "with some wording you will not find in `dev.jsonl`". Every dev request has a target product (none asks for something the shop does not sell).

## 3. Dev files

A request in a dev file is one JSON line:

```json
{"id": "dev-0042", "text": "I'm looking for black Pacevo running shoes size nine under four thousand please",
 "words": ["I'm", "looking", "for", "black", "Pacevo", "running", "shoes", "size", "nine", "under", "four", "thousand", "please"],
 "filters": {"category": "running shoes", "colour": "black", "size": "9", "brand": "Pacevo", "max_price": 4000},
 "target": "P0063", "earliest": 9, "tags": []}
```

`filters` is what the whole request asks for (`null` = not mentioned); `target` the one product that fits; `earliest` the word after which what has been said already pins the target down for good (used only for the "best possible" figure; the agent never sees it); `tags` say what is tricky (`correction`, `late_constraint`, `code_mixed` in the kit; our sets add more).

## 4. The test sets

There are **five test sets**: the kit's `dev.jsonl` and four sets written from scratch for this project. The agent never reads any of them; `scripts/`, the tests and the server do.

| Set | File | Requests | What it is |
|---|---|---|---|
| **dev** | `backend/dev.jsonl` | 300 | The organisers' public dev set |
| **dev_extra** | `backend/data/dev_extra.jsonl` | 150 | English, moderate difficulty |
| **dev_extra_brutal** | `backend/data/dev_extra_brutal.jsonl` | 150 | English, deliberately very hard |
| **dev_hinglish** | `backend/data/dev_hinglish.jsonl` | 150 | Hindi in Roman letters mixed with English, moderate |
| **dev_hinglish_brutal** | `backend/data/dev_hinglish_brutal.jsonl` | 150 | Hinglish, deliberately very hard |

**How the four new sets were made.** Each set was written by two **writers with no access to our code, our scores or any earlier test set**: they were given only the catalogue, the task description and the file format, in a folder of their own. Each wrote 75 requests (so 150 per set) **by hand**: the brief forbade templates and any code that assembles sentences, and required no two requests to share an opening or shape. Each writer covered half of the 16 categories (so every category appears in every set), no product more than twice, and every request must match **exactly one** product. The writer also labelled by hand the word after which the request is settled (`pinned_after`, which becomes `earliest`). The build script `scripts/build_blind.py` then **rejected any request that matched zero or several products**, had a bad label, or repeated an id: all 600 passed, none rejected. The writers' own files are in `backend/data/sources/`.

**What "brutal" means.** Every brutal request had to combine at least four of ten difficulties, and at least half had to combine six or more: two or more misspelt or phonetically spelt words; a rare or indirect name ("kicks", "gown", "wheatish", "teal"); numbers said in words or oddly ("fifteen hundred", "3,7oo"); one or two self-corrections; a negation ("not a t-shirt"); a long rambling opener or aside; distractor numbers (ages, dates, years); a roundabout price ("I will not pay a paisa more than..."); hesitations; and the key fact arriving last. The agent's own accuracy is the evidence that they are hard (section 6).

| Set | Mean words | Most common tags |
|---|---|---|
| dev | 13.3 | correction 55, late_constraint 50, code_mixed 25 |
| dev_extra | 11.8 | number_words 39, correction 21, price_ceiling 20, distractor_number 17, filler 14, long_opener 13 |
| dev_extra_brutal | 23.0 | typo 146, distractor_number 101, negation 52, long_opener 51, number_words 40, correction 36 |
| dev_hinglish | 10.9 | hindi_colour 66, hindi_numbers 60, code_mix 20, correction 20, distractor_number 15 |
| dev_hinglish_brutal | 19.8 | typo 106, distractor_number 86, hindi_numbers 81, long_opener 51, hindi_colour 44, negation 42 |

**Caveats to know before trusting a number:**

* **Some labels are the writer's judgement**: khaki or wheatish read as beige, slate as grey, charcoal as grey. The catalogue also has "tan", so a few "failures" are arguable.
* **162 products are the target of more than one set** (the writers worked independently, so this could not be prevented); the phrasings differ.
* The brutal sets' difficulty mix was **not counted by us per request**; two writers reported they had not verified the "four of ten" minimum for every request, and one reported 36 of 75 with six or more. The agent's low accuracy on them is the real evidence.
* **They are not wholly untouched.** After the first measurement we fixed one general gap the failures showed (a negation shortly before "more than", "above" or "over" now makes it a budget: "can't pay more than 2000", Hindi "se zyada nahi"). It changed `dev_extra` from 42.5 to 43.3 (accuracy 0.980 to 1.000) and `dev_extra_brutal` from 20.9 to 22.3, and nothing else. Nothing else was tuned on them.
* The kit's dev set influenced early choices (see [how-it-works.md](how-it-works.md)): the first synonyms, the correction-marker words, the synthetic generator's rates. It is **not** an unbiased estimate.

**The retired sets.** Five older test sets (`dev_extra` with 87 requests, `dev_blind` 200, `dev_brutal` 97, `dev_hn` 120, `dev_hb` 80) were used while the agent was built, so they were development sets, not blind sets. They are kept in `backend/data/archive/` with their scores (`BENCHMARKS.md`) only for comparison: 40.1, 45.7, 38.0, 40.4 and 36.9, against 43.3, 22.3 and others on the new ones. The old brutal sets were easier (accuracy 0.95 and 0.86) because we had studied them.

## 5. How the score is calculated

This is `evaluate.py`, the organisers' scorer, used unchanged. For **each request** it feeds the words one at a time. The agent may commit to a product at any word, and at the end gives a final answer.

| Part | Value |
|---|---|
| The final answer is the target product | **+0.4** |
| The first right commit, at word *k* of *n* | **+0.6 times (n minus k) / n** (the share of the request still to come) |
| Each commit to a product that is not the target | **minus 1.0** |
| Each search after the first (at most 10 counted) | **minus 0.02** |

The **score of a set** is 100 times the mean per-request score. Examples: a request answered right with no early commit scores 0.40 (so a perfect reader that never commits early scores exactly **40.0**); one committed right 2 words before the end of 10 scores 0.52; one wrong commit costs 1.0 and drops the request below zero. The scorer also reports:

| Figure | Meaning |
|---|---|
| **accuracy** | the share of requests whose final answer is the target |
| **wrong commits** | commits to a non-target, counted over all requests |
| **earliness** | the mean share of the request still to come at the first right commit, against the **best possible** (from `earliest`) |
| **searches per request** | all searches; "wasted" counts those beyond the first |
| **latency** | milliseconds per word (mean and 95th percentile) |
| **by tag** | the same figures per tag |
| **baseline** | the organisers' agent that waits for the whole request, for comparison |

The report also gives a **ceiling**: the score of a perfect early committer, which commits at the earliest word `earliest` on every request (49.8 on dev).

## 6. The latest benchmarks

From a fresh clone, `./run.sh evaluate` and `./run.sh report` (the committed `backend/outputs/report.md` and `results*.jsonl` are the same, byte for byte, apart from timing lines). The agent is `agent.py` (the hybrid). The baseline is the organisers' agent.

| Set | Requests | **Score** | Baseline score | Ceiling | Accuracy | Baseline accuracy | **Wrong early commits** | Earliness (best possible) | Searches per request |
|---|---|---|---|---|---|---|---|---|---|
| dev | 300 | **40.4** | 20.0 | 49.8 | 0.977 | 0.527 | **0** | 2.6% (16.3%) | 1.12 |
| dev_extra | 150 | **43.3** | 28.7 | 55.4 | 1.000 | 0.727 | **0** | 6.2% (25.6%) | 1.19 |
| dev_extra_brutal | 150 | **22.3** | 1.8 | 56.5 | 0.567 | 0.047 | **0** | 0.0% (27.6%) | 1.20 |
| dev_hinglish | 150 | **37.6** | 20.8 | 55.9 | 0.893 | 0.527 | **0** | 4.3% (26.5%) | 1.33 |
| dev_hinglish_brutal | 150 | **23.5** | 5.4 | 56.7 | 0.607 | 0.140 | **0** | 0.1% (27.8%) | 1.39 |

Zero wrong early commits in 900 requests. The two brutal sets score below the 40.0 floor because they have wrong final answers (accuracy 0.57 and 0.61), each costing the 0.4; they still score far above the baseline (1.8 and 5.4).

**By tag on the kit's dev set:** code_mixed 41.6 (25 requests), correction 40.6 (55), late_constraint 40.6 (50), plain 40.2 (177). Per-tag tables for every set are in `backend/outputs/report.md`.

**Cost and speed** (dev, this machine; they vary a little run to run):

| | |
|---|---|
| language-model calls per request | 0 |
| per-word latency, mean / median / 95th / 99th percentile / max | 0.176 / 0.164 / 0.326 / 0.585 / 0.876 ms |
| CPU per request (the whole request including searches) | 3.22 ms |
| cold start (fresh interpreter to a ready agent) | 165 ms |
| memory (process peak, everything loaded) | 58 MB |
| one million requests on one core | about 0.9 CPU-hours, no per-request API cost |
| size on disk: code / word list / risk model | 173 KB / 912 KB / 0.8 KB |
| dependencies | Python 3.14, standard library only |

(Latency rose from about 0.11 to 0.18 ms per word when every word began to also compute its plain-words notes.)

### The three agents

The three entry points differ only in how risk is judged: `agent.py` (hybrid: the rules while a value is fresh or just followed by a pause, the learned model once calm), `agent_heuristic.py` (rules only), `agent_learned.py` (learned model only). On the five sets, all three make **no wrong early commit**:

| Agent | dev | dev_extra | dev_extra_brutal | dev_hinglish | dev_hinglish_brutal |
|---|---|---|---|---|---|
| hybrid (submitted) | 40.4 | 43.3 | 22.3 | 37.6 | 23.5 |
| rules only | 40.6 | 47.3 | 22.3 | 38.2 | 23.6 |
| learned only | 41.0 | 44.1 | 22.3 | 38.1 | 23.6 |

On **12,000 fresh synthetic requests** (3 seeds of 4,000, outside-vocabulary rate 0.30; neither model was trained on them), where long-delayed corrections exist:

| Agent | Requests with a wrong early commit | Earliness | Mean score x100 |
|---|---|---|---|
| hybrid | 0.025% to 0.100% | 0.042 to 0.045 | 37.0 to 37.2 |
| rules only | 0.275% to 0.300% | 0.053 to 0.055 | 37.6 |
| learned only | 0.075% to 0.275% | 0.060 to 0.065 | 38.0 to 38.3 |

So **the hybrid is the most cautious, not the highest scoring.** It makes 2 to 8 times fewer wrong early commits than either alone, and pays for it in earliness. On the real sets the other two score equal or higher with no wrong commit; on the synthetic ones their extra earliness is worth more than the extra wrong commits it costs (one wrong commit is 1.0 on that request, about 0.3 points on a 300-request set). Which to submit is a judgement about risk; the submission uses the hybrid.

### Risk model: committed against retrained

| Set | Committed | Retrained | Wrong early commits (both) |
|---|---|---|---|
| dev | 40.41 | 40.40 | 0 |
| dev_extra | 43.33 | 43.95 | 0 |
| dev_extra_brutal | 22.27 | 22.27 | 0 |
| dev_hinglish | 37.65 | 37.62 | 0 |
| dev_hinglish_brutal | 23.55 | 23.55 | 0 |

On 6,000 fresh synthetic requests both made the same number of wrong early commits (3 and 1) with the same earliness. Retraining changes nothing that matters except `dev_extra` (+0.6); the committed model stays.

### Limit on wasted searches (stretch goal)

Measured when the stretch goal was added (the earlier test sets): with a limit of 0 the agent never searches early, so it never commits early (dev 38.9 against 40.4, 1.03 searches per request); a limit of 1 gave 40.3; 2 and above equalled no limit (1.11 searches per request). No limit ever caused a wrong early commit.

## 7. How the numbers were checked

Checked again on the fresh clone for this page:

* **Reproducible:** `./run.sh report` regenerates all five `results*.jsonl` files **byte for byte**; retraining the risk model twice gives identical files.
* **Kit files untouched:** `catalogue.csv`, `search.py`, `dev.jsonl`, `evaluate.py` and `backend/README.md` equal the first commit that has them.
* **Standard library only:** `python3 -S` (no installed packages at all) runs the agent on the dev set (first 60 requests: 40.4, 0 wrong commits); importing it loads no third-party module.
* **All 616 tests pass** (about 70 seconds).
* **The server and page:** 27 checks against the running app (every endpoint family, CORS, the five sets, scored replays, a live WebSocket run, the catalogue search, uploading two files and scoring them, the search limit, the real speech model with 11 seconds of silence), and 21 checks of the real page in a DOM simulator.

Checked at an earlier stage and **not repeated** since the final reader changes, so treat as historical: an independent re-implementation of the scoring formula reproduced every per-request score; during 387 requests the package never read dev files and never imported the kit's search except through the counted tool; the final answer did not change under uppercasing, lowercasing or adding "please thanks"; no lookahead (every proper prefix replayed in a fresh run matched the full run); 3,000 random word-soup requests and hostile input (Devanagari, emoji, control characters, a 20,000-letter word, a 400-digit number) caused no error.

**Not tested** on the machine used: real spoken audio, the browser microphone path, Chrome's built-in recogniser, the file picker in a real browser (the API behind it is tested), and the visual layout.

## 8. The tests

`./run.sh test` runs all 616 tests (`backend/tests/`, plain `unittest`; the tests that need the optional server packages skip without them; one that needs the real speech model skips until it is installed).

| File | Tests | What it checks |
|---|---|---|
| `test_tokens.py` | 20 | normalisation, pause flags, glued cues, the English word list |
| `test_numbers.py` | 24 | digits, "k" forms, English and Hindi number words, completeness, the number word file |
| `test_lexicon.py` | 42 | the vocabulary, plurals and variants, spoken sizes by rule, WordNet and Wikidata words, the grammar classes, floors on the kit's dev set |
| `test_hinglish.py` | 34 | the romanisation key rules; Hinglish read through English meanings |
| `test_spelling.py` | 29 | edit costs, the keyboard table, corrections and the guards that leave real words alone, brand mode |
| `test_slots.py` | 50 | what each word becomes: phrases, sizes, prices, cues, negation, growing numbers |
| `test_state.py` | 66 | beliefs, revisions, corrections, restatements, pending numbers and cues, cancelling and excluding |
| `test_unknown.py` | 36 | unknown brands, sizes and colours; Hindi words that are not brands; no false flags on clean requests |
| `test_policy.py` | 35 | break-even, the rules-only risk, search filters, the gates, the commit step |
| `test_risk.py` | 19 | the risk features, the learned model, the hybrid |
| `test_training.py` | 17 | the synthetic generator, labelling, the fit, the policy simulation |
| `test_agent.py` | 17 | the agent's flow, relaxing filters, the organisers' scorer on dev, `ask.py` |
| `test_scenarios.py` | 25 | whole requests: phrasings, corrections, holding back, guessed words |
| `test_edge_cases.py` | 14 | hostile input, very long requests, misuse of the agent protocol |
| `test_explain.py` | 11 | the per-word notes, what the answer gave up, the full trace |
| `test_search_limit.py` | 7 | the wasted-search limit |
| `test_report.py` | 5 | the report generator |
| `test_learned.py` | 9 | the optional learned lexicon |
| `test_listen.py` | 31 | the word stream, silence rules, brand names by sound, the terminal flow, the real model |
| `test_server_service.py` | 38 | runs, replays, results equal the committed ones, upload, catalogue search |
| `test_server_http.py` | 43 | every endpoint over real sockets, the WebSocket, voice, upload, API key, CORS, static files |
| `test_server_contract.py` | 19 | `docs/stream-contract.md` against the running system, and the typed models |
| `test_server_client.py` | 7 | the client script in every mode |
| `test_server_cli.py` | 7 | starting the server as a process, its options and refusals |
| `test_frontend.py` | 11 | the page against the API and the HTML, no external addresses, the shared dialog style, `stableWords` run in Node |

Several tests that read the kit's dev set are **floors at the measured values** (for example, at most 55 gold values not found and 37 plain requests read wrong), so any loss fails the suite: the reader does not pretend to know the words only dev uses.
