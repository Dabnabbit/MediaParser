# Inventory: thumbnail grid, tiles, badges, selection, grid actions

Function-and-purpose inventory (not a bug list). Written 2026-12-10 from a read of the code on
branch `feat/phase6-visual`. Nothing was run in a browser; everything below is traced from source.
"Stated" = a comment or planning doc says why. "Inferred" = my reading of names and behaviour.

Paths are relative to `/home/dab/Projects/MediaParser`. Short names used below:

| Short | File |
|---|---|
| tile.js | `app/static/js/tile.js` |
| tm.js | `app/static/js/tile-manager.js` |
| vs.js | `app/static/js/virtual-scroll.js` |
| sel-core | `app/static/js/selection-core.js` |
| sel-ev | `app/static/js/selection-events.js` |
| sel-act | `app/static/js/selection-actions.js` |
| results.js | `app/static/js/results.js` |
| slider.js | `app/static/js/slider.js` |
| filters.js | `app/static/js/filters.js` |
| tags.js / timestamp.js | `app/static/js/tags.js`, `app/static/js/timestamp.js` |
| main.css / tile.css / tags.css / viewport.css | `app/static/css/...` |
| index.html / base.html | `app/templates/...` |
| 03-CONTEXT / 04-CONTEXT | `.planning/phases/03-web-ui-upload-status/03-CONTEXT.md`, `.planning/phases/04-review-queues-timestamps/04-CONTEXT.md` |
| carousel-plan | `.planning/carousel-viewport-plan.md` |

---

## 0. Things a redesign most easily loses (read this first)

1. The tile is one element used everywhere: the same DOM tile is the grid thumbnail and the
   large image in the viewer (it animates from its grid cell to the centre). Stated: "Tiles are
   the universal unit - Same element renders at any size" (carousel-plan:50); "Grid stays in
   document flow - Never yanked out of position" (carousel-plan:53).
2. Badges are mode-aware. The same file shows different badges, and the confidence letter means
   something different, depending on the current mode (section 1).
3. Group membership is shown by a per-group colour on the border, halo and badge, not by layout.
4. Selection drives everything: bulk actions, tagging, and which files the viewer steps through.
5. A second click on the only selected tile opens the viewer. Double-click and Enter also do.
6. In Duplicates and Similar modes, opening a tile limits the viewer to that tile's group.
7. Selection is cleared on mode change on purpose (stated, sel-core:34-35).
8. The grid holds every file in the mode (no paging) and scrolls with a custom scrubber.

---

## 1. Tile anatomy and every indicator

### 1.1 Layout of a tile

Built by `Tile.buildInnerHTML` (tile.js:162-227). Square tile (`aspect-ratio: 1`, image
`object-fit: cover`; main.css:1420-1459).

| Zone | Content | Source |
|---|---|---|
| Top-left, wrapping row | Info badges, in this fixed order: confidence, recommended, duplicate, similar, reviewed, failed, discarded | tile.js:203-211; main.css:1758-1764 |
| Top-right | Selection checkbox (hidden until hover or selected) | tile.js:212-215; main.css:1767-1783 |
| Centre | Play-button circle if the file is a video | tile.js:223; main.css:1848-1874 |
| Bottom strip | Filename over a dark gradient, shown only when the tile is selected | tile.js:225; main.css:1929-1951 |
| Whole tile | Border, halo and wash for selection and group membership | main.css:1440-1444, 2214-2282 |

The badge layer does not take clicks (`pointer-events: none`, main.css:1748) except the
checkbox, the duplicate badge and the similar badge, which opt back in (main.css:1775, 1881, 2659).

### 1.2 Badges

Base look: 20px high, rounded 3px, bold 0.65rem, white on 70% black (main.css:1829-1841).

