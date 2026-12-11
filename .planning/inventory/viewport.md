# Viewport and details panel: function-and-intent inventory

Date: 2026-12-10. Read-only review; no code was run and nothing was seen in a browser.
Every claim below was traced in the source unless marked **not verified**.
Purpose labels: **stated** = a comment or planning doc says so (quoted or referenced);
**inferred** = deduced from naming and behaviour.

Paths are relative to `/home/dab/Projects/MediaParser/`. JS is in `app/static/js/`,
CSS in `app/static/css/`.

## 0. Files that make up the viewport

| File | Lines | Role |
|---|---|---|
| `viewport-core.js` | 448 | `ViewportController` class, state, `enter()`, `exit()`, `destroy()` |
| `viewport-animation.js` | 391 | FLIP for navigation, z-index juggling, grid position locking |
| `viewport-navigation.js` | 177 | next / previous / goTo / first / last, `updateNavigationSet()` |
| `viewport-ui.js` | 392 | on-screen controls, keyboard / click / wheel handlers, view modes, details toggle |
| `viewport-compare.js` | 179 | Compare view: equal-box row layout |
| `viewport-video.js` | 135 | swaps `<img>` for `<video>` on the current tile |
| `viewport-details.js` | 1223 | `ViewportDetailsPanel`: sections, action buttons, group advancement |
| `timestamp.js` | 306 | `TimestampHandler`: timestamp options and manual entry (rendered into the panel) |
| `tags.js` | 381 | `TagsHandler`: tag pills, add / remove, autocomplete (rendered into the panel) |
| `modal.js` | 299 | `showModal` (incl. anchored), `showToast`, `isModalOpen`, `fetchAllJobFiles` |
| `tile.js`, `tile-manager.js` | 664 / 579 | tile position states, resolution switching, `setupViewport()`, `ensureTile()` |
| `selection-core.js`, `selection-events.js` | 380 / 277 | how the viewport is opened and with which navigation set |
| `results.js:87-110` | | grid refresh after the viewport closes |
| `particles.js` | 962 | particles and synthesized sounds (never called directly by viewport code) |
| `viewport.css` (1042), `timeline.css` (229), `tile.css:206-292` | | styles |

Markup: the viewport has **no static markup**. `index.html` only provides the grid
`#unified-grid` (`app/templates/index.html:283`). All controls are created in JS
(`viewport-ui.js:20-98`) and the panel in `viewport-details.js:24-99`, appended to
`document.body`. `base.html:49-70` loads the scripts; `base.html:68` loads
`vendor/chrono.min.js` for date parsing.

"Timeline": there is **no timeline JS** (grep for "timeline" finds only the stylesheet
link, `app/templates/base.html:10`). `timeline.css` is misnamed: its header says
"Timestamp Source Display Styles" (`timeline.css:1-6`) and it styles the timestamp
option list. The visual timeline planned in `04-CONTEXT.md:130` was not built (see 7).

## 1. Layout and modes

### 1.1 Core idea

| Item | Behaviour | Ref | Purpose |
|---|---|---|---|
| Same tile, bigger | The grid tile itself is lifted out with `position: fixed`; no separate image element or modal | `viewport.css:82-99`, `tile.js:389-428` | **stated**: "Replace separate examination modal with in-place tile scaling for unified UX" (`STATE.md:171`); "Tiles are the universal unit - Same element renders at any size" (`carousel-viewport-plan.md:50`) |
| Grid stays put behind | Grid remains in page flow under an 85% black backdrop; grid tiles get `pointer-events: none` | `viewport.css:45-76`, `--vp-backdrop` at `:35` | **stated**: "Grid stays in document flow - Never yanked out of position; viewport tiles overlay on top" (`carousel-viewport-plan.md:53`) |
| Three tiles at once | prev (left, small, 60% opacity), current (centre, large), next (right, small, 60% opacity). Never more than 3 | `viewport.css:119-195`, `tile-manager.js:519-557` | **stated**: "Only 3 tiles are ever pulled out via `position: fixed`" (`carousel-viewport-plan.md:118`) |
| Tile badges stay on | Badges show on all three tiles and are enlarged on the current one; filename always shown on current, hidden on sides; checkbox and selection outline hidden | `viewport.css:201-266` | **stated** for checkbox: "selection doesn't apply during examination" (`viewport.css:238`); badges **inferred**: the tile's badge system carries into examination |
| Group border colour kept | Duplicate/similar group colour border survives in the viewport even if the tile was selected | `viewport.css:254-266` | **inferred**: group identity stays visible while comparing |
| Full resolution | The three visible tiles are switched to the full-resolution source, with a crossfade | `viewport-ui.js:198-223`, `tile.js:287-345, 403-412` | **stated**: "MIPMAP-style resolution - Image source auto-upgrades based on rendered size" (`carousel-viewport-plan.md:51`). See 7.1: the source URL is currently dead |
| Body scroll locked | `body.viewport-active { overflow: hidden }` | `viewport.css:11-13` | inferred |

