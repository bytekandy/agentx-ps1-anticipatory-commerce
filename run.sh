#!/usr/bin/env bash
# The one front door: run the whole app, or any of the project's tools, with their own options.
# macOS, Linux, or Git Bash / WSL on Windows. On macOS you can also double-click start.command.
#
#   ./run.sh [serve]             set up if needed, start the API and the page, open it in your browser (default)
#   ./run.sh evaluate [options]  the organisers' scorer, with its options: --agent FILE (default: our agent.py),
#                                --data FILE, --limit N, --log FILE, --no-baseline
#   ./run.sh search WORDS        the kit's catalogue search: ./run.sh search black running shoes
#   ./run.sh ask "request" [options]    one request in the terminal, word by word, with what the agent made of each
#   ./run.sh trace "request"     every stage of the agent on every word of one request (docs/worked-example.md)
#   ./run.sh listen [options]    speak a request in the terminal (installs the speech package and model first)
#   ./run.sh report [options]    regenerate backend/outputs/ (results and report.md) for all five sets
#   ./run.sh test [options]      the test suite (python -m unittest options, e.g. tests.test_slots)
#   (agent.py takes no options: it is the adapter evaluate.py loads. `./run.sh evaluate --agent agent_heuristic.py`
#   picks another one; `--agent file.py:ClassName` works too.)
#
# Options for serving:
#   (the speech package and its 37 MB model are installed on the first run, so the microphone works in any
#   browser; if that download fails the app still starts, without the server's speech)
#   ./run.sh --no-voice          skip the speech package and model (typing only, smaller install)
#   ./run.sh --backend-port 9000 --frontend-port 3000      other ports (--port is the backend's)
#   ./run.sh --no-browser        do not open a browser
#   ./run.sh --api-key SECRET --cors-origin http://localhost:3000     any other option goes to `python -m server`
#   BACKEND_PORT=9000 FRONTEND_PORT=3000 NO_BROWSER=1 ./run.sh        the same ports and switch as variables
#
# Help:
#   ./run.sh --help              this text
#   ./run.sh --tldr              the short cheat sheet: the commands you will use most
#   ./run.sh TOOL --help         the options of one tool (evaluate, search, ask, trace, listen, report, test)
#
# Needs Python 3.11 or newer and curl. The first run creates backend/.venv and installs the
# server packages into it. Ctrl-C stops both.
set -euo pipefail

caller_dir="$PWD"          # tools run from here, so a path you type means what you typed
cd "$(dirname "${BASH_SOURCE[0]}")"
root="$PWD"

die() { echo "error: $*" >&2; exit 1; }
# Help comes first, so it works before anything is installed. Only a first argument counts:
# `./run.sh evaluate --help` is the tool's own help.
case "${1:-}" in
    -h|--help|help) sed -n '2,/^set /{/^#/s/^# \{0,1\}//p;}' run.sh; exit 0 ;;
    --tldr|tldr) cat <<'TLDR'
run.sh in short (./run.sh --help for everything)

  ./run.sh                          start the page and the API, open the browser (first run sets up)
  ./run.sh --no-voice               skip the speech model (the microphone is installed by default)
  ./run.sh --no-browser             do not open a browser
  ./run.sh --backend-port N --frontend-port N     other ports

  ./run.sh evaluate --data FILE     score the agent on a test file (--limit N, --agent FILE, --log FILE)
  ./run.sh ask "navy hoodie M under 2000"         one request, word by word, with what was understood
  ./run.sh trace "request"          every stage on every word
  ./run.sh search black running shoes             the catalogue search
  ./run.sh listen                   speak a request in the terminal
  ./run.sh report                   regenerate outputs/report.md for the five sets
  ./run.sh test [tests.test_slots]  the tests

  ./run.sh TOOL --help              the options of one tool
  Needs Python 3.11+ and curl. Ctrl-C stops the app. More: docs/run-it.md
TLDR
        exit 0 ;;
