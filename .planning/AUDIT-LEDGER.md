# Audit remediation ledger

Source: code audit of 2026-12-10. Update this file as items land. Branches are
stacked (each phase branches from the previous one) and unpushed unless noted.

## Decisions (user, 2026-12-10)
- Themes: light and dark only (drop "legacy" and Windows XP).
- No logins/users; bind localhost by default.
- Keep `exiftool_files/` in git; make `scripts/build-windows.py` use it
  (SourceForge download of 13.50 is a 404). Needs a Windows test run.
- "Delete sources" deletes a server-path original only when its exported copy
  exists. Discarded/failed originals are kept.
- Tests must never touch `instance/mediaparser.db`: use the `app` fixture /
  `create_app(config_overrides=...)`, and monkeypatch `app.tasks.get_app`.

## Phase 1 — timestamps and export  [DONE, 221c6f6, fix/phase1-timestamps-export]
- [x] Local-time export names/folders/EXIF (+OffsetTime), QuickTime in UTC
- [x] Offset parsing (-05:00, -0500, Z, ISO T)
- [x] Settings timezone used by import and export
- [x] API timestamps carry +00:00
- [x] Folder tags resolve import root via import job
- [x] Re-export replaces previous output; 409 while one is active
- [x] Metadata write failures counted (job.error_message); AVI/MKV skipped
- [x] Test DB isolation

## Phase 2 — upload, finalize, media  [DONE, 597e630, fix/phase2-upload-finalize-media]
- [x] Collision-safe upload storage names; original filename/relative path kept
- [x] Folder tags for browser folder uploads
- [x] `/api/files/<id>/content` (range support); `/uploads/<path>` removed
- [x] Finalize scoped to its own job; delete_sources restricted
- [x] HEIC/HEIF via pillow-heif (thumb, preview, hash)
- [x] Video hash from 3 frames; videos never "exact" on perceptual match
- [x] Union-find perceptual grouping
- [x] Shared `window.escapeHtml`; dialogs, error panel, tile markup escaped

## Phase 3 — job control  [DONE, fix/phase3-job-control]
- [x] Import: bounded submission; pause/cancel/halt stop submitting and drain
- [x] Start guard: cancelled/paused/finished jobs are not (re)started
- [x] Single runner per job (runner token), import and export
- [x] No Huey auto-retry for job tasks; rollback before marking FAILED
- [x] Halt commits pending results; resume does not recount/reprocess errors
- [x] Worker honours FLASK_ENV
- [x] Docker: migrations in web container only
- [x] Tests (tasks called inline with `get_app` monkeypatched)
- Note: runner token lives in Setting `job_<id>_runner`; tasks are no longer retried by Huey.
- Not verified: docker-compose change (worker SKIP_MIGRATIONS + depends_on web) was not run.

## Phase 4 — frontend correctness and security  [DONE except deferred items, fix/phase4-frontend-security]
- [x] `run.py` binds 127.0.0.1 by default; debug endpoints need `MEDIAPARSER_DEBUG=1`
- [x] Bulk review respects mode (+confidence) filter; accept skips already-reviewed files
- [x] Key handlers stand down while a modal is open (`window.isModalOpen`)
- [x] File ID captured before confirm in discardFile / markNotDuplicate / markNotSimilar
- [x] Selection cleared on mode change; "keep this" limited to the current group
- [x] File list reloaded after grid discard
- [x] `loadFile` request sequencing; `advanceToNextGroup` try/finally
- [x] Polling: no overlap, stale-response guard, retry + toast, 404 handling
- [x] `window.fetchAllJobFiles` pages the list (server cap 2000); all 5 call sites
- [x] Upload: 413 / non-JSON error messages; folder drag-and-drop traversal
- [x] Tag autocomplete Enter; finalize-failure toast; export metadata warning toast
- [x] `similar_group_confidence` field name; duplicate_groups count; paging int parse
- [x] resolve_similar_group discard clears review/exact-group state
- DEFERRED (move to Phase 5 or later):
  - [ ] Chunk large uploads into several requests (needs an "append to job" API)
  - [ ] Single-file discard should accumulate metadata like bulk discard
  - [ ] Undiscard restores only SHA256 groups (not perceptual/similar groups)
  - [ ] `get_job_files` still has its own mode if/elif chain; switch to `_apply_mode_filter`
  - [ ] `quickstart.sh`/docs: mention `--host 0.0.0.0` for LAN use; Docker unaffected (gunicorn)