### 1.2 Three view modes (how many files can be compared)

Switched with the top-left toggle or `V`. Ordered "by center image size (small → medium → large)"
(`viewport-core.js:12-18`). The last-used mode is remembered for the next open within the
page session (`viewport-core.js:127-128`); it is not persisted across reloads.

| Mode | What is shown | Ref | Purpose |
|---|---|---|---|
| Compare | Up to **3** files (prev, current, next) in one row of **equal-sized** boxes filling the height, 4px gap, `object-fit: contain`, all at full opacity, filename shown on all | `viewport-compare.js:1-11, 52-75, 84-107`, `viewport.css:519-537` | **stated**: "Images use object-fit:contain inside their equal boxes for fair visual comparison" (`viewport-compare.js:5-7`) |
| Carousel (default) | Large centre (`min(65vw,740px)` × `min(68vh,580px)`), small sides (`min(17vw,200px)` × `min(28vh,240px)`) | `viewport.css:19-32` | **stated**: default mode on enter (`viewport-core.js:13`) |
| Fullscreen | One image at `min(90vw,1200px)` × `min(85vh,900px)`; side tiles hidden; edge arrow buttons appear. This is a larger in-page view, **not** browser fullscreen | `viewport.css:543-562`, `viewport-ui.js:166-169` | inferred: inspect one file closely |

With 2 files in the set, Compare shows 2 boxes; with 1, a single box (`viewport-compare.js:97-104`).
A group of 4+ is never all on screen; you page through it three at a time.
Compare re-lays out on window resize (debounced 100ms, `viewport-compare.js:164-177`) and
when the details panel opens/closes (`viewport-ui.js:362-364`).

Responsive: ≤900px side tiles fade to 30% and the panel narrows to 320px; ≤600px side
tiles, hints and arrows are hidden and the panel becomes a bottom sheet of 50vh
(`viewport.css:602-669, 978-1028`). Stated intent: "Desktop first (mobile basic/functional)"
(`04-CONTEXT.md:126`).

### 1.3 What the navigation set is, by how it was opened

Decided in `selection-core.js:125-160` (`getNavigableFileIds`). The layout is identical
in every mode; only the set of files you can page through and the panel's content differ.
**Stated**: "View modes are filters ... View mode determines navigation set, not behavior"
(`carousel-viewport-plan.md:52, 565`).

| Opened from | Navigation set | Panel differences |
|---|---|---|
| Multi-selection (2+ tiles selected), any mode | Only the selected files, in grid order. Takes priority over group logic (`selection-core.js:129-133`) | Per current mode. "Keep This, Discard Others" is narrowed to the current file's own group (`viewport-details.js:659-669`) |
| Duplicates mode, one tile | Only that file's exact-duplicate group (`selection-core.js:135-145`) | "Duplicate Group" section; duplicate actions; no timestamp section |
| Similar mode, one tile | Only that file's similar group (`selection-core.js:147-157`) | "Similar Group" section (type + confidence); similar actions; no timestamp section |
| Unreviewed mode | Every file currently in the grid (all visible files after filters) | Timestamp section; "Confirm & Next" + "Discard" |
| Reviewed mode | Every file currently in the grid | Timestamp section (read/select only, see 7.6); "Clear Review" + "Discard" |
| Discarded mode | Every file currently in the grid | "Restore" only (`viewport-details.js:488-494`) |
| Failed mode | Every file currently in the grid | View only: no actions, no tags, no confidence badge; error reason shown (`viewport-details.js:293-297, 309-330, 495-496`) |

Counter at bottom centre shows `index / total` of the navigation set (`viewport-ui.js:125-129`).

Ways to open (`selection-events.js`):

| Gesture | Ref |
|---|---|
| Double-click a tile | `:46-53` |
| Single-click a tile that is already the only selected tile | `:241-245` |
| `Enter` with 1 to 4 tiles selected | `:92-99` |
| Click the info zone of the selection chip with 1 to 4 selected (tooltip "Click to compare selected files" / "examine selected file") | `:119-128`, `selection-core.js:312-318` |
| `examine` dropdown action (handler exists; no such item in `index.html:186-218`) | `:208-213` |

The 1-to-4 limit applies to Enter and the chip only; double-click with any number selected
still opens the whole selection. Stated origin of the limit: "Multi-file preview: 2-4 files
side-by-side, arrow left/right to page through" (`04-CONTEXT.md:69`).

## 2. Interactions

### 2.1 Keyboard (viewport open) — `viewport-ui.js:233-292`