| Badge | Glyph / look | Trigger | Tells the user | Mode behaviour | Refs |
|---|---|---|---|---|---|
| Confidence | Letter H / M / L / N. Green, amber (black text), red; N has no colour rule so it shows the default dark chip | Always, unless the tile is failed | How sure the system is (meaning depends on mode, see 1.3) | Duplicates: `exact_group_confidence`. Similar: `similar_group_confidence`. Other modes: timestamp `confidence`. Falls back to timestamp confidence, then "none" | tile.js:149-156, 167-169, 204; main.css:1843-1845 |
| Recommended | Star on amber, not clickable | `is_recommended` true | "Recommended to keep" (tooltip): the system's pick of the best file in the group | Only in Duplicates and Similar modes | tile.js:194-198; main.css:1891-1896; computed server-side per group, `app/routes/jobs.py:352-379` |
| Duplicate | Overlapping-squares glyph (U+29C9) in the group's colour; grows 1.3x on hover; clickable | `is_duplicate` true | File is in an exact-duplicate group; the colour identifies which group. Tooltip "Duplicate group" | Hidden in Similar mode | tile.js:178-182; main.css:1876-1889 |
| Similar | "Approximately equal" glyph (U+2248) in the group's colour; grows on hover; pointer cursor | `is_similar` true | File is in a similar group. Tooltip "Similar group (burst / panorama / similar)" | Hidden in Duplicates mode | tile.js:186-191; main.css:2652-2667 |
| Reviewed | White check on green circle | `reviewed_at` set | A decision has been recorded for this file | All modes | tile.js:208; main.css:1898-1903 |
| Failed | White X on red circle; replaces the confidence badge | `processing_error` set, or current mode is Failed | File could not be processed | In Failed mode every tile gets it | tile.js:174, 204, 209; main.css:1913-1918 |
| Discarded | Bin emoji on grey circle | `discarded` true | File is excluded from the export | All modes (mainly seen in Discarded mode) | tile.js:210; main.css:1920-1926 |
| Video play overlay | 40px dark circle with a play triangle, centre of tile; enlarges on hover | MIME type starts with `video/` | This is a video | All modes | tile.js:170, 223; main.css:1848-1874 |

Badges are rebuilt in place when file data changes (`Tile.updateBadges`, tile.js:469-550),
for example after an action in the viewer.

Purpose:
- Stated (04-CONTEXT:38-43, 48): "Badges on thumbnails: Confidence badge (colored); Media type
  badge (different shape: circle=image, play-button=video); Checkmark badge when reviewed; Orange
  exclamation (!) for anomaly/warning; Red X for failed files"; "Always show confidence badges
  (consistency across all contexts)". ROADMAP.md:124: "Confidence score displayed with
  color-coded badge (green/yellow/red) for each file".
- Stated (03-CONTEXT:53): "Recommended pick badge: system suggests best version based on
  resolution/metadata quality".
- Stated for the mode filtering (tile.js:176, 184): the duplicate badge is "hidden in similar
  mode (not actionable yet/already resolved)"; the similar badge is "hidden in duplicates mode
  (not actionable yet)". So a tile only advertises the grouping the user can act on now.
- Discarded badge: inferred (marks excluded files; no doc found).

### 1.3 What the confidence letter means per mode

The chip tooltips in the action bar spell this out (filters.js:415-446):

| Mode | High | Medium | Low |
|---|---|---|---|
| Duplicates | Near-identical match (distance 0-1) | Close match (distance 2-3) | Weak match (distance 4-5) |
| Similar | Strong visual similarity | Moderate similarity | Marginal similarity |
| Unreviewed, Reviewed, Discarded, Failed | Multiple sources agree | Single reliable source | Filename only or conflicts |

Stated in code (tile.js:143-148): "duplicates mode: match confidence ... similar mode: match
confidence ... other modes: timestamp confidence". "N" (none) files are listed with Low
(filters.js:928-932: "Include 'none' with 'low' since they're both uncertain timestamps").

### 1.4 Borders, colours and other states

