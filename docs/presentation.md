# Presentation: architecture, features and script

The material for the pitch and the 3-minute video. Every number comes from
`backend/outputs/report.md`, `docs/data-and-benchmarks.md` or `docs/history.md`.
Re-check them against those files before the final run.

---

## 1. The one idea to land

> **An agent that knows exactly how sure it has to be before it acts, and
> works that threshold out from the scoring rule instead of guessing it.**

Most entries will tune a confidence cut-off by hand, or ask an LLM "are you
sure?". Ours works out the break-even risk from the score formula itself:

- a right early commit gains about 1 word in 13.3 of the 0.6 earliness reward;
- a wrong commit costs 1.0.

That gives a break-even risk of **3.9%**. The agent commits early only when
its estimated risk of being wrong is below 3.9% *and* one search returns
exactly one product. Otherwise it waits, because being late is cheap and
being wrong is expensive.

The result: **0 wrong early commits across 900 requests**, on five test sets
and with all three agent variants. It uses no LLM, no GPU and no network, and
takes 0.18 ms per word.

---

## 1b. Core innovations

| # | Innovation | What is new | Where |
|---|---|---|---|
| 1 | **Threshold derived from the scoring rule** | The commit threshold (3.9% break-even risk) is worked out from the score formula, not tuned by hand | `config.py` `break_even_risk` |
| 2 | **Confidence with a "kind"** | Every reading records *how* it was understood (exact, synonym, typo fix, translated, bare number). Guesses can win the final answer but can never trigger an early commit | `slots.py`, `config.py` `VocabConfig` |
| 3 | **Settled-state gating** | It won't commit while a correction is pending, a number may still grow ("eight" → "eight hundred"), a cue awaits its value, or something is unresolved | `state.py`, `numbers.py` |
| 4 | **Hybrid risk model** | Rules while a value is fresh, a 22-weight learned model once calm; 2–8× fewer wrong early commits than either alone on 12,000 unseen requests | `risk.py`, `data/risk_model.json` |
| 5 | **One search must return exactly one product** | It commits only when one search returns a single product, and never searches the same filters twice | `policy.py` |
| 6 | **Hinglish from public data, not hand lists** | 31,652 Roman spellings built by chaining Dakshina → MUSE → Wiktionary, plus 4 romanisation rules for unseen spellings | `correction.py`, `data/hinglish_dictionary.tsv` |
| 7 | **Keyboard-aware typo correction** | Noisy-channel fixes using real QWERTY key distances; a real English word is never "fixed" into a shop word ("short" stays short) | `spelling.py`, `data/keyboard_distance.tsv` |
| 8 | **Brand ear for voice** | The speech model knows none of the 18 brands, so names are restored by consonant skeleton ("looms see" → Loomsy) and flagged as guesses | `phonetic.py`, `speech.py` |
| 9 | **Honest unknowns** | Brands, sizes and colours the shop doesn't sell are flagged by sentence structure (no lists), never guessed; the answer says what it gave up | `unknown.py`, `agent.py` `finish()` |
| 10 | **Explanations that can't disagree** | A verdict and reason for every word, built from the agent's own functions, so the explanation always matches what the agent did | `explain.py` |
| 11 | **Evaluation integrity** | Blind test sets by independent writers, hand synonyms deleted (dev 43.3 → 40.4), ablation and provenance published | `outputs/provenance.md`, `docs/data-and-benchmarks.md` |

**One-line version for the slide:** *It knows exactly how sure it needs to
be, it knows how it knows each word, and it never acts on a guess.*

---

## 2. Architecture

