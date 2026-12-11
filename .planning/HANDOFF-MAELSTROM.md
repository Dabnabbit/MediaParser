# Handoff to a Maelstrom session (written on Fathom, 2026-12-11)

You are on Maelstrom, the Windows machine. Development of MediaParser happens on Fathom; you are
here only for the two jobs below that need Windows or something Maelstrom can reach. Do not develop
features here.

## Rules

- **The checkout in WSL at `/home/dab/Projects/MediaParser` is an old copy. Do not edit it, build
  from it, or commit in it.** Same for `/mnt/d/Work/Scripts/MediaParser`. Both are many commits
  behind.
- Work from a fresh clone of Gitea, branch `feat/phase6-visual`:
  `git clone -b feat/phase6-visual ssh://git@gitea.lan:2222/Dabentz/mediaparser.git`
  Put it somewhere new on the Windows side (for example `C:\Dev\MediaParser`), not inside the old
  WSL checkout. A build must run in Windows itself, not WSL.
- Push to the `local` remote (Gitea) only, and only when the user asks. `origin` is GitHub; a push
  to GitHub `main` publishes the Docker image.
- Status and history live in `.planning/AUDIT-LEDGER.md`. Add what you do to it, and read
  `CLAUDE.md` first.
- The user's standing decision: keep `exiftool_files/` in git and make the Windows build use it.

## Job 1: make the portable Windows build work

What it is: `scripts/build-windows.py` assembles a folder with embedded Python, ffmpeg, ExifTool and
the app; `MediaParser.bat` runs `tools\python\python.exe launcher.py`; `launcher.py` starts Flask
and the worker and opens the browser. It has never been built since the audit.

Known to be broken (found by reading, never run):

1. `EXIFTOOL_URL` in `scripts/build-windows.py` points at SourceForge for ExifTool 13.50 and
   returns 404.
2. `launcher.py` sets `EXIFTOOL_PATH` to `tools\exiftool\exiftool.exe`. The committed
   `exiftool_files/` (13.27) has `perl.exe` and `exiftool.pl` but no `exiftool.exe` launcher, so
   copying that folder alone does not give pyexiftool something to start.

What "done" means:

- `python scripts\build-windows.py` finishes on a clean machine state (empty cache) without the
  dead download. Preferred: use the committed `exiftool_files/` and solve the launcher (either
  commit the small launcher exe next to it, or point `EXIFTOOL_PATH` at a wrapper that pyexiftool's
  stay-open mode accepts; test whichever you choose, `perl.exe exiftool.pl -stay_open` through a
  `.bat` is known to be unreliable with pipes).
- The built folder, copied somewhere else (ideally a path with a space in it), starts from
  `MediaParser.bat`, and a real job runs end to end: upload the files in `tests\e2e-samples` and
  `tests\e2e-odd`, review, export. Check that exported JPEGs have `DateTimeOriginal` written
  (`exiftool -time:all file`), that the HEIC gets a thumbnail (needs `pillow-heif` in the embedded
  Python), and that a video gets a thumbnail (ffmpeg).
- New since the build was last touched, so check each is in the bundle: `app/static/fonts/`,
  `app/static/css/tokens.css` and `layout.css`, `app/static/js/store.js`, `icons.js`,
  `stage-banner.js`, the `pillow-heif` dependency, `app/lib/tz.py` (needs `tzdata` on Windows:
  Python's `zoneinfo` has no system zone database there, so `ZoneInfo('America/New_York')` fails
  without it; `tzdata` is in `requirements.txt`, so confirm it lands in the bundle).
- Record the result in the ledger: what you changed, what you ran, what you saw.

## Job 2 (only if the user asks): reach the old exports on the QNAP

Background: exports made before 2026-12-10 may carry shifted dates (the old code wrote UTC instead
of local time into the filename and EXIF), and images whose extension contradicts their content
were exported with no EXIF date. The files are on the QNAP (`FamilyBox`, `192.168.50.10`) under
`/share/CACHEDEV2_DATA/Pix`, which Immich reads as an external library.

`scripts/check_exported_dates.py` is a read-only scanner for this: it compares each exported
filename against dates inside the file that the old export never touched, and prints a verdict per
file plus a summary. It needs Python 3.9+ and `exiftool` only.

Fathom cannot reach the QNAP (no SSH key accepted, no share mounted). When this note was written
Maelstrom had only `\\FamilyBox\Roms` mapped. If the user gives you access to the Pix share, run:

    python scripts\check_exported_dates.py \\FamilyBox\<share>\<folder> --zone America/New_York --csv report.csv

Use the zone the photos were taken in. **Read only: do not rename, move or rewrite anything on the
QNAP.** Any repair is a separate decision for the user, because Immich indexes those paths.

## Things already settled, so do not redo them

- The old databases on Maelstrom (`instance/mediaparser.db` and
  `instance/mediaparser.pre-recovery-20261210.db` in the WSL checkout) are both empty: every table
  has zero rows. They cannot help with the date check.
- Fathom can SSH to Maelstrom as `ssh maelstrom` (lands in PowerShell as `daben`).
- The visual overhaul, store, icons and narrow-screen work are done on Fathom and verified in a
  browser there; nothing of that needs repeating on Windows beyond the end-to-end run in Job 1.