| Key | Action |
|---|---|
| `←` or `↑` | Previous file |
| `→` or `↓` | Next file |
| `Home` | First file in set |
| `End` | Last file in set |
| `V` / `v` | Cycle view mode: compare → carousel → fullscreen → compare |
| `Space` | Toggle the details panel |
| `Esc` | Close the viewport |
| `Esc` while typing in an input | Blurs the input only; a second `Esc` closes (`:240-250`) |
| Any key while a confirmation dialog is open | Ignored by the viewport; the dialog owns the keyboard (`:236-238`) |
| Any other key while typing in an input / textarea / select | Ignored by the viewport (`:242-250`) |

On-screen hint strip shows: `← Prev`, `→ Next`, `V View`, `Space Details`, `Esc Close`
(`viewport-ui.js:87-97`). Home/End and Up/Down are not advertised.

Grid shortcuts (Delete, Ctrl+A, Enter, Esc-clear-selection) stand down while the viewport
is open (`selection-events.js:65-66`). There are **no keyboard shortcuts for the action
buttons** (confirm, discard, keep) in the viewport.

Inside the panel: tag input `Enter` adds the tag; `↑`/`↓`/`Enter`/`Esc` drive the
autocomplete list (`tags.js:84-106, 290-298`). Inside a confirmation dialog: `Esc` cancels,
`Tab` is trapped, focus starts on the confirm button so `Enter` confirms (`modal.js:246-276`).

### 2.2 Mouse and wheel

| Input | Action | Ref |
|---|---|---|
| Click prev / next tile | Navigate; side tiles brighten, scale 1.05 and show a ‹ / › glyph on hover | `viewport-ui.js:298-317`, `viewport.css:129-133, 273-310` |
| Click current tile | Nothing ("could open details or do nothing") | `viewport-ui.js:316` |
| Click backdrop | Nothing ("could close or do nothing") | `viewport-ui.js:302-305` |
| Mouse wheel / trackpad scroll | down or right = next, up or left = previous; one step per 150ms; page scroll suppressed | `viewport-ui.js:323-341` |
| ‹ › edge buttons | Previous / next; visible only in Fullscreen mode | `viewport-ui.js:66-80, 166-169` |
| Mode toggle (top-left, 3 icon buttons) | Set view mode directly | `viewport-ui.js:33-64` |
| × (top-right; shifts left when panel open) | Close viewport | `viewport-ui.js:25-31`, `viewport.css:966-968` |
| × in panel header | Hide the details panel only | `viewport-details.js:127-132` |

**Zoom, pan and drag: none.** There is no zoom or pan code; images are `draggable="false"`
(`tile.js:222`). The wheel is used for navigation, not zoom.

### 2.3 Video — `viewport-video.js`

| Behaviour | Ref |
|---|---|
| When the current file is a video, its `<img>` is hidden and a `<video>` is inserted: native controls, **autoplay**, no loop, `playsInline`, poster = the preview frame, `preload=auto` | `:29-64` |
| Clicks on the video do not navigate | `:52` |
| While a video is active, tile badges stop taking clicks and the filename is hidden so the native controls are usable | `viewport.css:165-175` |
| Navigating away or closing pauses, unloads and removes the video and restores the image and the ▶ overlay | `:69-90, 97-134` |
| Side tiles and Compare neighbours show a still preview frame (`_preview.jpg`), never a playing video | `tile.js:568-576` |

Purpose **stated**: "Swaps the `<img>` for a `<video>` element when a video file becomes the
current viewport tile" (`viewport-video.js:4-5`). See 7.1: the source URL is dead.

### 2.4 Exit

| Trigger | Ref |
|---|---|
| `Esc`, × button | `viewport-ui.js:30, 275-278` |
| Filter/mode change (`filterChange` event), including automatic mode switches | `selection-core.js:76-80` |
| Navigation set becomes empty | `viewport-navigation.js:168-172`, `viewport-details.js:579-581` |
| Last group of the mode resolved | `viewport-details.js:1153-1165` |
| Job reset | `selection-core.js:366-376` |

What happens on exit (`viewport-core.js:178-340`):

1. The viewport tiles are frozen where they are, the backdrop starts fading
   (`viewport.css:676-683`), and the tiles animate back into their grid cells
   (left/top/width/height) over `--vp-transition-duration` (0.35s).
2. After 0.35s + 50ms: classes and controls removed, virtual scroll resumed, grid unlocked,
   scroll position restored to where it was on entry (`:326`), `viewportExit` fired with the
   last-viewed file id.
3. `results.js:89-110` then reloads counts, auto-switches mode if the current one is empty,
   **rebuilds the grid**, and scrolls to the last-viewed tile.
4. The panel hides and resets (`viewport-details.js:146-149`); any video is torn down.

Enter and exit are both blocked while a transition is in progress (`isTransitioning`,
`viewport-core.js:71, 179`).

**"Partial exit"**: the project CLAUDE.md lists "FLIP animations for enter, navigation, and
partial exit". The code has no state or function of that name. The closest matches are
(a) the two-phase exit above (animate, then tear down) and (b) individual tiles leaving the
carousel during navigation, which fly back to their grid cell while fading out
(`viewport-animation.js:156-212`). Which was meant is **not verified**.

