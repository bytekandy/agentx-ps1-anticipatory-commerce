# Run it: on any machine, every way

This page shows how to set the project up and use it: the web page, the terminal tools, the microphone, scoring a test file, the stream server, and the tests. Every command here was run on a fresh clone of the repository (Linux, Python 3.14.10) and worked. How the agent thinks is in [how-it-works.md](how-it-works.md); one request traced step by step is in [worked-example.md](worked-example.md).

## 1. What you need

| Need | For | Notes |
|---|---|---|
| Python 3.11 or newer | the setup scripts and the server | The agent itself needs Python only: no packages at all. It was developed and tested on Python 3.14. |
| `curl` | `run.sh` only | Used to check that the servers are up. |
| A web browser | the web page | Any modern browser. The microphone button works in any browser with a microphone. |
| A network connection | the first setup only | To install the server packages (about 36 MB) and, for voice, the speech model (37 MB download). After that, everything runs offline, except Chrome's own speech recognition (see section 5). |
| A microphone | voice only | Optional. |

Works on Linux, macOS, and Windows through Git Bash or WSL. Python 3.11 or newer is needed, and `python3` must be on the path.

## 2. The quickest start

Open a terminal in the repository folder and run:

```
./run.sh
```

What happens:

1. **First run only:** it creates a private virtual environment in `backend/.venv` and installs the server packages from `backend/requirements-server.txt` into it. Nothing is installed system-wide. (Measured: 75 seconds including the full test run, most of it the test suite.)
2. It starts the API on `http://127.0.0.1:8765` and the web page on `http://127.0.0.1:5173`, connected to each other.
3. It opens your default browser at `http://127.0.0.1:5173/?api=http://127.0.0.1:8765`.

Stop both with **Ctrl-C**. On macOS you can instead double-click `start.command`.

If no browser opens (for example on a remote machine), run `./run.sh --no-browser` and open the address it prints yourself.

The first run also installs the speech package and the 37 MB speech model, so the microphone works in every browser.
If that download fails (for example offline), the app still starts and tells you so.
To skip it (typing only, smaller install), use `./run.sh --no-voice`.

This also installs the speech package and downloads the 37 MB speech model into `backend/models/` (55 MB on disk). It is safe to repeat; nothing is downloaded twice.

## 3. Everything `run.sh` can do

`run.sh` is the one front door. With no word first it serves the web page. With a tool name first, it sets things up if needed and then runs that tool with **your options passed straight through**. Tools run from the folder you called them from, so a file path you type means what you typed.

**Help without reading this page:** `./run.sh --tldr` prints a short cheat sheet of the commands you will use most, `./run.sh --help` prints every command and option, and `./run.sh TOOL --help` (for example `./run.sh evaluate --help`) shows the options of one tool.

| Command | Runs | Example |
|---|---|---|
| `./run.sh` or `./run.sh serve` | the API and the page | `./run.sh --no-voice --no-browser` |
| `./run.sh evaluate [options]` | `backend/evaluate.py`, the organisers' scorer | `./run.sh evaluate --data my_file.jsonl --limit 50` |
| `./run.sh search WORDS` | `backend/search.py`, the kit's catalogue search | `./run.sh search black running shoes` |
| `./run.sh ask "request" [options]` | `backend/scripts/ask.py`, one request in the terminal | `./run.sh ask "navy hoodie size M under 2000"` |
| `./run.sh trace "request"` | `backend/scripts/trace_request.py`, every stage of the agent on every word | `./run.sh trace "beige Loomsy sneakers size 10 under 3000 please"` |
| `./run.sh listen [options]` | `backend/scripts/listen.py`, speak a request | `./run.sh listen --once` |
| `./run.sh report [options]` | `backend/scripts/report.py`, regenerate `backend/outputs/` | `./run.sh report --no-variants` |
| `./run.sh test [module]` | the test suite | `./run.sh test tests.test_slots` |

Options for **serving** (anything `run.sh` does not recognise goes to the server):