| State | Look | Trigger | Purpose | Refs |
|---|---|---|---|---|
| Resting | 2px transparent border, alt background behind image | default | - | main.css:1420-1433 |
| Hover | Scale 1.02, soft shadow; checkbox fades in; video play icon enlarges | mouse over | Affordance; inferred. 04-CONTEXT:172 mentions "Faux 3D effects ... CSS transforms for hover/selection effects" | main.css:1435-1438, 1780-1783, 1871-1874 |
| Selected | Scale 1.03, blue border, blue glow, 10% blue wash over the image, checkbox ticked and always visible, filename strip visible | file id in selection | Stated (04-CONTEXT:66): "Selection indication: combination of scale + shadow + colored border" | main.css:1440-1444, 1949-1951, 2214-2221 |
| Duplicate group | 3px solid border in the group colour plus a 4px translucent halo of the same colour that spills into the grid gap; stronger on hover | `is_duplicate` and mode is not Similar | Stated (04-CONTEXT:44, 89): "Border color indicates duplicate group membership". Halo stated (main.css:2233): "Box-shadow extends into the grid gap to visually link adjacent duplicates" | tile.js:104-108, 134; main.css:2227-2246 |
| Similar group | Same treatment using the similar group's colour | `is_similar` and mode is not Duplicates | Same idea for similar groups; inferred by parallel | tile.js:109-113, 135; main.css:2257-2274 |
| Group + selected | Blue selection border and glow replace the group colour (the badge keeps the group colour) | both | Stated (main.css:2249): "Selection overrides duplicate color" | main.css:2248-2255, 2276-2282 |
| Group colour | One hue per group, derived from a hash of the group id; fixed 75% saturation, 50% lightness; default amber when no id | per group | Stated (results.js:442-443): "Generate a consistent color for a duplicate group based on its hash". Same group is always the same colour across reloads | results.js:445-470 |
| Image swap | Image dips to 70% opacity while a higher-resolution source loads | tile grows past 180px or enters viewer | "MIPMAP": stated (tile.js:5) "Observe their own size and auto-switch image resolution" | tile.js:267-345; main.css:1461-1464 |
| No thumbnail | `/static/img/placeholder.svg` | `thumbnail_path` missing | Fallback | tile.js:559-563 |
| `.discarded`, `.reviewed` classes | No visual effect (no CSS rule found) | set by `buildClassName` | Hook only | tile.js:136-137 |

### 1.5 How the tile changes inside the viewer (for cross-reference with viewport.md)

- Checkbox hidden; selection border, glow and wash removed; group colour kept
  (viewport.css:239-265). Stated: "selection doesn't apply during examination".
- Badges on the current tile are enlarged (viewport.css:213-219); filename always shown on the
  current tile, hidden on side tiles (viewport.css:222-236).
- Grid tiles behind the backdrop ignore the mouse (viewport.css:73-76).

---

## 2. Selection

Owner: `SelectionHandler` (sel-core, sel-ev, sel-act). Stated (sel-ev:17; results.js:125-127):
"SelectionHandler owns ALL grid clicks" to avoid two handlers fighting. One delegated listener
on `#unified-grid`.

### 2.1 Ways to select and deselect

| Gesture | Result | Refs |
|---|---|---|
| Click a tile (no modifier) | Selection becomes just that tile | sel-ev:240-249 |
| Click the tile that is already the only selection | Opens the viewer on it | sel-ev:242-245 |
| Double-click a tile | Opens the viewer on it | sel-ev:47-53 |
| Ctrl-click or Cmd-click | Toggles that tile, keeps the rest | sel-ev:233-239 |
| Shift-click | Adds every file from the last-clicked tile to this one, in display order. Additive, it never removes. Works across tiles that are scrolled out of view | sel-ev:223-232 |
| Click the tile's checkbox | Toggles that tile without touching the rest; never opens the viewer | sel-ev:26-32; sel-core:194-204 |
| Click the duplicate badge | Selection becomes the whole exact-duplicate group of that file (within the files currently listed) | sel-ev:38-41, 261-276 |
| Ctrl+A / Cmd+A | Selects every file in the current list, including ones not rendered | sel-ev:84-90; sel-core:166-173 |
| Escape | Clears the selection (only if there is one) | sel-ev:69-74 |
| Action-bar checkbox zone | No selection: select all. Any selection: clear | sel-ev:110-117 |
| Action-bar count zone | No selection: select all. 1 to 4 selected: open viewer. More than 4: nothing | sel-ev:120-128 |
| Menu "Select Group" (Duplicates, Similar modes) | Expands the selection to the full group(s) of every selected file | sel-ev:184-192; sel-core:217-253 |
| Confidence chip menu "Select all HIGH / MEDIUM / LOW" | Adds every listed file with that confidence to the selection | filters.js:297-300, 401-405; sel-core:175-184 |
| Drag / lasso | Not implemented. The grid only suppresses text selection and image dragging while clicking (main.css:1415-1417, 1429-1431; tile.js:222) | - |
| Arrow keys between tiles | Not implemented; tiles are not focusable | - |