- NOT VERIFIED: none of the frontend JS from phases 2-4 has been run in a browser
  (no browser on this machine). Syntax-checked with `node --check` only. Needs a
  manual pass: upload (files, folder picker, folder drop), grid, viewport
  full-res + video, discard/keep flows, bulk review, export + finalize.

## Phase 5 — cleanup  [PARTLY DONE, chore/phase5-cleanup]
- [x] Removed `examination.js`, `debug-viewport.js` (and their script tags)
- [x] Removed dead Python: `write_timestamps`, `write_tags_to_file`, `get_best_datetime`,
      `get_file_type`, `get_thumbnail_path`, `extract_datetime_from_filename_sources`
- [x] `Job.query.get` legacy call replaced
- [x] CLAUDE.md updated for changed behaviour
- [ ] `results.js` `createThumbnailElement` legacy fallback (still called at one site;
      confirm in a browser that the TileManager path always runs before deleting)
- [ ] Unused JS methods (Tile.wrap/create/fromElement, selectDuplicateGroup, navigateToNext,
      getVisibleConfidence, updateFiles, setAllPositions, preloadFullRes, isIndexInRange,
      allowRecycling, getTileAtIndex, hideDetailsPanel) and stale IDs (`#summary-errors`,
      `#timestamp-sources-container`, `#tags-container`): remove after a browser pass
- [ ] Legacy pagination + `group_by` in `get_job_files`, `auto-confirm-high`, `/failed`
      endpoint, `Duplicate` model, `Job.retry_count` (model changes need a migration)
- [ ] Collapse COUNT queries in `/api/jobs/<id>/files`; use `_apply_mode_filter` there
- [x] Windows build (Maelstrom, 2026-12-11; zip kept there at
      `/home/dab/Projects/MediaParser/dist/MediaParser-Windows-v0.2.0.zip`, 135 MB).
      Changed:
      - `build-windows.py` no longer downloads ExifTool. It packages the committed
        `exiftool_files/` (13.27) with `scripts/windows/exiftool-launcher.exe`, the
        "exiftool(-k).exe" of the official 13.50 package (it only starts
        `exiftool_files\perl.exe exiftool.pl`, so it is not tied to a version).
      - Wheel files under `<name>.data/platlib` are now installed; pillow-heif keeps its DLLs
        there, so HEIC failed with "DLL load failed".
      - `build/_wheels` is emptied first; old wheels were being extracted next to new ones.
      - `processing.py` reads the HEIF header when libmagic does not report a media type:
        python-magic-bin's libmagic calls HEIC `application/octet-stream` (2 new tests).
      - `tasks.py` stores thumbnail paths with forward slashes.
      - `launcher.py --no-browser`.
      Ran: the build in WSL, and again with Windows Python 3.14 from an empty cache (3m38s).
      The Windows-built zip, extracted to a path with spaces on Windows 11, started from
      `MediaParser.bat`; through the API: upload of `tests/e2e-samples` + `tests/e2e-odd` + an
      mp4, and a folder import from a Windows path; export; finalize.
      Saw: 14 files, 1 failed (`empty.jpg`, expected); HEIC and mp4 got thumbnails; exports
      carry DateTimeOriginal + OffsetTimeOriginal in local time (-04:00/-05:00), HEIC included;
      the truncated JPEG was copied without metadata and reported. Fonts, tokens.css,
      layout.css, store.js, icons.js, stage-banner.js, tz.py and tzdata are in the bundle and
      `ZoneInfo('America/New_York')` works. 209 tests pass.
      NOT done: the UI opened in a Windows browser; review steps (export was forced).
- [ ] chown root-owned `app/static/css/viewport.css` (needs sudo; user)
- [ ] Items deferred from Phase 4 (see above)

## Phase 6 — visual overhaul  [IN PROGRESS, feat/phase6-visual]
- [x] Three direction mockups of the review screen published as a private canvas:
      https://claude.ai/artifact/Xp9iaG4DyLiDbiAywfYVw3
      A Darkroom (dark, dense, amber accent) / B Light table (light, airy, teal) /
      C Contact sheet (white, ruled, numbered frames). WAITING ON USER TO PICK.
- [x] Thumbnails generated at 480px (was 150). Existing thumbnails are NOT regenerated;
      only new imports get the larger size.
