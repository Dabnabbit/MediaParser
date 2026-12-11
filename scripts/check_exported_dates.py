#!/usr/bin/env python3
"""
Read-only check of files MediaParser exported in the past: is the date in the
filename (and the EXIF date written with it) the local capture time, or was it
shifted?

Background (audit phase 1, commit 221c6f6): the old export named files and wrote
EXIF:DateTimeOriginal / EXIF:CreateDate from the stored timestamp, which is UTC,
without converting to local time. A photo taken at 14:41 in New York in June
would be exported as ..._184100. The old code touched only those two tags (plus
QuickTime CreateDate/ModifyDate for video), so other dates inside the file still
say when it was really taken. This script compares the filename against them:

  IFD0:ModifyDate, XMP and maker-note dates   local time, untouched
  GPS date + time, QuickTime track/media dates UTC, untouched
  ExifIFD:OffsetTimeOriginal                   the camera's own UTC offset

It never writes. Needs Python 3.9+ and the exiftool program; nothing else.

  python3 check_exported_dates.py /path/to/exports --zone America/New_York --csv report.csv

Verdicts:
  ok          the name agrees with an untouched local date, or with UTC evidence converted to --zone
  shifted     the name is off from the true local time by a whole number of quarter hours
  name_is_utc the name equals the UTC evidence, and local time at that moment was different
  no_date     the file has no EXIF date at all (metadata was never written; see `ext` column)
  mismatch    the name and the EXIF date written with it disagree
  unknown     nothing untouched to compare against (cannot tell from the file alone)
  unclear     evidence exists but differs by an odd amount (edited or re-saved file)
"""
import argparse
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

NAME_RE = re.compile(r'^(\d{8})_(\d{6})(?:_\d{3})?\.[A-Za-z0-9]+$')
DATE_RE = re.compile(r'^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})')
OFFSET_RE = re.compile(r'([+-])(\d{2}):?(\d{2})$')
TOLERANCE = timedelta(seconds=2)

# Tags the old export did not write. Local wall-clock time.
LOCAL_WITNESSES = (
    'IFD0:ModifyDate', 'XMP-exif:DateTimeOriginal', 'XMP-xmp:CreateDate', 'XMP-photoshop:DateCreated',
    'XMP-xmp:ModifyDate', 'Composite:SubSecModifyDate', 'Apple:ContentCreateDate', 'Keys:CreationDate',
    'Canon:DateTimeOriginal', 'Nikon:DateTimeOriginal', 'Samsung:TimeStamp',
)
# Tags the old export did not write. UTC by specification.
UTC_WITNESSES = ('Composite:GPSDateTime', 'Track1:TrackCreateDate', 'Track1:MediaCreateDate',
                 'Track2:TrackCreateDate', 'Track2:MediaCreateDate')


def parse(value):
    """'2019:06:04 14:41:00[.12][-04:00]' -> (naive datetime, offset timedelta or None)."""
    if not isinstance(value, str):
        return None, None
    m = DATE_RE.match(value.strip())
    if not m:
        return None, None
    try:
        dt = datetime(*map(int, m.groups()))
    except ValueError:
        return None, None
    if dt.year < 1990:
        return None, None
    off = OFFSET_RE.search(value.strip())
    offset = None
    if off:
        offset = timedelta(hours=int(off.group(2)), minutes=int(off.group(3)))
        if off.group(1) == '-':
            offset = -offset
    elif value.strip().endswith('Z'):
        offset = timedelta(0)
    return dt, offset


def quarter_hours(delta):
    """delta as a signed number of quarter hours if it is one (within tolerance) and within a day."""
    seconds = delta.total_seconds()
    q = round(seconds / 900)
    if abs(seconds - q * 900) <= TOLERANCE.total_seconds() and abs(q) <= 14 * 4:
        return q
    return None


def fmt_delta(delta):
    s = int(delta.total_seconds())
    sign = '-' if s < 0 else '+'
    s = abs(s)
    return f'{sign}{s // 3600:02d}:{s % 3600 // 60:02d}' + (f':{s % 60:02d}' if s % 60 else '')


def judge(name_dt, tags, zone):
    """Return (verdict, delta or None, evidence string)."""
    written, _ = parse(tags.get('ExifIFD:DateTimeOriginal') or tags.get('ExifIFD:CreateDate')
                       or tags.get('QuickTime:CreateDate'))
    if written is None:
        return 'no_date', None, 'no EXIF/QuickTime date in the file'
    if 'ExifIFD:DateTimeOriginal' in tags and abs(written - name_dt) > TOLERANCE:
        return 'mismatch', written - name_dt, f'name vs ExifIFD:DateTimeOriginal {tags["ExifIFD:DateTimeOriginal"]}'

    # 1. UTC evidence: the strongest, because it does not depend on what the camera thought the zone was.
    for key in UTC_WITNESSES:
        utc, _ = parse(tags.get(key))
        if utc is None:
            continue
        if zone is not None:
            expected = utc.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)
            if abs(name_dt - expected) <= TOLERANCE:
                return 'ok', timedelta(0), f'{key} {tags[key]} is {expected} in zone'
            if abs(name_dt - utc) <= TOLERANCE:
                return 'name_is_utc', name_dt - expected, f'name equals {key} (UTC); local was {expected}'
        elif abs(name_dt - utc) <= TOLERANCE:
            return 'name_is_utc', None, f'name equals {key} (UTC); pass --zone to confirm'
        # GPS clocks and camera clocks drift apart; fall through to the local witnesses.

    # 2. The camera's own offset, if it recorded one: name should be UTC + offset.
    #    (The old export left OffsetTimeOriginal alone, so DateTimeOriginal in UTC + this offset is inconsistent.)
    # 3. Untouched local dates.
    best = None
    for key in LOCAL_WITNESSES:
        local, _ = parse(tags.get(key))
        if local is None:
            continue
        delta = name_dt - local
        if abs(delta) <= TOLERANCE:
            return 'ok', timedelta(0), f'agrees with {key}'
        q = quarter_hours(delta)
        if q is not None and best is None:
            best = ('shifted', delta, f'{fmt_delta(delta)} from {key} {tags[key]}')
        elif best is None:
            best = ('unclear', delta, f'{fmt_delta(delta)} from {key} {tags[key]}')
    if best:
        return best
    return 'unknown', None, 'no untouched date in the file to compare against'


