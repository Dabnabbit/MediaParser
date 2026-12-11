# MediaParser Project Context

## Where the project lives

The working copy is `/home/dab/Projects/MediaParser` on Fathom (LXC 105, `192.168.50.114`).
The checkout at the same path on Maelstrom (WSL) and `/mnt/d/Work/Scripts/MediaParser` are
old copies: do not edit them.

- Remotes: `local` is Gitea (`gitea.lan`, the normal remote, all branches); `origin` is GitHub
  (`main` only; a push to GitHub `main` builds and publishes the Docker image).
- The container is shared with other projects; check before starting heavy parallel work.

## Running Services

### Standalone mode (single command)
```bash
./quickstart.sh                  # Full setup + launch (for testers)
.venv/bin/python run.py --standalone          # If already set up
.venv/bin/python run.py --standalone --port 8080 --no-browser
```
Starts Flask + Huey consumer in one process. Huey worker threads run as daemon
threads inside the Flask process. Werkzeug reloader is disabled (would duplicate
consumer threads). Use two-process mode for hot-reload during development.

### Two-process mode (development)
```bash
.venv/bin/python run.py          # Flask dev server (debug + reloader on)
.venv/bin/python run_worker.py   # Huey worker (separate terminal)
```

### Docker (production)
```bash
cp .env.production .env   # Set SECRET_KEY and TIMEZONE
# Edit docker-compose.yml media mount path
docker compose pull
docker compose up -d
```

### `run.py` flags
| Flag | Description |
|------|-------------|
| `--standalone` | Embed Huey consumer as daemon threads (single process) |
| `--no-browser` | Don't auto-open browser (standalone only) |
| `--port PORT` | Listen port (default: 5000) |
| `--host HOST` | Bind address (default: 127.0.0.1). There is no login; use `0.0.0.0` only on a trusted network |

Without `--standalone`, behavior is identical to before (debug on, reloader on,
no embedded consumer). `gunicorn run:app` still works — argparse only runs
inside `__main__`.

### `launcher.py` flags (portable desktop build)
| Flag | Default | Description |
|------|---------|-------------|
| `--port PORT` | 5000 | Listen port |
| `--host HOST` | 127.0.0.1 | Bind address |
| `--no-browser` | off | Don't open the browser once the server is up |
| `--workers N` | 2 | Huey worker thread count |
| `--max-upload-mb N` | 500 | Max upload size per request (MB) |
| `--error-threshold F` | 0.10 | Halt job if error rate exceeds this |
| `--min-valid-year N` | 2000 | Ignore timestamps before this year |
| `--ffmpeg-timeout N` | 30 | Video frame extraction timeout (seconds) |
| `--jpeg-quality N` | 85 | Thumbnail JPEG quality (1-100) |
| `--exact-threshold N` | 5 | Hamming distance for exact duplicates |
| `--similar-threshold N` | 16 | Hamming distance for similar detection |
| `--sqlite-timeout N` | 5000 | SQLite busy timeout (milliseconds) |

Flags map to env vars passed to Flask/worker subprocesses. Users can create
alternative `.bat` files with different tuning profiles (e.g. `MediaParser-HQ.bat`).

### `quickstart.sh`
One-command setup for testers. Detects package manager (apt/brew/dnf/pacman),
installs system deps (exiftool, ffmpeg, libmagic), creates venv, installs pip
packages, launches `--standalone`. Passes flags through (e.g. `./quickstart.sh --no-browser`).

### Worker health check (`/api/worker-health`)
- **Standalone mode:** checks embedded consumer thread liveness (`is_alive()`)
- **Two-process/Docker:** uses `pgrep` to find worker process
- Returns same `{"worker_alive": true/false}` shape in both modes

