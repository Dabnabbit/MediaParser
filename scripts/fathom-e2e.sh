#!/usr/bin/env bash
# Run the app and a browser smoke test on the Fathom build host.
#
#   scripts/fathom-e2e.sh            # sync, build image, start app, run scripts/e2e/smoke.mjs
#   scripts/fathom-e2e.sh run FILE   # run another script from scripts/e2e/ against the running app
#   scripts/fathom-e2e.sh stop       # remove the test container
#
# Fathom (LXC 105) already runs a Playwright 1.65 server on 127.0.0.1:3210 (container
# "playwright-fathom", host network); the client library is in /root/pw-browser. The app
# runs in its own container with a scratch database, so no real data is touched.
# `docker build` cannot run RUN steps inside this LXC (AppArmor), so the image is made with
# `docker run --security-opt apparmor=unconfined` + `docker commit`, as the Playwright
# container itself is run.
set -euo pipefail
HOST="${FATHOM_HOST:-root@192.168.50.114}"
PORT="${E2E_PORT:-5057}"
REMOTE=/root/mediaparser-test
cd "$(dirname "$0")/.."

on_host() { ssh -o BatchMode=yes "$HOST" "$@"; }

run_script() {
  on_host "mkdir -p /root/mediaparser-e2e"
  scp -q "scripts/e2e/$1" "$HOST:/root/mediaparser-e2e/"
  on_host "cd /root/mediaparser-e2e && /opt/node/bin/node $1"
  mkdir -p e2e-out && scp -q "$HOST:/root/mediaparser-e2e/out/*.png" e2e-out/ 2>/dev/null || true
}

case "${1:-all}" in
  stop) on_host "docker rm -f mediaparser-test >/dev/null 2>&1 || true" ;;
  run)  run_script "$2" ;;
  all)
    rsync -az --delete --exclude .venv --exclude instance --exclude storage --exclude exiftool_files \
      --exclude .git --exclude old --exclude logs --exclude build --exclude dist --exclude .build-cache \
      --exclude e2e-out --exclude __pycache__ --exclude .pytest_cache ./ "$HOST:$REMOTE/"
    on_host "set -e; docker rm -f mp-build mediaparser-test >/dev/null 2>&1 || true
      docker run --name mp-build --security-opt apparmor=unconfined -v $REMOTE:/src:ro python:3.12-slim bash -c '
        set -e; apt-get update -qq && apt-get install -y -qq --no-install-recommends exiftool ffmpeg libmagic1 curl >/dev/null 2>&1
        mkdir /app && cp -r /src/. /app && cd /app && pip install -q --no-cache-dir -r requirements.txt
        mkdir -p instance storage logs /output'
      docker commit -c 'WORKDIR /app' mp-build mediaparser-test >/dev/null && docker rm mp-build >/dev/null
      docker run -d --name mediaparser-test --network host --security-opt apparmor=unconfined -e OUTPUT_DIR=/output \
        mediaparser-test python run.py --standalone --no-browser --port $PORT >/dev/null
      sleep 7; curl -sf http://127.0.0.1:$PORT/api/worker-health"
    echo
    run_script smoke.mjs
    ;;
  *) echo "usage: $0 [all|run FILE|stop]" >&2; exit 2 ;;
esac
