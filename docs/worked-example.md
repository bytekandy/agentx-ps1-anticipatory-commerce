# A worked example: how a spoken request becomes a product

This page follows **one real request, word by word**, through every stage of the agent, and says at each step which file does the work and why. Every number below was printed by the real code; you can reproduce all of it (section 9).

The request mixes everything that makes real requests hard: Hinglish, English, a typo, punctuation, a spoken correction, and a budget said in Hindi number words.

> **hi, mere liye Loomsy ki safed shrt chahiye, size XL... nahi nahi, M mein, do hazaar tak please**

Roughly: "hi, for me, a *Loomsy* *white* *shirt* please, size XL... no no, M, up to two thousand, please."

The shop has exactly one product that fits what the shopper means: **P0353, Loomsy Mandarin Collar Shirt, White, size M, Rs. 1,599**. The challenge is to find it from the words alone, and, if possible, to say so *before the request ends*, but never to name a wrong product early (a wrong early commit costs 1.0 point; a right answer is worth 0.4 and each word saved early adds a little).

Part A traces this request. Part B traces a short, clean request that *does* commit early, because it shows the commit decision, which Part A never reaches. Section 7 changes this request in three small ways and measures what happens.

## 1. The big picture

Words arrive one at a time. After each word the agent does this, and never looks at a word that has not been spoken yet:

```
word -> 1 tokens -> 2 correction -> 3 reading -> 4 state -> 5 policy -> wait, or commit
                                                                         |
end of the request ------------------------------------------------ 6 finish -> the answer
```