## Environment
- **Platform:** Ubuntu 24.04 in an LXC on Fathom (moved from WSL2 on 2026-12-10)
- **Python:** 3.12 with venv at `.venv/`
- **System deps:** exiftool, ffmpeg, libmagic (installed by `quickstart.sh` or Dockerfile)
- **Docker:** Production deployment via Docker (two-service compose: web + worker)
- **CI/CD:** GitHub Actions auto-builds and pushes to GHCR on every push to `main`
- **Image:** `ghcr.io/dabnabbit/mediaparser:latest`

## Environment Variables

All tunable constants are configurable via env vars with safe defaults. See `.env.production` for full list.

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_UPLOAD_MB` | 500 | Max upload size per request (MB) |
| `HUEY_WORKERS` | 2 | Huey worker thread count |
| `ERROR_THRESHOLD` | 0.10 | Halt job if error rate exceeds this (0.0-1.0) |
| `MIN_VALID_YEAR` | 2000 | Ignore timestamps before this year |
| `FFMPEG_TIMEOUT` | 30 | Video frame extraction timeout (seconds) |
| `JPEG_QUALITY` | 85 | Thumbnail JPEG quality (1-100) |
| `EXACT_THRESHOLD` | 5 | Hamming distance for exact duplicate detection |
| `SIMILAR_THRESHOLD` | 16 | Hamming distance for similar detection |
| `SQLITE_BUSY_TIMEOUT_MS` | 5000 | SQLite busy timeout (milliseconds) |
| `MEDIAPARSER_DATA_DIR` | unset | Folder holding `instance/` (database, task queue) and `storage/` instead of the checkout |
| `MEDIAPARSER_DEBUG` | unset | Set to `1` to enable the destructive debug endpoints (clear database/storage) |

## Testing

```bash
.venv/bin/python -m pytest -q     # unit/integration tests (some call the real ExifTool)
scripts/e2e.sh                    # browser smoke test: upload, review, open viewer
scripts/e2e.sh run other.mjs      # another script from scripts/e2e/
scripts/e2e.sh start | stop       # leave the scratch app running on :5057 for manual checks
scripts/e2e-windows.sh            # build the Windows zip here, run it on Maelstrom, test it from here
```

`scripts/e2e-windows.sh` is how Windows work is done from Fathom: `scripts/build-windows.py` is a
cross-build (about 20 s here), the zip is copied to `%LOCALAPPDATA%\MediaParser-e2e` on Maelstrom
over `ssh maelstrom`, started there, and the same browser scripts run against it through an SSH
tunnel on port 5077. `start` leaves it running for manual checks; `stop` ends it. Set `WIN_HOST`
to use another Windows machine.

`scripts/e2e.sh` starts the app from `.venv` with `MEDIAPARSER_DATA_DIR=e2e-out/data` (wiped on
each start), so the dev database is never touched. The browser is the Playwright 1.65 server
already on this host (container `playwright-fathom`, `ws://127.0.0.1:3210/`); the client library
is `/root/pw-browser/node_modules/playwright-core`, run with `/opt/node/bin/node`. Screenshots
go to `e2e-out/shots/`. Samples: `tests/e2e-samples/` (synthetic); `TestImages/` (real photos,
git-ignored).

When a pytest run gates a commit, do not pipe it through `tail` in an `&&` chain: the pipe
hides the failure.

## Behaviour worth knowing (2026-12 audit remediation)
- **Timestamps** are stored as naive UTC. Export filenames, year folders and EXIF dates
  are written in the configured zone (Settings timezone, else `TIMEZONE`); the API sends
  `+00:00`. Helpers live in `app/lib/tz.py`.
- **Uploads** are stored as `storage/uploads/job_<id>/u<index>_<safe name>`; the real
  filename and the browser's relative path stay in the DB. Files are served by ID at
  `/api/files/<id>/content` (there is no `/uploads/<path>` route).
- **Jobs**: tasks are not auto-retried; a task only starts a PENDING/RUNNING job; the
  newest task owns a job via the `job_<id>_runner` Setting.
- **Finalize** only removes its own job's working files. "Delete sources" removes a
  server-path original only if its exported copy exists.