## 3. Details panel

Created once at page load, slides in from the right (360px wide; carousel re-centres in the
remaining space, `viewport.css:569-596, 689-707`). Opens automatically on every enter
(`viewport-core.js:153-154`, `viewport-details.js:135-139`). Header "File Details" with ×.
Purpose **stated**: "Shows file information, timestamps, tags, and actions in a slide-out
panel" (`viewport-details.js:1-7`).

On each navigation the panel fetches `/api/files/<id>` (the grid listing lacks timestamp
options) and ignores stale responses during fast navigation (`viewport-details.js:226-268`).

### 3.1 Sections (top to bottom)

| Section | Content | Shown when | Ref |
|---|---|---|---|
| File | Name (ellipsised, full name in tooltip), Size (B/KB/MB/GB), Type (MIME), Dimensions (W × H) | always | `:34-46, 277-282, 1182-1199` |
| Status | Badges: confidence (HIGH / MEDIUM / LOW / NONE), Failed + error text, Reviewed, Discarded, Duplicate, Similar | always | `:306-353` |
| Duplicate Group | "N of M in group"; then either "Recommended to keep (highest quality)" or the file's `W×H • size` | Duplicates mode and file is in a group | `:358-394` |
| Similar Group | "N of M in group"; group type badge (`burst` / `panorama` / `similar`); "`<level>` confidence" | Similar mode and file is in a group | `:399-426`, `main.css:2600-2630` |
| Timestamp | Option list + manual entry (3.2) | Unreviewed and Reviewed modes only | `:252-261` |
| Tags | Pills with remove ×, add input with autocomplete (3.3) | all modes except Failed | `:263-267, 293-297` |
| Actions footer | Mode-dependent buttons (3.4) | all except Failed | `:431-534` |

Confidence badge meaning changes with mode: in Duplicates/Similar it is the **match**
confidence of the group; elsewhere it is the **timestamp** confidence
(`viewport-details.js:311-322`; same rule on tiles, **stated** at `tile.js:143-148`).

"N of M" uses the navigation set size, which equals the group only when opened from a
single tile (`:371-375`).

Quality / recommended markers: the tile carries a ★ "Recommended to keep" badge in
Duplicates and Similar modes (`tile.js:193-198`), visible on the viewport tiles. The panel
text "Recommended to keep (highest quality)" exists but appears unreachable (7.2).
Purpose **stated**: Phase 5 goal "Users review exact duplicate groups, compare quality
metrics, and select which files to keep" (`ROADMAP.md:130`).

### 3.2 Timestamp section — `timestamp.js`

| Element | Behaviour | Ref | Purpose |
|---|---|---|---|
| Option rows | One row per distinct candidate time (sources that agree are grouped by the backend). Shows the date/time, a confidence badge, and "N sources agree" or "1 source" | `:63-107` | **stated**: "Displays grouped timestamp options from backend / Shows confidence levels and source agreement" (`:5-8`) |
| Badges on rows | "Recommended" if the option is both earliest and highest-scored; otherwise "Earliest" and/or "Most Reliable" separately | `:68-78` | **stated**: "Highlights earliest and highest-scored options" (`:8`); "System pre-selects recommended timestamp with 'Recommended' badge" (`04-CONTEXT.md:133`) |
| System pick | Backend's chosen option is pre-selected and has a green left border (`system-pick`) | `:38-44, 86`, `timeline.css:39-42` | stated as above |
| Choosing | Click anywhere on a row or its radio | `:166-179` | **stated**: "Click source row to select it" (`04-CONTEXT.md:134`) |
| Manual Entry row | Radio + free-text box, placeholder "e.g., Jan 2020, 2019-08-15, 2020". Pre-filled with the selected option's date (YYYY-MM-DD). Focusing the box selects Manual. Live preview: "Parsed: …" (green), "Could not parse date" (red), or hint "Pre-filled from selected date" | `:118-162, 181-219` | **stated**: "Manual entry with Chrono parsing" (`:9`); "Pre-fill with system's recommended timestamp"; "Partial dates allowed" (`04-CONTEXT.md:150-152`) |
| Parsing | chrono natural-language parser, falling back to `new Date()` | `:238-251` | stated above |
| No sources | "No timestamp sources detected" + manual entry | `:52-59` | inferred: a date can still be supplied |
| Saving | Nothing is saved until "Confirm & Next" (3.4). Timestamps are per file only | `viewport-details.js:599-611` | **stated**: "Timestamps are single-file only (not bulk)" (`04-CONTEXT.md:76`) |

Display format: `en-US`, short month, day, year, hour:minute, in the browser's zone (`:270-286`).

### 3.3 Tags section — `tags.js`

