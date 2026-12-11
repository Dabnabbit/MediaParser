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

## Phase 4 — frontend correctness and security  [TODO]
- [ ] Bind 127.0.0.1 by default (`run.py`); debug endpoints behind explicit flag
- [ ] Bulk review respects mode filter; "accept" never overwrites a manual timestamp
      (`jobs.py` bulk_review + `selection-actions.js:331`, `filters.js:636-654`)
- [ ] Key handlers ignore keys while a modal is open (`selection-events.js:56-98`,
      `viewport-ui.js:233`); capture target file ID before confirm
      (`viewport-details.js` discardFile / markNotDuplicate / markNotSimilar)
- [ ] Clear selection on mode change (`selection-core.js:32`); "keep this, discard
      others" acts on the group only (`selection-core.js:123`, `viewport-details.js:721,857`)
- [ ] Reload file list after grid discard (`selection-actions.js:54-61`)
- [ ] Sequence `loadFile` requests (`viewport-details.js:226-243`)
- [ ] Polling: no overlap, backoff on error, visible failure (`progress.js:403-481`)
- [ ] `advanceToNextGroup` try/finally (`viewport-details.js:1046-1141`)
- [ ] Page file list instead of `limit=10000` (`results.js:150`, `filters.js:494,600`,
      `selection-actions.js:126`); cap `limit` server-side
- [ ] Chunk large uploads; handle 413 and non-JSON errors (`upload.js:207`)
- [ ] Folder drag-and-drop traversal (`upload.js` handleDrop)
- [ ] Tag autocomplete Enter order (`tags.js:48` vs `:94`)
- [ ] Finalize-failure message (`progress.js:743-746`)
- [ ] `similar_confidence` -> `similar_group_confidence` (`viewport-details.js:418`)
- [ ] Surface export metadata warnings (job.error_message) in the UI
- [ ] `/api/progress` duplicate_groups query returns 0/1, not a count (`api.py`)
- [ ] `get_job_files`: int() on page/per_page can 500
- [ ] Single-file discard: accumulate metadata like bulk; resolve_similar_group
      discard should clear review fields; undiscard restores only SHA groups
- [ ] Browser-test all frontend changes from phases 2 and 4

## Phase 5 — cleanup  [TODO]
- [ ] Remove `examination.js`, `debug-viewport.js`, legacy renderer in
      `results.js:298-377`, unused methods, stale element IDs
- [ ] Remove dead Python: `write_timestamps`, `write_tags_to_file`,
      `get_thumbnail_path`, `extract_datetime_from_filename_sources`,
      `get_best_datetime`/`get_file_type` if unused, legacy pagination and
      `group_by`, `auto-confirm-high`, `Duplicate` model write path, `retry_count`
- [ ] Collapse COUNT queries in `/api/jobs/<id>/files`
- [ ] `build-windows.py` uses committed `exiftool_files/` (Windows test needed)
- [ ] `Job.query.get` legacy call in finalize; `tempfile.mktemp` gone already
- [ ] chown root-owned `examination.js`, `viewport.css` (needs sudo; user)
- [ ] Update CLAUDE.md / PROJECT.md for changed behaviour
- [ ] Route/task test coverage for remaining untested endpoints

## Phase 6 — visual overhaul  [TODO, needs user to pick a direction]
- [ ] 2-3 static HTML mockups (upload, grid, viewport) for user to choose
- [ ] Single token set; replace ~189 hard-coded colours; light + dark only
- [ ] One SVG icon set (replace Unicode glyphs)
- [ ] 480px thumbnails (tile slider goes to 240px); regenerate on demand
- [ ] Focus-visible, ARIA labels, prefers-reduced-motion
- [ ] Split `main.css` by component

## Open notes
- Dev DB was emptied by the old test fixtures; copy kept at
  `instance/mediaparser.pre-recovery-20261210.db` (user has not asked for recovery).
- Docker image not rebuilt since `pillow-heif` was added.
- Phase 3 follow-up note: with near-instant per-file work the task commits progress in a
  tight loop and can starve the web process's pause/cancel write (SQLite busy
  retry is not fair). Not seen with real files; tests use a 10ms fake. If it
  shows up in practice, commit progress less often.
