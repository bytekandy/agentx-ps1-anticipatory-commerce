# How it works: the approach, problem by problem

This page explains how the agent is built and why. It is organised by **problem**: each section says what is hard, what idea we used, which file does it, which data it uses, and what we measured or tried and dropped. One request followed step by step through all of it is in [worked-example.md](worked-example.md). Where every dataset comes from, and the test sets and scores, is in [data-and-benchmarks.md](data-and-benchmarks.md). How to run everything is in [run-it.md](run-it.md).

## 1. The task, and the one idea behind everything

A shopper says a request one word at a time ("beige Loomsy sneakers size ten under four thousand rupees please"). A catalogue of 1,074 products is behind it. The agent receives the words **as they come**, may **commit to a product before the request ends**, and is scored by the organisers' `evaluate.py`:

| Event | Score |
|---|---|
| The final answer is the right product | +0.4 |
| Each early commit to the right product | + 0.6 times the share of the request still to come |
| Each early commit to a **wrong** product | **minus 1.0** |
| Each search after the first one | minus 0.02 |

Reading every request correctly and never committing early scores exactly 40.0. Early commits can add about 10 points at the very most; one wrong commit takes back a whole point. **So the agent is built around one asymmetry: being late is cheap, being wrong is expensive.** Every design choice below follows from it. The agent is also never allowed to look ahead: what it does after word *t* depends only on words 1 to *t*.

The agent is **standard-library Python only** (no model, no network, no packages). The optional web page, the server, and speech use extra packages; the agent does not.

### The shape of the agent

```
words ->  tokens  ->  correction  ->  reading  ->  state  ->  policy  ->  wait or commit
          tokens.py   correction.py   slots.py     state.py    policy.py   (and a trace record)
                      spelling.py     lexicon.py   unknown.py  risk.py
                                      numbers.py
                                      sizes.py
                                      grammar.py
end of request -> finish(): read it all again, one search, the answer       (agent.py)
```

Each stage is a plain function of the words so far; no stage keeps hidden memory. `FilterState` and `CommitPolicy` hold the small amount of per-request memory. Three entry points exist for the organisers' harness, differing only in how risk is judged: `agent.py` (hybrid, the submission), `agent_heuristic.py` (rules only) and `agent_learned.py` (learned model only).

## 2. The principles that shaped it

| Principle | What it means in the code |
|---|---|
| **Never commit on a guess** | Every reading carries a *kind* and a confidence. A spelling fix, a translation, a WordNet synonym, a bare number, a guessed category are all "guesses": they may give the right *final* answer (a search can confirm it) but can never trigger an *early* commit. |
| **Unsure means unsettled** | While a correction may be coming, a number may still grow, or a cue is waiting for its number, the state is "unsettled" and the agent waits. |
| **Say what you did not understand** | A brand, size or colour the shop cannot answer to is flagged, never silently ignored (`unknown.py`). |
| **Meaning comes from data and rules, not from word lists we typed** | What words mean comes from the catalogue, public sources (WordNet, Wikidata, Dakshina, MUSE, Wiktionary) and rules. The only hand-written words left are the small closed classes of grammar words in `grammar.py`. The reader does not pretend to know words only our test sets used. |
| **Explain yourself** | Every word gets a verdict and a reason (`explain.py`), shown in the terminal and on the page. |
| **Measure, and keep the negative results** | Section 15 lists what we tried and dropped, with numbers. |

## 3. Problem: what is this word? (`tokens.py`)

**The problem.** Words arrive exactly as typed or spoken: "UK.", "Rs.1,500,", "XL...", "size9", "navy,blue", "it's".

**The idea.** `make_tokens` turns each raw word into one or more **tokens**: the raw text, a cleaned form for matching (lower case, edge punctuation removed, "Rs.1,500" reduced to "1500", "1500/-" to "1500", "3.5K" to "3.5k"), and a **pause flag** if the word ended with a comma, full stop, ellipsis or similar. A size or price cue glued to its number ("size9", "uk10", "under1000") is split into two tokens. The cue words are taken from `grammar.py`, so there is one list of them.

**Why the pause flag.** A pause is often where a correction or an afterthought begins, so the policy treats a value that was just followed by a pause as risky (section 11).