| Stage | Question it answers | Main files |
|---|---|---|
| 0. Arrival | Who hands the agent a word? | `evaluate.py` (the organisers' scorer) or the page or `ask.py`; `backend/agent.py`; `anticipatory/agent.py` |
| 1. Tokens | What is this word, cleaned up? | `anticipatory/tokens.py` |
| 2. Correction | Is it a typo, a Hindi word, a possessive? Rewrite it. | `anticipatory/correction.py`, `spelling.py`, data `hinglish_dictionary.tsv`, `keyboard_distance.tsv` |
| 3. Reading | Which filter does it fill (category, colour, size, brand, budget), and how sure are we? | `anticipatory/slots.py`, `lexicon.py`, `numbers.py`, `sizes.py`, `grammar.py`, data `catalogue.csv`, `generated_lexicon.json`, `wikidata_lexicon.json`, `number_words.tsv` |
| 4. State | What does the shopper want *now*, after corrections? Is it settled? | `anticipatory/state.py`, `unknown.py` |
| 5. Policy | Is it safe to name a product now? | `anticipatory/policy.py`, `risk.py`, `config.py`, data `risk_model.json` |
| 6. Finish | The request is over: read it all again, check with one search, answer. | `anticipatory/agent.py` |
| Explaining | What did the agent make of each word, in plain words? | `anticipatory/explain.py` |

The agent finds products only through a counted search tool (the kit's `search.py`), because the competition counts searches.

## 2. Part A, step by step

The 18 words are numbered; the numbers are used throughout.

| # | Word | # | Word | # | Word |
|---|---|---|---|---|---|
| 1 | hi, | 7 | shrt | 13 | M |
| 2 | mere | 8 | chahiye, | 14 | mein, |
| 3 | liye | 9 | size | 15 | do |
| 4 | Loomsy | 10 | XL... | 16 | hazaar |
| 5 | ki | 11 | nahi | 17 | tak |
| 6 | safed | 12 | nahi, | 18 | please |

### Stage 1. Tokens (`tokens.py`)

`make_tokens` turns the word exactly as it arrived into a *token*: the raw word, a cleaned form used for matching, and a flag saying whether the word ended with a pause.

| Raw | Token text | Pause flag | What happened |
|---|---|---|---|
| `hi,` | `hi` | yes | comma removed, but remembered as a pause |
| `Loomsy` | `loomsy` | no | lower-cased |
| `XL...` | `xl` | yes | the ellipsis is a pause |
| `chahiye,` `mein,` `nahi,` | `chahiye` `mein` `nahi` | yes | commas become pauses |

The pause flag matters later: a pause often comes right before a correction or an afterthought, and the policy is extra careful right after one. Glued forms are also split here ("size9" becomes "size", "9"; "under1000" becomes "under", "1000"); this request has none.

### Stage 2. Correction (`correction.py`)

Before anything is read, the tokens pass through four small steps, in order. Each takes tokens and returns tokens; none knows what a colour is.

| Step | What it does | In this request |
|---|---|---|
| `drop_possessives` | "Pacevo's" becomes "Pacevo" | nothing to do |
| `gloss_hindi` | a romanised Hindi word is replaced by its English meaning | **word 6, `safed` becomes `white`** |
| `correct_typos` | noisy-channel spelling correction of words that name products (`spelling.py`) | **word 7, `shrt` becomes `shirt`** |
| `correct_misspelt_brands` | a capitalised, unexplained word near a brand name | nothing to do |

**`safed` becomes `white`.** The dictionary `anticipatory/data/hinglish_dictionary.tsv` (built from Dakshina, MUSE and Wiktionary by `scripts/build_hinglish_dictionary.py`) lists the English meanings of "safed", most common first: *white, fair, clean, blank*. The reader takes the first meaning that the English side can use. Only "white" is a word the shop's English reader can use (the other three name nothing it sells), so it is chosen. A translation is marked **firm** (confidence 0.80) only when exactly one of the word's meanings is usable and that meaning is a colour or a number word; otherwise it is plain `translated` (0.70). A category word is never firm, because category words are the ones that double as verbs and nouns, and a firm translation is the only kind that may trigger an early commit. Nothing in the code knows that "safed" is a colour; the *English reader* does the rest.

Other Hindi words here (`mere`, `liye`, `ki`, `chahiye`, `mein`) have dictionary meanings ("my", "of"...), but none of those meanings names anything the shop sells, so they are left alone. They simply fill no filter.

**`shrt` becomes `shirt`.** `spelling.py` asks: of all the words the shop uses, which one most probably produced what was typed? A word's *prior* is how often the shop uses it; the *channel* is how likely that slip is. "shrt" to "shirt" is one missing letter, cost 1.0 (`edit_cost`), the first letter matches, "shirt" is common in the catalogue, and "shrt" is not itself a real English word, so there is no reason to leave it alone. The cost of a slip depends on the keyboard (`keyboard_distance.tsv`, a 26 by 26 table): a neighbouring key is a cheap mistake, a far key is as expensive as any wrong letter. A corrected word is **a guess**: its reading gets confidence 0.60 (`confidence_fuzzy`) and is marked "fuzzy". Remember this: it is why the agent never commits early in this request.

### Stage 3. Reading (`slots.py` and the files it calls)

`read_words` scans the corrected tokens left to right and produces **mentions**: a slot (category, colour, size, brand, max_price or min_price), a value, how it was found (`kind`), why (`via`), how sure (`confidence`), and whether a number may still grow (`complete`).

How a word becomes a mention:

* **Words that name things** go to `lexicon.py`, which knows the shop's own words from `catalogue.csv` (categories, colours, brands, sizes) and public synonyms from WordNet and Wikidata (`generated_lexicon.json`, `wikidata_lexicon.json`). An exact catalogue word has confidence 0.95; a plural or hyphen variant 0.90; a synonym 0.85; a spelling-corrected word 0.60; a translated one 0.70 or 0.80.
* **Numbers** go to `numbers.py`, which reads digits ("3000", "1.5k") and number words in English and Hindi from `number_words.tsv`.
* **Cue words**, the small closed classes of words that tell what a number *is*, are in `grammar.py`: "size" and "uk" mark a size, "under", "tak" and "se kam" mark a ceiling, "above" a floor, "oops" and "nahi" announce a correction.

What each word produced (positions are token numbers, counting from 0):

| # | Word | Mention found | How |
|---|---|---|---|
| 4 | Loomsy | brand = Loomsy | exact catalogue word, 0.95 |
| 6 | safed | colour = white | translated, firm, 0.80 |
| 7 | shrt | category = shirts | spelling guess ("fuzzy"), 0.60 |
| 9 | size | (nothing yet) | a **size cue**: the agent now knows a size is coming |
| 10 | XL... | size = XL | exact, right after the cue ("size-cue"), 0.97 |
| 13 | M | size = M | exact, 0.95 (this one will replace XL; see Stage 4) |
| 15 | do | (nothing) | "do" is the number 2 in Hindi, but a lone 2 is neither a price nor a shoe size here |
| 16 | hazaar | max_price = 2000 | "do hazaar" read as number words, but only a bare number so far (0.65) and **may still grow**: "do hazaar paanch sau" is 2500 |
| 17 | tak | max_price = 2000 | now a **ceiling cue after the number** ("tak" means "up to"): 0.90 and complete |

Two details worth seeing. First, at word 16 the agent does not trust a number that might still grow: it marks it "pending" and refuses to act on it, and the next word either closes it or extends it. Second, `tak` does not mean anything on its own; the reader gives it meaning by what it sits next to.

### Stage 4. State (`state.py`, `unknown.py`)

`build_snapshot` folds all mentions into one **belief per slot**, applies corrections, and reports whether the reading is settled. After every word the snapshot has:

* the **filters** read so far;
* a **confidence**: the weakest slot's confidence, **halved while unsettled**;
* **settled**: false while a correction is on its way, a number may still grow, or a cue is waiting for its number;
* a list of **guessed** values (a typo fix, a translation that is not firm, a bare number) that may serve the final answer but never an early commit;
* **unresolved** items: things the shopper asked for that nothing in the shop answers to (an unknown brand), found by `unknown.py`.

Following the request through:

| # | Word | Filters after the word | Sure | Settled? | Why |
|---|---|---|---|---|---|
| 4 | Loomsy | brand | 0.95 | yes | |
| 6 | safed | brand, colour white | 0.80 | yes | the weakest slot is the translated colour |
| 7 | shrt | + category shirts | 0.60 | yes | the weakest is now the typo guess; **guessed: category** |
| 9 | size | same | **0.30** | **no** | a size cue is waiting for its number: 0.60 halved |
| 10 | XL... | + size XL | 0.60 | yes | the cue met its number |
| 11 | nahi | same | **0.30** | **no** | "nahi" is a **correction marker** (in `grammar.py`); the agent waits for the replacement |
| 12 | nahi, | same | 0.30 | no | a second marker: still waiting |
| 13 | M | size becomes **M** | 0.60 | yes | the replacement arrived |
| 16 | hazaar | same, budget still pending | 0.30 | no | a number that may still grow |
| 17 | tak | + max_price 2000 | 0.60 | yes | the number is complete |

**The correction.** `find_markers` spots "nahi" and "nahi," (the words are in `CORRECTION_MARKER_WORDS`; "oops", "sorry", "no wait", "matlab" and "make that" are there too). A marker raises `correction_pending`, which makes the snapshot unsettled until a replacement value turns up within a few words (`correction_window`, 6). At word 13 the size M arrives after the marker, so M **replaces** XL and the belief records it: `size = M`, revised once, marked, earlier value XL. Without a marker, a second size would also win but be trusted less (0.60), because the shopper might have meant both. The word after a marker is treated as the answer, which is how "black, no wait, white" ends on white.

### Stage 5. Policy (`policy.py`, `risk.py`)

After each word, `CommitPolicy.step` decides: **wait** or **commit**. It has four gates, then a risk test, then a search. In order:

1. **Gates** (`blocked_reason`): a category must be known; a category sold in sizes needs its size; the reading must be settled; and no value may be a guess. The reasons the agent printed for this request:

| Words | Reason it waited |
|---|---|
| 1 to 6 | `category not known` |
| 7, 8, 10, 13 to 15, 17, 18 | `guessed, so no early commit: category: shirts` (the typo) |
| 9, 11, 12, 16 | `unsettled: correction pending, number still growing or a cue awaiting its number` |

2. **The risk test** (`risk.py`): only if every gate is open does the agent ask how likely a commit now would be wrong. **This request never gets that far.** The typo on word 7 made the category a guess, and a guess never commits early, so the risk was never even computed. See Part B for what that test looks like.

3. **The search**: only when the risk is under the break-even level does the agent spend a (counted) search.

This is deliberate. A wrong early commit costs a whole point, much more than a right early commit earns, so the agent is built to prefer being late to being wrong. On the five test sets it made **0 wrong early commits** in 900 requests.

### Stage 6. Finish (`agent.py`)

When the request ends, `finish()` does what it could not do word by word:

1. **Read the whole request again** with "nothing more can follow" set, so numbers waiting for a next word are settled and pending states close.
2. Build the search filters from the settled beliefs: `category shirts, colour white, size M, brand Loomsy, max_price 2000`.
3. **One search** with those filters. It returns exactly one product: **P0353, Loomsy Mandarin Collar Shirt, White, M, Rs. 1,599** (under 2,000). That is the answer.
4. If the search had found nothing, the agent would drop one filter at a time, **the least sure first**, and say which one it gave up (the answer card shows "not matched").

### The score

`evaluate.py` scores each request as: **0.4 for the right final answer**, plus **0.6 times the share of the request still to come when the right product was committed**, minus **1.0 for each wrong early commit**, minus **0.02 for each wasted search**.

This request: right answer (0.4), no early commit (0 words early), one search (none wasted): **0.40**.

### What you see on screen

`./run.sh ask "hi, mere liye Loomsy ki safed shrt chahiye, size XL... nahi nahi, M mein, do hazaar tak please"` prints one line per word, with a tag saying what the agent made of it, then what it knows so far and, if waiting, why. The tags come from `explain.py` and appear in the web page too:

```
safed          translated      'safed' means 'white': colour = white
               so far: colour=white, brand=Loomsy  (sure 0.80)
shrt           corrected       'shrt' read as 'shirt': category = shirts (a guess, so no early commit)
               so far: category=shirts, colour=white, brand=Loomsy  (sure 0.60)
size           cue             tells what the next number is
               so far: ...  (sure 0.30)  [holding back: a cue was heard and its value has not come]
XL...          understood      size = XL
nahi           correction cue  the next value replaces the last one
               so far: ...  (sure 0.30)  [holding back: a correction is on its way]
M              understood      size = M
hazaar         understood      part of the same phrase
               so far: ...  (sure 0.30)  [holding back: a number that may still grow (max_price)]
tak            cue             tells what the next number is
               so far: category=shirts, colour=white, size=M, brand=Loomsy, max_price=2000  (sure 0.60)
...
No early commit (the agent waited until the end).
Final answer: Loomsy Mandarin Collar Shirt, White (P0353, Loomsy, white, size M, Rs. 1599)
```

Each tagged line shows the reading **at the moment that word arrived**. The word `do` is tagged "ignored" because a lone "do" fills nothing; `hazaar` completes the phrase. The summary at the end is the final reading.

## 3. Part B: a clean request, and the commit decision

> **beige Loomsy sneakers size 10 under 3000 please do hurry**

No typos, no translation, no correction: nothing is a guess, so the policy can reach the risk test.

| # | Word | Reading | Policy |
|---|---|---|---|
| 1 | beige | colour = beige | wait: category not known |
| 2 | Loomsy | + brand | wait: category not known |
| 3 | sneakers | + category | wait: **size not known** (sneakers are sold in sizes) |
| 4 | size | a size cue | wait: unsettled, a cue is waiting |
| 5 | 10 | + size 10 | all gates open, **risk 0.52 above break-even 0.04: wait** |
| 6 | under | a ceiling cue | wait: unsettled |
| 7 | 3000 | + max_price 3000 | **risk 0.52 above break-even 0.04: wait** |
| 8 | please | nothing new | **risk 0.0203, search made, 1 product matches: COMMIT P0081** |
| 9 | do | | already committed |
| 10 | hurry | | already committed |

**Why wait at words 5 and 7.** The gates are open but the shopper has *just* said the size and the budget. `HybridRisk` uses the hand-written **rules** while a value is fresh or has just been followed by a pause (a fresh value is when corrections strike: "size 10... no, 9"), and these rules say the risk is 0.52. That is far above the **break-even risk**, about **0.039**: committing one word earlier is worth only about 0.6 times 1/13 of a point, while a wrong commit costs 1.0 and forfeits that gain, so a commit must be wrong less than about 4 percent of the time to pay off (`break_even_risk` in `policy.py`, constants in `config.py`).

**Why commit at word 8.** One calm word has passed after the last value. The state is quiet, so `HybridRisk` hands over to the **learned model** (`risk_model.json`: a logistic regression with 22 weights, trained on synthetic requests by `scripts/train_risk.py`, then multiplied by a safety factor of 2.5). It says 0.0203, below 0.039. Only now does the policy spend a search: the counted search with all five filters returns **one** product, P0081, and the agent commits. Two words follow ("do", "hurry"); the agent says nothing more.

**The score:** right answer (0.4) plus 0.6 times the 2 words still to come out of 10 (0.12): **0.52**, with one search and none wasted.

## 4. Where the numbers come from

| Number | Value | Defined in |
|---|---|---|
| exact catalogue word / variant / synonym | 0.95 / 0.90 / 0.85 | `config.py`, `VocabConfig` |
| spelling-corrected word | 0.60 | `confidence_fuzzy` |
| translated Hindi word, plain / firm | 0.70 / 0.80 | `confidence_translated`, `confidence_translated_firm` |
| a size right after "size" | 0.97 | `config.py`, `SlotsConfig.confidence_size_cued` (a size after its cue "9 UK" is 0.90; a lone number with no clue is 0.45) |
| confidence while unsettled | halved | `StateConfig.unsettled_factor` |
| how long a correction may take to arrive | 6 words | `StateConfig.correction_window` |
| break-even risk, one word saved | 0.0387 | `policy.break_even_risk` |
| learned model's safety factor | 2.5 | `risk_model.json` (set by `train_risk.py`) |

## 5. What each file contributed, in the order the request met them

| File | Its part in this example |
|---|---|
| `evaluate.py` / `ask.py` / the page | handed over the words one at a time |
| `backend/agent.py` | the adapter that turns the kit's `tools` into the agent's search port |
| `anticipatory/agent.py` | the loop: tokens, correction, reading, state, policy, trace; and `finish()` |
| `tokens.py` | cleaned "hi," into "hi" with a pause flag, "XL..." into "xl" with a pause |
| `correction.py` | `safed` to `white`; `shrt` to `shirt` |
| `hinglish_dictionary.tsv` | what "safed" means |
| `spelling.py`, `keyboard_distance.tsv` | that "shrt" is probably "shirt" |
| `lexicon.py`, `catalogue.csv`, `generated_lexicon.json`, `wikidata_lexicon.json` | that "Loomsy" is a brand, "white" a colour, "shirt" a category |
| `numbers.py`, `number_words.tsv` | "do hazaar" is 2000 and may still grow |
| `grammar.py` | what "size", "tak" and "nahi" mean (`sizes.py`, which reads spoken sizes such as "extra large", was not needed here: "XL" and "M" are catalogue words) |
| `slots.py` | turned all of that into mentions with confidences |
| `state.py` | merged mentions into beliefs; M replaced XL; settled or not |
| `unknown.py` | checked that nothing asked for was missing from the shop |
| `policy.py`, `risk.py`, `risk_model.json`, `config.py` | the gates, the risk, the break-even, the search |
| `explain.py` | the plain-words notes on every word |
| `search.py` (the kit's) | the one counted search that found P0353 |

## 6. Why it is built this way

* **One word at a time, no peeking.** The agent is causal by design: nothing it decides can depend on a word not yet spoken. Tests check that what it has read at word t is still true at the end.
* **Guesses are used, but never trusted early.** A typo fix, a translated word or a bare number can serve the final answer, where a search can confirm it, but cannot trigger an early commit.
* **Waiting is cheap, being wrong is not.** The asymmetry of the score drives everything: it is the reason for the gates, the fresh-value caution, the break-even test and the safety factor.
* **No hand-written word lists for meaning.** What words mean comes from the catalogue, public sources (WordNet, Wikidata, Dakshina, MUSE, Wiktionary) and rules. The small fixed lists left are the little grammar words in `grammar.py`.
* **It explains itself.** Every word gets a verdict and a reason; the same notes appear in the terminal and the page.

## 7. Change the request, change the outcome

Each row is the Part A request with one small change, measured with the official scorer. The right answer (P0353) is found every time.

| Request | Early commit | Searches | Score | Why |
|---|---|---|---|---|
| **Part A** as written (typo and correction) | none | 1 | **0.40** | the typo makes the category a guess for the whole request |
| `shrt` fixed to `shirt` | **after word 15 of 18** | 2 | **0.48** | nothing is guessed (`safed` is a *firm* translation, which may commit); once M has replaced XL and a calm word has passed, one white Loomsy shirt in M is the only match, **before the budget is even said**. A second search at the end re-checks it once the budget has arrived (0.5 minus 0.02 for that extra search) |
| `shrt` kept, no correction (`size M`) | none | 1 | **0.40** | the typo still blocks the early commit |
| a different request with an unknown brand: `beige Zorgo sneakers size ten under three thousand` | none | 1 | (no right answer exists: the shop has no Zorgo) | "Zorgo" is flagged "not in the shop"; nothing commits early, and the answer says what it left out |

## 8. What the agent does *not* do

* It does not call a language model or any online service; it is standard-library Python and uses about 3 milliseconds of CPU per request (measured on the final test).
* It does not remember anything between requests, except words taught through "This is what I wanted" (the optional learned lexicon).
* It does not read ahead: the answer to a request depends only on the words up to that moment.

## 9. Reproduce this yourself

```
./run.sh trace "hi, mere liye Loomsy ki safed shrt chahiye, size XL... nahi nahi, M mein, do hazaar tak please"
./run.sh trace "beige Loomsy sneakers size 10 under 3000 please do hurry"
./run.sh ask   "hi, mere liye Loomsy ki safed shrt chahiye, size XL... nahi nahi, M mein, do hazaar tak please"
```

`trace` prints, for every word, the tokens, the corrections, every mention with its confidence, the state, the policy decision and the plain-words notes (`backend/scripts/trace_request.py`). `ask` prints the short version. In the web page, type or say the same request and watch the **notes list** under the agent's slots. To score it with the official scorer, replay the same words with a `target`; an example is in [run-it.md](run-it.md#6-score-a-test-file-for-example-the-organisers-one).

How the whole system is built, file by file, is in [how-it-works.md](how-it-works.md).
