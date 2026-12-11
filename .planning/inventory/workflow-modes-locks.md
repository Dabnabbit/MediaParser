# Inventory: workflow, unified workflow bar, modes, locks, job lifecycle

Written 2026-12-10 from the code on branch `feat/phase6-visual` (HEAD 7a47f81). Read-only audit of
function and intent, not a bug hunt. Nothing here was run in a browser; every claim is from
reading code unless marked "not verified". Paths are relative to `/home/dab/Projects/MediaParser`.

Short names used below: `filters.js` = `app/static/js/filters.js`, `progress.js`, `results.js`,
`upload.js`, `settings.js`, `vd.js` = `app/static/js/viewport-details.js`, `sel-actions.js` =
`app/static/js/selection-actions.js`, `main.css` = `app/static/css/main.css`, `jobs.py` =
`app/routes/jobs.py`, `review.py` = `app/routes/review.py`.

Purpose labels: **stated** = written down by the owner/planning docs (quoted with ref);
**inferred** = my reading of the code, not confirmed by the owner.

---

## 0. The one-paragraph model

A job's files are a fixed total. After processing, each non-failed, non-discarded file sits in
exactly one *queue* in intent (Duplicates → Similar → Unreviewed → Reviewed), and the user works
the queues strictly in that order. Every decision moves a file one way along the bar: out of a
group queue into Unreviewed, out of Unreviewed into Reviewed, or out of the bar entirely
(Discarded chip). The bar is a single horizontal picture of that: green "Reviewed" grows from the
left, the remaining queues shrink on the right, and when only green is left the Export step lights
up. Design statement: "Upload → Process → DUPLICATES → SIMILAR → UNREVIEWED → REVIEWED → Export
... (exact matches) must resolve first ... (sequences/near-matches) must resolve second"
(`.planning/designs/duplicate-detection-system.md:19-26`).

---

## 1. Phases, what the user sees, job state machine, refresh

### 1.1 Frontend state machine (`#job-section[data-state]`)

Set by `ProgressHandler.setState` (`progress.js:135-186`). `data-status` on the same element
carries the server job status for colour (`progress.js:520-523`, `main.css:1183-1207`).

| data-state | Entered by | Visible | Controls |
|---|---|---|---|
| `idle` | page load with no stored job (`progress.js:294`), `resetToIdle` (`191-248`) | Upload area only (`progress.js:155-157`) | none |
| `uploading` | `showPending` when a browser upload starts (`progress.js:300-342`) | Bar (upload fill), metrics row | none (no cancel during upload, `progress.js:182-184`) |
| `processing` | `startPolling` (`progress.js:368-401`); used for BOTH import processing and export | Bar, metrics row (Time / ETA / Files / Current / Errors, `index.html:26-47`) | Pause/Resume + Cancel (`progress.js:174-181`, `587-605`) |
| `complete` | import job COMPLETED (`progress.js:687`) | Bar morphed to mode segments, summary pills, results grid + action bar | "New" (confirm dialog, `progress.js:624-633`) |
| `failed` | job FAILED / CANCELLED / HALTED or 404 (`progress.js:272-276`, `480-487`) | Bar frozen where it stopped, error colours | "New" only |
| `finalized` | export finished and finalize succeeded (`progress.js:797`) | "Export Complete" card with output path + Download ZIP (`index.html:159-164`) | "New" (no confirm, `progress.js:621-623`) |

### 1.2 Server job statuses

`JobStatus` enum: pending, running, completed, failed, paused, cancelled, halted
(`app/models.py:20-28`). Two job types are used: `import` and `export` (`models.py:169`).

| Transition | Where | Rule |
|---|---|---|
| (new) → PENDING | `app/routes/upload.py:175-178` (upload), `292-295` (server path), `jobs.py:1130-1133` (export) | job row created, task enqueued |
| PENDING/RUNNING → RUNNING | `app/tasks.py:221-233`, `505-519` | a task only starts a PENDING or RUNNING job (`STARTABLE_STATES`, `tasks.py:49`); newest task owns the job via runner token `job_<id>_runner` (`tasks.py:52-91`) |
| RUNNING → PAUSED | `jobs.py:152-160` | only from RUNNING; worker notices on next loop and stops handing out files (`tasks.py:353-360`) |
| PAUSED → RUNNING | `jobs.py:173-183` | re-enqueues; resume skips files that already have a hash or an error (`tasks.py:242-251`) |
| RUNNING/PAUSED/PENDING → CANCELLED | `jobs.py:162-171` | everything already finished is kept (`tasks.py:367-371`) |
| RUNNING → HALTED | `tasks.py:297`, `373-389` | error rate > `ERROR_THRESHOLD` (default 10%) after at least 10 files (`tasks.py:26-27`, `105-120`) |
| RUNNING → COMPLETED | `tasks.py:400-413` | after SHA256 grouping and perceptual grouping |
| any → FAILED | `tasks.py:94-102`, `426-429` | unhandled exception; not auto-retried (`tasks.py:206`) |

### 1.3 Phases

Breadcrumb in the header: `Upload — Process — Review — Export` (`index.html:15-23`). There is no
"Finalize" breadcrumb step; finalize is automatic after export (see 1.3.5). `setPhase` marks
earlier steps `completed` (green tick) and the current one `active` (`progress.js:69-84`,
`main.css:1077-1088`). The active step shows a spinner while uploading/processing, a pause glyph
when PAUSED, a warning glyph when HALTED, a cross when FAILED (`main.css:1132-1168`).

#### 1.3.1 Upload
| Item | Detail | Ref |
|---|---|---|
| Ways in | click the drop box (file picker), "Select Files", "Select Folder" (webkitdirectory), drag-drop of files or folders (walked recursively), or a typed server path + Import / Enter | `index.html:91-113`, `upload.js:23-52`, `66-124`, `142-173` |
| Allowed types | jpg jpeg png gif heic heif mp4 mov avi mkv, filtered client-side and server-side | `upload.js:14`, `135-140`; `app/routes/upload.py:26-29` |
| Pre-flight | browser uploads first call `/api/worker-health`; if the worker is down a modal says so and the upload does not start | `upload.js:187-210` |
| Server path import | no worker pre-flight, no upload fill; goes straight to polling. Files are NOT copied: `storage_path` = the original path | `upload.js:160-165`; `upload.py:300-311` |
| What is stored | browser upload: `storage/uploads/job_<id>/u<index>_<safe name>`, original name + relative folder path kept in DB, original mtime restored on the copy | `upload.py:60-71`, `183-214` |
| Bar | purple upload fill follows XHR byte progress, striped while active; text "Uploading..." then "Processing..." at 100% | `upload.js:236-243`; `progress.js:347-361`; `main.css:747-750`, `784-797` |
| Failure | toast, back to idle | `upload.js:256-287` |

Purpose (stated): "Like a single pane where upload is small at top, progress shows processing,
and results expand below when done" (`.planning/phases/03-web-ui-upload-status/03-CONTEXT.md:84`);
"Single pane flow: Upload → Progress → Grid (all in one frame)"
(`.planning/phases/04-review-queues-timestamps/04-CONTEXT.md:30`).