- **HEIC** needs `pillow-heif` (in `requirements.txt`).
- **Tests**: never point at `instance/mediaparser.db`. Use the `app` fixture or
  `create_app(config_overrides=...)`, and monkeypatch `app.tasks.get_app` for tasks.
- Remaining work is tracked in `.planning/AUDIT-LEDGER.md`.

## Frontend conventions (Round 2, 2026-12)
- Colours, fonts and radii come from the token block in `app/static/css/tokens.css`.
  `main.css` holds base component rules; `layout.css` loads after it and holds the shell, stage
  banner and narrow-screen rules. Light and dark only. Accent (amber) is for the primary action; selection and focus are blue.
- Shared state lives in `app/static/js/store.js` (`window.appStore`). Bind a handler field to it
  rather than keeping a second copy.
  It holds the job, mode, strict setting, counts, selection and whether the viewer is open.
  After changing the selection Set in place, call `appStore.touch('selection')`.
- Icons come from `app/static/js/icons.js`: `icon('name')` in JS, `data-icon="name"` in HTML.
- The top bar (title, steps, stats, gear) is inside `#job-section` in `index.html`.

## Current Development Focus
- All 8 GSD phases complete (v1 milestone)
- Docker deployment complete (Dockerfile, docker-compose.yml, GHCR via GitHub Actions)
- Carousel viewport refactor complete (replaces examination modal)
- FLIP animations for enter, navigation, and partial exit
- Anchored modal positioning for viewport action confirmations
- Ongoing UI polish and sound/particle enhancements
- Product naming in progress (currently "MediaParser", seeking a better name)

## Recent Session Work (outside GSD tracking)
The following was tested and fixed in sessions not tracked by GSD:
- Pause/resume job control - fully working
- Worker health check endpoint
- Progress polling and UI updates
- Session resume on page refresh
- Various UI improvements and bug fixes
- Carousel viewport system (major architectural refactor)
- FLIP animation for navigation enter/leave (tiles animate to/from grid positions)
- Fixed tile.css transition selector (was applying to grid tiles, causing shoot-off bug)
- Anchored modal positioning (confirmation dialogs appear near the triggering button)
- In-viewport group advancement (resolving a duplicate/similar group loads next group without exiting viewport)
- Docker deployment: Dockerfile, docker-compose.yml, docker-entrypoint.sh, .dockerignore, .env.production
- GitHub Actions CI/CD: auto-builds Docker image and pushes to GHCR on push to main
- `.gitattributes` fix: forces LF line endings for shell scripts (CRLF breaks Docker entrypoint)
- Standalone mode (`run.py --standalone`): embeds Huey consumer as daemon threads in Flask process
- `quickstart.sh`: one-command setup + launch for testers (system deps, venv, pip, standalone)
- Dual-mode worker health check: thread liveness in standalone, pgrep in two-process/Docker

### Sound Effects (Web Audio API) — `app/static/js/particles.js`
Synthesized sound effects added to particle system, no audio files needed:
- **Confetti** → white noise pop/snap (bandpass 1200Hz, 80ms)
- **Fireworks** → initial burst → 200ms gap → crackle pops + high-freq sizzle tail
- **Fart** → sawtooth sweep (90-120Hz) with LFO wobble + bandpassed noise texture
- **`successSound()`** → ascending two-tone square wave (520→780Hz), lowpass softened
- **`failSound()`** → "nah-uh" double buzzer (185Hz square wave, two 90ms pulses)

AudioContext lazy-inited on first user gesture via capture-phase document listener.
All sounds respect `opts.mute` (per-call) and `particles.muted` (global toggle).
Success/fail sounds share the same square-wave family for coherence.

### Implemented: Sound & Particle Enhancements
- **Lock icon shatter** — `particles.shatter()` metallic shard burst on segment unlock, triggered from `filters.js`
- **Job complete** — fart + fail sound on high error rate (>=10%), morph-to-modes transition
- **Export segment unlocks** — success sound on unlock in `filters.js`
- **Mode bars morph** — `morphToModes()` animates progress bar into mode segments