```
                       ┌──────────────────────────────────────────────────────┐
  typed word  ─┐       │                 AGENT  (stdlib Python)               │
               │       │                                                      │
  voice ───────┤       │  1 tokens      "Rs.1,500," → 1500 · "size9" → size 9 │
  (browser STT │       │  2 correction  Hindi gloss · typo fix · brand fix    │
   or Vosk +   ├─word─▶│  3 reading     mentions: slot, value, confidence,    │
   brand ear)  │       │                kind (exact / synonym / guess …)      │
               │       │  4 state       one belief per slot + revisions,      │
  replay/test ─┘       │                settled? correction pending?          │
                       │  5 policy      gates → risk < 3.9% → search == 1 ?   │
                       │                      │                               │
                       │            wait ◀────┴────▶ COMMIT (product id)      │
                       │                                                      │
                       │  end: finish()  re-read all · one search · relax the │
                       │                 least-sure filter · say what it gave │
                       │  explain.py     a verdict + reason for every word    │
                       └──────────────────────────────────────────────────────┘
                                  │                        ▲
                       counted search tool          public word data
                       (1,074 products)       WordNet · Wikidata · Norvig ·
                                              Dakshina+MUSE+Wiktionary (31,652
                                              Hinglish spellings) · QWERTY table

   FastAPI server (optional): WebSocket live · REST step/run · SSE replay ·
   voice socket · upload & score · catalogue search · results
   Web page (no build step): word chips · slot panel · per-word notes ·
   score card · samples · upload · search-limit slider · mic
```

### The six stages per word

| # | Stage | Module | What it does |
|---|---|---|---|
| 1 | Tokens | `anticipatory/tokens.py` | Normalises money, punctuation and pauses; splits glued cues |
| 2 | Correction | `anticipatory/correction.py`, `spelling.py` | Hindi through its English meaning; noisy-channel typo fix using QWERTY key distance; misspelt brands |
| 3 | Reading | `anticipatory/slots.py`, `lexicon.py`, `numbers.py`, `sizes.py`, `grammar.py` | Turns words into *mentions* with a confidence and a **kind** (exact 0.95, synonym 0.75, typo fix 0.60, bare number 0.45 …) |
| 4 | State | `anticipatory/state.py`, `unknown.py` | One belief per slot (category, colour, size, brand, budget), with corrections, cancellations and negation; flags what the shop cannot answer |
| 5 | Policy | `anticipatory/policy.py`, `risk.py`, `config.py` | Wait by default; commits only if **gates** pass, **risk < break-even** and **a search returns exactly one product** |
| 6 | Explain | `anticipatory/explain.py` | A verdict for every word (understood, corrected, translated, guessed, cue, not in the shop, ignored). It reuses the agent's own functions, so it cannot disagree with the agent |

### Three commit gates (all must hold)

1. **Settled:** no correction pending, no number that may still grow ("eight" → "eight hundred"), category known, and size known if the category is sized.
2. **No guesses:** a typo fix, a translated word, a synonym or a bare number may win the *final* answer but can **never** trigger an early commit.
3. **Risk below 3.9%, and one search returns exactly one product.** The same filters are never searched twice.

### Hybrid risk model

| Model | How | Wrong early commits on 12,000 synthetic requests |
|---|---|---|
| Rules (`agent_heuristic.py`) | Hand rules: a fresh value or a pause is risky | 0.275–0.300% |
| Learned (`agent_learned.py`) | 22-weight logistic regression, 0.8 KB, trained on 30,000 synthetic requests, 3 on-policy refits | 0.075–0.275% |
| **Hybrid (`agent.py`, submitted)** | Rules while a value is fresh, learned model once calm | **0.025–0.100%** |

The hybrid is the **most cautious, not the top scorer**, and we chose that on
purpose. Tell the judges this openly: it shows we optimised for the hidden set,
not for dev.

---

## 3. Features (what to show)

**Language understanding**
- Hinglish: 31,652 Roman spellings chained Dakshina → MUSE → Wiktionary ("safed" → white, "do hazaar tak" → under 2000, "saadhe teen hazaar" → 3500).
- Typos with a QWERTY-distance channel ("shrt" → shirt, but "short" never becomes "shirt").
- Self-corrections: "black, no wait, white", "nahi nahi, M mein", "size eight, actually six".
- Negation: "not a t-shirt", "anything but Pacevo", "nothing above 2000" (a ceiling, not a floor).
- Cancellation: "colour doesn't matter". Afterthoughts: "…and in navy".
- Unsold things ("size 14", "purple shirt", an unknown brand) are flagged and never guessed; the answer says what it gave up.