#### 1.3.2 Process
| Item | Detail | Ref |
|---|---|---|
| Polling | `/api/progress/<id>`; 300 ms for the first 10 polls then 1.5 s; one request at a time; 5 failures in a row → toast "Lost contact with the server" | `progress.js:10-13`, `403-413`, `423-509` |
| Bar | blue processing fill (on top of the purple upload fill) = `progress_current / progress_total`, striped while active | `progress.js:533-541`; `main.css:752-755`, `784-797` |
| Metrics | elapsed, ETA (elapsed/done × remaining, only while RUNNING), "n / total", current filename, error count (hidden at 0) | `index.html:26-47`; `progress.js:542-581`; `app/routes/api.py:34-50` |
| Controls | Pause ↔ Resume, Cancel (confirm: "Cancel this job and start over?" → back to idle) | `progress.js:587-648` |
| Stuck worker | PENDING for more than 10 s → "Worker not responding - is Huey running?" in the Current pill and HALTED colours | `progress.js:17`, `451-469`, `825-833` |
| Server work per file | type check, SHA256, perceptual hash, timestamp candidates, confidence, dimensions, thumbnail; files processed in filename order | `tasks.py:237`, `279-318`; `app/lib/processing.py:83-258` |
| After all files | SHA256 groups, then perceptual exact/similar groups, then COMPLETED | `tasks.py:400-413` |
| Bad batch | HALTED when >10% of files error (min 10 processed); UI shows the `failed` state with only "New" | `tasks.py:297`, `373-389`; `progress.js:480-482` |

Purpose (stated): "Error threshold: Halt job if failure rate exceeds ~10% — prevents wasting time on
bad batches" (`.planning/phases/02-background-workers-core-processing/02-CONTEXT.md:42`);
"File order: Process in filename order (alphabetical) — predictable, matches file browser" (`:51`).

#### 1.3.3 Review
Entered by `handleJobComplete` (`progress.js:676-730`):
1. state `complete`; metrics row hidden; summary pills shown: time, total files, "ok" count, a red
   "failed" chip and an amber/grey "discarded" chip (each hidden at 0) (`index.html:48-80`,
   `progress.js:689-706`, `filters.js:820-825`).
2. `resultsHandler.showResults` → `loadSummary` (counts) → `autoSelectMode` → `loadFiles`
   (`results.js:192-216`).
3. bar morphs to mode segments (`progress.js:723-729`).

What the user can do: pick a mode (segment / reviewed overlay / failed chip / discarded chip),
toggle confidence chips, select tiles, open the viewport, run per-mode actions from the action
bar or the segment/chip dropdowns, tag, resize tiles. Per-mode actions are listed in section 3.4.

#### 1.3.4 Export
| Item | Detail | Ref |
|---|---|---|
| Trigger | the "Export" breadcrumb word turns into an amber pill button only when everything is reviewed (section 4, rule L4) | `filters.js:851-895`; `main.css:1090-1130` |
| Dialog "Export & Finalize" | summary line "N files to export · N discarded · N failed"; editable output directory (saved and validated on confirm); three checkboxes: Clean up working files (default on), Clear processing records (default on), Delete source files (default off); "Checked items cannot be undone." Choices remembered per tab (sessionStorage) | `progress.js:862-954` |
| Unresolved groups | server answers 400 → second dialog "Unresolved Groups ... Force export anyway?" | `jobs.py:1067-1090`; `progress.js:977-993` |
| During export | a new `export` job is polled; state `processing`, breadcrumb "Export" active with spinner; amber striped export fill grows over the bar; Pause/Cancel visible; results grid and segments stay on screen underneath | `progress.js:998-1012`, `148`, `537-538`; `main.css:757-776`, `834-837` |
| Server work | auto-tags, then per file: build `YYYY/YYYYMMDD_HHMMSS.ext` in the configured zone (or `unknown/<name>`), copy with collision suffix `_001`, write timestamp + tags to the copy | `tasks.py:577-637`; `app/lib/export.py:21-70`, `73-106` |

#### 1.3.5 Finalize (automatic, not a separate user step)
`handleExportComplete` (`progress.js:732-823`) immediately POSTs `/api/jobs/<export id>/finalize`
with the checkbox choices saved before export (`localStorage.exportCleanupOptions`). On success:
segments hidden, grid hidden, state `finalized`, card "Export Complete" with the output path and
a "Download ZIP" button (`/api/download-output`, zips the whole output directory,
`jobs.py:1391-1440`). On finalize failure: toast "Export finished, but cleanup failed. Your
exported files are safe..." and reset to idle (`progress.js:755-762`, `780-784`). If the export
wrote files but could not write metadata, the server's warning is toasted (`progress.js:766-768`;
`api.py:106-109`; `tasks.py:702-706`).

### 1.4 What survives a page refresh

| Thing | Stored in | Behaviour after refresh | Ref |
|---|---|---|---|
| Current job id | `localStorage.currentJobId` | PENDING/RUNNING/PAUSED → resume polling. COMPLETED → results shown again, segments shown with no morph animation (`showModesDirectly`). FAILED/CANCELLED/HALTED → `failed` state. 404 → cleared, idle | `progress.js:250-295`, `107-121`, `724-726` |
| Export job id | `localStorage.exportJobId` | restored so the poll drives the export fill and completion runs finalize | `progress.js:251-255`, `1000` |
| Export cleanup choices | `localStorage.exportCleanupOptions` (and `sessionStorage.exportCleanupPrefs` for the next dialog) | read when the export completes | `progress.js:740-741`, `950-953` |
| All review decisions (reviewed, final timestamp, discarded, groups, tags) | database | re-read from `/api/jobs/<id>/summary` and `/files` | `jobs.py:920-1018` |
| Current mode | `localStorage.filterState.mode` is saved (`filters.js:956-968`) but `showResults` calls `reset()` then `autoSelectMode()` (`results.js:199-212`), so after refresh the mode is always re-derived from counts, not restored | inferred from code |
| Confidence chip visibility, sort | `localStorage.filterState` | restored (`reset()` keeps visibility, `filters.js:1012`) | `filters.js:970-995` |
| Strict workflow toggle | `localStorage.strictWorkflow` | restored | `filters.js:45`; `settings.js:88` |
| Theme | `localStorage['theme-preference']` | applied before first paint | `app/static/js/theme.js:11-56`; `base.html:13-14` |
| Selection, scroll position, open viewport | memory only | lost | — |

Note: while an export runs, `startPolling` overwrites `currentJobId` with the export job id
(`progress.js:375`), so the import job id is no longer stored anywhere in the browser.

Purpose (stated): "Session Continuity — Resume where you left off when returning to browser"
(`.planning/phases/03-web-ui-upload-status/03-CONTEXT.md:55-56`).

---

## 2. The unified workflow bar

Markup: `#workflow-track` with five absolutely-positioned layers (`index.html:119-154`).