- [x] Baseline a11y in main.css: `:focus-visible` outline, `prefers-reduced-motion`
- [ ] After the pick: one token set (colour/type/spacing/elevation); replace the 189
      hard-coded colours; light + dark only (remove "legacy" and Windows XP themes and
      their options in the theme select + theme.js)
- [ ] One inline-SVG icon set replacing Unicode glyphs
- [ ] ARIA labels on icon-only buttons; particles/sounds skip under reduced motion
- [ ] Split main.css by component
- [ ] Regenerate-on-demand for old 150px thumbnails
- [ ] Browser pass over everything (nothing here has been seen rendered)

## Open notes
- Dev DB was emptied by the old test fixtures; copy kept at
  `instance/mediaparser.pre-recovery-20261210.db` (user has not asked for recovery).
- Docker image not rebuilt since `pillow-heif` was added.
- Phase 3 follow-up note: with near-instant per-file work the task commits progress in a
  tight loop and can starve the web process's pause/cancel write (SQLite busy
  retry is not fair). Not seen with real files; tests use a 10ms fake. If it
  shows up in practice, commit progress less often.

## Workflow redesign proposal (2026-12-10, awaiting user decision)
User asked for an honest assessment of the review workflow and dark mockups of a better one.
Proposal (canvas page "Proposed workflow", same link as above): review by exception.
- Overview after import: "N ready, nothing needed" + three queues (Look-alikes, Unsure
  dates, Problems) + "Handled automatically" list with undo
- Look-alikes: one group at a time, suggested keeper, keyboard keys, undo, up-next strip
- Unsure dates: decided per batch (grouped by source folder), not per file
- Export: available any time for the ready set; rest stays in queues
- Exact (byte-identical) copies auto-resolved, undoable
Canvas page "Visual directions" also has, per style, the layered workflow bar kept (x1)
and a stepper + tabs alternative (x2). User has NOT yet chosen a style or the workflow.
Backend this needs: auto-accept high-confidence timestamps, auto-resolve exact groups,
batch grouping for low-confidence files, incremental export.

## Functional audit (2026-12-10, IN PROGRESS)
User feedback on the workflow mockups: they dropped intentional design. The original
(a) forces ONE direction because some decisions must precede others, (b) uses the layered
bar to show decisions chipping away at the total, (c) has a tile badge system and tile
selection/navigation that the mockups omitted. Also open: Duplicates and Similar should
probably stay separate steps (my mockup merged them into "Look-alikes").
The first audit was bug-only. Three background reviewers are writing a function-and-intent
inventory to `.planning/inventory/`:
  grid-tiles-selection.md, viewport.md, workflow-modes-locks.md
NEXT: read those, report to user what the app deliberately does, list what the mockups
dropped, THEN revise mockups against the inventory. Do not restyle or rebuild before that.
Canvas (pages "Visual directions" and "Proposed workflow"):
https://claude.ai/artifact/Xp9iaG4DyLiDbiAywfYVw3

### Functional audit result (2026-12-10): inventories DONE
All three files exist in `.planning/inventory/`. Fixed from them: full-res/video still used
removed `/uploads/` route (a9f79a3); export resume enqueued the import task (this commit).
Key intents to design against (see inventories for refs):
- Order: Duplicates -> Similar -> Unreviewed (timestamps) -> Reviewed -> Export -> Finalize.
  Reasons: kept copy inherits timestamp candidates from discarded copies; exact = easy
  keep-one, similar = harder keep-many; H/M/L means match strength in group modes and
  timestamp certainty in review modes, which only works because the stages do not overlap.
- Bar is ONE object: upload fill -> processing fill -> segments -> green overlay -> export fill.
  Reads [Reviewed | Unreviewed | Similar | Dupes], widths are FILE COUNTS, work is consumed
  from the right, green grows from the left. Discarded/Failed are chips outside the bar.
- Nothing auto-resolved at import (DUP-06); every bulk action confirms with counts.
- Tile is the viewer (same element, grid stays behind). Mode-aware badges, group hue,
  selection model, selection toolbar, tile size slider, three viewer modes (Compare/
  Carousel/Fullscreen), mode-specific action sets, Confirm & Next with no skip.