| Element | Behaviour | Ref |
|---|---|---|
| Pills | One per tag, each with × to remove immediately (no confirmation); `DELETE /api/files/<id>/tags/<name>` | `:262-278, 339-359` |
| Empty state | "No tags" | `:253-258` |
| Add box | "Type tag, press Enter"; lowercased and trimmed; `POST /api/files/<id>/tags` | `:302-337` |
| Autocomplete | Up to 5 matches from the 20 most-used tags, with usage counts; arrow keys + Enter or click to fill the box | `:131-172, 174-192` |

Purpose **stated**: "Full management in examination (add/remove)" versus "Quick add in toolbar
(add only)" (`tags.js:5-9`); "Tags NOT visible on grid thumbnails — only in examination view";
"Case insensitive, normalized to lowercase" (`04-CONTEXT.md:108-114`).

### 3.4 Action buttons per mode — `viewport-details.js:431-534`

| Mode | Button | What it does | Confirmation |
|---|---|---|---|
| Unreviewed (file not reviewed) | **Confirm & Next** (primary) | Saves the chosen timestamp (selected option, parsed manual entry, else the detected one) via `POST /api/files/<id>/review`; marks reviewed; advances. Button reads "Saving..." (`:589-631`) | None |
| Unreviewed / Reviewed | **Discard** (red, below a divider) | `POST /api/files/<id>/discard`; advances (`:671-706`) | Anchored, dangerous: "Discard File — Discard "name"?" [Discard] |
| Reviewed (file reviewed) | **Clear Review** | `DELETE /api/files/<id>/review`; clears reviewed state and final timestamp; advances (`:633-657`) | None |
| Any (file discarded), and Discarded mode | **Restore** | `DELETE /api/files/<id>/discard`; advances (`:708-732`) | None |
| Duplicates | **Keep This, Discard Others** (green) | Bulk-discards every other file of this file's group (reason `duplicate_resolution`), clears the kept file's duplicate flag, then advances to the next group. Reads "Keeping..." (`:734-797`) | Anchored, dangerous: "Keep Duplicate — Keep "name" and discard N other file(s)?" [Keep This] |
| Duplicates | **Not a Duplicate** | Removes this file from the group. If 2+ remain, stays in the group; if 1 remains, that one is released too and it advances to the next group. Reads "Removing..." (`:799-862`) | Anchored: "Not a Duplicate — Remove "name" from the duplicate group?" [Remove] |
| Duplicates | **Discard** (red) | As above, single file | As above |
| Similar | **Keep This, Discard Others** (green) | `POST /api/similar-groups/<id>/resolve` with this file as keeper; next group (`:864-929`) | Anchored, dangerous: "Keep Similar — Keep "name" and discard N other file(s)?" [Keep This] |
| Similar | **Keep All** | `POST /api/similar-groups/<id>/keep-all`; group dissolved, nothing discarded; next group. Reads "Keeping All..." (`:931-975`) | Anchored: "Keep All Similar — Keep all files in this similar group?" [Keep All] |
| Similar | **Not Similar** | Removes this file from the group; same 2+/1 rule as Not a Duplicate (`:977-1040`) | Anchored: "Not Similar — Remove "name" from the similar group?" [Remove] |
| Similar | **Discard** (red) | Single file | As above |
| Failed | none | "view only, no actions" (`:495-496`) | |

**Undo**: there is no undo control. Reversal is by the explicit opposites: Restore (for
discard) and Clear Review (for confirm). Planned but absent: "Undo (Ctrl+Z) for immediate
reversal + explicit unreview for deliberate reversion" (`04-CONTEXT.md:103`).

Purposes, **stated**:
- "Confirm & Next button (single action, moves to next file)"; "No explicit skip — just navigate away if not ready to decide" (`04-CONTEXT.md:139-140`).
- Duplicate actions: "'Not a duplicate' — removes file from group, returns to main grid; 'Discard' — excludes file from output entirely; 'Select best' — keeps this image, others auto-discarded" (`04-CONTEXT.md:91-94`).
- Keep All exists because "Unlike exact duplicates (keep one), similar groups allow keeping multiple files" (`06-04-PLAN.md:52`).
- Lone survivor released: "Last file can't be a 'duplicate' alone — clear its group" (`viewport-details.js:836`).
- Discard-others limited to one group: "With a multi-file selection the navigation set is the selection, which can span several groups; 'discard others' must never reach beyond one" (`viewport-details.js:660-663`).
- "Confirmation dialogs required for all destructive and bulk actions" (`04-CONTEXT.md:118`).

### 3.5 Anchored confirmation dialogs — `modal.js:79-166`