| # | Layer (z-index) | Colour | Width / size rule | Shown when | Ref |
|---|---|---|---|---|---|
| 1 | `#upload-fill` (1) | purple `--color-uploading` | XHR bytes sent % | uploading, processing (stays at 100% under the blue) | `progress.js:347-357`, `384-391`; `main.css:747-750` |
| 2 | `#processing-fill` (2) | blue `--color-running` | `round(progress_current / progress_total × 100)` of the import job | processing | `progress.js:533-541`; `main.css:752-755` |
| 3 | `#mode-segments` (3): Unreviewed, Similar, Dupes (DOM order = left to right) | blue `#3b82f6`, purple `#8b5cf6`, amber `#f59e0b` | container: `left = reviewed%`, `width = 100 − reviewed%`; each segment `flex-grow = its file count`; count 0 → `collapsed` (zero width); under 8% of the non-reviewed total → `seg-small` (icon + chevron only) | track `data-state="review"` | `index.html:125-144`; `filters.js:751-794`, `815-818`; `main.css:803-811`, `816-864`, `918-926`, `958-962` |
| 4 | `#reviewed-overlay` (4), a button | green `#22c55e` | `width = reviewed / (reviewed + duplicates + similar + unreviewed) × 100%`; under 8% → label hidden; ≥99.5% → `full-width` | track `data-state="review"` and count > 0 | `filters.js:758-760`, `804-813`; `main.css:967-997`, `1055-1057` |
| 5 | `#export-fill` (5) | amber `--color-mode-export`, striped while exporting | `progress_current / progress_total` of the export job | during export; stays visible over the review layers | `progress.js:537-538`, `1003-1009`; `main.css:757-776`, `834-837` |

Left-to-right reading in review: `[ Reviewed ✓ | Unreviewed ○ | Similar ≈ | Dupes ⧉ ]`. The work
order runs right to left: Dupes first, then Similar, then Unreviewed, and finished files pile up
in green on the left.

### 2.1 What counts are in the bar and what is not
- The bar's denominator is `reviewed + duplicates + similar + unreviewed` (`filters.js:759-760`).
- **Discarded and failed files are not in the bar.** They are "summary indicators, not bar
  segments" (`main.css:870`) shown as chips in the header (`index.html:52-79`). So discarding a
  file makes the whole bar's total smaller; the user sees the queue shrink and (from the second
  discard on) particles fly from the active segment to the Discarded chip (`filters.js:827-849`).
- Segment numbers are **file counts, not group counts** (`jobs.py:940-961`). The summary endpoint
  also returns `exact_duplicate_groups` and `similar_groups` (`jobs.py:1004-1006`) but nothing in
  the UI displays them.
- The counts are not a strict partition: a file with both an exact and a similar group is counted
  in both segments, and a reviewed file that later regains a group (via restore, section 6) is
  counted in Reviewed and Duplicates (`jobs.py:940-984`). Inferred; not verified with data.

### 2.2 Morphs between phases
| Moment | What happens | Ref |
|---|---|---|
| Upload → Process | upload fill stays at 100%, processing fill resets to 0 and grows over it; status forced to RUNNING to avoid a grey flash | `progress.js:384-396` |
| Process → Review | processing fill set to 100%, 300 ms later `data-state="review"` on the track: fills fade out (opacity 0.4 s), segments and the reviewed overlay fade in. Counts are loaded BEFORE the morph so segments appear at their final proportions | `progress.js:89-102`, `718-729`; `main.css:829-842`, `993-997` |
| Refresh on a completed job | same end state, no animation | `progress.js:107-121` |
| During review | segment `flex-grow`, overlay `width`, container `left/width` all transition 0.4 s, so every decision visibly slides the boundaries | `main.css:825`, `859`, `990` |
| Review → Export | export fill grows from the left over everything | `progress.js:1003-1009` |
| Export → Finalized | `data-state` removed from the track (segments hidden); finalize card shown | `progress.js:787`, `126-130` |
| New | all fills snap to 0, breadcrumb cleared | `progress.js:199-231` |

### 2.3 Extra signals on the bar
| Signal | Rule | Meaning | Ref |
|---|---|---|---|
| Active segment | brighter, inset underline, light sweep every 4 s | "you are here" | `filters.js:696-704`; `main.css:905-911`, `2669-2693` |
| `locked` | section 4 | desaturated, 60% opacity, not clickable, chevron hidden | `filters.js:784-786`; `main.css:928-939` |
| `has-items` pulse | Dupes or Similar segment that has files, is not locked, and is not the current mode | "this still needs you" | `filters.js:788-793`; `main.css:2695-2698` |
| Barber-pole stripes on Unreviewed | while `duplicates + similar > 0` | this count is not final / not workable yet. CSS comment: "Matches the processing-fill barberpole pattern for visual continuity" | `filters.js:796-801`; `main.css:872-890` |
| Barber-pole stripes on Reviewed | while `0 < reviewed% < 100` | review in progress | `filters.js:811-812`; `main.css:1024-1042` |
| Shimmer across Reviewed | once, when everything is reviewed | done | `filters.js:864-870`; `main.css:999-1022` |
| Segment chevron ▾ | opens bulk actions for that mode (also right-click and 500 ms long-press) | section 5.4 | `filters.js:119-152`, `219-272` |

### 2.4 Purpose of the bar
- **stated (owner, relayed)**: the layered bar exists "to show decisions chipping away at the
  total" (`.planning/AUDIT-LEDGER.md:137-139`).
- **stated**: "Progress shown by filter counts changing (reviewed growing, others shrinking)"
  (`.planning/phases/04-review-queues-timestamps/04-CONTEXT.md:104`).
- **stated** (memory note): "Progress bar morphs into mode segments on job completion"; "Mode
  segments use flex-grow proportional to file counts"; "Phase breadcrumb below bar: Upload →
  Process → Review" (project MEMORY.md, "Unified Workflow Bar").
- **inferred**: one object carries the whole job from first byte uploaded to last file exported,
  so the user never loses the sense of "how much is left"; the same track is re-used rather than
  swapped for tabs so that the mode switcher IS the progress display.

---

## 3. Modes

Valid modes: duplicates, similar, unreviewed, reviewed, discarded, failed (`jobs.py:29`). Exactly
one is current (`filters.js:16-17`, `649-664`). No other modes exist.

### 3.1 Membership rules (server)
Defined twice with the same logic: `_apply_mode_filter` (`jobs.py:32-64`, used by bulk review) and
the inline chain in `get_job_files` (`jobs.py:267-302`); the same filters produce the counts
(`jobs.py:440-467`, `937-988`).

| Mode | A file is in it when | Where shown |
|---|---|---|
| Duplicates | `exact_group_id` set AND not discarded AND no `processing_error` | amber segment "Dupes" |
| Similar | `similar_group_id` set AND not discarded AND no `processing_error` | purple segment |
| Unreviewed | `reviewed_at` null AND not discarded AND no error AND `exact_group_id` null AND `similar_group_id` null | blue segment |
| Reviewed | `reviewed_at` set AND not discarded AND no error (group membership NOT checked) | green overlay |
| Discarded | `discarded` true (even if it also has an error) | header chip |
| Failed | `processing_error` set (even if also discarded) | header chip |

How groups come to exist:
- Exact: identical SHA256 (`tasks.py:160-191`), plus images whose perceptual hashes differ by
  ≤ `EXACT_THRESHOLD` (5) bits; videos never join an exact group on a perceptual match
  (`app/lib/perceptual.py:20`, `321-357`).
- Similar: perceptual distance above the exact threshold and ≤ `SIMILAR_THRESHOLD` (16); labelled
  burst (< 2 s apart), panorama (< 30 s) or similar by the dominant pairwise gap
  (`perceptual.py:21-23`, `64-95`, `142-173`). Groups merge transitively (`perceptual.py:275-318`).