`tokens.py` also loads the English word-frequency list used to tell real words from typos and names ([data: English word frequencies](data-and-benchmarks.md#english-word-frequencies)).

## 4. Problem: what do the shop's words mean? (`lexicon.py`)

**The problem.** The shopper says "sneakers", "sneaker", "slides", "navy blue", "extra large". The agent must map them to the catalogue's own values: category `sneakers`, colour `navy`, size `XL`.

**The idea.** `Lexicon` is built from four sources, each with its own confidence ([config.py](../backend/anticipatory/config.py), `VocabConfig`):

| Source | Example | Confidence | Kind |
|---|---|---|---|
| Exact catalogue value | "sneakers", "Loomsy", "navy" | 0.95 | exact |
| A variant made by rule: plural or singular, hyphens, spacing | "sneaker", "t shirt", "bagpack" | 0.90 | variant |
| Another name from WordNet or Wikidata | "rucksack" for backpacks, "crimson" for red | 0.75 (a guess) | generated |
| Spoken letter sizes, by rule | "extra large", "2xl" | 0.85 | synonym |

Matching is on whole tokens, never substrings, and the **longest phrase wins** ("navy blue" over "navy"). Words that two sources give to different values are dropped (`Lexicon.conflicts` must stay empty; a test enforces it). A multi-word phrase survives a comma inside it ("navy, blue" is still navy blue) but two separate values are not merged by a comma.

**Synonyms from public sources, not from memory** ([WordNet](data-and-benchmarks.md#wordnet), [Wikidata](data-and-benchmarks.md#wikidata)). An early version had about 110 hand-typed synonyms, half of them read off the dev set, so the agent looked better on dev than it deserved. We removed all of them. Now:

* `scripts/build_wordnet_lexicon.py` maps each of the 16 categories and 16 colours to a named WordNet meaning and collects its synonyms, with rules: the word's commonest meaning must be ours, a word claimed by two values is dropped, no catalogue colour word inside a category word, no "-ness" nouns, and a short `NOT_SOLD` list (sari, caftan, dirndl) so something the shop does not sell stays unknown. It also derives **shade phrases** from WordNet's own definitions: navy is "a dark shade of blue", so "dark blue" means navy; pink is "a light shade of red"; a phrase two colours claim ("light brown": tan and beige) is dropped. Output: `generated_lexicon.json`.
* `scripts/build_wikidata_lexicon.py` asks Wikidata (CC0) for the labels of the same 16 product types, filtered so a label is dropped if it contains a cue word ("waist" would have turned jeans into shirts) or already reads as a catalogue value. Output: `wikidata_lexicon.json`.
* **Spoken sizes by rule** (`sizes.py`): a size is a base (small, medium, large) with a number of X in front; the X can be said as a letter, as "extra", as several, as a count ("2xl"), or doubled ("double xl"). `read_size` counts the X; the catalogue has XS to XXL, so "4xl" is a size the shop does not sell and is flagged.
* **One rule from the catalogue itself** (`Lexicon._qualified_category`): a word of a multi-word category name ("running" in "running shoes"), used by one category only, before a word reading as another category with the same sizes ("sneakers") means the first category: "running sneakers" is running shoes; "track sneakers" is not track pants, which are sized in letters.

**What we do not know stays unknown.** A word no source knows ("kicks", "floaters", "tee") is not read. The agent waits and answers at the end; `unknown.py` may flag it. We measured the cost honestly: dropping the last 25 hand-typed words cost 4 points on dev at first (42.6 to 38.6, and 17 wrong answers instead of none); the catalogue-derived rule above won back part of it. See section 15.

## 5. Problem: numbers that may still grow (`numbers.py`)

**The problem.** "eight" may be a shoe size or the start of "eight hundred"; "9" may be a size or the start of "9 hundred"; price phrases run up to four words ("four thousand five hundred").

**The idea.** `read_number(tokens, start)` answers: does a number begin here, what is its value, how many tokens does it use, and is it **complete**? It reads digits (with Indian grouping "1,00,000"), "k" forms ("1.5k", "1.5 k"), and number words in English and Hindi, composed by a small grammar of atoms (unit, teen, tens, half, hundred, thousand). A reading is `complete` only when the next word, or a pause, proves it cannot grow. Until then the state is "a number may still grow" and the agent waits.

**Data.** The words are in `anticipatory/data/number_words.tsv` ([data: number words](data-and-benchmarks.md#number-words)), built by `scripts/build_number_words.py`: English units, teens and tens (the rule joins them: "forty five", "forty-five"); Hinglish 1 to 100 in full, because Hindi 11 to 99 are irregular, each its own word; the multipliers (hundred, sau, thousand, hazaar); the halves "dedh" (1.5) and "dhai" (2.5); and "saadhe" (add a half). Further Roman spellings from the Dakshina dataset are kept only when within one edit, or one romanisation key, of the canonical word ("dus" for "das": yes; "chai", which is tea: no).

## 6. Problem: what *is* a number? (`grammar.py`, `slots.py`)

**The problem.** "2000" may be a budget, a size, a year, or a count. "under 1500", "1500 tak" (Hindi for "up to"), "Rs. 1500", "above 2000", "size 9", "32 waist" all say different things.

**The idea.** `grammar.py` holds the **closed classes of little words** that decide what a number means, each named for what it does and documented. Examples: `PRICE_CEILING_CUES` ("under", "below", "within", "max", "not more than", "budget", "tak", "se kam", "rs"...), `PRICE_FLOOR_CUES` ("above", "over", "at least", "more than"), `SIZE_CUES` ("size", "uk", "waist", "number"), `UNITS_THAT_ARE_NOT_SIZES` ("year", "pairs", "10th", "kg"), `CORRECTION_MARKER_WORDS` ("oops", "sorry", "no", "nahi", "matlab", "actually"), `AFTERTHOUGHT_WORDS` ("and", "also", "aur"), `FILTER_NAME_WORDS`. These sets are small, nothing public lists them for this task, so they are the one place where we write words down. Every other module imports them from here, so there is one list of each.

`slots.py` (`read_words`) is a **pure function of the words so far**: it produces *mentions* ("tokens i to j mean slot S has value V, with this confidence, found this way"). It uses the lexicon for phrases, `numbers.py` for numbers and the cue words for meaning:

* a number **after a price cue** is a budget ("under 3000": `price-cue`, 0.95; "3000 tak": `price-after`, 0.90); after a size cue a size (`size-cue`, 0.97; "9 UK" 0.90); with no cue a **bare** number is a weak guess (a budget 0.65; a size only if it fits the category: 0.45);
* **negation turns a floor into a ceiling** if it comes within five words before the floor cue and no pause intervenes: "nothing above 2000", "can't pay more than 2000", "I do not want to spend more than 800" are budgets; "no" and "nahi" are left out because they are correction markers;
* "price cap" and "budget cap" claim the word "cap" (a category) so that "price cap 2000" is a budget;
* a size that cannot belong to the category (size 9 for jeans, any size for a backpack) is dropped once the category is known.

The fitted-to-dev risk of these lists is real, so we measured it: switching each group off in turn changes nothing on the kit's dev set (`scripts/provenance.py`, output `outputs/provenance.md`).

## 7. Problem: typos (`spelling.py`, `correction.py`)

**The problem.** "snekers", "blak", "Pacvo", "shrt".

**The idea.** Noisy-channel spelling correction, the way search and speech systems do it: of all the words we know, which one most probably produced what was typed? The score is `prior(word) times channel(typed given word)`.

* The **prior** is how common the word is in the shop (how many catalogue rows use it).
* The **channel** is how likely that slip is. A slip to a neighbouring key, two swapped letters or a doubled letter is cheap; anything else costs a full unit. Costs are summed edit distance. The "neighbouring key" fact is a **26 by 26 distance table** (`keyboard_distance.tsv`, computed from where the keys of a QWERTY keyboard are by `scripts/build_keyboard_distances.py`; [data: keyboard distances](data-and-benchmarks.md#keyboard-distances)): a touching key costs 0.5, a key far away costs a full 1.0, and in between the cost grows with the distance.

Only words that **name a product** are corrected (categories, colours, brands, sizes), never cue words or numbers. A typed word is left alone when it is already known; when it is a real English word that is not vastly rarer than the shop word it resembles (a real word is corrected only if the shop word is at least 100 times more common: "short" is never turned into "shirt", but "runing" becomes "running"); when it is short (three letters or fewer are never corrected); when its first letter differs from every candidate; or when no candidate wins clearly (a runner-up almost as good means we do not know). A **misspelt brand** has its own mode: a capitalised word that nothing explains is checked against the brand names alone ("Northwest" to "Northweft"), with one more edit allowed for a long brand.

A corrected word is **a guess**: its reading is `fuzzy` with confidence 0.60 and can never trigger an early commit. We measured the recovery: slipping every product word in the three common ways and correcting it recovers at least 90 percent, with at most 7 percent wrongly corrected. `correction.py` runs the correction steps in a fixed, named order (`drop_possessives`, `gloss_hindi`, `correct_typos`, `correct_misspelt_brands`); none of them knows what a colour or a category is.

## 8. Problem: Hinglish (`correction.py`, `hinglish_dictionary.tsv`)

**The problem.** Indian shoppers mix Hindi, written in Roman letters, with English: "neela shirt", "Pacevo ki safed shirt, dedh hazaar tak". A hand list of Hindi words never ends.

**The idea.** Read each unknown Hindi word **through its English meaning** and let the existing English reader do the rest. Nothing in the code knows that "neela" is a colour.

* **The dictionary** ([data: Hinglish dictionary](data-and-benchmarks.md#hinglish-dictionary)): `scripts/build_hinglish_dictionary.py` chains three public sources. Dakshina says which Devanagari word a Roman spelling stands for and how often; MUSE and Wiktionary say what each Devanagari word means in English. The result, `hinglish_dictionary.tsv`, has 31,652 Roman spellings, each with up to 5 English meanings, the most attested first ("kala" gives black before art). Dakshina alone has no meanings; it is the bridge.
* **The rules** (`gloss_hindi`): a word that the lexicon, the catalogue and the number reader do not know is replaced by the **first of its meanings that the English reader can use** (a colour, a category, a number word; a size word only beside a size cue; a correction word only if it is the first meaning). A spelling Dakshina never saw ("baarah") is found through the **romanisation key**, which gives two spellings of one Hindi word the same key by four named rules (aspirated "ch" written with or without the "h"; long vowels written doubled; "v" and "w" one sound; a repeated letter, or "ch", counts once). A word that is also ordinary English ("hare") counts only right before a category word. A capitalised mid-sentence word (a brand) is never touched. A translated category never replaces one the shopper already named ("dekhe", meaning "saw", can also read as "watch").
* **Confidence.** A translation is a guess (0.70, `translated`), except when exactly one meaning is usable and it is a colour or a number word: then it is `translated_firm` (0.80) and may trigger an early commit. A word whose usable meanings point to different values ("hari": brown, yellow, green) is left unread.

Hindi number words come from the number table (section 5), not from the dictionary: "hazaar", "dedh" and "dhai" are not in it, and removing the list measurably cost accuracy.

## 9. Problem: corrections, afterthoughts, "doesn't matter" (`state.py`)

**The problem.** "black, no wait, white", "size M, oops, XS", "...and from Pacevo", "colour doesn't matter", "not a t-shirt". The reading after word *t* is not just the last value of each slot.

**The idea.** `build_snapshot` folds all mentions into a **belief per slot** (value, confidence, revision history) and reports how stable that is. It is a pure function of the words, so the same words always give the same snapshot; `FilterState` takes them one at a time.

| Situation | What the state does |
|---|---|
| A second value for a slot after a **correction marker** ("oops", "sorry", "no wait", "I meant", "make that", "nahi", "matlab") | Replaces the first; the revision is `marked` and trusted. |
| A second value with **no marker** | The last value still wins, at lower confidence (0.60), because the shopper may have meant both. |
| A marker has been heard and its replacement has not come | `correction_pending`: the state is unsettled and the agent waits, for up to six words (`correction_window`; on dev, corrections came 1 to 3 words after their marker). |
| A bare number right after a marker for a slot that has a value ("size eight, actually six") | Read as the new value of that slot (a *restatement*). |
| An "afterthought" ("and in navy", "oh, and from Pacevo", "aur size M") | An ordinary value, flagged `late`; a connector said last ("...grey in") makes the agent wait a word or two to see what follows. |
| "colour doesn't matter", "any brand" | The slot is cleared. |
| "not a t-shirt", "anything but Pacevo" | The value is **excluded**: a search cannot filter on "not", so the agent drops such products from what a search returns. |
| A number that may still grow | Listed as pending and not part of the reading until it settles. |

The snapshot's **confidence** is the weakest slot's confidence, halved while unsettled; **settled** is false while a correction is on its way, a number may still grow, a cue awaits its number, or something is unresolved. The snapshot also lists the **guessed** values. The state never searches and never decides to commit; that is the policy's job.

## 10. Problem: things the shop does not sell (`unknown.py`)

**The problem.** "black running shoes from Nike, size 14, in purple" has three constraints nothing in the shop answers to. If the agent ignores them it may commit to black running shoes from another brand: the shopper asked for something we do not sell and the agent pretends not to have noticed.

**The idea.** Find such words **from structure**, using no list of brands, colours or sizes. A word is flagged when something *explains* nothing about it and its position says it is a constraint: after "from", "by" or "brand"; before "brand", "ka", "wala"; a capitalised word in the middle of a sentence; a number after a size cue that is no catalogue size ("size 14", "size 10.5", "size 4XL"); a size that exists but not for the category ("size 32 sandals"); a word right before a category, colour or brand word ("purple shirt"); a word after "in" ("in violet"). What the shop knows (every word in the catalogue, every word the lexicon understands) is "explained" and never flagged; function words are separated from content words by the English frequency list. Days and events ("for Diwali", "by Friday") are excluded by the words before them.

**Hindi words are not brands.** A structural rule would flag every romanised Hindi word before "ka" as a brand. The rule `means_something`: a word is explained if it is lowercase as typed, is not an English word, and the Hinglish dictionary's first meaning for it is a real English word of another spelling ("saste": cheap, "shaadi": wedding). Brand names are protected by the same test, because they are in the English frequency list (nike, tata, zara).

A flagged word makes the state unsettled (no early commit), and the final answer is the best match **without** it. Every pattern is cautious on purpose: a false flag only costs a little earliness; a miss means committing to something the shopper did not ask for. On the kit's dev set (all satisfiable) the detector raises at most 21 false flags in 300 requests; on 1,500 clean synthetic requests it raises none.

## 11. Problem: when is it safe to commit? (`policy.py`, `risk.py`)

**The problem.** The whole score depends on this. Commit too soon and a late correction makes it wrong (minus 1.0); wait too long and there is no earliness to earn.

**The idea.** `CommitPolicy.step` runs after every word. The default action is **wait**. A commit needs all of these, in order:

1. **Gates** (`blocked_reason`): the reading is settled, no value in it is a guess, the category is known, and for a category sold in sizes the size is known (until then no single product can match: mean candidates as slots are added are 80, 17, 7.9, 1.5, 1.0 for category, colour, brand, size, price).
2. **Risk**: the model's estimate of the chance a commit now is wrong is below the **break-even risk**.
3. **Search**: a counted search with the current filters returns **exactly one** product. The same filters are never searched twice.

**The break-even risk** comes from the score formula. Committing one word earlier earns about 0.6 times 1/13 of a point; a wrong commit costs 1.0 and forfeits that gain; so a commit pays only if it is wrong less than about **3.9 percent** of the time (`break_even_risk`, constants in `config.py`: 1 word saved, 13.3 average words, 0.2 forfeited share).

**The risk model** (`risk.py`) is plug-in (`RiskModel.p_wrong(features)` returns a probability):

* `HeuristicRisk`: hand-coded rules from what dev showed. An unsettled state is never safe; a **fresh** value (said less than one word ago) is dangerous, because corrections follow the value they replace within one to three words; a pause right after the last word is where corrections begin; a weakly read value is riskier.
* `LearnedRisk`: a **logistic regression with 22 weights** over 22 plain features (words seen, quiet words since the last value, at a pause, confidence gap, revisions, markers, which filters are present, which slot was last mentioned, age of the oldest value...), trained offline, stored in 0.8 KB of JSON, multiplied by a **safety factor of 2.5**. It can see what the rules cannot: a correction that targets an old slot long after ("...size L, from Loomsy, sorry, I meant M").
* `HybridRisk` (the submitted agent): the rules while a value is fresh or just followed by a pause, the learned model once the state is calm. The hybrid is the **most cautious** of the three, not the highest scoring: on fresh synthetic requests it makes 2 to 8 times fewer wrong early commits than either alone, but commits later; on the five test sets all three make no wrong early commit and the other two score equal or higher (numbers in [data-and-benchmarks.md](data-and-benchmarks.md#the-three-agents)).

**Training data and method** ([data: risk model and synthetic training data](data-and-benchmarks.md#risk-model-and-synthetic-training-data)). `scripts/make_training_data.py` builds 30,000 synthetic requests (plus 5,000 for validation) from random catalogue products: it renders each filter as a phrase, adds an opener and a tail, and optionally injects a correction (about 18 percent) or a late constraint. 30 percent of category and colour phrases come from pools **written independently of the reader's vocabulary** ("trainers", "kicks", "mocha", "onyx"), so the model sees how often a word the reader cannot place leads to a wrong early commit. `scripts/train_risk.py` replays each request word by word through the real state and policy gates, labels each prefix where one product matches (1 if it is not the target), fits the regression with Newton's method and a small ridge penalty, and **refits on-policy** three times (the agent commits at the first prefix that looks safe, the riskiest one, so a model trained on every prefix is over-confident exactly where it is used). The safety factor is the smallest whose wrong-commit rate on fresh synthetic requests is no higher than the heuristic's **and under an absolute cap of 0.15 percent**. The kit's `dev.jsonl` stays untouched as a held-out check. Training is deterministic.

**What this buys.** On all five test sets (900 requests) the submitted agent made **0 wrong early commits**. On 6,000 fresh synthetic requests, 3 and 1 requests per 3,000 had one (0.10 and 0.03 percent).

**A limit worth knowing.** The synthetic generator's *rates* (how often a correction happens, how delayed) were read off the kit's dev set. And the committed `risk_model.json` was trained before the final reader changes; retraining gives a close model, not an identical one. We compared the two head to head: no difference in wrong commits, scores within 0.1 except `dev_extra` (+0.6 for the retrained one). We kept the committed one.

## 12. Problem: the end of the request (`agent.py`)

`AnticipatoryAgent` implements the kit's interface (`start`, `observe`, `finish`). `observe` runs the stages in order and records one **trace record** per word (what was read, how sure, what was decided, why, the plain-words notes). `finish` does what no single word can:

1. **Re-read the whole request** with "nothing more can follow" set, so a number waiting for a next word is settled.
2. **If the filters equal those of the last search** and it returned exactly one product, return that (no new search).
3. Otherwise **one search** with the settled filters. If it finds nothing, something was misread (or the shop has no such product): **drop one filter at a time, the least sure first** ("a category read straight from a word goes last", because dropping it once answered a dress to a request for a hoodie), and say which one was given up (`not_matched`).
4. Values the shopper **ruled out** ("not a t-shirt") are removed from what the search returns.

## 13. Problem: showing its work (`explain.py`)

Every word gets one **note**: *understood*, *corrected*, *translated*, *guessed*, *cue*, *correction cue*, *not in the shop* or *ignored*, with a short sentence ("colour = navy"), and the agent says why it is holding back ("a correction is on its way"). `explain.py` re-reads the words with the same functions the agent uses, so it cannot disagree with it. The notes appear in `ask.py` and `trace_request.py` (terminal), in each `word` event's `trace.notes`, and in the page. The note for a word shows the reading **at the moment it arrived**; the final recap shows the finished reading. `explain.unmatched` names what the final answer gave up.

## 14. The stretch goals and the extras

**A limit on wasted searches** (`PolicyConfig.max_wasted_searches`, 0 to 10, default none; `with_search_limit`). The first search is free and each extra costs 0.02. With a limit *n*, the agent may make at most *n* early searches; 0 means it never searches early, so never commits early (measured when it was added: dev 38.9 instead of 40.4, and 1.03 searches per request). Limit 1 gave 40.3; 2 and above equalled no limit (1.11 searches per request). No limit ever causes a wrong commit. Reachable as `--max-wasted-searches` in `ask.py` and `listen.py`, as a REST and WebSocket parameter, and as the slider in the page.

**Speech to text** (`speech.py`, `phonetic.py`, `scripts/listen.py`, the page's microphone). Vosk's small Indian-English model (Apache 2.0, 37 MB, downloaded on demand, never in the repository) is a streaming recogniser: it reports the words so far while you speak.

* `WordStream` passes a word on only when it cannot change any more: all but the word being said, and everything once a pause makes the result final.
* `listen_words` ends a request after **10 seconds of real silence** (not at the recogniser's own half-second pauses), and stops after 10 seconds in which nothing was said.
* The recogniser is limited to the shop's words (`shop_vocabulary`: categories, colours, brands, number words, the cue words of `grammar.py`, and the little words of a request), filtered with `Model.vosk_model_find_word` so Vosk raises no warnings. The small model has **no pronunciation for any of the 18 brand names**, so
* `BrandEar` (`phonetic.py`) puts a brand back by **sound**: the consonant skeleton of "Loomsy", "looms see" and "lumsy" is "lms". A match needs the same skeleton (or one edit for skeletons of four or more consonants with the same first sound); two brands matching is no match; shop words never become a brand; a match waits one word in case a longer one follows. It is a guess, and **every substitution is shown**. Audora and Horavo (two consonants) are too short to match safely.
* In the page, the browser's own recogniser is used first when it has one; otherwise (or on failure) the audio is streamed to the server's `/api/voice`, which runs the same code. A second click pauses without answering.

Speech models make mistakes; we could not test real spoken audio or the browser microphone on the machine used for the final test, only the server side with the real model and scripted audio.

**Teaching by use** (`learned.py`, `scripts/learn_lexicon.py`, "This is what I wanted"). Optional and off by default: a correction ("clogs, I mean sandals") or an accepted product can teach the agent a word, in a separate file, after two agreeing observations, at confidence 0.60 (a guess, never an early commit). The agent itself never writes anything, so a harness run stays read-only and deterministic.

## 15. What we tried and dropped (negative results, kept on purpose)

| Idea | What we measured | Decision |
|---|---|---|
| **Word vectors for unknown words** (Model2Vec `potion-base-8M`, 30 MB, MIT) as a last-resort reader | A few words in a hundred on a probe; **nothing** on the real sets; peak memory 33 MB to 162 MB; a new dependency. Fails exactly where it was needed: colour shades, Hindi, compounds | Safe, but not worth it; removed |
| **A Hindi word list from Dakshina** for the unknown-word detector | It would hide real unknown brands: "Gucci" appears 9 times and "Tata" 8 times in the Hindi sentences, more than the Hindi shopping words it was meant to free | Not used; fixed the cause instead (`means_something`) |
| **Wider romanisation rules** (merge ai/e, au/o, ph/f...) | Merges up to 37 percent of spelling variants but joins different words ("haar" to "hara", "kaal" to "kaala") | Kept the four conservative rules; the real-data check merges 0 different words |
| **WordNet unit words** instead of the list of "not a size" words | WordNet's units hold more traps than words ("s", "min", "moon", "12"); lengths like "inch" are valid sizes | Kept a short list in `grammar.py` |
| **Average request length of 11.4** (the mean over six sets) instead of dev's 13.3 | Scores 0.1 to 0.2 higher but **doubles** wrong early commits on 6,000 synthetic requests (9 against 6, 7 against 3) | Kept 13.3; a wrong commit costs 1.0 |
| **The 25 hand-typed synonyms the public sources missed** (floaters, joggers, tee, headset...) | Dev 42.6 with them, 38.6 without (17 wrong answers) | Removed anyway (decision: do not pretend to generalise); one catalogue rule won back part of it |
| **`hold_words` = 0** (commit without waiting a word after a fresh value) | About 0.3 points higher but 2 wrong early commits on the other sets | Kept 1 |
| **Model-only risk** | Higher dev score but wrong commits in an early stage | Hybrid is the default |

## 16. The server and the page (optional, not part of what the harness runs)

**The server** (`backend/server/`, FastAPI, [stream-contract.md](stream-contract.md) is the complete protocol): `app.py` (routes, API key, CORS, the WebSocket protocols), `service.py` (`StreamService`: runs, replays, examples, results, upload, catalogue), `models.py` (the typed models; a test checks they match what the service sends), `events.py` (event shapes, `ProductDirectory`). It offers one request at a time over a **WebSocket** (`/api/ws`), the same stateless over **REST** (`/api/step`, `/api/answer`, `/api/run`), a paced **server-sent-events replay** of any request (`/api/replay`), the test sets (`/api/examples`, `/api/results/{set}`), a **catalogue search** (`/api/catalogue`), an **upload** of a test file (`/api/upload`) that is then listed, replayed and scored like the built-in sets, the **voice** socket (`/api/voice`), and feedback for the learned lexicon. It listens on this machine only, refuses another address without an API key, and bounds everything (500 words per request, 100 characters per word, 16 KB bodies except the 5 MB upload).

**The page** (`frontend/`: `index.html`, `app.js`, `style.css`, fonts; plain JavaScript, no build step, no external addresses): a chat-style layout with the words, the agent's slots, the per-word notes, the answer cards, a samples menu with a dropdown of the five test files and an upload, the catalogue browser, the results dialog, light and dark themes, and the microphone. A test loads the real page against the real server in a DOM simulator.

## 17. Honest limits

* **Earliness is modest** (2.6 percent of a request on dev against 16.3 percent possible). Every faster setting we tried added wrong commits.
* **The reader does not generalise to synonyms no public source supplies.** The two brutal sets show it: accuracy 0.57 and 0.61.
* **Long-delayed corrections** (an old slot corrected long after, with nothing in front of it) are the one case no signal predicts; they are why 0.1 percent of synthetic requests still end in a wrong early commit.
* **The synthetic training rates came from dev**, and the committed risk model is slightly stale (above).
* **Some test labels are the writer's judgement** (khaki as beige, wheatish as beige, slate as grey), so a few "failures" are arguable.
* **Not tested here:** real spoken audio, the browser microphone, Chrome's own recogniser, the visual layout.

## 18. File index

**`backend/anticipatory/`** (the agent; standard library only)

| File | One line |
|---|---|
| `agent.py` | the loop and the trace record; `finish()` |
| `config.py` | every tunable number, as frozen dataclasses |
| `grammar.py` | the closed classes of grammar words, each named for what it does |
| `tokens.py` | word normalisation; English word frequencies |
| `correction.py` | possessives, Hindi glossing (with the dictionary and the romanisation key), typo and brand correction |
| `spelling.py` | noisy-channel spelling correction, with the keyboard distance table |
| `numbers.py` | digits, "k" forms, English and Hindi number words, completeness |
| `sizes.py` | spoken letter sizes by rule |
| `lexicon.py` | catalogue vocabulary plus WordNet and Wikidata synonyms |
| `slots.py` | the words to mentions with confidences |
| `unknown.py` | constraints the shop cannot answer |
| `state.py` | beliefs, revisions, pending corrections and numbers |
| `risk.py` | `HeuristicRisk`, `LearnedRisk`, `HybridRisk` |
| `policy.py` | the catalogue port, the gates, the break-even, the search |
| `explain.py` | the plain-words notes; what the answer gave up |
| `learned.py` | optional learned words |
| `speech.py`, `phonetic.py` | speech to words; brand names by ear (optional) |
| `data/` | `english_words.tsv`, `generated_lexicon.json`, `wikidata_lexicon.json`, `hinglish_dictionary.tsv`, `number_words.tsv`, `keyboard_distance.tsv`, `risk_model.json` |

**`backend/`**: `agent.py`, `agent_heuristic.py`, `agent_learned.py` (the harness entry points), the kit files (`catalogue.csv`, `dev.jsonl`, `evaluate.py`, `search.py`, `README.md`, never edited), `server/` (the optional API), `scripts/` (below), `tests/`, `data/` (the four new test sets, their writers' sources and the archive of the old ones), `outputs/` (committed results and reports), `models/` (the speech model, git-ignored).

**`backend/scripts/`**

| Script | Purpose |
|---|---|
| `ask.py`, `trace_request.py`, `listen.py` | one request in the terminal (short, full trace, by voice) |
| `report.py` | regenerate `outputs/` for all five sets |
| `build_blind.py` | build a test set from hand-written requests (rejects any that do not match exactly one product) |
| `build_wordnet_lexicon.py`, `build_wikidata_lexicon.py`, `build_hinglish_dictionary.py`, `build_number_words.py`, `build_keyboard_distances.py` | build the data files from public sources |
| `make_training_data.py`, `train_risk.py` | the synthetic world and the risk model |
| `provenance.py`, `coverage_probe.py`, `dakshina_probe.py`, `check_reader.py`, `analyze_dev.py` | analysis tools: which word groups matter, how well synonyms are covered, Dakshina checks, how well the reader matches dev |
| `learn_lexicon.py`, `stream_client.py` | teaching the optional lexicon; a client for the server |

**Root**: `run.sh` (the one front door), `start.command` (macOS double click), `frontend/run.sh` (page only), `backend/setup.sh` (set up and run the API).
