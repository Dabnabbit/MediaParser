# Handoff: MediaParser on Fathom

Written 2026-12-10 by the session that ran on Maelstrom (WSL). That checkout is now the old
copy; do not edit it. The working copy is `/home/dab/Projects/MediaParser` on Fathom
(LXC 105, `root@192.168.50.114`), branch `feat/phase6-visual`.

## 1. State of the repo

- Remotes: `local` = Gitea `ssh://git@gitea.lan:2222/Dabentz/mediaparser.git` (private, all
  branches pushed); `origin` = GitHub `Dabnabbit/MediaParser` (only `main`; none of the audit
  work is there, and pushing to GitHub `main` triggers the Docker image build).
- Branches are stacked, oldest first: `fix/phase1-timestamps-export`,
  `fix/phase2-upload-finalize-media`, `fix/phase3-job-control`, `fix/phase4-frontend-security`,
  `chore/phase5-cleanup`, `feat/phase6-visual`. The last one contains everything.
- Nothing has been merged to `main`. The user has not been asked how they want it merged.
- Last known test result (on Maelstrom): 205 passed.
- Check the Gitea default branch is `main`; it may have defaulted to the first branch pushed.

## 2. Finish the setup on Fathom

1. Install what is missing: `python3.12-venv` (or uv) and `exiftool`. ffmpeg and libmagic are
   already there. The user had not approved apt installs when the old session ended; confirm.
2. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest`
3. `.venv/bin/python -m pytest -q` and expect 205 passed. Some tests call the real ExifTool.
4. Sample files: `TestImages/` (55 MB, git-ignored) exists only on Maelstrom at
   `/home/dab/Projects/MediaParser/TestImages`. Copy it over if real photos are wanted. Ten
   synthetic samples are on Fathom in `/root/mediaparser-test-samples`.
5. Update `CLAUDE.md`: the Environment section still says WSL2, and the "Correct Working
   Directory" section talks about `/mnt/d/...`.

## 3. Clean up what the old session left on Fathom

- Container `mediaparser-test` (running, `127.0.0.1:5057`) and image `mediaparser-test:latest`
  (1.52 GB): `docker rm -f mediaparser-test && docker rmi mediaparser-test`.
- `/root/mediaparser-test` (an rsync copy of the repo, now replaced by the real clone).
- `/root/mediaparser-e2e` (the smoke script and its screenshots).
- `/root/mediaparser-test-samples`: move into the clone (for example `tests/e2e-samples/`,
  small enough to commit) before deleting, because `scripts/e2e/smoke.mjs` reads it.
- Rewrite `scripts/fathom-e2e.sh` to run locally: no ssh or rsync, start the app from the venv
  (`.venv/bin/python run.py --standalone --no-browser --port 5057`) with a scratch database and
  storage folder, then run the node script. The Docker build workaround in it is only needed if
  you want to test the image.

## 4. Rules that must hold

- Tests and test runs must never use `instance/mediaparser.db`. Use the `app` fixture or
  `create_app(config_overrides=...)`, and monkeypatch `app.tasks.get_app` for task tests. The old
  fixtures wiped the dev database once.
- When a pytest run gates a commit, do not pipe it through `tail` in an `&&` chain: the pipe
  hides the failure.
- Commit or push only when the user asks. Normal remote is `local` (Gitea).
- Seaclipse shares this container. Its limit is two compiling agents at 20 GB RAM; MediaParser is
  light, but do not start heavy parallel work without checking.

## 5. Browser testing

- Playwright 1.65.0 server: container `playwright-fathom`, `ws://127.0.0.1:3210/`, host network.
  Client: `/root/pw-browser/node_modules/playwright-core`, run with `/opt/node/bin/node`.
- `scripts/e2e/smoke.mjs` uploads the samples, waits for review, opens the viewer, and prints
  counts, badges, console errors and failed requests. It passed once, against the Docker image.