My "Proposed workflow" mockups violate: auto-resolve of copies, merged Look-alikes, bar
proportional to steps not files, no badges/selection/viewer, batch dating, tag sidebar.
Open bugs found by the inventories, NOT fixed (need user decision or a browser):
- strict-workflow toggle shows unticked while lock is on (filters.js:45 vs settings.js:88)
- no lock icon / unlock sound on locked segments although CLAUDE.md says so
- "Confirm & Next" jumps to first file, not next (viewport-navigation.js:157-176)
- cancelled/failed export or halted import leaves only "New"
- single-file discard and similar-resolve skip timestamp-candidate merge
- "Select all HIGH" in group modes uses timestamp confidence, chips show match confidence
- similar badge looks clickable but has no handler; Reviewed mode cannot save a changed date
NEXT: user to say whether to (a) restyle the existing design faithfully, or (b) change
the workflow; then redraw mockups from the inventory.

### Functional bug fixes from the inventories (2026-12-10, committed on feat/phase6-visual)
User direction: fix identified functional bugs first; THEN new aesthetic + workflow mockups
that may disregard the user's earlier rules (order, no auto-resolve, etc.) "as long as we
don't lose actual capability". Capability list = the three inventory files.
- [x] Confirm & Next lands on the following file (was: first in set)
- [x] Strict-workflow toggle shows real state; padlock on locked segments; success sound on unlock
- [x] Similar badge click selects its group
- [x] "Select all HIGH/MED/LOW" and hide-level use the confidence shown in the current mode;
      hiding a level deselects its files
- [x] Grid Not Duplicate / Not Similar ask for confirmation
- [x] Reviewed files: "Save Date" button
- [x] Panel close button goes through the controller (carousel no longer left shifted)
- [x] "Recommended to keep" in the panel carried over from the listing
- [x] Single-file discard and similar resolve pass date candidates to kept files (tests)
- [x] Failed/cancelled export returns to the review instead of stranding on "New"
- [x] Paused export resume uses the export task (test); full-res/video by file ID
- [ ] Restore (undiscard) only rebuilds SHA256 groups, not perceptual/similar ones
- [ ] Halted/failed IMPORT still leaves only "New"
- [ ] Menu items never disabled; Failed mode opens an empty menu
- [ ] A file can count in both Dupes and Similar
- [ ] Dead second badge system in tile.css; never-emitted warning badge, loading indicator
All frontend fixes are syntax-checked only (no browser on this machine).
NEXT: read the three inventory files in full, then build new mockups (canvas) that keep
every capability: badges, group hue, selection model + toolbar, size slider, tile-as-viewer,
3 viewer layouts, per-mode actions, date chooser, tags, file-count bar, chips for
discarded/failed, confirm dialogs, settings.

### Round 2 mockups (2026-12-10, awaiting user feedback)
Canvas page "Round 2: nothing lost" (same link): R2Grid (duplicates stage), R2ViewerDupes,
R2ViewerDates. Dark style. Keeps: file-count bar [Reviewed|Unreviewed|Similar|Dupes] with
padlocks + striping, Discarded/Failed chips outside, breadcrumb, 3-zone selection pill, H/M/L
chips (eye + menu), tag input, size slider, badges (conf letter, star, group glyph in group
hue), group border + halo, selected state, video overlay, tile-as-viewer over dimmed grid,
Compare/Carousel/Fullscreen toggle, per-mode actions, date chooser, tags in panel.
ADDITIONS shown (not in app today): date under each tile; stage banner surfacing the existing
"Auto-resolve HIGH" bulk action as the primary step action; keyboard keys on viewer actions
(K/N/D/Enter); "kept copy inherits dates" note.
NOT yet drawn: Similar stage (Keep All), Compare and Fullscreen layouts, Reviewed/Discarded/
Failed modes, upload/processing/export states, settings, confirm dialogs, light theme.
Generator scripts were inline (not saved); board sources are on the canvas.