### 3.2 How a file moves
| Action | From → To | Ref |
|---|---|---|
| Keep this / auto-resolve / Keep Selected (others discarded) | discarded ones: group → Discarded. Kept one: group cleared → Unreviewed (if it was the last one left, orphan cleanup clears its group) | `review.py:26-60`, `574-670`; `vd.js:734-797`; `sel-actions.js:220-280` |
| Not a duplicate / Keep all (not duplicates) | Duplicates → Unreviewed (or → Similar if it also has a similar group) | `review.py:751-792` |
| Not similar / Keep All (similar) | Similar → Unreviewed | `review.py:900-961` |
| Confirm & Next / Accept & Review / Mark Reviewed | Unreviewed → Reviewed | `review.py:155-217`; `jobs.py:881-898` |
| Clear Review | Reviewed → Unreviewed | `review.py:220-253`; `jobs.py:900-905` |
| Discard | any → Discarded (review and both groups cleared) | `review.py:461-509`, `634-651` |
| Restore | Discarded → Unreviewed, or → Duplicates if another live file in the job has the same SHA256 | `review.py:512-571`, `673-748` |
| (none) | Failed is terminal: view-only, no actions, tag controls hidden | `filters.js:359`, `714-718`; `vd.js:495-496`; `index.html:217` |

### 3.3 Auto-selection of the current mode
`autoSelectMode` picks the first non-empty of Duplicates → Similar → Unreviewed, else Reviewed
(`filters.js:1052-1070`). It runs:
- when results are first shown or after refresh (`results.js:208-212`);
- whenever a summary load finds the current mode has 0 files (`results.js:229-234`);
- when the viewport closes and the current mode is empty (`results.js:89-101`);
- after the last group in a mode is resolved inside the viewport (`vd.js:1153-1175`).
If the chosen mode differs from the previous one: 300 ms later the newly active segment gets a
one-shot shimmer and the "shatter" particle effect (section 7) (`filters.js:1072-1089`).

Inside the viewport, resolving a group loads the next group of the same mode without leaving the
viewport (`vd.js:1079-1150`); only when the mode is empty does it exit and auto-switch.

### 3.4 What each mode lets the user do
| Mode | Action bar menu (`index.html:186-218`) | Segment/indicator dropdown (`filters.js:232-272`, `344-360`) | Viewport buttons (`vd.js:437-528`) | Timestamp editor |
|---|---|---|---|---|
| Duplicates | Keep Selected, Discard Selected, Not Duplicate, Select Group | Auto-resolve HIGH/MEDIUM/LOW groups, Auto-resolve ALL, Keep all (not duplicates) | Keep This, Discard Others; Not a Duplicate; Discard | hidden (`vd.js:253-257`) |
| Similar | Keep Selected, Discard Selected, Not Similar, Select Group | same set, for similar groups | Keep This, Discard Others; Keep All; Not Similar; Discard | hidden |
| Unreviewed | Accept & Review, Mark Reviewed, Discard | Accept all HIGH/MEDIUM/LOW, Mark all reviewed | Confirm & Next; Discard | shown |
| Reviewed | Clear Review, Discard | Clear all reviews | Clear Review; Discard | shown |
| Discarded | Restore Selected, Restore All | Restore all N discarded | Restore | hidden |
| Failed | none | none | none (error reason shown) | hidden |

Selections are cleared on every mode change so an action can never hit files from another mode
(`app/static/js/selection-core.js:32-41`). The viewport closes on mode change (`:76-80`).

Purpose of modes (stated): "Replaced visibility toggles with mutually exclusive modes ...
Confidence filters (H/M/L) work within each mode" (`.planning/STATE.md:605-609`); file header:
"Modes are mutually exclusive workflow stages" (`filters.js:4`). Failed/Discarded as chips rather
than segments (inferred): they are side exits from the pipeline, not work to be done; the code
calls them "side-channel modes" (`filters.js:820`).

---

## 4. ORDERING AND LOCKS

### 4.1 The required order
`Upload → Process → Duplicates → Similar → Unreviewed (timestamps) → Reviewed → Export → Finalize`

### 4.2 Rules enforced in code

| ID | Rule | Exact condition | Enforced where | Can it be bypassed? |
|---|---|---|---|---|
| L1 | Similar is locked until Duplicates is empty | `counts.duplicates > 0` | `_isModeLocked` (`filters.js:671-674`), checked in `setMode` (`filters.js:652-655`); segment gets `.locked` = no pointer events, chevron hidden, so neither the mode nor its bulk dropdown can be opened (`filters.js:784-786`; `main.css:928-939`) | Yes: only applies when "Strict workflow progression" is on (L9). Frontend only |
| L2 | Unreviewed is locked until Duplicates AND Similar are empty | `counts.duplicates > 0 || counts.similar > 0` | same (`filters.js:675-678`) | same |
| L3 | A file in any unresolved group cannot be timestamp-reviewed | Unreviewed membership requires both group ids null (`jobs.py:46-53`); timestamp editor and "Confirm & Next" only exist in unreviewed/reviewed modes (`vd.js:253-257`, `497-505`); review actions only in those modes' menus (`index.html:202-211`) | data rule + UI | Not through the UI, even with strict mode off: grouped files simply are not in the Unreviewed list. The bulk-review API with `scope: selection` does not check groups (`jobs.py:827-831`), but no UI path sends grouped ids there |
| L4 | Export is offered only when everything is reviewed | `duplicates == 0 && similar == 0 && unreviewed == 0 && reviewed > 0`, plus an import job id, no export running, not finalized | `filters.js:851-863`; click handler ignores clicks unless `.export-ready` (`filters.js:889-893`); pill is withdrawn the moment any count comes back (`filters.js:896-906`) | Frontend only (see L5) |
| L5 | Server refuses export with unresolved groups | any exact or similar group with ≥ 2 non-discarded members → HTTP 400 | `jobs.py:1067-1090` | Yes, deliberately: `force: true`; the UI offers "Force Export" (`progress.js:977-993`). Planned as "a WARNING, not a hard block" (`.planning/phases/07-output-generation-tagging/07-04-PLAN.md:127`) |
| L6 | Export needs a finished import | source job type `import` and status COMPLETED | `jobs.py:1051-1061` | No |
| L7 | One export at a time | another export job on these files that is PENDING/RUNNING/PAUSED → 409 | `jobs.py:1092-1106`; client guard `progress.js:857-859` | No |
| L8 | Finalize only after a completed export | job type `export` and status COMPLETED | `jobs.py:1191-1201` | No |
| L9 | Strict toggle | `localStorage.strictWorkflow`; FilterHandler treats anything but `'false'` as ON (`filters.js:45`); toggle in Settings: "Strict workflow progression — Lock stages until prior ones are resolved" (`base.html:108-112`; `settings.js:85-97`) | — | — |
| L10 | Auto-advance order | Duplicates → Similar → Unreviewed → Reviewed | `autoSelectMode` (`filters.js:1052-1070`); runs whether or not strict mode is on | With strict off the user may click ahead, but is still dropped at the earliest unfinished stage every time a mode empties or the page reloads |
| L11 | Discard undoes review | discarding clears `reviewed_at`, `final_timestamp`, both group ids | `review.py:479-486`, `646-650`, `883-888` | No. Comment: "Discard clears review and duplicate status (mutually exclusive states)" |
| L12 | Restore re-opens earlier stages | a restored file returns unreviewed and may re-form a SHA256 group, which re-locks Similar/Unreviewed and withdraws the Export pill | `review.py:531-555`, `709-738`; `filters.js:671-678`, `896-906` | No |
| L13 | Delete-sources safety | a server-path original is deleted only if "Delete source files" was ticked AND its exported copy exists, is non-empty and is a different path; failed, discarded and unexported originals are always kept | `jobs.py:1257-1289` | No |
| L14 | No new job over an active one | none. Starting an upload simply stops polling the old job and forgets its id (`progress.js:300-304`) | — | not enforced |