esac
# A tool instead of the app: set up, then run it with the options it was given, untouched.
tool="${1:-}"
case "$tool" in
    evaluate|search|ask|trace|listen|report|test)
        shift
        setup_flags=(--setup-only); [ "$tool" = listen ] && setup_flags+=(--voice)
        ./backend/setup.sh "${setup_flags[@]}" >/dev/null
        py="$root/backend/.venv/bin/python"; [ -x "$root/backend/.venv/Scripts/python.exe" ] && py="$root/backend/.venv/Scripts/python.exe"
        case "$tool" in
            evaluate)
                cd "$caller_dir"
                # an agent given as a bare file name is looked for next to evaluate.py, as `--agent agent.py` is documented
                case " $* " in *" --agent "*|*" --agent="*) ;; *) set -- --agent "$root/backend/agent.py" "$@" ;; esac
                args=(); prev=""
                for a in "$@"; do
                    if [ "$prev" = "--agent" ] && [ ! -e "$a" ] && [ -e "$root/backend/${a%%:*}" ]; then a="$root/backend/$a"; fi
                    args+=("$a"); prev="$a"
                done
                exec "$py" -W ignore "$root/backend/evaluate.py" "${args[@]}" ;;
            search) cd "$caller_dir"; exec "$py" -W ignore "$root/backend/search.py" "$@" ;;
            ask) cd "$caller_dir"; exec "$py" -W ignore "$root/backend/scripts/ask.py" "$@" ;;
            trace) cd "$caller_dir"; exec "$py" -W ignore "$root/backend/scripts/trace_request.py" "$@" ;;
            listen) cd "$caller_dir"; exec "$py" -W ignore "$root/backend/scripts/listen.py" "$@" ;;
            report) cd "$caller_dir"; exec "$py" -W ignore "$root/backend/scripts/report.py" "$@" ;;
            test) cd "$root/backend"; [ $# -gt 0 ] || set -- discover -s tests -t .
                  exec "$py" -W ignore -m unittest "$@" ;;
        esac ;;
    serve) shift; case "${1:-}" in -h|--help) exec "$root/run.sh" --help ;; esac ;;
esac

backend_port="${BACKEND_PORT:-8765}"
frontend_port="${FRONTEND_PORT:-5173}"
voice_flag=(--voice)
server_args=()
while [ $# -gt 0 ]; do
    case "$1" in
        --voice) voice_flag=(--voice); shift ;;
        --no-voice) voice_flag=(); shift ;;
        --no-browser) NO_BROWSER=1; shift ;;
        --backend-port|--port) [ $# -ge 2 ] || die "$1 needs a value"; backend_port="$2"; shift 2 ;;
        --frontend-port) [ $# -ge 2 ] || die "$1 needs a value"; frontend_port="$2"; shift 2 ;;
        *) server_args+=("$1"); shift ;;
    esac
done
command -v curl >/dev/null || die "curl not found; install it, or run backend/setup.sh and frontend/run.sh yourself"

api="http://127.0.0.1:$backend_port"
page="http://127.0.0.1:$frontend_port/?api=$api"

up() { curl -s -o /dev/null --max-time 1 "$1"; }
up "$api/api/health" && die "port $backend_port is already in use (another copy running?); set BACKEND_PORT"
up "http://127.0.0.1:$frontend_port/" && die "port $frontend_port is already in use; set FRONTEND_PORT"

if ! ./backend/setup.sh --setup-only ${voice_flag[@]+"${voice_flag[@]}"}; then
    [ ${#voice_flag[@]} -gt 0 ] || exit 1
    echo "warning: the speech package or model did not install (offline?); starting without server speech." >&2
    echo "         Browsers with their own speech recognition still work. Retry later with ./run.sh" >&2
    ./backend/setup.sh --setup-only
fi

pids=()
cleanup() {
    trap - EXIT INT TERM
    for pid in ${pids[@]+"${pids[@]}"}; do kill "$pid" 2>/dev/null || true; done
    wait 2>/dev/null || true
    echo "stopped"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

SETUP_QUIET=1 ./backend/setup.sh --api-only --port "$backend_port" ${server_args[@]+"${server_args[@]}"} & pids+=($!)
for _ in $(seq 1 60); do
    up "$api/api/health" && break
    kill -0 "${pids[0]}" 2>/dev/null || die "the backend stopped while starting (see the output above)"
    sleep 0.5
done
up "$api/api/health" || die "the backend did not answer on $api within 30 seconds"

./frontend/run.sh --port "$frontend_port" --api "$api" >/dev/null 2>&1 & pids+=($!)
for _ in $(seq 1 20); do up "http://127.0.0.1:$frontend_port/" && break; sleep 0.25; done
up "http://127.0.0.1:$frontend_port/" || die "the page server did not start on port $frontend_port"

echo
echo "  App:      $page"
echo "  API docs: $api/docs"
echo "  Ctrl-C to stop both."
echo

if [ -z "${NO_BROWSER:-}" ]; then
    if command -v open >/dev/null; then open "$page"
    elif command -v xdg-open >/dev/null; then xdg-open "$page" >/dev/null 2>&1 || true
    elif command -v explorer.exe >/dev/null; then explorer.exe "$page" || true
    fi
fi

# Stop when either server stops.
while kill -0 "${pids[0]}" 2>/dev/null && kill -0 "${pids[1]}" 2>/dev/null; do sleep 1; done
die "a server stopped unexpectedly"
