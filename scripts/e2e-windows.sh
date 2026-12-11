#!/usr/bin/env bash
# Test the Windows portable build from Fathom.
#
# Builds the zip here (the build is a cross-build: it only downloads and unpacks), copies it to a
# Windows machine over SSH, starts it there, and runs the browser scripts in scripts/e2e/ against
# it through an SSH tunnel, using Fathom's Playwright browser. Nothing is installed on the Windows
# machine; everything lives in %LOCALAPPDATA%\MediaParser-e2e and is replaced on each start.
#
#   scripts/e2e-windows.sh                 build, deploy, start, run the default scripts, stop
#   scripts/e2e-windows.sh start           build + deploy + start, leave it running (tunnel on $WIN_PORT)
#   scripts/e2e-windows.sh run a.mjs ...   run scripts against the running copy
#   scripts/e2e-windows.sh stop            stop the copy on Windows and close the tunnel
#
# Needs: `ssh $WIN_HOST` working with key auth and landing in PowerShell (Windows OpenSSH).
set -euo pipefail
cd "$(dirname "$0")/.."

WIN_HOST="${WIN_HOST:-maelstrom}"
WIN_PORT="${WIN_PORT:-5077}"
VERSION="${VERSION:-e2e}"
OUT="e2e-out/shots-win"
PIDFILE="e2e-out/win-ssh.pid"
LOG="e2e-out/win-app.log"
DEFAULT_SCRIPTS=(smoke.mjs check-odd-files.mjs flow-duplicates.mjs flow-banner.mjs check-selection.mjs check-view-modes.mjs)
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=8 "$WIN_HOST")

remote_stop() {
  "${SSH[@]}" 'Get-Process | Where-Object { $_.Path -like "*\MediaParser-e2e\*" } | Stop-Process -Force -ErrorAction SilentlyContinue' >/dev/null 2>&1 || true
}

stop() {
  remote_stop
  if [ -f "$PIDFILE" ]; then kill "$(cat "$PIDFILE")" 2>/dev/null || true; rm -f "$PIDFILE"; fi
}

start() {
  mkdir -p e2e-out "$OUT"
  echo "building..."
  .venv/bin/python scripts/build-windows.py --version "$VERSION" >e2e-out/win-build.log 2>&1 \
    || { tail -20 e2e-out/win-build.log; exit 1; }
  stop
  echo "copying to $WIN_HOST..."
  "${SSH[@]}" 'New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\MediaParser-e2e" | Out-Null'
  scp -q -o BatchMode=yes "dist/MediaParser-Windows-v$VERSION.zip" "$WIN_HOST:AppData/Local/MediaParser-e2e/build.zip"
  # tar ships with Windows 10+ and is several times faster than Expand-Archive
  "${SSH[@]}" '$d="$env:LOCALAPPDATA\MediaParser-e2e"; if (Test-Path "$d\app") { Remove-Item -Recurse -Force "$d\app" }; New-Item -ItemType Directory "$d\app" | Out-Null; tar -xf "$d\build.zip" -C "$d\app"; if ($LASTEXITCODE -ne 0) { exit 1 }'
  echo "starting..."
  nohup ssh -o BatchMode=yes -o ExitOnForwardFailure=yes -L "$WIN_PORT:127.0.0.1:$WIN_PORT" "$WIN_HOST" \
    "cd \"\$env:LOCALAPPDATA\\MediaParser-e2e\\app\\MediaParser\"; cmd /c \"MediaParser.bat --no-browser --port $WIN_PORT\" 2>&1" \
    >"$LOG" 2>&1 </dev/null &
  echo $! >"$PIDFILE"
  for _ in $(seq 1 60); do
    [ "$(curl -s -m 3 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$WIN_PORT/api/worker-health" || true)" = "200" ] && { echo "up on http://127.0.0.1:$WIN_PORT"; return 0; }
    sleep 1
  done
  echo "the Windows copy did not answer; see $LOG"; tail -15 "$LOG"; stop; exit 1
}

run() {
  local rc=0
  for script in "$@"; do
    echo "== $script"
    E2E_URL="http://127.0.0.1:$WIN_PORT" E2E_OUT="$OUT" /opt/node/bin/node "scripts/e2e/$script" || rc=1
  done
  return $rc
}

case "${1:-all}" in
  start) start ;;
  stop)  stop ;;
  run)   shift; run "$@" ;;
  all)   start; trap stop EXIT; run "${DEFAULT_SCRIPTS[@]}" ;;
  *)     echo "usage: $0 [all|start|run FILE...|stop]"; exit 2 ;;
esac