### Browser testing on Fathom (2026-12-10) — WORKING
`scripts/fathom-e2e.sh` syncs the repo to Fathom, builds a test image, runs the app on :5057
with a scratch DB and drives it through the Playwright server already on Fathom (:3210).
Sample files: /root/mediaparser-test-samples (synthetic JPEGs incl. 2 exact copies + 1 resized
copy + a .txt). The smoke script expects that folder; it is NOT created by the script yet.
First real run (smoke.mjs): upload -> process -> review bar OK; 3 duplicate groups, badges,
group colours, padlocked/striped Unreviewed, viewer opens, full-res by ID loads at 1200px,
"Recommended to keep" shows; no console errors.
Seen in screenshots, to look at: "Keep This, Discard Others" renders pale grey (looks
disabled; btn-success style?); next tile is partly hidden behind the details panel; panel tag
input placeholder is cut off; elapsed shows "0s".
NEXT browser checks: keep/discard flows + confirm dialogs, stage unlock (padlock, sound N/A),
Similar stage, Unreviewed date chooser + Confirm & Next order, Save Date, selection model,
bulk menus, tagging, folder drop, export + finalize, stopped export returning to review,
pause/resume, video + HEIC.

### Project moved to Fathom + Gitea (2026-12-10)
- Gitea: private repo `dabentz/mediaparser`, remote name `local`
  (ssh://git@gitea.lan:2222/Dabentz/mediaparser.git). All 7 branches pushed. GitHub stays `origin`
  (main only; nothing from the audit has been pushed to GitHub).
- Fathom (LXC 105, root@192.168.50.114): clone at /home/dab/Projects/MediaParser on
  `feat/phase6-visual`. Claude memory copied to /root/.claude/projects/-home-dab-Projects-MediaParser/.
- The Maelstrom checkout (/home/dab/Projects/MediaParser there) is now the OLD copy: do not edit it.
- STILL NEEDED on Fathom before tests run natively: `python3.12-venv` (or uv) and `exiftool`
  (apt; not installed, awaiting user OK). libmagic and ffmpeg are present.
- Once working on Fathom: change `scripts/fathom-e2e.sh` to run locally (no ssh/rsync), delete
  /root/mediaparser-test, /root/mediaparser-test-samples (move samples into the clone's ignored
  TestImages or tests/), /root/mediaparser-e2e, and the `mediaparser-test` container/image.
- TestImages/ (55 MB, git-ignored) was NOT copied; it is only on Maelstrom.
- Gitea default branch may not be `main` (first branch pushed); set it in repo settings.
- Update CLAUDE.md "Environment" (still says WSL2) after the move is confirmed.

### Fathom setup finished (2026-12-11)
- Installed `python3.12-venv` and `libimage-exiftool-perl` (12.76); `.venv` built; 205 passed here.
- `MEDIAPARSER_DATA_DIR` (config.py, huey_config.py): moves `instance/` and `storage/` out of the
  checkout. Default unchanged.
- `scripts/fathom-e2e.sh` -> `scripts/e2e.sh`: runs locally from `.venv` with scratch data in
  `e2e-out/data`; no ssh, rsync or Docker. `smoke.mjs` takes `E2E_URL`/`E2E_OUT`/`E2E_SAMPLES`.
  Smoke run passes (3 duplicate groups, viewer opens, no console errors or failed requests).
- Samples copied to `tests/e2e-samples/`. `TestImages/` is present on Fathom after all.
- Gitea default branch is `main`. CLAUDE.md updated for Fathom.
- Old session's leftovers removed: `mediaparser-test` container and image, `/root/mediaparser-test`,
  `/root/mediaparser-e2e`, `/root/mediaparser-test-samples`.
- Nothing from this section is committed yet.

### Round 2 accepted (2026-12-11)
User: "Round 2 looks good"; older styles removed from the canvas at their request. The canvas now has
one page: each Round 2 board beside a screenshot of the current app in the same state (dark theme,
synthetic samples, `scripts/e2e/shots-current.mjs`). The date-viewer screenshot lifts the stage lock
in script to reach Unreviewed. Still not drawn: see the "NOT yet drawn" list above.

### Round 2 implementation: first pass done (2026-12-12), UNCOMMITTED
User agreed (2026-12-11): keep Flask/SQLite/Huey; apply Round 2 on the existing vanilla frontend;
add one shared state store; Windows portable build is a separate task.
Verified in the browser on Fathom (dark and light): idle, grid in duplicates stage, viewer on a
duplicate group, viewer choosing a date, keep/discard confirm, all three groups resolved from the
viewer, date stage unlocking. 205 tests pass; no console errors.
DONE
- Tokens: main.css starts with one token block (light default, dark, system). Accent (amber, dark
  text) is separate from selection/focus (blue). Legacy + Windows XP themes removed (CSS, theme.js,
  the theme select). Hard-coded colours replaced with tokens in all five stylesheets, except
  overlays that sit on photos and the viewer chrome (always dark, see viewport.css).
- Fonts: Inter + JetBrains Mono bundled in `app/static/fonts/` (OFL), no network needed.
- Layout: the app header is gone; title, steps, stats, controls and the settings gear are one top
  bar inside `#job-section` (index.html), so the `[data-state]`/`[data-status]` rules still apply.
  File-count bar is 44px with label left / count right, striped locked stages, amber underline on
  the active stage. Discarded/Failed chips moved beside the bar. Job status is a hairline round the
  bar instead of a ring round the page.
- Viewer: opens under the header and bar (`--vp-top`, set by `window.getViewportTop()`), tile sizes
  derive from the stage left of the panel, so the next tile is no longer hidden behind the panel
  (was an open bug). Text view switch, "Back to grid Esc", counter at the top, panel restyled.
  Compare and Fullscreen checked 2026-12-12: `scripts/e2e/check-view-modes.mjs` asserts the tiles
  stay inside the stage in all three layouts.
- Fixed on the way: `.btn-success` had no style ("Keep This, Discard Others" looked disabled);
  tag input placeholder cut off.
- Store: `app/static/js/store.js` (`window.appStore`: get/set/subscribe/bind). Views of it:
  FilterHandler.currentMode/strictMode/counts/importJobId, ResultsHandler.jobId (same key as
  importJobId), ViewportDetailsPanel.currentMode (read-only), settings strict toggle.
- Viewer action keys (2026-12-12): K keep, A keep all, N not duplicate/similar, D discard, R restore,
  Enter confirm/save date. A key presses the panel's button, so confirmations still run. Shown on
  the buttons. `E2E_KEYS=1 scripts/e2e.sh run flow-duplicates.mjs` covers K.
- Tests: `scripts/e2e/shots-current.mjs` (E2E_THEME=light|dark), `scripts/e2e/flow-duplicates.mjs`.
NOT DONE (Round 2 boards show these; the app does not have them yet)
- Stage banner with the primary bulk action; date under each tile (needs non-square rows in the
  virtual scroller); richer counter text ("Group 12 of
  94 - copy 2 of 3"); filename as the panel title; inline-SVG icon set (chevrons and some glyphs
  are still Unicode); selection pill outline when something is selected.
- Store: selection (selection-core + tile-manager + results.selectedFiles), visible confidence and
  viewer state are still per-handler. `filterChange`/`filterCountsUpdated` window events still
  exist; move listeners to `appStore.subscribe`. ES modules not started.
- main.css has a "Round 2 layout" section at the end and viewport.css a "Round 2 viewer" section
  that override older rules above them; fold together when splitting main.css by component.
- Not looked at in a browser: Similar stage, Reviewed/Discarded/Failed
  modes, processing/paused/export states, settings drawer, modals other than keep-duplicate, narrow
  widths, video and HEIC.
- Seen: dates in the panel are shown in the browser's zone ("01:03 PM" for a 08:03 filename in the
  UTC test browser); check against the configured-zone rule.