Never locked: Reviewed, Discarded, Failed (`filters.js:679-680`). The user can always look back
at what they have done, recover a discard, or inspect failures.

**The server does NOT require files to be reviewed before export.** The export task takes every
file that is not discarded and has no error, reviewed or not, and uses `final_timestamp` or else
`detected_timestamp` (`tasks.py:533-544`, `606-607`). "All reviewed before export" (L4) exists
only in the browser.

### 4.3 Why each dependency exists

| Dependency | Reason | Status |
|---|---|---|
| Duplicates before timestamps | The surviving copy inherits the timestamp evidence of the copies that are discarded: `accumulate_metadata` merges the discarded files' `timestamp_candidates` into the kept file and "Does not change detected_timestamp or final_timestamp — those are left for user review" (`app/lib/duplicates.py:115-164`, called from bulk discard `review.py:614-632`). The timestamp editor then offers those merged candidates (`review.py:81-100`). Reviewing a timestamp first would be a decision on incomplete evidence | **stated**: "Best timestamp auto-recommended from across entire group (any file's sources)" (`04-CONTEXT.md:95`); mechanism verified in code |
| Duplicates/Similar before timestamps | Any timestamp work on a file that is later discarded is thrown away (L11), and timestamps are decided one file at a time ("Timestamps are single-file only (not bulk)", `04-CONTEXT.md:76`), so culling first minimises the expensive step | **inferred** from L11 + the quote |
| Duplicates/Similar before timestamps | Design statement: "enforcing a sequential resolution workflow before timestamp review" and "UNREVIEWED ... Only reached after DUPLICATES and SIMILAR are resolved (0 groups remaining)" (`designs/duplicate-detection-system.md:8`, `76-78`); "Workflow enforces: Duplicates → Similar → Unreviewed. Must resolve each before proceeding." (`.planning/STATE.md:197`) | **stated** |
| Duplicates before Similar | "Duplicates should be resolved first (exact matches, easier decisions); Similar groups next (perceptual matches, harder decisions); Unreviewed last (timestamp detection only)" (`.planning/phases/06-duplicate-detection---perceptual/06-04-SUMMARY.md:116-119`). Different decision shape: duplicates = keep exactly one, similar = keep several (`designs/...:34`, `55`; `STATE.md:199`, `214`) | **stated** |
| Duplicates before Similar | Discarding exact copies removes them from their similar groups too and dissolves groups left with one member (`review.py:48-60`, `660-661`), so the harder similar comparisons get fewer and smaller | **inferred** from code |
| One H/M/L vocabulary for three different things | "Reuse HIGH/MEDIUM/LOW confidence system for duplicate detection (no timestamp overlap due to workflow order)" (`STATE.md:198`). The chips mean match-closeness in group modes and timestamp-certainty in review modes; this is only unambiguous because the user is never in both at once | **stated**. A redesign that merges stages or shows them side by side breaks this |
| Everything reviewed before export | "Defer export section until all review work done — Prevents exporting with unresolved duplicates or unreviewed files" (`07-04-SUMMARY.md:29-30`); "Export button appears only after all review work is complete (duplicates, similar, unreviewed resolved)" (`:65`). Underlying: output filenames and year folders are derived from the timestamp, so an unreviewed file can be filed under the wrong year (`export.py:43-60`) | **stated** (first part), **inferred** (second) |
| Duplicates reviewed before anything is dropped | "DUP-06: User reviews duplicate groups before any files are discarded" (`.planning/REQUIREMENTS.md:35`); "select which files to keep before any deletions occur" (`.planning/ROADMAP.md:130`). Hence every bulk/auto action has a confirm dialog with keep/discard counts (`filters.js:544-552`) and nothing is auto-resolved at import | **stated** |
| Export before delete sources | "User chooses keep or delete AFTER export completes ... Prevents data loss if export fails midway" (`07-RESEARCH.md:163`). Today the choice is made in the export dialog but only executed after the export job is COMPLETED, per file, and only where the copy exists (L8, L13) | **stated**; implementation changed, safety kept |
| Export and finalize joined | One dialog "Export & Finalize"; finalize fires automatically (`progress.js:743-762`) | **inferred**: the app is a one-pass tool that leaves no state behind; a finished job is meant to disappear |

### 4.4 History worth knowing
The lock was first built as a nudge, not a wall: "Auto-select enforces Duplicates → Similar →
Unreviewed order, but shows warning toast if user manually skips ahead instead of blocking ...
Warnings respect user agency while guiding best practices" (`06-04-SUMMARY.md:113-122`). The
current code blocks silently instead (no toast, locked segment is inert) and adds the Settings
toggle to turn blocking off. The old `.mode-warning-toast` CSS is still present and unused
(`main.css:2636-2639`). Inferred: the owner later decided the order should be a hard default.

---

## 5. Confidence levels

Two unrelated measurements share the labels HIGH / MEDIUM / LOW (see 4.3).

### 5.1 Timestamp confidence (`File.confidence`, enum high/medium/low/none)
Computed once at import by `calculate_confidence` (`app/lib/confidence.py:29-116`), called from
`app/lib/processing.py:213`.

| Step | Rule | Ref |
|---|---|---|
| Candidates | every date found in metadata plus a date parsed from the filename | `processing.py:187-209` |
| Source weights | EXIF:DateTimeOriginal 10, EXIF:CreateDate 8, QuickTime:CreateDate 7, EXIF:ModifyDate 5, filename with time 3, filename date only 2, File:FileModifyDate 1 | `confidence.py:18-26` |
| Sanity filter | drop anything before `MIN_VALID_YEAR` (default 2000) | `confidence.py:70-78` |
| Pick | the EARLIEST remaining candidate becomes `detected_timestamp` | `confidence.py:80-84` |
| Agreement | candidates within 30 s of the pick count as agreeing | `confidence.py:87-93` |
| HIGH | picked source weight ≥ 8 AND at least one other source agrees | `confidence.py:101-103` |
| MEDIUM | picked source weight ≥ 5 OR another source agrees | `confidence.py:104-106` |
| LOW | otherwise | `confidence.py:107-109` |
| NONE | no candidates, or none pass the year filter | `confidence.py:66-78` |

Purpose (stated): "Pick the earliest available time found within reason — mirrors original CLI
behavior" (`02-CONTEXT.md:72`); "Low-confidence timestamps are queued for user review"
(`REQUIREMENTS.md:22`). Confidence is never recomputed after import, including after duplicate
candidates are merged in.