| Property | Behaviour | Ref |
|---|---|---|
| Position | Placed just above the button that triggered it (8px gap), right-aligned to it; below it if there is no room above | `:148-166`, `main.css:2810-2818` |
| Style | Dangerous actions get a red confirm button | `:136` |
| Dismiss | Cancel button, ×, click outside, `Esc` | `:236-250` |
| Keyboard | Focus starts on the confirm button; `Tab` trapped; viewport shortcuts suspended | `:252-276`, `viewport-ui.js:236-238` |
| Target captured | The file id is captured before the dialog opens, so the action hits the file named in the dialog | `viewport-details.js:673-674, 801` |

Purpose: **stated** in project CLAUDE.md, "Anchored modal positioning (confirmation dialogs
appear near the triggering button)"; and "navigating behind a confirmation would change the
file it is asking about" (`viewport-ui.js:236-237`). Keeping the eye and pointer where the
decision is being made is **inferred**.

## 4. Flow behaviours

### 4.1 After a single-file action (Confirm, Clear Review, Discard, Restore)

`applyAndAdvance` (`viewport-details.js:563-587`):

1. The tile's data and badges are updated in place (e.g. ✓ appears).
2. The file is removed from the navigation set.
3. If files remain, the carousel moves on and the panel loads the new current file. If none
   remain, the viewport closes and the grid and counts reload (`:1055-1062`).
4. Counts are refreshed (`loadSummary`). If that leaves the current mode at zero, the mode
   auto-switches, which closes the viewport (`results.js:221-240`, `selection-core.js:76-80`).

Purpose **stated**: "After a file action ... update the tile, remove it from the navigation
set, advance to the next file, and refresh counts" (`:557-560`). Which file it lands on: see 7.3.

### 4.2 In-viewport group advancement — `viewport-details.js:1064-1176`

Runs after Keep This/Discard Others, Keep All, and Not a Duplicate / Not Similar when the
group is down to 0 or 1.

| Step | Behaviour | Ref |
|---|---|---|
| Counts | Fetches the job summary directly and updates the workflow-bar counts, deliberately avoiding the auto-mode-switch | `:1086-1095` |
| More groups in this mode | Fetches the mode's file list **without rebuilding the grid**, picks the **first group in the list**, swaps the navigation set in place (carousel animates to the new group, starting at its first file), and reloads the panel | `:1103-1149` |
| No more groups | Closes the viewport, waits for the exit to finish, then auto-selects the next mode in the fixed order Duplicates → Similar → Unreviewed → Reviewed, and reloads the grid | `:1153-1175`, `filters.js:1052-1070` |
| Guard | `_advancingGroup` tells `results.js` not to run its own exit refresh meanwhile | `:1083-1084`, `results.js:90-91` |

While advancing, the grid behind the backdrop is not refreshed; it is rebuilt when the
viewport finally closes (`results.js:102`).

Purpose **stated**: "After resolving a group, advance to the next group in the current mode.
If no more groups remain, exit viewport and auto-switch mode" (`:1065-1067`); project
CLAUDE.md: "resolving a duplicate/similar group loads next group without exiting viewport";
order **stated**: "Enforce sequential resolution: Duplicates → Similar → Unreviewed"
(`filters.js:1056`). The user stays in one continuous decide-next-decide loop: **inferred**.

### 4.3 Grid refresh after closing

`results.js:87-110`: reload counts → auto-select mode if the current one is empty → reload
files and re-render → scroll the last-viewed tile into view. **Stated**: "Reload grid when
viewport exits (reflects any changes made during examination)".

## 5. Feedback

### 5.1 Motion

| Effect | When | What it communicates | Ref |
|---|---|---|---|
| Enter FLIP | Opening | The clicked tile and its two neighbours fly from their grid cells to the carousel while the backdrop fades in (0.35s) | `viewport-core.js:94-143`, `viewport-animation.js:280-327`, `viewport.css:52-64` |
| Navigation slide | prev/next | Tiles already in the carousel slide and resize between prev/current/next roles | `tile-manager.js:541-556` |
| Navigation FLIP in | A new tile joins | Flies in from its grid cell, fading in, behind existing carousel tiles. If its grid cell is off-screen it just fades in at its target | `viewport-animation.js:67-79, 139-154, 180-193` |
| Navigation FLIP out | A tile drops out | Flies back to its grid cell while fading out | `viewport-animation.js:156-212` |
| Exit FLIP | Closing | Tiles return to their grid cells; backdrop fades out | `viewport-core.js:195-285` |
| Current always on top | During all moves | Inline z-index: current 10, sides 5, leaving 3 | `viewport-animation.js:86-114` |
| Grid locked | While open | The grid behind does not reflow when tiles are lifted out | `viewport-animation.js:341-362` |
| Resolution crossfade | Thumbnail → full | Brief dip to 70% opacity, then swap | `tile.js:325-345`, `tile.css:210-217` |
| Panel slide | Open/close | 0.3s slide from the right (bottom on phones) | `viewport.css:700-707` |
| Reduced motion | OS setting | All transitions/animations collapse to ~0ms (global rule). The JS timers still wait 350ms; particles and sounds are not gated | `main.css:2984-2993` |