- GSD: user said (2026-12-12) it is no longer useful here. Its hooks are still configured globally in
  `/root/.claude/settings.json` (they write `.planning/STATE.md` and print context warnings); not
  removed, because that file covers every project on this machine. STATE.md edits are left uncommitted.
- 2026-12-12, later: date on each grid tile (inside the tile, bottom edge; the board drew it under
  the tile, which needs non-square rows in the virtual scroller, so not done that way); filename is
  the panel title; counter reads "Copy 1 of 2 in this group" / "File 1 of 3 unreviewed". GSD hooks
  and status line removed from `/root/.claude/settings.json` (backup beside it).
- NEXT TASK FROM USER (2026-12-12): after the overhaul, work out whether files exported BEFORE the
  phase 1 timestamp fixes got wrong dates (old exports wrote names/EXIF in UTC instead of local
  time, and mis-parsed offsets). Needs: where the old exported archive lives, and the old database
  (`instance/mediaparser.pre-recovery-20261210.db` is on Maelstrom only).
- 2026-12-12, stage banner: `stage-banner.js` + `#stage-banner` above the grid, driven by the store
  (mode, counts). Buttons call existing FilterHandler bulk methods, which confirm with counts.
  `scripts/e2e/flow-banner.mjs` covers the duplicates action. The dates "Accept all H" button is
  untested in a browser: the synthetic samples have no H dates.
  Remaining from the boards: SVG icon set, date UNDER the tile. Remaining structural: selection and
  viewer state into the store, ES modules, fold the "Round 2" override sections into the base rules.
