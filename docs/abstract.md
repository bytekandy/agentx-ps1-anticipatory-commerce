# Abstract: an agent that acts before the shopper finishes speaking

## Problem and impact
A shopper who speaks or types a request word by word still waits for the last word before a shop reacts. An agent that can safely start earlier shortens every voice and chat purchase. The risk is a premature wrong answer, which costs more than the time saved. Our agent decides after every word whether it knows enough to commit to one product, and holds back when a correction ("black, no wait, white"), a late constraint, a number still being spoken, a guessed word or an unfamiliar word could still change the answer. It understands English, Hindi written in Roman letters, typos and speech, and says in plain words what it understood, corrected, translated, ignored and could not place.

## What we built
A deterministic agent in standard-library Python with no language model, no network and no installed packages. It reads each word, keeps a belief for category, colour, size, brand and price, tracks corrections and numbers still being spoken, and searches only when a commit is worth its cost. A 22-weight statistical model, trained on synthetic requests, estimates the chance that a commit is wrong; a rules layer takes over while a value is fresh or just followed by a pause. It commits only when exactly one product matches, nothing in the reading is a guess, and that chance is below the break-even point derived from the scoring formula (3.9 percent).

Meaning comes from public data and rules, not from word lists we typed: the catalogue, WordNet and Wikidata for synonyms, a Hinglish dictionary chained from Dakshina, MUSE and Wiktionary for Hindi, a keyboard-distance table for typos, and rules for spoken sizes and number words. Around the agent: a web page (with per-word explanations, a catalogue browser, upload and scoring of a test file, and a microphone that works in any browser), a terminal tool for speech, and an optional server.

## Results (scored by the organisers' own evaluate.py, on a fresh clone)
| Test set | Requests | Score | Kit baseline | Accuracy | Wrong early commits |
|---|---|---|---|---|---|
| dev (public) | 300 | 40.4 | 20.0 | 0.977 | 0 |
| dev_extra (English, written from scratch) | 150 | 43.3 | 28.7 | 1.000 | 0 |
| dev_extra_brutal | 150 | 22.3 | 1.8 | 0.567 | 0 |
| dev_hinglish | 150 | 37.6 | 20.8 | 0.893 | 0 |
| dev_hinglish_brutal | 150 | 23.5 | 5.4 | 0.607 | 0 |

No wrong early commit in 900 requests. The four extra sets were written by writers who saw only the catalogue; the brutal ones are deliberately very hard (typos, rare names, number words, corrections, negations, distractor numbers, rambling openers), and the agent reads about six in ten, because it does not pretend to know words no public source supplies. On 12,000 fresh synthetic requests, 0.03 to 0.10 percent end in a wrong early commit. The earliness gain is modest by design (2.6 percent of a request on dev out of 16.3 possible): every faster setting we tried added wrong commits. Dev scores are optimistic: some tuning came from reading dev.

## Cost estimate
No model calls and no per-request fees. Mean 0.18 ms per word, 3.2 ms of CPU per whole request, 58 MB of memory at peak, 165 ms cold start, about 2.0 MB of code and data on disk. One core handles a million requests in roughly 0.9 CPU-hours.

## Innovation
1. Commit decisions are priced from the score itself: the break-even risk comes from the formula, not a hand-picked threshold.
2. A hybrid risk model: rules while a value is fresh, a learned model once it settles; the most cautious of three variants we measured.
3. Guesses never trigger an early commit: a typo fix, a translated word, a synonym from a public source or a bare number may give the right final answer but not an early commit.
4. Honest handling of the unknown: a brand, size or colour the shop does not sell is detected, blocks an early commit, and is named in the answer; a real-word guard stops "short" becoming "shirt".
5. Hinglish by reading each Hindi word through its English meaning, with rules that keep it from over-reaching, instead of a growing word list.
6. Every word is explained (understood, corrected, translated, guessed, cue, not in the shop, ignored), and the answer says which filter it had to give up.
7. Speech: words reach the agent as soon as they cannot change; brand names the speech model cannot say are put back by sound, and every substitution is shown.
8. A tunable limit on wasted searches (stretch goal), reachable from the terminal, the API and the page.

## Interface and reproducibility
An optional FastAPI server streams the agent's reading word by word over WebSocket and server-sent events, replays any test request with its score, scores an uploaded test file with the organisers' scorer, searches the catalogue as you type and turns speech into words. One command (`./run.sh`) sets everything up; the committed result logs regenerate byte for byte, and 617 tests pass on a fresh clone. Full documentation starts at the README.