Purpose **stated**: "Uses FLIP animation for tiles entering/leaving the viewport so they
smoothly animate to/from their grid positions instead of snapping" (`viewport-animation.js:18-20`);
"'Photo picked up from table' metaphor discussed for examination view — tactile feeling of
lifting and examining" (`04-CONTEXT.md:171`). The practical effect, that the user never loses
track of where a photo sits in the grid, is **inferred**.

### 5.2 Particles and sounds

Viewport code never calls `window.particles`. Effects that viewport actions trigger
**indirectly** through count updates (canvas is fullscreen at z-index 10000, so it draws
above the backdrop; the workflow bar it points at is behind the backdrop):

| Effect | Trigger | Meaning | Ref |
|---|---|---|---|
| Soft "ding" + shimmer on the Discarded chip | First discard of the job (chip appears) | A discarded pile now exists | `filters.js:828-838`, `particles.js:440-443` |
| Amber dots trail from the active mode segment to the Discarded chip (up to 8) | Discard count increases | Files moved from this queue to the discard pile | `filters.js:839-848`, `particles.js:446` |
| Shimmer + metallic shard burst + latch click on the newly active segment | Mode auto-switches (e.g. last duplicate group resolved), 300ms later | The next stage has unlocked | `filters.js:1073-1088`, `particles.js:383-385` |
| Random burst (confetti pop / fireworks crackle; 5% chance of the fart cloud + success chime) on the Export breadcrumb | Everything reviewed, Export becomes available | Celebration, with a deliberate joke variant | `filters.js:869-884` |

Whether these read well while the viewport's backdrop is up is **not verified** (never seen
rendered). Sounds are Web Audio synthesis, no audio files; `particles.muted` exists but no UI
toggles it (`particles.js:28`; no reference in `settings.js` or templates). Sounds listed in
`particles.js:656-931`: pop, crackle, fart, latch, notify, success, fail.

### 5.3 Toasts and button states

| Feedback | When | Ref |
|---|---|---|
| Error toast (red pill, bottom centre, 3s, z-index 10001) | Any failed action: "Failed to save review", "Failed to unreview", "Failed to discard", "Failed to restore", "Failed to resolve duplicates: …", "Failed to remove from duplicate group: …", "Failed to resolve similar group: …", "Failed to keep all: …", "Failed to remove from similar group: …", "Failed to add tag", "Failed to remove tag" | `viewport-details.js:624-1033`, `tags.js:335, 357`, `modal.js:288-299` |
| Success | **No toast.** Success is shown by the carousel advancing, the tile badge changing, and the counts in the workflow bar | `viewport-details.js:563-587` |
| Busy labels | "Saving...", "Keeping...", "Removing...", "Keeping All..."; buttons disabled meanwhile | `:592-596, 760-763, 812-815, 948-951` |

## 6. Intent summary (what a redesign must not lose)

| Feature | Purpose | Evidence |
|---|---|---|
| The grid tile becomes the viewer; grid visible behind | One consistent object from grid to examination; spatial continuity | stated (`STATE.md:171, 175, 178`) |
| Three-up carousel + Compare (equal boxes) + Fullscreen | Compare neighbours fairly; inspect one closely | stated (`viewport-compare.js:5-7`, `carousel-viewport-plan.md:422-428`) |
| Navigation set scoped to the group in Duplicates/Similar | Compare only the candidates for one decision | stated (`carousel-viewport-plan.md:147`, `06-04-PLAN.md:209`) |
| Navigation set = multi-selection | Ad-hoc comparison of hand-picked files | stated (`04-CONTEXT.md:69`) |
| Duplicates and Similar are separate modes with different actions | Exact duplicates keep one; similar may keep several ("Keep All") | stated (`06-04-PLAN.md:52`) |
| Badge confidence switches meaning by mode | Show the confidence relevant to the decision at hand | stated (`tile.js:143-148`) |
| Timestamp options grouped by agreement, with Recommended / Earliest / Most Reliable and manual entry | Let the user see why a date was picked and override it | stated (`timestamp.js:5-9`, `04-CONTEXT.md:128-152`) |
| Timestamp section hidden in Duplicates/Similar | Dates are decided after look-alikes are resolved (sequential workflow) | inferred (`viewport-details.js:252-257`, `filters.js:1056`) |
| Confirm & Next, no skip button | One action per file; skipping = navigating away | stated (`04-CONTEXT.md:139-140`) |
| Tag add/remove in the panel | Full tag management lives here; toolbar is add-only | stated (`tags.js:5-9`) |
| Anchored confirmations for destructive/group actions only | Confirm near the button; routine actions stay one-click | stated (CLAUDE.md, `04-CONTEXT.md:118`) |
| Group auto-advance; auto mode switch when a mode empties | Keep the user in flow; enforce Duplicates → Similar → Unreviewed | stated (`viewport-details.js:1065-1067`, `filters.js:1056`) |
| Failed files are view-only with the error reason | Explain, don't offer meaningless actions | stated (`viewport-details.js:311, 324, 495-496`) |
| FLIP in/out of grid cells | "Picked up from table" feel; no snapping | stated (`04-CONTEXT.md:171`, `viewport-animation.js:18-20`) |
| Return to same scroll position / last-viewed tile | Don't lose your place | stated (`viewport-core.js:91, 325-326`, `results.js:103`) |

