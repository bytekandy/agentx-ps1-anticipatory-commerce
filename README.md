# AgentX PS1 - Anticipatory Commerce

Entry for **AgentX: The Agentic Commerce Challenge** (Techfest 2026-27, IIT Bombay, by Rezolve.ai), Problem Statement 1.

## What it does

A shopping request arrives **one word at a time**: "black running shoes, size nine, under two thousand...". After every word the agent keeps a running reading of what the shopper wants (category, colour, size, brand, budget) and decides whether to **wait**, **search** the catalogue, or **commit** to one product right now. Committing early is rewarded; committing to the wrong product is punished harder. So the agent is built to prefer being late to being wrong, and to say what it did and did not understand.

It reads English, Hindi written in Roman letters (Hinglish), typos, spoken corrections ("black, no wait, white"), number words ("do hazaar tak"), and speech. It is **standard-library Python only** (no language model, no network, no installed packages), about 3 ms of CPU per request.

How it is scored (the organisers' `evaluate.py`): 0.4 for the right final answer, plus 0.6 times the share of the request still to come at the first right commit, minus 1.0 per wrong commit, minus 0.02 per search after the first. Reading every request right and never committing early scores exactly 40.0.

## Results

Measured on a fresh clone with the organisers' own scorer. **No wrong early commit in any of the 900 requests.**

| Test set | Requests | Score | Kit baseline | Accuracy |
|---|---|---|---|---|
| `dev` (the organisers' public set) | 300 | **40.4** | 20.0 | 0.977 |
| `dev_extra` (English, moderate) | 150 | **43.3** | 28.7 | 1.000 |
| `dev_extra_brutal` (English, very hard) | 150 | **22.3** | 1.8 | 0.567 |
| `dev_hinglish` (Hinglish, moderate) | 150 | **37.6** | 20.8 | 0.893 |
| `dev_hinglish_brutal` (Hinglish, very hard) | 150 | **23.5** | 5.4 | 0.607 |

The four extra sets were written from scratch by writers who saw only the catalogue (see [docs/data-and-benchmarks.md](docs/data-and-benchmarks.md)). The brutal sets are meant to be hard, and they are: the agent reads about 6 in 10 right, because it does **not** pretend to know words that no public source supplies. Full numbers, per-tag tables and costs: [`backend/outputs/report.md`](backend/outputs/report.md).

## Quick start

macOS, Linux, or Git Bash / WSL on Windows; Python 3.11 or newer and `curl` (the agent itself needs only Python).

```
./run.sh                    # sets up on the first run, starts the page and the API, opens your browser
./run.sh --voice            # the same, and installs the speech model so the microphone works in any browser
./run.sh evaluate --data backend/data/dev_hinglish.jsonl     # the organisers' scorer on one set
./run.sh ask "navy hoodie size M under 2000"                  # one request in the terminal, word by word
./run.sh trace "beige Loomsy sneakers size 10 under 3000 please"     # every stage on every word
./run.sh test                                                 # all 617 tests
```

`./run.sh --tldr` prints a short cheat sheet and `./run.sh --help` everything, so you need not read this page to use it. `run.sh` takes the options of each tool it runs (`evaluate`, `search`, `ask`, `trace`, `listen`, `report`, `test`) and of the server. Everything, including voice, uploading a test file, the catalogue search and troubleshooting, is in [docs/run-it.md](docs/run-it.md).

## The documents

| Read this | To learn |
|---|---|
| [docs/run-it.md](docs/run-it.md) | how to set up and use every part on any machine: the page, the terminal tools, voice, scoring a test file, the server, the tests |
| [docs/how-it-works.md](docs/how-it-works.md) | the approach, problem by problem: which file does what, which idea, which data, what we tried and dropped |
| [docs/worked-example.md](docs/worked-example.md) | **one request traced step by step** through every stage, with the files that act at each step |
| [docs/data-and-benchmarks.md](docs/data-and-benchmarks.md) | every dataset (source, licence, use), the five test sets, how scores are calculated, the latest numbers, the tests |
| [docs/stream-contract.md](docs/stream-contract.md) | the server's complete interface: endpoints, messages, errors, limits |
| [docs/abstract.md](docs/abstract.md) | the one-page abstract: impact, what was built, results, cost, innovation |
| [docs/architecture-note.md](docs/architecture-note.md) | the one-page architecture |
| [docs/history.md](docs/history.md) | how the project got here: the stage-by-stage notes, experiments and their results |

## How the agent thinks

```
word -> tokens -> correction -> reading -> state -> policy -> wait or commit      end of request: finish -> answer
```

| Stage | What it decides | Files in `backend/anticipatory/` |
|---|---|---|
| tokens | what this word is, cleaned up | `tokens.py` |
| correction | typo, Hindi word, possessive: rewrite it | `correction.py`, `spelling.py` |
| reading | which filter it fills and how sure we are | `slots.py`, `lexicon.py`, `numbers.py`, `sizes.py`, `grammar.py` |
| state | what the shopper wants now, after corrections; is it settled | `state.py`, `unknown.py` |
| policy | is it safe to commit now | `policy.py`, `risk.py`, `config.py` |
| the loop and the answer | the kit's `start / observe / finish`; the final search | `agent.py` |
| explaining | what the agent made of each word | `explain.py` |
| optional | words taught by use; speech to words; brand names by ear | `learned.py`, `speech.py`, `phonetic.py` |

`backend/agent.py` is the entry point the evaluator loads (the hybrid risk model: rules while a value is fresh, a 22-weight learned model once calm); `agent_heuristic.py` (rules only) and `agent_learned.py` (learned model only) are variants. The hybrid is the most cautious of the three, not the highest scoring (see the benchmarks page).

## Repository layout

```
run.sh start.command         the one front door (see Quick start); macOS double-click
backend/
  agent.py agent_heuristic.py agent_learned.py   entry points for evaluate.py
  anticipatory/    the agent package, with data/ (the 7 data files, see data-and-benchmarks.md)
  server/          optional FastAPI interface: REST, WebSocket, server-sent events, voice, upload, catalogue
  scripts/         ask.py, trace_request.py, listen.py, report.py, build_*.py, train_risk.py, ...
  tests/           617 tests
  data/            the four new test sets, their writers' sources (sources/) and the old sets (archive/)
  outputs/         committed results for all five sets, the generated report
  models/          the speech model (git-ignored, downloaded on demand)
  catalogue.csv dev.jsonl search.py evaluate.py README.md   the organisers' starter kit, never edited
frontend/          the web page (plain JavaScript, no build step)
docs/              the documents above
```

## The two stretch goals

**Speech to text.** In the page (the microphone button, any browser; the browser's own recogniser is used first when it has one, otherwise our Vosk) and in the terminal (`./run.sh listen`). Words reach the agent as soon as they cannot change any more, so it reacts in the middle of your sentence. The small speech model cannot say the shop's brand names, so brands are put back by sound and every substitution is shown. A second click pauses; ten seconds of silence also pauses; nothing is answered until you press Enter or the arrow. Details and limits: [docs/run-it.md](docs/run-it.md#5-voice) and [docs/how-it-works.md](docs/how-it-works.md#14-the-stretch-goals-and-the-extras).

**A tunable limit on wasted searches.** The first search of a request is free and each further one costs 0.02. `--max-wasted-searches N` (the slider in the page, a parameter of the API) caps the searches made while the request is still arriving: 0 means never search early (so never commit early). Measured: no limit ever caused a wrong commit.

## Data sources

Besides the organisers' catalogue, the agent reads seven data files. Four come from public sources (word frequencies, WordNet, Wikidata, the Hinglish dictionary) and three we made (number words, keyboard distances, the risk model), all built by the scripts in `backend/scripts/`. Full table with licences and sizes: [docs/data-and-benchmarks.md](docs/data-and-benchmarks.md#1-all-data-at-a-glance).

* **English word frequencies:** Peter Norvig's `count_1w.txt` (Google web corpus counts).
* **Synonyms:** Princeton WordNet 3.0 (used under the WordNet licence; Copyright 2006 Princeton University) and Wikidata (CC0).
* **Hinglish dictionary:** Dakshina (Google, CC BY-SA 4.0), MUSE (Facebook, CC BY-NC 4.0, **non-commercial**) and Wiktionary through kaikki.org (CC BY-SA). The file is a derivative: attribution and share-alike apply.
* **Number words, keyboard distances, the risk model:** written or computed by us; the risk model is trained on synthetic requests.
* **Speech model** (not in the repository): Vosk `vosk-model-small-en-in-0.4`, Apache 2.0. **Fonts:** Geist and Geist Mono (SIL Open Font License, licence file included).

## Known limits

* **Earliness is modest** (2.6 percent of a request on dev, against 16.3 percent possible): every faster setting we tried added wrong commits.
* **Synonyms no public source supplies are not understood** ("kicks", "floaters", rare colour names). The agent notices a word it cannot place, does not commit early on it, and answers at the end. This is why the two brutal sets score low.
* **A brand, size or colour the shop does not sell is flagged, never guessed**, and the answer says what it left out.
* **Not tested on the machine used for the final test:** real spoken audio, the browser microphone path, Chrome's own recogniser, and the visual layout of the page.
* The synthetic requests that train the risk model copy the *rates* of the kit's dev set, and the committed risk model is slightly older than the last reader changes (retraining gives a close, not identical, model; no difference in wrong commits).
