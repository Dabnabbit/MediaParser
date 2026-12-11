"""Tests for timezone handling in parsing, export naming and metadata tags."""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.lib.export import generate_output_filename
from app.lib.metadata import build_timestamp_tags, can_write_metadata, write_metadata
from app.lib.timestamp import convert_str_to_datetime, get_datetime_from_name
from app.lib.tz import iso_utc, to_local, to_utc_naive, format_offset


class TestOffsetParsing:
    def test_offset_with_colon(self):
        dt = convert_str_to_datetime('2024:01:15 12:00:00-05:00', 'UTC')
        assert dt == datetime(2024, 1, 15, 17, 0, 0, tzinfo=timezone.utc)

    def test_offset_without_colon(self):
        dt = convert_str_to_datetime('2024:01:15 12:00:00-0500', 'UTC')
        assert dt == datetime(2024, 1, 15, 17, 0, 0, tzinfo=timezone.utc)

    def test_positive_offset_overrides_default_zone(self):
        dt = convert_str_to_datetime('2024:06:01 08:00:00+09:00', 'America/New_York')
        assert dt == datetime(2024, 5, 31, 23, 0, 0, tzinfo=timezone.utc)

    def test_half_hour_offset(self):
        dt = convert_str_to_datetime('2024:06:01 12:00:00+05:30', 'UTC')
        assert dt == datetime(2024, 6, 1, 6, 30, 0, tzinfo=timezone.utc)

    def test_zulu_suffix(self):
        dt = convert_str_to_datetime('2024-06-01T12:00:00Z', 'America/New_York')
        assert dt == datetime(2024, 6, 1, 12, 0, 0, tzinfo=timezone.utc)

    def test_subseconds_before_offset(self):
        dt = convert_str_to_datetime('2024:01:15 12:00:00.50-05:00', 'UTC')
        assert dt == datetime(2024, 1, 15, 17, 0, 0, tzinfo=timezone.utc)

    def test_no_offset_uses_default_zone(self):
        dt = convert_str_to_datetime('2024:01:15 12:00:00', 'America/New_York')
        assert dt == datetime(2024, 1, 15, 17, 0, 0, tzinfo=timezone.utc)

    def test_hyphenated_date_is_not_an_offset(self):
        # "-0115" must be read as month/day, not as a -01:15 offset
        dt = convert_str_to_datetime('2024-0115', 'UTC')
        assert (dt.year, dt.month, dt.day) == (2024, 1, 15)
        assert dt.utcoffset().total_seconds() == 0
        assert dt.hour == 23

    def test_filename_date_unaffected(self):
        dt = get_datetime_from_name('IMG_2024-01-15_120000.jpg', 'UTC')
        assert dt == datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


def make_file(name='photo.jpg', final=None, detected=None):
    return SimpleNamespace(original_filename=name, final_timestamp=final, detected_timestamp=detected)


class TestLocalTimeExportNaming:
    def test_new_years_eve_stays_in_local_year(self, tmp_path):
        # 20:30 on Dec 31 in New York is stored as 01:30 Jan 1 UTC
        stored = to_utc_naive(convert_str_to_datetime('2023:12:31 20:30:00', 'America/New_York'))
        assert stored == datetime(2024, 1, 1, 1, 30, 0)

        result = generate_output_filename(make_file(detected=stored), tmp_path, 'America/New_York')
        assert result == tmp_path / '2023' / '20231231_203000.jpg'

    def test_dst_summer_offset(self, tmp_path):
        stored = datetime(2024, 7, 4, 16, 0, 0)  # naive UTC
        result = generate_output_filename(make_file(final=stored), tmp_path, 'America/New_York')
        assert result.name == '20240704_120000.jpg'

    def test_without_zone_uses_timestamp_as_is(self, tmp_path):
        stored = datetime(2024, 1, 1, 1, 30, 0)
        result = generate_output_filename(make_file(detected=stored), tmp_path)
        assert result == tmp_path / '2024' / '20240101_013000.jpg'


class TestTimestampTags:
    def test_image_gets_local_time_and_offset(self):
        tags = build_timestamp_tags('out.jpg', datetime(2024, 1, 1, 1, 30, 0), 'America/New_York')
        assert tags['EXIF:DateTimeOriginal'] == '2023:12:31 20:30:00'
        assert tags['EXIF:CreateDate'] == '2023:12:31 20:30:00'
        assert tags['EXIF:OffsetTimeOriginal'] == '-05:00'
        assert not any(k.startswith('QuickTime') for k in tags)

    def test_video_gets_utc_quicktime_tags_only(self):
        tags = build_timestamp_tags('out.MP4', datetime(2024, 1, 1, 1, 30, 0), 'America/New_York')
        assert tags == {
            'QuickTime:CreateDate': '2024:01:01 01:30:00',
            'QuickTime:ModifyDate': '2024:01:01 01:30:00',
        }

    def test_unwritable_types(self):
        assert not can_write_metadata('clip.avi')
        assert not can_write_metadata('clip.MKV')
        assert can_write_metadata('photo.jpg')

    def test_unwritable_type_reports_failure(self, tmp_path):
        target = tmp_path / 'clip.avi'
        target.write_bytes(b'not really a video')
        assert write_metadata(target, timestamp=datetime(2024, 1, 1), tz_name='UTC') is False

    def test_nothing_to_write_is_success(self, tmp_path):
        assert write_metadata(tmp_path / 'clip.avi') is True


class TestTzHelpers:
    def test_iso_utc_adds_offset_to_naive(self):
        assert iso_utc(datetime(2024, 1, 1, 1, 30)) == '2024-01-01T01:30:00+00:00'
        assert iso_utc(None) is None

    def test_to_utc_naive_converts_other_offsets(self):
        aware = datetime.fromisoformat('2024-06-01T08:00:00+09:00')
        assert to_utc_naive(aware) == datetime(2024, 5, 31, 23, 0, 0)

    def test_format_offset(self):
        assert format_offset(to_local(datetime(2024, 1, 1), 'Asia/Kolkata')) == '+05:30'
        assert format_offset(to_local(datetime(2024, 7, 1), 'America/New_York')) == '-04:00'