- 2026-12-11 evening: `scripts/e2e/walk-all.mjs` walks a whole job with `TestImages/` (134 real
  files incl. 2 videos) through every stage, the viewer in each, settings, and export
  (`E2E_EXPORT=1`), screenshotting each as `e2e-out/shots/walk-*.png`. Result: no console errors,
  no failed requests, 128 exported. Looked at: processing, duplicates, similar (carousel + compare),
  unreviewed + viewer with date options, selection, reviewed, discarded, settings, exporting,
  export complete. NOT looked at: paused, failed files (none in the set), HEIC, light theme of
  these states, narrow widths, the "Accept all H dates" banner button (the set has no H dates).
  Fixed from it: processing bar used the old blue/lavender (now amber on a quiet backing); viewer
  backdrop let the grid show through; Reviewed banner text was wrong once export is ready.
- BUG FOUND AND FIXED (export): an image whose extension contradicts its content (a JPEG saved as
  `.png`, 2 of the 134 test files, from Messenger) was exported WITHOUT its date, because ExifTool
  refuses to write to it. Export now names such a file by its real type (`_export_extension` in
  `app/lib/export.py`, jpeg/png/gif/webp only). Any earlier export has such files with no EXIF
  date written: add to the old-timestamp check.
- Windows portable build is no longer blocked on hardware: the user said Maelstrom can be used
  for Windows-specific build work (dev stays on Fathom).
- Icon set done: `app/static/js/icons.js` (`icon(name)` for JS templates, `data-icon="name"` in
  HTML). Replaced the Unicode glyphs in tiles, stage bar, chips, modals, tags, panel, settings
  close. Left: the reset arrow in settings (`&#x21BA;`), text arrows in key hints.
  Light theme of the whole walkthrough also checked (no errors; similar grid, selection, settings
  looked at). REMAINING on the overhaul: selection + viewer state into the store, ES modules, fold
  the "Round 2" override sections into the base CSS; checks of paused, failed files, HEIC, narrow
  widths, stage menus open.
- Store, second pass (2026-12-11): `selection` (one Set shared by SelectionHandler.selectedIds,
  TileManager.selectedIds, ResultsHandler.selectedFiles; `appStore.touch('selection')` after an
  in-place change) and `viewerActive` (ViewportController.isActive) are in the store. The mode
  copies in SelectionHandler and the details panel are gone; selection clears via
  `subscribe('mode')`. `scripts/e2e/check-selection.mjs` covers it. All scripts + 207 tests pass.
  Still per-handler: `visibleConfidence` (one owner, FilterHandler, so no duplicate to remove).
  `filterChange` / `filterCountsUpdated` events remain for "reload the grid" and "refresh the
  action bar"; they carry no state any more.
  REMAINING: ES modules; fold the "Round 2" CSS override sections into the base rules.