### 5.2 Group confidence (`exact_group_confidence`, `similar_group_confidence`, strings)
| Group | HIGH | MEDIUM | LOW | Ref |
|---|---|---|---|---|
| Exact | average pairwise perceptual distance ≤ 1, or no perceptual hashes at all (pure SHA256 group) | ≤ 3 | > 3 | `perceptual.py:99-100`, `176-214` |
| Similar | average ≤ 8 | ≤ 13 | > 13 | `perceptual.py:101-102`, `105-139` |

### 5.3 How it is shown and filtered
| Where | Behaviour | Ref |
|---|---|---|
| Tile badge H/M/L | group confidence in Duplicates/Similar modes, timestamp confidence elsewhere; no badge on failed files | `app/static/js/tile.js:149-156`, `162-174` |
| Viewport badge | same switch | `vd.js:307-322` |
| Three chips in the action bar, each with three zones: eye (toggle), badge + count (toggle), ▾ (bulk menu) | click toggles that level's visibility in the grid; hidden level shows a slashed eye; a level with 0 files is dimmed and inert | `index.html:220-269`; `filters.js:100-108`, `683-692`, `720-734`; `main.css:1555-1660` |
| Chip tooltips change with mode | Duplicates: "Near-identical match (distance 0–1)" / "Close match (distance 2–3)" / "Weak match (distance 4–5)"; Similar: "Strong visual similarity" / "Moderate" / "Marginal"; review modes: "Multiple sources agree" / "Single reliable source" / "Filename only or conflicts" | `filters.js:413-475` |
| Query | visible levels are sent as `confidence=`; in non-group modes LOW also includes NONE ("both uncertain timestamps"); Discarded and Failed ignore confidence and the chips are inert | `filters.js:918-934`, `722` |
| All three off | grid shows "No files match the current filters"; counts still refresh | `results.js:146-155`, `254` |
| Chip counts | after a file-list load: per-level counts for the current mode (group confidence in group modes); after a summary load: timestamp confidence across all live files of the job. Whichever arrived last wins | `jobs.py:404-437`, `990-995`; `results.js:160-166`, `226-227` |
| Persistence | visibility saved in localStorage and kept across jobs | `filters.js:956-995`, `1012` |

### 5.4 Bulk actions that confidence enables
| Mode | From the segment ▾ | From a chip ▾ | Effect | Ref |
|---|---|---|---|---|
| Duplicates / Similar | Auto-resolve HIGH / MEDIUM / LOW groups; Auto-resolve ALL; Keep all (not duplicates/similar) | Auto-resolve that level; Select all at that level | For each target group keep the recommended file, discard the rest, after a confirm showing "Auto-resolve N groups? Keep N, discard N." Recommended = highest `(megapixels × 1,000,000 + bytes) × format multiplier` (RAW 1.3, PNG/TIFF 1.1, JPEG 1.0, HEIC/WebP 0.9) | `filters.js:246-255`, `302-310`, `481-570`; `app/lib/duplicates.py:16-30`, `73-112`; `jobs.py:352-381` |
| Unreviewed | Accept all HIGH / MEDIUM / LOW; Mark all reviewed | Accept all at level; Mark all at level reviewed; Select all at level | Accept = trust the detected timestamp and mark reviewed. Scoped to the current mode on the server | `filters.js:256-263`, `311-321`, `625-647`; `sel-actions.js:286-352`; `jobs.py:833-864` |
| Reviewed | Clear all reviews | Clear review from level; Select all at level | back to Unreviewed | `filters.js:264-268`, `322-330` |
| Discarded | Restore all N discarded (indicator ▾) | none | | `filters.js:344-358` |

Purpose: **stated** "HIGH confidence files auto-confirm (no explicit review needed)"
(`04-CONTEXT.md:101`) and, for duplicates, quick actions like "Auto-keep highest resolution in all
groups" (`designs/...:40-42`). In the current UI nothing is auto-confirmed at import: HIGH files
wait in Unreviewed until the user chooses "Accept all HIGH" (one click + confirm). **Inferred**:
confidence is the user's lever for "trust the machine on the easy ones, look at the hard ones",
while every batch still passes through an explicit confirmation (DUP-06).

"Select all <level>" selects visible tiles by *timestamp* confidence even in group modes
(`selection-core.js:175-184`), unlike the chip counts shown there.

---

## 6. What each decision means for the data, and what export/finalize do with it

### 6.1 Decisions
| Term in UI | Data change | Ref |
|---|---|---|
| **Confirmed** ("Confirm & Next" in the viewport) | `final_timestamp` = the option selected in the timestamp editor (or the detected one), `reviewed_at` = now, optional `timestamp_source`, plus a `UserDecision` row `timestamp_override` | `vd.js:589-631`; `review.py:155-217` |
| **Accept & Review** (bulk) | `final_timestamp = detected_timestamp`, `reviewed_at` = now. Skips files with no detected timestamp and files already reviewed ("their final timestamp may be a manual correction") | `jobs.py:881-889` |
| **Mark Reviewed** (bulk) | `reviewed_at` = now; `final_timestamp = detected_timestamp` only if there is one. This is the only bulk way to pass a file with no timestamp | `jobs.py:891-898` |
| **Reviewed** (state) | `reviewed_at` is set. Means "the user has signed off this file's date". It is the only thing the green overlay counts | `jobs.py:54-59` |
| **Clear Review / unreview** | `reviewed_at = null`, `final_timestamp = null` (a manual date is lost) | `review.py:220-253`; `jobs.py:900-905` |
| **Discarded** | `discarded = true`, `reviewed_at`, `final_timestamp`, `exact_group_id` and all similar fields cleared; a group left with one live member is dissolved. Bulk discard first merges the discarded files' timestamp candidates into the kept members of the same group; single-file discard does not | `review.py:461-509`, `574-670` |
| **Keep This, Discard Others** (duplicates) | bulk-discard the other members of this group, then clear the kept file's group | `vd.js:734-797` |
| **Keep This, Discard Others** (similar) | `/api/similar-groups/<id>/resolve`: similar fields cleared on all members, non-kept ones discarded (no candidate merge) | `vd.js:864-929`; `review.py:846-897` |
| **Keep Selected** (grid) | discard the unselected members of every group that has a selected member; several can be kept | `sel-actions.js:220-280` |
| **Not a duplicate** | `exact_group_id = null` for that file; if one live member remains its group is cleared too. File is kept and moves on | `review.py:751-792`, `26-38` |
| **Not similar** | similar fields cleared for that file; same orphan cleanup | `review.py:929-961`, `48-60` |
| **Keep All** (similar) / **Keep all (not duplicates/similar)** | whole group(s) dissolved, nothing discarded | `review.py:900-926`; `filters.js:572-623` |
| **Undiscard / Restore** | `discarded = false`. Group membership is re-derived from SHA256 only: if another live file of the same job has the same hash, both get the exact group back; otherwise no group. Similar and perceptual-exact groups are not restored; review is not restored | `review.py:512-571`, `673-748` |
| **Failed** | `processing_error` set by the worker (or "Export error: ..." by a failed export copy). No user action can change it | `tasks.py:289-297`, `639-643` |