| Option | Meaning |
|---|---|
| `--no-voice` | skip the speech package and model (they are installed by default) |
| `--no-browser` | do not open a browser |
| `--backend-port N` (or `--port N`) | the API port (default 8765) |
| `--frontend-port N` | the page port (default 5173) |
| `--api-key SECRET` | require this key on the API (see section 8) |
| `--cors-origin URL` | allow another web page to call the API |
| `--verbose` | log every request |

The same ports and switch can be set with the variables `BACKEND_PORT`, `FRONTEND_PORT` and `NO_BROWSER=1`. `PYTHON=/path/to/python` chooses the interpreter used to create the environment.

`evaluate.py` takes `--agent`, `--data`, `--limit`, `--log` and `--no-baseline`. When you give no `--agent`, `run.sh` uses our `agent.py` (the kit's own default is its slow baseline). A bare agent file name such as `agent_heuristic.py` is found next to `evaluate.py`. `agent.py` itself takes no options: it is the small adapter that `evaluate.py` loads.

## 4. The web page

After `./run.sh`, the page has:

| Part | What it does |
|---|---|
| **The input bar** | Type a request. A word is sent to the agent each time you type a space, and it cannot be taken back (say a correction instead: "black, no wait, white"). The arrow appears when there is something to send; Enter sends too. **+** starts a new query. |
| **Your words** | One chip per word. A solid chip means the reading is settled; a dashed chip means the agent is still waiting; a black chip is the word where the agent committed to a product. |
| **The agent's slots** | Category, colour, size, brand and budget as the agent understands them after the latest word, a confidence bar, and why it is holding back (for example "a correction is on its way"). |
| **What the agent made of each word** | One row per word with a tag: *understood*, *corrected* (a misspelling read as a shop word), *translated* (a Hindi word read through its English meaning), *guessed*, *cue* ("size", "under"), *correction cue* ("oops"), *not in the shop*, or *ignored*. A line below the list counts them. A row shows the reading **at the moment the word arrived**: "2000" shows *guessed* until "tak" arrives after it. |
| **The answer cards** | The early commit, if there was one, then the final answer, then (for a replayed test request) the score card. If the shop had nothing that fits everything, the card says what the answer gave up, for example "colour: asked blue, the answer is black". "This is what I wanted" teaches the agent from that request (the learned lexicon). |
| **Samples** | A dropdown of the five test files, then the requests in the chosen file. Click one to replay it at the pace set by "Pause per word", scored with the organisers' scorer. **Upload file** loads your own test file (section 6). |
| **The model menu** (Hybrid, Rules, Learned) | Picks the risk model. The **Wasted searches** slider limits how many searches the agent may spend while the request arrives (0 means it never commits early; the last notch means no limit). |
| **Catalogue** (top bar) | A large search over the shop's 1,074 products. Type part of words ("snea black") and the list narrows as you type. |
| **Results** (top bar) | The saved scores for any of the five sets, or for the file you uploaded, with a by-tag table and the kit baseline next to ours. |
| **API key / Light mode** (top bar) | The key box is only needed if the server was started with `--api-key`. Light mode is remembered by the browser. |

## 5. Voice

There are two ways to turn speech into words, and the page chooses for you.

| | The browser's own recogniser | Our Vosk recogniser |
|---|---|---|
| **When it is used** | When the browser has one (Chrome, Edge). It is tried first. | When the browser has none (Firefox and others), or when the browser's fails (offline, blocked). Add `?voice=server` to the address to force it. |
| **Where it runs** | In the browser. Chrome sends the audio to Google's servers. | On this machine only. Nothing leaves it. |
| **Needs** | Nothing installed. | Installed by `./run.sh` on the first run (package and 37 MB model); `--no-voice` skips it. |
| **Brand names** | Not specially handled: "Loomsy" may come out as "lumsy". | The small model has no pronunciations for the shop's brands, so a step called the brand ear puts a brand back when what was heard *sounds like* exactly one brand ("looms see" becomes Loomsy). Each substitution is shown. Two brands, Audora and Horavo, are too short to match safely. |
| **When a request ends** | You click the mic again. | Ten seconds of silence after you have spoken, or you click again. |

How to use the microphone button:

1. **First click:** start listening. The status line shows what it hears. Words go to the agent as they become stable, so the agent reacts in the middle of your sentence.
2. **Second click:** pause. It does *not* send an answer, so you can finish the request by typing. Press **Enter** or the **arrow** for the answer, or click the mic to carry on.
3. **Ten seconds of silence** also pauses it; if nothing at all was said for ten seconds, it stops by itself.
4. The browser asks for microphone permission the first time. It works on `localhost` and `127.0.0.1`, and on `https` addresses.

In the terminal the same recogniser is `./run.sh listen`. A silence of ten seconds ends the request and prints the answer; ten seconds of nothing stops it. Useful options: `--once` (stop after one request), `--wav FILE` (read a 16-bit mono recording instead of the microphone), `--pause SECONDS` (change the ten seconds), `--no-brand-ear`, `--open-vocabulary` (do not limit the recogniser to the shop's words), `--download` (fetch the model), `--agent` and `--max-wasted-searches`. The terminal microphone needs the PortAudio system library (the `sounddevice` package uses it); the page does not.

What we could not test on the machine used for the final test: real spoken audio, the microphone permission and audio path in a real browser, and Chrome's built-in recogniser. The server side of voice (the model loading, partial results, the silence rules) was tested with the real Vosk model and with scripted audio.

## 6. Score a test file (for example the organisers' one)

A test file is in the organisers' format: one JSON object per line, with `words` (or `text`) and, to be scored, `target` (a product id). `filters`, `earliest`, `tags` and `id` are used when present. A JSON array of such objects, or plain text with one request per line (listed but not scorable), also loads.

**From the terminal** (this is the official scorer and the number that counts):

```
./run.sh evaluate --data path/to/their_file.jsonl
./run.sh evaluate --data path/to/their_file.jsonl --log per_request.jsonl --no-baseline
```

It prints accuracy, wrong early commits, earliness, searches, latency and the score, with the kit baseline beside it, then a table by tag.

**From the page:** open **Samples**, press **Upload file**, choose the file (up to 5 MB and 2,000 requests). It appears as "your file: name" in the Samples dropdown (click a request to replay it with its score card) and in **Results** (the whole file scored, with the baseline). The server keeps the uploaded file in memory until it restarts. Uploading `backend/dev.jsonl` gives 40.4 over 300 requests, exactly what the terminal gives.

## 7. The terminal without any setup

The agent uses only the Python standard library, so from `backend/` you can run it with nothing installed:

```
cd backend
python evaluate.py --agent agent.py                                   # score on the kit's dev file
python evaluate.py --agent agent.py --data data/dev_extra_brutal.jsonl
python evaluate.py --agent agent_heuristic.py                         # the rules-only variant
python evaluate.py --agent agent_learned.py                           # the learned-model-only variant
python scripts/ask.py "beige Loomsy sneakers size 10 under 3000"      # one request, word by word
python search.py white Pacevo sneakers                                # the kit's search
python scripts/report.py                                              # regenerate backend/outputs/ (about 30 seconds)
```

`ask.py` prints, for each word, what the agent made of it and what it knows so far (with a "holding back" reason while it waits), then a recap and the final answer, and says when the answer had to give something up. Options: `--agent hybrid|heuristic|learned` and `--max-wasted-searches N`.

## 8. The server, directly

`run.sh` starts the server for you; to run it yourself (after `pip install -r requirements-server.txt` in an environment of your own):

```
cd backend
python -m server --static ../frontend      # the page and the API together on http://127.0.0.1:8765/ (API docs at /docs)
```

Options: `--host`, `--port` (0 picks a free port), `--static DIR`, `--api-key KEY` (or the `STREAM_API_KEY` variable), `--cors-origin URL` (repeatable), `--no-local-cors`, `--timeout-keep-alive S`, `--verbose`. The server listens on this machine only, and refuses to listen on any other address without an API key. With a key, every endpoint except `/api/health` needs it as the header `X-API-Key`, a bearer token, or `?api_key=`; the page has a box for it.

A small client is included: `python scripts/stream_client.py --live "beige Loomsy sneakers size 10 under 3000"` (WebSocket), `--rest` (one stateless request per word), `--replay-example dev-0006` (server-sent events). Every endpoint, message and error is in [stream-contract.md](stream-contract.md).

## 9. Run the tests

```
./run.sh test                          # all 617 tests (about 70 seconds)
./run.sh test tests.test_explain       # one file
```

Tests that need the optional server packages are skipped if they are missing; one test that uses the real speech model is skipped until the model is installed. What each test file covers is in [data-and-benchmarks.md](data-and-benchmarks.md).

## 10. Rebuild the data files (optional)

The shipped data files are committed, so none of this is needed to run anything. To rebuild them you need a network and `pip install -r backend/requirements-build.txt` (NLTK, for the WordNet step):

| Script | Rebuilds |
|---|---|
| `scripts/build_wordnet_lexicon.py` | `anticipatory/data/generated_lexicon.json` |
| `scripts/build_wikidata_lexicon.py` | `anticipatory/data/wikidata_lexicon.json` |
| `scripts/build_hinglish_dictionary.py` | `anticipatory/data/hinglish_dictionary.tsv` |
| `scripts/build_number_words.py` | `anticipatory/data/number_words.tsv` |
| `scripts/build_keyboard_distances.py` | `anticipatory/data/keyboard_distance.tsv` |
| `scripts/train_risk.py` | `anticipatory/data/risk_model.json` (about two minutes, pure Python) |
| `scripts/build_blind.py` | a test set from hand-written requests |

Note on `train_risk.py`: it is deterministic, but the committed `risk_model.json` was trained earlier in the project, before the final reader changes, so retraining gives a close but not identical model. We compared the two on all five test sets and on 6,000 fresh synthetic requests: no difference in wrong early commits, and scores within 0.1 except `dev_extra` (+0.6 for the retrained one). We kept the committed model. Where each file comes from and why is in [data-and-benchmarks.md](data-and-benchmarks.md).

## 11. When something goes wrong

| What you see | Why, and what to do |
|---|---|
| `error: port 8765 is already in use` | Another copy is running. Stop it, or use `--backend-port` and `--frontend-port`. |
| `error: Python 3.11 or newer not found` | Install a newer Python, or set `PYTHON=/path/to/python`. |
| `error: curl not found` | Install curl, or run `./backend/setup.sh` and `./frontend/run.sh` yourself. |
| Dependency install fails | Check the network; delete `backend/.venv` and run again. |
| The page says it cannot connect | The API is not running, or the page was opened as a file. Start it with `./run.sh`, or open the address `run.sh` prints. A wrong API key is refused the same way. |
| 401 from the API | The server was started with `--api-key`; paste the key into the page's "API key" box, or send the header. |
| The mic button says the microphone is blocked | Allow the microphone in the address bar. It only works on `localhost`, `127.0.0.1` or `https`. |
| "voice_unavailable" or "no speech model" | Run `./run.sh` without `--no-voice` (or `python scripts/listen.py --download` in `backend/`). |
| The mic stops after ten seconds of nothing | That is the design: ten seconds without a word stops it. Click again. |
| The terminal microphone fails | `listen.py` needs `sounddevice` and the PortAudio library; use `--wav FILE`, or use the page's microphone. |
| Uploaded file shows no score | Its requests have no `target`, or a `target` that is not a product id in the catalogue. Only requests with a known target are scored. |

## 12. What the final test measured

| | |
|---|---|
| Fresh clone, first `./run.sh test` (environment, install, 611 tests) | 75 seconds |
| `./run.sh` from nothing to both servers up | 22 seconds |
| Private environment on disk / speech model on disk | 36 MB / 55 MB |
| Server packages installed | fastapi 0.165.0, uvicorn 0.55.0, httpx 0.29.0, httpx-sse 0.4.3, pydantic 2.14.4, starlette 1.10.0, websockets 17.4 |
| Speech packages | vosk 0.3.45, sounddevice 0.5.6 |
| Catalogue search | about 3 ms per keystroke |
| Voice socket ready (real model) | 201 ms |
