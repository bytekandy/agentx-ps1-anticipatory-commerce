# Architecture note (one page)

**Goal:** after each word of a shopper's request, decide whether to commit to one product now, search, or wait. Scoring rewards earliness and punishes a wrong commit (1.0, against about 0.05 gained per word saved), so the design is built around the cost of being wrong.

## Pipeline (all in `backend/anticipatory/`, standard library only)
```
word -> tokens -> correction -> reading -> state -> policy -> wait | commit        end: finish -> answer
        tokens.py  correction.py  slots.py    state.py   policy.py   (one counted search,
                   spelling.py    lexicon.py  unknown.py risk.py      the kit's search.py)
                                  numbers.py
                                  sizes.py, grammar.py
```
1. **Tokens.** Normalises each word ("Rs.1,500," becomes 1500, "XL..." becomes "xl" with a pause flag), splits glued cues ("size9").
2. **Correction.** Four named steps run before anything is read: drop possessives; read a Hindi word through its English meaning (a Hinglish dictionary of 31,652 spellings built from Dakshina, MUSE and Wiktionary, with a romanisation key for unseen spellings); correct typos with a noisy-channel model (keyboard-distance edit costs, a 60,000-word frequency list so real words are never "corrected"); correct a misspelt brand. A corrected or translated word is a **guess**.
3. **Reading.** Turns words into mentions with a confidence by source (exact catalogue word 0.95, public synonym 0.75, spelling fix 0.60, translated Hindi 0.70 or 0.80 if unambiguous). Synonyms come from WordNet and Wikidata; spoken sizes and English and Hindi number words are read by rule and table; a small closed list of grammar words (`grammar.py`) says whether a number is a budget, a size or neither.
4. **State.** One belief per slot (category, colour, size, brand, budget); revises on correction markers ("no wait", "nahi nahi"); flags numbers that may still grow, cues awaiting their number, guessed values and constraints the shop cannot answer (an unknown brand).
5. **Policy.** Commits only when the state is settled, nothing in it is a guess, the category (and size, where sold) is known, the estimated risk is below the break-even risk of 3.9 percent (derived from the score), and one counted search returns exactly one product. **Risk** is `HybridRisk`: hand-written rules while a value is fresh or just followed by a pause, and a 22-weight logistic regression (trained on 30,000 synthetic requests, safety factor 2.5) once calm. `agent.py` is the hybrid; `agent_heuristic.py` and `agent_learned.py` are the two halves.
6. **Finish.** At the end of the request the agent reads it all again, searches once, and if nothing fits drops the least sure filter first and says which.
7. **Explaining.** Every word gets a verdict and a reason (`explain.py`), shown in the terminal and the page.

## Around the agent (optional; the agent needs none of it)
* **Server and page.** FastAPI: WebSocket for live words, REST, server-sent-events replay, test sets and scores, upload of a test file scored with the organisers' scorer, catalogue search, voice. A plain-JavaScript page draws what the server sends and holds no decision logic.
* **Speech.** Vosk's small model (37 MB, downloaded on demand) streams words that cannot change any more; brand names it cannot say are put back by sound and every substitution is shown. The page uses the browser's own recogniser first when it has one.
* **Stretch goal.** `max_wasted_searches` caps the searches made while the request arrives.
* **Learned words.** An optional file taught by corrections and accepted answers; absent, an unplaceable word is dropped.

## Design decisions
* **No language model:** no per-request cost, 0.18 ms per word, fully reproducible; meaning comes from the catalogue, public datasets and rules.
* **Never commit on a guess; never guess on the unknown:** a flagged constraint blocks an early commit and the answer names what it left out.
* **Honest limits:** synonyms no public source supplies are not understood (the two brutal test sets score 22.3 and 23.5), long-delayed corrections are unpredictable (0.03 to 0.10 percent wrong early commits on synthetic data), earliness is modest (2.6 percent of a request on dev).

## Numbers (organisers' scorer, fresh clone)
dev 40.4 (baseline 20.0), dev_extra 43.3, dev_extra_brutal 22.3, dev_hinglish 37.6, dev_hinglish_brutal 23.5; 0 wrong early commits in 900 requests; 3.2 ms CPU per request, 58 MB. Details: [data-and-benchmarks.md](data-and-benchmarks.md); the approach: [how-it-works.md](how-it-works.md); one request traced: [worked-example.md](worked-example.md); the server interface: [stream-contract.md](stream-contract.md).