Purpose of "discard instead of delete" (stated): "'Discard' — excludes file from output entirely"
(`04-CONTEXT.md:93`); nothing is removed from disk during review, so every discard is recoverable
until finalize.

### 6.2 Export
| Kind of file | What export does | Ref |
|---|---|---|
| Reviewed | copied to `<output>/<YYYY>/<YYYYMMDD_HHMMSS>.<ext>` using `final_timestamp` in the configured zone; timestamp and tags written into the copy | `tasks.py:533-624`; `export.py:21-70` |
| Live but unreviewed (only via Force Export or the API) | exported the same way using `detected_timestamp` | `tasks.py:606-607` |
| No timestamp at all | copied to `<output>/unknown/<sanitised original name>` | `export.py:61-70` |
| Still in an unresolved group (forced) | every member is exported | `tasks.py:535-544` |
| Discarded | skipped | `tasks.py:537` |
| Failed | skipped | `tasks.py:538` |
| Same timestamp twice | `_001`, `_002` ... suffix | `export.py:73-106` |
| Tags | auto-tags from folder structure / filename syntax are generated for the export set just before copying | `tasks.py:577-583` |
| Second export of the same job | previous output files are deleted first and old "Export error" marks cleared | `jobs.py:1108-1124` |
| Copy failed | file gets `processing_error = "Export error: ..."`; job HALTs above the error threshold | `tasks.py:639-669` |

The dialog's "N files to export" is the Reviewed count (`progress.js:874-882`).

### 6.3 Finalize (options chosen in the export dialog)
| Option (default) | Effect | Ref |
|---|---|---|
| Clean up working files (on) | deletes this job's thumbnails and previews; for browser uploads deletes `storage/uploads/job_<id>/` (all uploaded copies, including discarded and failed ones) | `jobs.py:1291-1317` |
| Clear processing records (on) | deletes decisions, tag links, the job's File rows (including discarded/failed), both Job rows, per-job settings, tags no longer used | `jobs.py:1319-1380` |
| Delete source files (off) | server-path import: deletes an original only if its exported copy exists (L13). Browser upload: same as cleaning the upload directory | `jobs.py:1257-1289`, `1307` |
| always | exported output is kept; the output directory path is returned for the card | `jobs.py:1209-1211`, `1384-1388` |

If "Clear processing records" is unticked the rows stay in the database, but the browser forgets
the job (`progress.js:776-778`) and there is no screen to reopen it.

---

## 7. Feedback tied to progress

| Feedback | Fires when | Ref |
|---|---|---|
| Stripes moving on a fill | upload, processing or export in flight | `main.css:764-797` |
| Section border colour | purple uploading, blue running, amber paused, green completed, red failed/halted | `main.css:1183-1207` |
| Fart particles + "nah-uh" fail sound on the Process breadcrumb | import completes with ≥ 10% of files failed | `progress.js:708-716` |
| One-shot shimmer on the newly active segment + **shatter**: metallic shards, a rising open-padlock emoji and a latch sound | every time `autoSelectMode` lands on a different mode than before: first entry to review, Duplicates emptied → Similar, Similar emptied → Unreviewed, Unreviewed emptied → Reviewed. Fires even when the stage was not locked (strict off) | `filters.js:1072-1089`; `app/static/js/particles.js:383-428`, `827` |
| Notify "ding" + shimmer on the Discarded chip | the first discard of a job (chip appears) | `filters.js:827-837`; `main.css:1345-1372` |
| Particle trail from the active segment to the Discarded chip (up to 8 particles) | every later increase of the discard count | `filters.js:838-847`; `particles.js:446` |
| Shimmer sweeping the green overlay | all files reviewed (once, until the state is left) | `filters.js:864-870`; `main.css:999-1022` |
| Export word pops into a glowing amber pill, then 350 ms later confetti or fireworks with their sounds (5% chance: fart + success chime instead) | the moment everything is reviewed | `filters.js:871-885`; `main.css:1105-1120`, `2700-2706`; `particles.js:375-381` |
| Toasts (bottom, 3 s default; errors longer) | "Resolved N groups", "Cleared N files from duplicate groups", "N files updated", "Discarded N files", "Restored N files", all failures, lost server contact, export/finalize problems | `app/static/js/modal.js:288-299`; `filters.js:563`, `616`; `sel-actions.js:61`, `103`, `339`; `progress.js:488`, `507`, `757-767` |
| Confirm dialogs | every bulk or destructive action; viewport dialogs are anchored next to the button pressed | `modal.js:79-278`; `vd.js:677-683` |
| `has-items` pulse, active shine, locked dimming | section 2.3 | |

Not found in code: a lock icon on locked segments (the padlock exists only inside the shatter
effect), and a success sound "on unlock" (the success chime plays only in the 5% easter egg).
CLAUDE.md lists both as implemented. All sounds honour `particles.muted`, but no control sets it
(`particles.js:28`). `prefers-reduced-motion` shortens CSS animations (`main.css:2983-2993`) but
does not stop canvas particles or sounds (open item, `AUDIT-LEDGER.md:108`).

Purpose (inferred; CLAUDE.md groups these under "Sound & Particle Enhancements"): each effect marks
a boundary in the one-way flow (a stage opening, a file leaving the bar, the job becoming
exportable), so the bar's changes are noticed rather than silent.

---

## 8. Settings and other controls

| Control | Behaviour | Ref |
|---|---|---|
| Settings drawer | gear button in the header; closes on ×, backdrop click or Escape | `base.html:23-28`, `73-142`; `settings.js:40-61`, `103-121` |
| Theme | System / Light / Dark / Legacy / Windows XP; saved in localStorage; applied before first paint. Owner decision: keep light and dark only (`AUDIT-LEDGER.md:7`) | `base.html:84-91`; `theme.js:11-77` |
| Output directory | text field + reset-to-default + Save; server creates the folder if missing and checks it is writable. Also editable inside the export dialog | `base.html:93-99`; `settings.js:151-212`; `app/routes/settings.py:80-131`; `progress.js:895-896`, `923-940` |
| Strict workflow progression | checkbox, takes effect immediately | `base.html:108-112`; `settings.js:85-97` |
| Timezone | used for import parsing and export names/EXIF; server API accepts and validates it, default from `TIMEZONE` env (America/New_York). **No field in the drawer**; settable only via the API or env | `settings.py:33-48`, `133-162`; `app/lib/tz.py:52-67`; `config.py:40` |
| Debug tools | shown only when `MEDIAPARSER_DEBUG=1`: database size, row counts, storage sizes, Clear Database / Clear Storage / Clear All (page reloads after Clear All) | `base.html:115-140`; `settings.js:253-417`; `settings.py:183-351`; `config.py:53` |
| Worker health | checked before a browser upload (modal if down); also inferred during polling from a job stuck PENDING > 10 s. Server: embedded threads → PID → pgrep → queued task | `upload.js:187-210`; `progress.js:451-461`; `api.py:134-203` |
| Pause / Resume | button in the header while RUNNING / PAUSED; breadcrumb shows pause glyph, border amber | `progress.js:587-616`; `jobs.py:152-183` |
| Cancel | confirm, then job CANCELLED and UI back to idle | `progress.js:634-647` |
| New | in complete/failed: confirm "Start a new import? Current results will be cleared." then UI reset. The job and its files are NOT deleted on the server; the browser just forgets the id | `progress.js:624-633`, `191-248` |
| Tile size slider, quick tag box, selection chip | in the action bar; covered by the grid/tiles inventory | `index.html:271-277` |