Keyboard shortcuts stand down while typing in an input, while a dialog is open, and while the
viewer is open (sel-ev:57-66).

Purpose:
- Stated (04-CONTEXT:64-69): "Shift-click for range selection, Ctrl-click for toggle"; "Can
  deselect individual files from multi-selection"; "Multi-file preview: 2-4 files side-by-side".
- Stated (04-CONTEXT:90): "Click/action auto-selects entire duplicate group".
- Stated (03-CONTEXT:48): "Multi-select capability built into the grid (Phase 4+ will add actions)".
- Checkbox: inferred. It gives a toggle that needs no modifier key and cannot open the viewer by accident.
- The 1-to-4 limit on Enter / count zone: stated in a comment (sel-ev:93) "Open examination view
  for selection (1-4 files for comparison)".

### 2.2 What persists

| Event | Selection | Refs |
|---|---|---|
| Scrolling (tiles destroyed and rebuilt) | Kept. Ids live in `SelectionHandler.selectedIds`, mirrored to `TileManager.selectedIds`, and re-applied when a tile is created | tm.js:42-43, 109-112; sel-core:255-263 |
| Tile-size change | Kept (same mechanism) | - |
| Confidence chip toggled (same mode) | Kept, even for files the chip just hid | sel-core:32-41 only clears on mode change |
| Mode change | Cleared. Stated: "A selection made in one mode must not carry into another, where the selected files are no longer visible but actions still hit them" | sel-core:32-41 |
| Opening and closing the viewer | Kept; the grid reloads and re-applies it | results.js:89-110, 262-266 |
| After discard, restore, keep-selected, not-duplicate, not-similar, bulk review of a selection | Cleared | sel-act:62, 108, 157, 182, 208, 274, 344-346 |
| After adding a tag | Kept (so several tags can be added to the same selection; inferred) | tags.js:194-238 |
| New job / reset | Cleared, viewer closed | sel-core:366-376; results.js:48-77 |
| Page refresh | Lost (not stored) | - |

### 2.3 The action bar (the "selection toolbar")