- Narrow screens (2026-12-11): `scripts/e2e/shots-states.mjs` screenshots paused, the open stage
  menu, and grid + viewer at 1024, 768 and 390 wide, and reports horizontal overflow. Was: 39px
  overflow at 768, 417px at 390, viewer unusable on a phone. Now: no overflow at any of the three;
  top bar wraps, banner stacks, filters wrap, viewer panel is a bottom sheet with the photo above.
  A small ACTIVE stage segment now keeps its name and count. Paused state and stage menu looked at:
  fine. Not looked at: chip menus and the selection menu open (the script's selectors miss them),
  failed files, HEIC, touch gestures on a real phone.
- CSS split (2026-12-11): `main.css` is now three files loaded in the same order, so the cascade
  is unchanged: `tokens.css` (fonts + tokens), `main.css` (base component rules), `layout.css`
  (the former "Round 2 layout" section onward: shell, banner, icons, narrow screens). All browser
  scripts pass. NOT done: merging each layout.css override into the base rule it overrides (same
  selector defined in both files), and the same for the "Round 2 viewer" section of viewport.css.
  That and ES modules are the only structural items left; neither changes what the user sees.
- Odd files (2026-12-11): `scripts/e2e/check-odd-files.mjs` with `tests/e2e-odd/` (a HEIC, a
  truncated JPEG, an empty file, the same picture as JPEG). HEIC gets a thumbnail and is matched
  as a duplicate of the JPEG; the empty file lands in Failed with its reason shown in the panel;
  the truncated JPEG is kept with a placeholder thumbnail. No console errors. Browser checks still
  not done: chip menus and selection menu open, touch gestures on a real phone.
- Old-export date check (2026-12-11). User: the old exports are on the QNAP in their final
  places, read by Immich (per homelab notes: `/share/CACHEDEV2_DATA/Pix`, Immich external library).
  - The old dev databases on Maelstrom (current and `pre-recovery-20261210`) were copied to scratch
    and inspected read-only: every table has 0 rows. No help; not needed.
  - `scripts/check_exported_dates.py` (stdlib + exiftool, read-only) judges each exported file from
    the file itself: the old export rewrote only EXIF DateTimeOriginal/CreateDate (and QuickTime
    Create/ModifyDate), so IFD0:ModifyDate, XMP/maker dates (local) and GPS / QuickTime track dates
    (UTC) still say when it was taken. Verdicts: ok, shifted, name_is_utc, no_date, mismatch,
    unknown, unclear. Tested on 4 synthetic files only (one of each of the first four); NOT yet run
    on real exports.
  - BLOCKED: Fathom cannot reach the QNAP (SSH key refused, nothing mounted); Maelstrom has only
    the Roms share mapped. Ways in: mount the Pix share read-only on Fathom, or run the script
    inside the `mediaparser` container on the QNAP (it has Python + exiftool and mounts Pix at
    `/media` read-only), or map the share on Maelstrom.
- `.planning/HANDOFF-MAELSTROM.md` written for a Maelstrom session: Windows portable build (job 1)
  and, if asked, the QNAP scan (job 2). Fathom reaches Maelstrom with `ssh maelstrom`.
- Fathom took Maelstrom's `feat/windows-build` (f6ab46c) by fast-forward into
  `feat/phase6-visual` on 2026-12-11. On Fathom after it: 209 tests pass, `smoke.mjs` and
  `check-odd-files.mjs` pass with no console errors (HEIC still gets its thumbnail on Linux).
  The zip is not in git: `dist/MediaParser-Windows-v0.2.0.zip` on Maelstrom; worktree
  `/home/dab/Projects/MediaParser-winbuild` kept there for further Windows work.
  Windows build still open: the UI has not been opened in a Windows browser, and the review
  steps were skipped (export was forced through the API).
- MERGED (2026-12-11, user: "merge and clean up"): `main` on Fathom and Gitea is 9f79ee4, by
  fast-forward; it holds phases 1-6 and the Windows build. The seven phase/feature branches were
  deleted on Gitea and here (tips recorded: phase1 221c6f6, phase2 597e630, phase3 fc8f07d,
  phase4 1c463db, phase5 3729148, windows-build f6ab46c, phase6-visual 9f79ee4). GitHub `main`
  (origin) was NOT pushed: that publishes the Docker image and needs the user's go-ahead.
  New work: branch from `main`. Maelstrom's worktree and zip were left alone.
- GitHub `main` pushed 2026-12-11 (user: "sure try it out"): e935433; the Docker image workflow
  finished with success in 2m43s. The image on GHCR is current again (HEIC included).
- Windows from Fathom (2026-12-11): `scripts/build-windows.py` runs on Fathom (zip in ~20 s).
  `scripts/e2e-windows.sh` builds, copies the zip to Maelstrom (`ssh maelstrom`,
  `%LOCALAPPDATA%\MediaParser-e2e`), starts `MediaParser.bat --no-browser --port 5077` there, and
  runs the browser scripts against it through an SSH tunnel with Fathom's Playwright. Full run:
  1m45s; smoke, check-odd-files (HEIC thumbnail on Windows), flow-duplicates, flow-banner,
  check-selection, check-view-modes all pass with no console errors. This closes "UI not opened
  in a Windows browser" as far as rendering through the Windows server goes; the browser itself
  is still Fathom's Chromium, so Edge/Windows-font rendering and the double-click start
  (`MediaParser.bat` opening the default browser) remain unseen.
  Note: closing the SSH session does not stop the app on Windows; the script stops processes whose
  path is under `MediaParser-e2e`.