---

## 9. Feature → purpose summary

| Feature | Purpose | Basis |
|---|---|---|
| One-way stage order | later decisions depend on earlier ones (evidence merge, wasted work, label reuse) | stated: `designs/...:8`, `STATE.md:197-198`, `06-04-SUMMARY.md:116-119`, owner via `AUDIT-LEDGER.md:137-139` |
| Locked segments + strict toggle | make the order the default while leaving an escape hatch | stated for the order; inferred for hard-vs-soft (4.4) |
| Auto-advance to the next stage | the user never has to find what to do next; finishing a queue is an event | stated: `STATE.md:170`, `216` |
| Layered bar | show the total and how decisions chip away at it | stated: owner; `04-CONTEXT.md:104` |
| Bar morph from progress to segments | one continuous object from upload to export | stated (memory note); inferred intent |
| Discarded/Failed as chips outside the bar | side exits, not work | inferred (`main.css:870`, `filters.js:820`) |
| Stripes on Unreviewed while groups remain | that number will still change; not yet workable | inferred (`main.css:872-873`) |
| Separate Duplicates and Similar stages | different question (which copy vs which shots), different answer shape (one vs many), different risk | stated: `designs/...:12-15`, `34`, `55`; `STATE.md:196`, `199`, `214-215` |
| Recommended keeper + auto-resolve by confidence | speed on the obvious cases, with a confirm | stated: `designs/...:40-42`; `STATE.md:160`, `164`, `168` |
| Confidence chips | filter the queue to easy or hard cases and bulk-act on a level | stated: `STATE.md:609`; `04-CONTEXT.md:22` |
| Earliest-date pick | matches the original CLI tool | stated: `02-CONTEXT.md:72` |
| Discard is reversible, nothing deleted until finalize | safety: "without losing anything important" | stated: `REQUIREMENTS.md:4`, `35` |
| Export gated on all reviewed | no wrong-year files, no unresolved copies in the archive | stated: `07-04-SUMMARY.md:29-30` |
| Force export | the group check is a warning, not a wall | stated: `07-04-PLAN.md:127` |
| Finalize options | user decides what to clean; originals only go when the copy exists | stated: `AUDIT-LEDGER.md:11-12`; `REQUIREMENTS.md:49` |
| Pause/resume/cancel, halt at 10% | long jobs on big folders; do not burn time on a bad batch | stated: `02-CONTEXT.md:42`, `57-58` |
| Refresh resume | "Resume where you left off" | stated: `03-CONTEXT.md:55-56` |
| Sounds/particles | mark stage boundaries; personality | inferred |

---

## 10. Half-built, unreachable or contradictory (brief)

1. **Strict toggle shows the wrong default.** FilterHandler treats an unset preference as ON
   (`filters.js:45`), the checkbox renders it as OFF (`settings.js:88`). A first-time user sees an
   unticked box while stages are locked.
2. **Lock visuals vs docs.** No lock icon is rendered on locked segments and no success sound
   plays on unlock; the shatter fires on every auto mode change, locked or not (section 7).
3. **Soft-warning leftovers.** `.mode-warning-toast` CSS is unused (`main.css:2636`); planning
   docs still describe toasts on skip-ahead.
4. **Events nobody sends.** `duplicateGroupResolved` and `duplicatesResolved` are listened for
   (`filters.js:65-74`) but never dispatched anywhere in `app/`.
5. **"All reviewed" is UI-only**; the server exports unreviewed files (4.2). A stale comment says
   "Export job only has reviewed files" (`jobs.py:1248`).
6. **Auto-confirm HIGH is described but not wired.** `POST /api/jobs/<id>/auto-confirm-high`
   exists (`jobs.py:728-769`) with no caller; it also ignores groups and discarded state.
7. **Other endpoints with no UI caller**: `/api/current-job` (`api.py:118-131`),
   `/api/jobs/<id>/duplicates` and `/similar-groups` (`jobs.py:531-677`), `/failed`
   (`jobs.py:680-725`), `/api/duplicates/groups/<hash>/keep-all` (`review.py:795-843`), legacy
   paging and `group_by` (`jobs.py:383-399`, `485-498`).
8. **Tag filter and sort have no controls.** The file list accepts `tag=` and four sort fields
   (`jobs.py:235-237`, `304-306`, `337-350`) and FilterHandler carries `sortField/sortOrder`
   (`filters.js:37-39`), but nothing in the page sets them. TAG-04 "filter view by tag" is marked
   done in `REQUIREMENTS.md:42`.
9. **Timezone has no UI** (section 8).
10. **Halted/failed/cancelled import is a dead end.** The plan was "Preserve already-processed
    files, offer user choice: resume remaining, retry failures, or start fresh"
    (`02-CONTEXT.md:45`); the UI offers only "New" and shows no results (`progress.js:480-482`).
11. **Export interruption loses the review session from the UI.** Cancel during export resets to
    idle; a failed/halted export leaves only "New"; in both cases the import job id is no longer
    stored in the browser and there is no job picker. Data stays in the database.
12. **Resume of a paused export (not verified by running; traced by reading).** `control_job`
    always re-enqueues with `enqueue_import_job` whatever the job type (`jobs.py:173-183`). For an
    export job that would run the import task, which finds nothing to process, re-runs duplicate
    grouping over all files including discarded ones (`tasks.py:160-191`, `400-404`) and marks the
    job COMPLETED without copying the remaining files; the browser would then auto-finalize. The
    Pause button is shown during export (`progress.js:174-181`). Needs a test before any redesign
    keeps pause on the export step.
13. **Restore is lossy.** Only SHA256 groups come back; similar and perceptual-exact groups and
    the review do not (`review.py:531-555`; deferred in `AUDIT-LEDGER.md:65`). Single-file discard
    and similar-group resolve skip the timestamp-candidate merge that bulk discard does
    (`AUDIT-LEDGER.md:64`), which weakens the main stated reason for the order.
14. **Counts can overlap** (2.1) and **chip counts flip** between job-wide timestamp counts and
    per-mode counts depending on which request finished last (5.3).
15. **Tooltips vs thresholds.** Duplicate chip tooltips say distance 0–1 / 2–3 / 4–5
    (`filters.js:415-419`); real rule is the group's *average* ≤1 / ≤3 / else, and pure SHA256
    groups are always HIGH (`perceptual.py:176-214`). The confidence docstring says 1 s agreement,
    the code uses 30 s (`confidence.py:39`, `87-89`).
16. **Small leftovers**: `#summary-errors` is looked up but not in the template (`progress.js:45`);
    `Duplicate` model and `Job.retry_count` unused (`AUDIT-LEDGER.md:86`); Download ZIP packs the
    whole output folder, not just this export (`jobs.py:1408-1429`); "New" leaves the old job and
    its uploaded copies on the server; the Save button label changes from "Save" to "Save
    Settings" after first use (`base.html:102`; `settings.js:198`).
17. **Server-path import skips the worker pre-flight and the "uploading" state** that browser
    uploads get (`upload.js:160-165`).
