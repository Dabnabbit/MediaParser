#!/usr/bin/env bash
# Run the app against scratch data and drive it with a browser script.
#
#   scripts/e2e.sh             # start app, run scripts/e2e/smoke.mjs, stop app
#   scripts/e2e.sh run FILE    # same, with another script from scripts/e2e/
#   scripts/e2e.sh start       # start the app and leave it running (prints the URL)
#   scripts/e2e.sh stop        # stop an app left running by `start`
#
# The app runs from .venv on 127.0.0.1:$E2E_PORT (default 5057) with
# MEDIAPARSER_DATA_DIR pointing at a fresh folder under e2e-out/, so the dev database
# and storage are never touched. The browser is the Playwright server already running
# on this host (container "playwright-fathom", ws://127.0.0.1:3210/, host network); the
# client library is in /root/pw-browser. Screenshots land in e2e-out/shots/.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
PORT="${E2E_PORT:-5057}"
OUT="$ROOT/e2e-out"
DATA="$OUT/data"
PIDFILE="$OUT/app.pid"
NODE="${NODE:-/opt/node/bin/node}"

stop_app() {
  [ -f "$PIDFILE" ] || return 0
  local pid; pid=$(cat "$PIDFILE")
  kill "$pid" 2>/dev/null || true
  for _ in $(seq 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
  rm -f "$PIDFILE"
}

start_app() {
  stop_app
  rm -rf "$DATA"; mkdir -p "$DATA" "$OUT/shots"
  MEDIAPARSER_DATA_DIR="$DATA" OUTPUT_DIR="$DATA/output" FLASK_ENV=production \
    .venv/bin/python run.py --standalone --no-browser --port "$PORT" >"$OUT/app.log" 2>&1 &
  echo $! >"$PIDFILE"
  for _ in $(seq 50); do
    curl -sf "http://127.0.0.1:$PORT/api/worker-health" >/dev/null && return 0
    kill -0 "$(cat "$PIDFILE")" 2>/dev/null || break
    sleep 0.2
  done
  echo "app did not start; see $OUT/app.log" >&2; tail -20 "$OUT/app.log" >&2; exit 1
}

run_script() {
  E2E_URL="http://127.0.0.1:$PORT" E2E_OUT="$OUT/shots" E2E_SAMPLES="${E2E_SAMPLES:-$ROOT/tests/e2e-samples}" \
    "$NODE" "$ROOT/scripts/e2e/$1"
}

case "${1:-all}" in
  start) start_app; echo "http://127.0.0.1:$PORT (data: $DATA, log: $OUT/app.log)" ;;
  stop)  stop_app ;;
  run)   start_app; trap stop_app EXIT; run_script "$2" ;;
  all)   start_app; trap stop_app EXIT; run_script smoke.mjs ;;
  *) echo "usage: $0 [all|run FILE|start|stop]" >&2; exit 2 ;;
esac