**Voice (stretch goal)**
- The browser's own speech recognition first, offline Vosk on the server as the fallback.
- **Brand ear:** the small speech model knows none of the 18 brands, so names are put back by consonant skeleton ("looms see" → Loomsy), and every substitution is shown.

**Search limit (stretch goal)**
- `max_wasted_searches` from 0 to 10 on the page slider, API and CLI. At 0 the agent never commits early (dev 38.9); never a wrong commit.

**Product and engineering**
- One command: `./run.sh` (the speech model installs with it), with the page and API up in about 22 s from nothing.
- Live WebSocket, REST, SSE replay, upload-and-score a test file, catalogue search-as-you-type.
- Server output is identical to the official scorer on all 900 requests.
- 617 tests; all five result files regenerate byte for byte from a fresh clone.

**Cost**
- 0 LLM calls · 0.176 ms per word (p95 0.326) · 3.22 ms CPU per request · 58 MB · about 1.1 MB on disk · about 0.9 CPU-hours per million requests.

---

## 4. Results

| Set | Requests | Ours | Kit baseline | Accuracy | Wrong early commits |
|---|---|---|---|---|---|
| dev (organisers') | 300 | **40.4** | 20.0 | 0.977 | 0 |
| extra | 150 | **43.3** | 28.7 | 1.000 | 0 |
| extra brutal | 150 | **22.3** | 1.8 | 0.567 | 0 |
| Hinglish | 150 | **37.6** | 20.8 | 0.893 | 0 |
| Hinglish brutal | 150 | **23.5** | 5.4 | 0.607 | 0 |

How to frame it:
- **On dev, 40.0 is the floor** for a perfect reader that never commits early. We are above it with zero wrong commits.
- **The real gap is on the hard sets:** 12× the baseline on extra brutal (22.3 vs 1.8) and 4× on Hinglish brutal (23.5 vs 5.4).
- The four new sets were **written blind** by writers who saw only the catalogue: no templates, every request unique, and each one checked to match exactly one product.

### The integrity story (our differentiator)

In Stage 20 we found about 110 hand-typed synonyms, half of them read off dev.
**We deleted them** and replaced them with public sources (WordNet, Wikidata,
the Hinglish dictionary). Our dev score dropped from 43.3 to 40.4. We published
the ablation (`backend/outputs/provenance.md`): 183 of 199 WordNet words occur
in no test set. Later we retired our own over-studied test sets and wrote new
ones from scratch. Most teams' dev numbers flatter them; ours are what you
should expect on the hidden set.

### Honest limits (say them before a judge asks)

- Earliness is modest: 2.6% of a request on dev against 16.3% possible. Every faster setting we tried added wrong commits.
- On the brutal sets, words no public source supplies ("kicks", "wheatish", "charcoal") are not understood. The agent flags them, waits and answers at the end.
- A correction aimed at an old slot long after can still slip through: about 0.03–0.10% of synthetic requests.
- Real-microphone audio has had limited testing.

---

## 5. Demo plan (live, about 90 s)

Run `./run.sh` beforehand and have the page open.

| Step | Do | Point at |
|---|---|---|
| 1 | Type `Black hoodie XXL Urbanyx, my brother is tall and likes loose fits` | It commits after word 5 of 12 (P0657), one word after the brand, with 7 words still to come. The black chip lands mid-sentence |
| 1b | Type `Urbanyx wala laal backpack mil jayega kya, jaldi chahiye yaar` | Hinglish early commit: "laal" → red, commits after word 5 of 10 (P0895) |
| 2 | Type `hi, mere liye Loomsy ki safed shrt chahiye, size XL... nahi nahi, M mein, do hazaar tak please` | Per-word notes: *translated*, *corrected* ("a guess, so no early commit"), *correction cue*; the size flips XL → M; it **chooses** to wait and answers right at the end (P0353). This is the safety story |
| 3 | Say `black running shoes from looms see, size nine` into the mic | The brand ear turns "looms see" into Loomsy and flags it as a guess |
| 4 | Drag the wasted-searches slider to 0, replay a sample | No early commit, still the right answer: the dial works |
| 5 | Upload a test file (or `backend/dev.jsonl`) | Scored with the official scorer in seconds: 40.4 |

Backup if the network or mic fails: `./run.sh trace "<request>"` in the terminal
shows all six stages for every word.

---

## 6. Script: 3-minute video

*About 420 spoken words. [Brackets] are what is on screen.*

**0:00–0:20 · Hook**
[Black screen, then a voice request appearing word by word]
> "When you talk to a shop assistant, they don't wait for you to finish. They
> start reaching for the shelf. But if they grab the wrong thing, you lose
> trust. Problem Statement 1 asks exactly that: *when* should an agent act on
> half a sentence?"

**0:20–0:50 · The insight**
[The score formula, then "3.9%" growing large]
> "The scoring rule tells you the answer. A right early commit earns a few
> hundredths of a point. A wrong one costs a whole point. Work it through and
> an agent should only act early when it is more than 96% sure. That is 3.9%
> break-even risk. We didn't tune a threshold; we derived it."

**0:50–1:25 · How it works**
[The architecture diagram, each stage lighting up in turn]
> "Every word passes six stages: tokens, correction, reading, state, policy and
> explanation. Hinglish goes through a 31,000-spelling dictionary built from
> public data. Typos are fixed using the real distance between keys. Each
> reading carries not just a value but a *kind*. A guess, like a typo fix or a
> translated word, can win the final answer but can never trigger an early
> commit. Then a hybrid risk model, rules plus a 22-weight learned model, has
> to agree it is under 3.9%, and one search has to return exactly one product."

**1:25–2:15 · Live demo**
[Screen recording of the page: demo steps 1–3]
> "Here's a plain request: 'black hoodie, XXL, Urbanyx, my brother is tall…'.
> Watch: it has the product with seven words still to come. Now Hinglish with
> a typo and a change of mind: 'safed shrt, size XL, nahi nahi, M'. It
> translates, fixes the typo, sees the correction cue, and because a typo fix
> is a guess, it refuses to act early. It waits, and gets it right. And by voice: the speech model has never heard our brand
> names, so we put them back by sound. 'Looms see' becomes Loomsy, and it tells
> you it guessed."

**2:15–2:45 · Results and integrity**
[Results table, then the 43.3 → 40.4 line]
> "Zero wrong early commits in 900 requests. Twelve times the baseline on our
> hardest set. And these are honest numbers. We deleted our own hand-typed
> synonyms and lost three points on dev rather than memorise it. Our new test
> sets were written blind by people who saw only the catalogue."

**2:45–3:00 · Close**
[`./run.sh` in a terminal; "0 LLM calls · 0.18 ms/word · 58 MB"]
> "No LLM, no GPU, no network: under a fifth of a millisecond per word, on a
> laptop. One command to run. An agent that knows when it knows."

---

## 7. Likely judge questions

| Question | Answer |
|---|---|
| Why not an LLM? | Latency (it has to decide after *every* word), cost, determinism, and an LLM can't tell you its own probability of being wrong. Ours runs in 0.18 ms and every decision has a stated reason. |
| Isn't 40.4 barely above the 40.0 floor? | On dev, yes, by design: zero wrong commits matters more than a few early ones. The gap shows on hard requests: 22.3 vs 1.8 and 23.5 vs 5.4. |
| How do you know you didn't overfit? | Blind sets by independent writers, public-source word lists, a published ablation, hand synonyms deleted at a cost of 3 points, and a risk model trained only on synthetic data. |
| Why the hybrid if the learned model scores higher? | It makes 2–8× fewer wrong early commits on 12,000 unseen synthetic requests. We are optimising for the hidden set. |
| What breaks it? | Slang no public source has ("kicks"), and a very late correction to an old slot. Both are measured and documented. |
| Can it scale? | About 0.9 CPU-hours per million requests, stateless REST and a live WebSocket, 1,260 words per second with 16 clients. |