def exiftool_batches(paths, exiftool, batch=400):
    for i in range(0, len(paths), batch):
        chunk = paths[i:i + batch]
        proc = subprocess.run(
            [exiftool, '-json', '-G1', '-a', '-time:all', '-FileTypeExtension', '-api', 'largefilesupport=1',
             '-charset', 'filename=utf8', '--'] + [str(p) for p in chunk],
            capture_output=True, text=True)
        try:
            rows = json.loads(proc.stdout) if proc.stdout.strip() else []
        except json.JSONDecodeError:
            rows = []
        by_path = {r.get('SourceFile'): r for r in rows}
        for p in chunk:
            yield p, by_path.get(str(p), {})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root', type=Path, help='folder that holds the exported files (searched recursively)')
    ap.add_argument('--zone', help='IANA zone the photos were taken in, e.g. America/New_York')
    ap.add_argument('--csv', type=Path, help='write one row per file here')
    ap.add_argument('--exiftool', default='exiftool')
    ap.add_argument('--all-names', action='store_true',
                    help='also report files not named YYYYMMDD_HHMMSS (skipped by default: not ours)')
    args = ap.parse_args()

    zone = None
    if args.zone:
        if ZoneInfo is None:
            sys.exit('--zone needs Python 3.9+')
        zone = ZoneInfo(args.zone)

    files, skipped = [], 0
    for p in sorted(args.root.rglob('*')):
        # QNAP keeps thumbnails and its recycle bin in folders like .@__thumb and @Recycle
        if not p.is_file() or any(part.startswith(('.', '@')) for part in p.relative_to(args.root).parts):
            continue
        if NAME_RE.match(p.name):
            files.append(p)
        else:
            skipped += 1
    print(f'{len(files)} files named like a MediaParser export under {args.root} ({skipped} others skipped)',
          file=sys.stderr)

    counts, deltas, by_year, rows = Counter(), Counter(), {}, []
    for n, (path, tags) in enumerate(exiftool_batches(files, args.exiftool), 1):
        m = NAME_RE.match(path.name)
        try:
            name_dt = datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S')
        except ValueError:
            counts['bad_name'] += 1
            continue
        verdict, delta, evidence = judge(name_dt, tags, zone)
        real_ext = (tags.get('File:FileTypeExtension') or '').lower()
        ext = path.suffix.lower().lstrip('.')
        ext_note = '' if not real_ext or real_ext == ext or {real_ext, ext} <= {'jpg', 'jpeg'} else f'{ext} is really {real_ext}'
        counts[verdict] += 1
        if verdict in ('shifted', 'name_is_utc') and delta is not None:
            deltas[fmt_delta(delta)] += 1
        by_year.setdefault(name_dt.year, Counter())[verdict] += 1
        rows.append([str(path), verdict, fmt_delta(delta) if delta is not None else '', evidence, ext_note])
        if n % 2000 == 0:
            print(f'  {n}/{len(files)}', file=sys.stderr)

    if args.csv:
        with open(args.csv, 'w', newline='') as fh:
            w = csv.writer(fh)
            w.writerow(['path', 'verdict', 'name_minus_true', 'evidence', 'ext'])
            w.writerows(rows)

    print('\nVerdicts:')
    for verdict, count in counts.most_common():
        print(f'  {verdict:12} {count}')
    if deltas:
        print('\nShift of the name from the true local time (shifted + name_is_utc):')
        for delta, count in deltas.most_common(12):
            print(f'  {delta:>9}  {count}')
    wrong_ext = sum(1 for r in rows if r[4])
    if wrong_ext:
        print(f'\n{wrong_ext} files have an extension that contradicts their content.')
    print('\nBy year (of the name):')
    for year in sorted(by_year):
        print(f'  {year}  ' + '  '.join(f'{k}={v}' for k, v in by_year[year].most_common()))
    for verdict in ('shifted', 'name_is_utc', 'no_date', 'mismatch'):
        sample = [r for r in rows if r[1] == verdict][:5]
        if sample:
            print(f'\nExamples, {verdict}:')
            for r in sample:
                print(f'  {r[0]}  {r[2]}  {r[3]}')


if __name__ == '__main__':
    main()