## 7. Half-built, unreachable or contradictory (brief; not a bug hunt)

1. **Full-resolution images and video playback point at a removed route.** `tile.js:574` and
   `viewport-video.js:22` build `/uploads/<original_path>`. No `/uploads` route exists in
   `app/` (grep), the ledger records "`/uploads/<path>` removed" (`AUDIT-LEDGER.md:29`), and
   the replacement `/api/files/<id>/content` (`app/routes/review.py:133`) is referenced by no
   JS. Expected effect: images silently stay on the thumbnail (the preload's `onerror` just
   stops, `tile.js:341-343`); the video player gets a 404 source. Video stills (`_preview.jpg`)
   are unaffected. The ledger already flags "viewport full-res + video" as needing a browser
   pass (`AUDIT-LEDGER.md:68-71`). Not verified at runtime.
2. **"Recommended to keep (highest quality)" in the panel appears unreachable.** The panel
   always replaces the list record with `/api/files/<id>` (`viewport-details.js:236-241`),
   and that response has no `is_recommended` (`app/routes/review.py:104-130`); only the list
   serializer sets it (`app/routes/jobs.py:522`). The ★ tile badge still works.
3. **"Confirm & Next" goes to the first file of the set, not the next one.** After removal,
   `updateNavigationSet` cannot find the current file and falls back to index 0
   (`viewport-navigation.js:157-176`). Same for Discard / Restore / Clear Review.
4. **Next group = first group in the list**, not the one after the group just resolved
   (`viewport-details.js:1127-1137`). Usually the same thing since resolved groups leave the list.
5. **Panel × and the layout get out of step.** The panel's × hides the panel but the grid
   keeps its `with-details` class, so the carousel stays shifted left and the next `Space`
   only removes the class (`viewport-details.js:127-132` vs `viewport-ui.js:350-360`).
6. **Reviewed mode shows selectable timestamp options but no button to save a change**; only
   "Clear Review" and "Discard" are offered (`viewport-details.js:499-520`).
7. **Manual entry falls back silently.** If Manual is selected but the text was never typed
   (pre-filled) or does not parse, Confirm saves the detected timestamp instead
   (`timestamp.js:186-192, 253-268`, `viewport-details.js:599-603`).
8. **Planned but not present**: timeline visual for source agreement (`04-CONTEXT.md:130`);
   calendar picker (`:149`); source weight tooltips (`:135`, stub at `timeline.css:227-229`);
   Ctrl+Z undo (`:103`); click-outside to dismiss (`:84`; backdrop click is a no-op);
   `Enter` = confirm and `Delete` = discard inside the viewport (`:124`); multi-keep
   checkboxes for similar groups (`06-04-PLAN.md:22, 279`); timestamp gap between burst
   frames (`06-04-PLAN.md:342`); zoom/pan.
9. **Events with no listener**: `viewportModeChange`, `fileSelected`, `fileExamine`
   (dispatched at `viewport-ui.js:179`, `selection-core.js:104, 116`).
10. **Unused or leftover**: `hidden` tile position ("Legacy state, unused",
    `carousel-viewport-plan.md:116`); `navigateToNext`, `formatTimestamp`
    (`viewport-details.js:1045-1051, 1201-1209`); `hideDetailsPanel`, `goToFile`, `toggle`;
    `examine` dropdown action with no menu item; `.vp-timestamp-display`, `.vp-tag`,
    `.vp-error` styles (`viewport.css:857-894, 939-943`); legacy badge block in
    `timeline.css:148-164`; `particles.muted` with no control.
11. **Contradictory comments/styles**: `tile.css:280-286` hides side-tile badges while
    `viewport.css:201-210` shows them (the latter wins by specificity); the nav-arrow comment
    says "visible in carousel + fullscreen" (`viewport.css:316`) but code shows them only in
    fullscreen; the plan's exit flow describes no exit animation (`carousel-viewport-plan.md:432-441`)
    though one now exists; mode tooltips all say "(V)" though V cycles rather than selects.
12. **Dimension field names differ**: list uses `image_width/height`, detail uses
    `width/height`; the panel only reads the latter (works because it always refetches).
13. **Group-size assumptions under multi-selection**: "N of M in group" and the
    "one file left, release it" rule use the navigation set, not the real group
    (`viewport-details.js:371-375, 829-844`); "Keep All" acts on the whole server-side group.