- Seen in that run's screenshots and not yet looked into: "Keep This, Discard Others" renders
  pale grey and looks disabled; the next tile is partly hidden behind the details panel; the
  panel's tag input placeholder is cut off; elapsed time shows "0s".
- Every frontend change made in the audit is otherwise unverified in a browser. Work through
  this list and fix what breaks:
  keep/discard flows and their confirm dialogs; stage unlock (padlock goes, next stage opens);
  Similar stage including Keep All; date chooser and that Confirm & Next goes to the following
  file; Save Date on a reviewed file; selection (click, ctrl, shift, badge click, select by
  H/M/L, hide a level deselects); bulk menus; quick tag and panel tags; dropping a folder;
  export and finalize; a cancelled export returning to the review; pause and resume of import
  and export; a video file and a HEIC file.

## 6. Where the knowledge is

- `.planning/AUDIT-LEDGER.md`: the running record. Decisions, what each phase changed, open
  bugs, and the notes on each round of mockups. Read it first and keep it updated.
- `.planning/inventory/`: what the interface does and why, with file references:
  `grid-tiles-selection.md`, `viewport.md`, `workflow-modes-locks.md`.
- Claude memory for the project (already copied to `/root/.claude/projects/-home-dab-Projects-MediaParser/memory/`).

## 7. Open bugs, not fixed

- Restore (undiscard) rebuilds only exact-hash groups, not perceptual or similar ones.
- A halted or failed import leaves only "New"; there is no way back to the job.
- Menu items are never disabled; Failed mode opens an empty menu.
- A file can count in both Dupes and Similar.
- Large uploads go in one request (no chunking; needs an "append to job" endpoint).
- Windows build: `exiftool_files/` has `perl.exe` and `exiftool.pl` but no `exiftool.exe`
  launcher, which `launcher.py` expects; the download URL in `build-windows.py` is a 404. Needs a
  Windows machine.
- Docker: the published image has not been rebuilt since `pillow-heif` was added, and the
  compose change (worker waits for web, `SKIP_MIGRATIONS`) has never been run.
- Remaining cleanup is listed under Phase 5 in the ledger.

## 8. The design work, and what the user has said about it

Canvas: https://claude.ai/artifact/Xp9iaG4DyLiDbiAywfYVw3 (private to the user). Pages:
"Visual directions" (three styles), "Proposed workflow" (rejected, see below), "Round 2:
nothing lost" (current). The scripts that generated the boards were not saved; the board
sources are on the canvas.

What the user told the old session, in order:

1. Light and dark themes only.
2. The first mockups lost the layered workflow bar. It exists to show decisions chipping away
   at the total. They wanted to see it kept, and also alternatives that replace it.
3. The original design forces one direction on purpose, because some decisions must come
   before others. A proposal with free tabs was wrong.
4. Mockups dropped tagging, then the badge system and tile selection/navigation. This is what
   led to the inventory.
5. Fix the functional bugs first (done, see the ledger), then, with a solid understanding of the
   whole application, try new aesthetics and workflows. Those may disregard the user's earlier
   rules "as long as we don't lose actual capability".

Where it stands: "Round 2" has three dark boards (grid in the duplicates stage, viewer on a
duplicate group, viewer choosing a date) that follow the existing order and keep the
inventoried features. The user has not responded to them. Not drawn yet: the Similar stage,
Compare and Fullscreen layouts, Reviewed/Discarded/Failed modes, upload/processing/export
states, settings, confirm dialogs, the light theme, and any variant that bends the rules while
keeping every capability.

Now that a browser is available, take screenshots of the real app in each state before drawing
more. The old session designed blind and got it wrong three times.

## 9. Also on Maelstrom, not on Gitea

- `.planning/STATE.md` has an uncommitted edit that the old session did not make.
- `instance/mediaparser.pre-recovery-20261210.db`: a backup of the dev database taken after the
  test fixtures were found to have emptied it.