Markup index.html:169-278; styles main.css:1984-2208. It is always visible above the grid and
changes with the mode (stated, main.css:1981: "ACTION BAR (always visible, mode-aware)"). The
original plan had it appear only when files are selected (04-CONTEXT:73-74: "Contains: selection
count, tag input, bulk actions (discard), clear selection").

Left to right:

| Control | What it does | Refs |
|---|---|---|
| Selection pill, zone 1 (checkbox icon) | Select all / clear. Icon shows a tick when anything is selected. Tooltip switches between "Select all visible files" and "Clear selection" | index.html:173-178; sel-core:301-311; main.css:2117-2134 |
| Selection pill, zone 2 (count) | Shows "N total" with nothing selected, "N selected" otherwise. Click behaviour in 2.1. Tooltip says "Click to examine selected file" (1) or "Click to compare selected files" (2-4) | sel-core:312-335 |
| Selection pill, zone 3 (chevron) | Opens the actions menu for the current mode | sel-ev:131-139; index.html:186-218 |
| Confidence chips H / M / L | Eye or count zone: show or hide files of that confidence in the grid. Chevron: per-level bulk menu (below). Dimmed and inert when the count is zero, and in Discarded and Failed modes | index.html:220-269; filters.js:100-108, 283-330, 708-722 |
| Tag input + "Tag" button | Add one tag to the selected files (section 4.3). Hidden in Failed mode | index.html:274-275; filters.js:702-706 |
| Tile-size slider | 80 to 240px, default 150 (section 3.2) | index.html:276 |

Actions menu by mode (index.html:187-217; dispatch sel-ev:170-215):

| Mode | Items |
|---|---|
| Duplicates | Keep Selected, Discard Selected, Not Duplicate, Select Group |
| Similar | Keep Selected, Discard Selected, Not Similar, Select Group |
| Unreviewed | Accept & Review, Mark Reviewed, Discard |
| Reviewed | Clear Review, Discard |
| Discarded | Restore Selected, Restore All |
| Failed | None. Stated (index.html:217): "Failed - view only, no per-file actions" |

Enabling: menu items are never greyed out. Every action except Restore All silently does
nothing when the selection is empty (early returns at sel-act:19, 38, 76, 171, 196, 222, 296).
Restore All needs no selection.

Confidence chip menu by mode (filters.js:283-330): Duplicates / Similar: "Auto-resolve HIGH
duplicates" (keep the recommended file in each group, discard the rest), "Select all HIGH".
Unreviewed: "Accept all HIGH", "Mark all HIGH reviewed", "Select all HIGH". Reviewed: "Clear
review from HIGH", "Select all HIGH". No menu in Discarded or Failed.

---

## 3. Navigation, sizing, ordering, scrolling

### 3.1 Opening the viewer and which files it steps through

Entry points: click on the sole selected tile, double-click, Enter with 1 to 4 selected, the
count zone with 1 to 4 selected (sel-ev:47-53, 92-99, 120-124, 242-245). With several files
selected the viewer starts on the first one selected.

The set the viewer navigates (`getNavigableFileIds`, sel-core:125-160), first rule that matches:

| Condition | Viewer steps through |
|---|---|
| More than one file selected | Only the selected files, in grid order |
| Duplicates mode and the tile is in a duplicate group | Only that group's files |
| Similar mode and the tile is in a similar group | Only that group's files |
| Otherwise | Every file currently listed in the grid |

Purpose: stated (carousel-plan:119-148) "View modes are filters ... When examination opens,
navigation is constrained to the filtered file set only." Group scoping: inferred from the
duplicate workflow ("Pick ONE file to keep per group", `.planning/designs/duplicate-detection-system.md:34`).
Selection scoping: stated (04-CONTEXT:69) "Multi-file preview: 2-4 files side-by-side".

On leaving the viewer the grid reloads, switches mode automatically if the current mode is now
empty, and scrolls so the last viewed tile is on screen (results.js:89-110; stated: "reflects any
changes made during examination").

### 3.2 Tile size

- Slider in the action bar, 80-240px, live while dragging (index.html:276; results.js:113-123, 417-424).
  It sets the `--tile-size` CSS variable; columns are recomputed and centred (main.css:1728-1732, 2306).
- Not remembered between page loads. Narrow screens default to 100px (main.css:1529-1531).
- At 180px and above a tile asks for the full-resolution image (tile.js:17-20; tm.js:86-99).
- Purpose, stated (03-CONTEXT:88): "Thumbnail size should be variable - larger for duplicate
  comparison, smaller for bulk tagging". The plan was three presets, 100 / 150 / 200
  (04-CONTEXT:47); it became a continuous slider.

### 3.3 Sorting and grouping

- Order is fixed: detected timestamp, oldest first; discarded files always last
  (filters.js:38-39, 937-938; `app/routes/jobs.py:337-350`). Stated default (04-CONTEXT:52-54):
  "Sort: Derived timestamp, oldest first".
- There is no control to change the sort. The server accepts four fields (timestamp, original
  timestamp, filename, file size) and the plan lists the same four (04-CONTEXT:56-62).
- There is no grouping in the layout. Groups are shown only by colour. Group members sit next to
  each other only when their timestamps are adjacent (usual for exact duplicates; inferred, not verified).
- Filtering: by mode (workflow bar) and by confidence chips. No tag filter control exists in the
  page although TAG-04 "User can filter view by tag" is marked complete (REQUIREMENTS.md:42) and
  the file-list helper documents a `tag` parameter (`app/static/js/modal.js:33`).

### 3.4 Scrolling

| Behaviour | Detail | Refs |
|---|---|---|
| Own scroll area | Grid is a fixed-height box, `100vh - 280px`, min 300px; the page itself does not scroll through tiles | main.css:2288-2307 |
| All files loaded | The whole mode is fetched (in pages of 2000 behind the scenes) and kept in memory; stated "Grid scrolls natively; no offset/limit windowing needed" | results.js:131-150; modal.js:39-63 |
| Virtual rendering | Only visible rows plus 3 rows above and below have DOM tiles. Purpose stated (vs.js:2): "Only renders DOM for visible tiles" (performance on large imports) | vs.js:42, 169-196; tm.js:249-313 |
| Custom scrubber | Native scrollbar hidden; a 36px strip on the right has a draggable thumb sized to the visible fraction. Drag, click the track to jump, mouse wheel over it, touch drag. Label under it shows "N files". Fades out when everything fits | slider.js:46-127, 133-161, 185-197; main.css:2298-2335 |
| Keyboard scrolling | Only when the scrubber track has focus: arrows move a quarter page, Shift+arrow a full page, Home / End | slider.js:108-126 |
| Reset to top | Every reload of the list (mode change, chip toggle, any bulk action) returns to the top | results.js:258-259 |
| Return from viewer | Scrolls to the last viewed file, about a third of the way down the box | results.js:103-109; vs.js:276-289 |
| Empty / error | "No files match the current filters"; "Failed to load files" | results.js:176, 254 |
| Auto mode switch | If the current mode's count drops to zero the app picks the next mode by itself | results.js:229-235 |

Scrubber purpose: named "Position Slider (Window Scrubber)" (index.html:285; main.css:2285);
stated (slider.js:4) "Custom scrollbar that syncs bidirectionally with the grid's native scroll".
Why a custom one instead of the native bar: not stated.

---

## 4. Grid actions and their feedback

Stated rule (04-CONTEXT:118): "Confirmation dialogs required for all destructive and bulk actions".

| Action | How to trigger | What it does | Confirm | Feedback | Refs |
|---|---|---|---|---|---|
| Discard | Menu "Discard (Selected)"; Delete or Backspace key (any mode) | Marks selected files discarded (excluded from export) | Yes, red button: "Discard N files from output?" | Toast "Discarded N files"; list and counts reload; selection cleared. The discarded counter in the header shimmers with a sound on first appearance, or gets a particle trail from the mode segment when it grows | sel-act:17-68; sel-ev:76-82; filters.js:827-848 |
| Keep Selected | Menu, Duplicates / Similar | Discards every unselected file in the groups the selection touches; works across several groups at once | Yes, red: "Keep N selected file(s) and discard M other(s) from group?" or "... across G groups?" | No success toast; list and counts reload; selection cleared. Toast "No other files in group to discard" when nothing to do | sel-act:220-280 |
| Not Duplicate / Not Similar | Menu | Removes the selected files from their group | No | No toast on success; list reloads; selection cleared | sel-act:169-214 |
| Accept & Review | Menu, Unreviewed | Accepts the detected timestamp as final and marks reviewed (skips files with no detected date or already reviewed) | Yes: "Accept & review N selected files?" | Toast "N files updated"; reload; selection cleared | sel-act:286-352; `app/routes/jobs.py:881-888` |
| Mark Reviewed | Menu, Unreviewed | Marks reviewed without changing a chosen timestamp | Yes | Same | `app/routes/jobs.py:890-897` |
| Clear Review | Menu, Reviewed | Un-reviews and clears the final timestamp | Yes | Same | `app/routes/jobs.py:899-904` |
| Bulk review by confidence | Chip menu, or the mode segment menu | Same three review actions applied to every file of one confidence level in the current mode | Yes: "Accept & review all N HIGH confidence files?" | Toast "N files updated"; reload; selection untouched | filters.js:628-636; sel-act:301-307 |
| Bulk review of whole mode | Mode segment menu "Mark all reviewed" / "Clear all reviews" | Applies to everything matching the current filters | Yes: "... N filtered files?" | Same | filters.js:641-647; sel-act:309-316 |
| Auto-resolve groups | Chip menu or mode segment menu, Duplicates / Similar | Keeps the recommended file in each matching group, discards the rest | Yes, red: "Auto-resolve G HIGH groups? Keep K, discard D." | Toast "Resolved G groups"; reload | filters.js:480-570 |
| Restore Selected / Restore All | Menu, Discarded; also the discarded counter's menu | Un-discards | Yes | Toast "Restored N files"; reload; selection cleared | sel-act:74-163 |
| Add tag | Tag box + Enter, or the Tag button | Adds one tag to all selected files | No | Toast `Added "tag" to N files`; with no selection, error toast "Please select files first". Grid does not reload; selection stays | tags.js:194-238 |

Sounds and particles are not fired by the grid itself. They come from the count update in
`filters.js` (discard trail, shimmer, unlock shatter, export celebration, filters.js:827-885,
1085) and belong to the workflow-bar inventory. Not traced further here.

### 4.3 Tagging detail

| Feature | Behaviour | Refs |
|---|---|---|
| Quick add | Free text, trimmed and lower-cased; new tags are created by typing them. Add-only | tags.js:194-238 |
| Autocomplete | Suggestions come from the 20 most-used tags, cached for 60 seconds and refreshed after each add. Shows up to 5 that contain the typed text, each with its usage count. Up / Down to highlight, Enter or click copies it into the box (a second Enter submits), Escape closes | tags.js:63-192; tags.css:114-161 |
| Removal | Not available from the grid. Per file only, in the viewer's details panel (pill with an x) | tags.js:247-300, 339-359 |
| Visibility | Tags are never shown on tiles | - |
| Keyboard isolation | Typing in the tag box does not trigger grid shortcuts | sel-ev:156-161 |

Purpose, stated (04-CONTEXT:106-114): "Quick add panel in selection toolbar - add tags only";
"Full management in examination view - view, add, remove tags"; "Input methods: quick-select
from recent/common + free text with autocomplete"; "Case insensitive, normalized to lowercase";
"Tags NOT visible on grid thumbnails - only in examination view". REQUIREMENTS.md:40: "User can
bulk assign tags to multiple selected files".

### 4.4 Timestamps in the grid

- The grid shows no date. The only timestamp signal on a tile is the confidence letter (outside
  Duplicates / Similar modes) and the reviewed tick.
- The only grid-level timestamp actions are the bulk ones above (accept the detected date, or
  clear it). Stated (04-CONTEXT:76): "Timestamps are single-file only (not bulk)" for choosing a
  specific date.
- Choosing between detected dates or typing one ("Jan 2020", "2019-08-15", parsed with Chrono)
  happens per file in the viewer; `timestamp.js` renders only there (timestamp.js:1-10). Options
  carry "Recommended", "Earliest", "Most Reliable" labels and "N sources agree"
  (timestamp.js:67-83). See viewport.md.
- Stated (04-CONTEXT:101): "HIGH confidence files auto-confirm (no explicit review needed)" -
  this is the intent behind "Accept all HIGH".

---

## 5. Purpose summary

| Feature | Purpose | Evidence |
|---|---|---|
| Single unified grid with mode + confidence filters | Replaced per-bucket accordions so one grid serves every stage | Stated, 04-CONTEXT:11, 20-21 |
| Confidence badge on every tile | Show how trustworthy the date (or match) is at a glance; kept everywhere for consistency | Stated, 04-CONTEXT:39, 48; ROADMAP.md:124 |
| Mode-aware badge set | Only show the grouping that is actionable in this stage | Stated, tile.js:176, 184 |
| Recommended star | Point to the best copy so the user can accept the suggestion | Stated, 03-CONTEXT:53 |
| Group colour on border, halo, badge | Tell groups apart and link their members visually without changing layout | Stated, 04-CONTEXT:44; main.css:2233; results.js:442 |
| Duplicate-badge click selects group | Fast "act on this whole group" | Stated, 04-CONTEXT:90; 04-04-SUMMARY:26-27 |
| Reviewed tick | Show progress file by file | Stated, 04-CONTEXT:100, 104 |
| Failed X, Discarded bin | Mark files that will not be exported | Stated for failed (04-CONTEXT:43); inferred for discarded |
| Video play overlay | Tell videos from photos | Stated as "media type badge", 04-CONTEXT:40 |
| Shift / Ctrl selection, checkbox, select all | Bulk work on many files | Stated, 04-CONTEXT:64-68 |
| Second click / double-click / Enter opens viewer | Inspect a file or compare 2-4 | Stated, 04-CONTEXT:69; carousel-plan:197 ("Click=select, dblclick=examine") |
| Viewer limited to selection or group | Compare exactly the candidates in question | Stated, carousel-plan:119-148; inferred for group rule |
| Selection cleared on mode change | Prevent actions hitting files the user can no longer see | Stated, sel-core:34-35 |
| Always-visible, mode-aware action bar | Offer only the actions valid for the stage | Stated in name (main.css:1981); rationale inferred |
| Quick tag with autocomplete | Bulk tagging with consistent tag names | Stated, 04-CONTEXT:106-112 |
| Tile-size slider | Large for comparing, small for bulk work | Stated, 03-CONTEXT:88 |
| Virtual scroll | Keep very large imports responsive | Stated, vs.js:2-14 |
| Scrubber | Fast travel through a long list | Inferred from name "Window Scrubber" |
| Same tile element in grid and viewer, resolution auto-upgrade | "Photo picked up from table" feel; no separate modal | Stated, carousel-plan:46-53; 04-CONTEXT:171 |
| Confirm dialogs on destructive and bulk actions | Safety | Stated, 04-CONTEXT:118 |

---

## 6. Half-built, unreachable or contradictory (brief)

| Item | Note | Refs |
|---|---|---|
| Similar badge looks clickable but is not | Pointer cursor and hover growth like the duplicate badge, but only the duplicate badge has a click handler; clicking it just selects the tile. "Select Group" in the menu is the working route | main.css:2659-2667; sel-ev:38-41 |
| "Select all HIGH" in Duplicates / Similar modes | Matches on timestamp confidence, while the chip counts and tile letters in those modes are match confidence. The files selected can differ from the files labelled | sel-core:175-184; tile.js:153-154 |
| Full-resolution image in the grid | Tiles of 180px or more request `/uploads/<original_path>`, and project notes say that route no longer exists (files are served at `/api/files/<id>/content`). The request would fail quietly and the tile keeps its thumbnail. Not verified in a browser. Comment "thumbnails are 150px" is also stale (now 480px) | tile.js:19, 568-576; CLAUDE.md "Uploads" |
| Sort control | State, saved state and API support exist; no control in the page | filters.js:38-39, 986-987 |
| Tag filter | Marked complete in requirements; no control in the page | REQUIREMENTS.md:42 |
| Warning badge | CSS for an amber "!" badge exists and the plan lists it; nothing emits it | main.css:1905-1911; 04-CONTEXT:42 |
| Date under thumbnail and hover tooltip (filename, dimensions, size) | Planned (04-CONTEXT:45-46). The current tile shows neither; only the unused legacy renderer builds a tooltip | results.js:329-330, 365 |
| Filename on hover | The live rule shows the filename only when selected. The hover rule lives in `tile.css` under `.media-tile` / `.tile-filename`, class names nothing generates | main.css:1949; tile.css:177-204 |
| `tile.css` badge system | `.tile-badge`, `.tile-checkbox`, `.media-tile`, `.badge-row`, `.tile-badge.media-video` are not produced by any script or template; the live badges are `.thumb-badge` in `main.css` | tile.css:16-204 |
| Legacy tile renderer | `createThumbnailElement` only runs if TileManager is missing; lacks the recommended badge | results.js:267-273, 293-372; AUDIT-LEDGER.md:79-80 |
| `showLoading` and `#grid-loading` | Never called; no loading indicator appears while the list loads | results.js:384-395 |
| Scrubber leftovers | Styles for a drag tooltip and position / context labels with no matching elements | main.css:2389-2427 |
| "examine" menu action | Handled in the dispatcher; no menu item uses it | sel-ev:208-213 |
| Failed mode menu | Chevron opens an empty menu | index.html:217 |
| Menu items never disabled | They no-op with nothing selected, with no hint why | sel-act early returns |
| Delete key | Offers discard in every mode, including Discarded and Failed | sel-ev:76-82 |
| Silent successes | Keep Selected, Not Duplicate, Not Similar give no toast, unlike Discard and Restore | sel-act:169-214, 271-275 |
| Selection after hiding a confidence level | Hidden files stay selected and still receive actions (the mode-change fix does not cover this) | sel-core:32-41 |
| Enter with 2-4 selected | Opens the viewer in whatever view was used last, not necessarily Compare, though the tooltip says "compare". Not verified in a browser | sel-core:313-315; viewport-core.js:128-129 |
| Unused helpers | `selectDuplicateGroup`, `Tile.wrap/create/fromElement`, `updateFiles`, `setAllPositions`, `preloadFullRes`, `getTileAtIndex`, `allowRecycling`, `isIndexInRange`; `fileExamine` event fallback; `timestamp.js` / `tags.js` default containers `#timestamp-sources-container`, `#tags-container` do not exist in the templates | AUDIT-LEDGER.md:81-84 |
| Planned but absent | Undo (Ctrl+Z) for review actions (04-CONTEXT:103); three size presets; "Clear filters" button; hide zero-count chips (they are dimmed instead) | 04-CONTEXT:25-26, 47, 103 |
