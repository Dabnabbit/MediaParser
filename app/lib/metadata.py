"""
EXIF and file metadata extraction.

Wraps PyExifTool for consistent metadata extraction across media types.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any
import os
import logging
import exiftool

from app.lib.timestamp import convert_str_to_datetime
from app.lib.tz import as_utc, to_local, format_offset

logger = logging.getLogger(__name__)


# Path to exiftool executable - use system default or override via environment
# In production (Docker), system exiftool is installed via apt
EXIFTOOL_PATH = os.environ.get('EXIFTOOL_PATH', 'exiftool')

# Tags to check for datetime, in priority order
DATETIME_TAGS = [
    'EXIF:DateTimeOriginal',     # Best: original capture time
    'EXIF:CreateDate',           # Second best: when digitized
    'QuickTime:CreateDate',      # Video files
    'EXIF:ModifyDate',           # When last edited
    'File:FileModifyDate',       # Filesystem (least reliable)
    'File:FileCreateDate',       # Filesystem (least reliable)
]

# Tags that indicate file type
FILETYPE_TAGS = [
    'File:FileType',
    'File:FileTypeExtension',
    'File:MIMEType',
]


def extract_metadata(file_path: Path | str) -> dict[str, Any]:
    """
    Extract all metadata from a file using ExifTool.

    Args:
        file_path: Path to the file

    Returns:
        Dictionary of metadata tags and values
    """
    path_str = str(file_path) if isinstance(file_path, Path) else file_path

    with exiftool.ExifToolHelper(executable=EXIFTOOL_PATH) as et:
        metadata_list = et.get_metadata(path_str)
        if metadata_list:
            return metadata_list[0]
    return {}


def get_best_datetime(
    file_path: Path | str,
    default_tz: str = 'UTC'
) -> tuple[Optional[datetime], str, str]:
    """
    Get the best available datetime from file metadata.

    Checks EXIF tags in priority order (DateTimeOriginal first),
    then falls back to filesystem dates.

    Args:
        file_path: Path to the file
        default_tz: Timezone to assume for dates without timezone info

    Returns:
        Tuple of (datetime, source_tag, confidence)
        confidence is 'high', 'medium', or 'low'
    """
    metadata = extract_metadata(file_path)

    found_dates: list[tuple[datetime, str]] = []

    for tag in DATETIME_TAGS:
        if tag in metadata:
            value = metadata[tag]
            if isinstance(value, str):
                # QuickTime timestamps are typically stored in UTC per spec
                # EXIF timestamps are typically stored in local time
                # File timestamps include timezone info from exiftool
                if tag.startswith('QuickTime'):
                    tag_tz = 'UTC'
                else:
                    tag_tz = default_tz
                dt = convert_str_to_datetime(value, tag_tz)
                if dt:
                    found_dates.append((dt, tag))

    if not found_dates:
        return None, 'none', 'none'

    # Priority: EXIF:DateTimeOriginal > other EXIF > filesystem
    for tag in DATETIME_TAGS:
        for dt, source in found_dates:
            if source == tag:
                # Determine confidence
                if source in ('EXIF:DateTimeOriginal', 'EXIF:CreateDate'):
                    confidence = 'high'
                elif source.startswith('QuickTime') or source == 'EXIF:ModifyDate':
                    confidence = 'medium'
                else:
                    confidence = 'low'
                return dt, source, confidence

    # Shouldn't reach here, but just in case
    dt, source = found_dates[0]
    return dt, source, 'low'


def get_all_datetime_candidates(
    file_path: Path | str,
    default_tz: str = 'UTC',
    metadata: dict | None = None
) -> list[tuple[datetime, str]]:
    """
    Get all available datetime candidates from file metadata.

    Unlike get_best_datetime which returns only the best match,
    this returns ALL valid timestamps for confidence scoring
    and review UI display.

    Args:
        file_path: Path to the file
        default_tz: Timezone to assume for EXIF dates without timezone info
                   (QuickTime dates are assumed UTC per spec)
        metadata: Pre-extracted metadata dict (avoids redundant ExifTool call)

    Returns:
        List of (datetime, source_tag) tuples
    """
    if metadata is None:
        metadata = extract_metadata(file_path)
    found_dates: list[tuple[datetime, str]] = []

    for tag in DATETIME_TAGS:
        if tag in metadata:
            value = metadata[tag]
            if isinstance(value, str):
                # QuickTime timestamps are typically stored in UTC per spec
                # EXIF timestamps are typically stored in local time
                if tag.startswith('QuickTime'):
                    tag_tz = 'UTC'
                else:
                    tag_tz = default_tz
                dt = convert_str_to_datetime(value, tag_tz)
                if dt:
                    found_dates.append((dt, tag))

    return found_dates


def get_file_type(file_path: Path | str) -> Optional[str]:
    """
    Get the actual file type from metadata (not just extension).

    Returns normalized extension like 'jpg', 'png', 'mp4'.
    """
    metadata = extract_metadata(file_path)

    for tag in FILETYPE_TAGS:
        if tag in metadata:
            value = str(metadata[tag]).lower()
            # Normalize common variations
            if '/' in value:
                value = value.split('/')[1]
            if value == 'jpeg':
                value = 'jpg'
            return value

    return None


def get_image_dimensions(file_path: Path | str, metadata: dict | None = None) -> tuple[Optional[int], Optional[int]]:
    """
    Get image width and height from metadata.

    Args:
        file_path: Path to the file
        metadata: Pre-extracted metadata dict (avoids redundant ExifTool call)

    Returns:
        Tuple of (width, height) or (None, None) if not available
    """
    if metadata is None:
        metadata = extract_metadata(file_path)

    width = metadata.get('EXIF:ImageWidth') or metadata.get('File:ImageWidth') or metadata.get('QuickTime:ImageWidth')
    height = metadata.get('EXIF:ImageHeight') or metadata.get('File:ImageHeight') or metadata.get('QuickTime:ImageHeight')

    return (
        int(width) if width else None,
        int(height) if height else None
    )


def write_timestamps(file_path: Path | str, timestamp: datetime) -> bool:
    """
    Write corrected timestamps to EXIF metadata on output files.

    Writes to EXIF:DateTimeOriginal and EXIF:CreateDate for photos,
    plus QuickTime:CreateDate and QuickTime:ModifyDate for videos.
    Uses -overwrite_original to prevent backup file clutter.

    Args:
        file_path: Path to the output file (NEVER called on source files)
        timestamp: Corrected datetime to write

    Returns:
        True on success, False on error
    """
    path_str = str(file_path) if isinstance(file_path, Path) else file_path

    # Format timestamp for ExifTool: YYYY:MM:DD HH:MM:SS
    formatted_ts = timestamp.strftime('%Y:%m:%d %H:%M:%S')

    # Build base tags for all files
    tags = {
        'EXIF:DateTimeOriginal': formatted_ts,
        'EXIF:CreateDate': formatted_ts,
    }

    # Add video-specific tags for video files
    ext = Path(path_str).suffix.lower()
    if ext in {'.mp4', '.mov', '.avi', '.mkv'}:
        tags['QuickTime:CreateDate'] = formatted_ts
        tags['QuickTime:ModifyDate'] = formatted_ts

    try:
        with exiftool.ExifToolHelper(executable=EXIFTOOL_PATH) as et:
            et.set_tags(path_str, tags, params=['-overwrite_original'])
        return True
    except Exception as e:
        logger.error(f"Failed to write timestamps to {path_str}: {e}")
        return False


def write_tags_to_file(file_path: Path | str, tag_names: list[str]) -> bool:
    """
    Write tags (keywords) to file metadata.

    Writes to both IPTC:Keywords and XMP:Subject for broadest compatibility
    with photo management tools (Google Photos, Apple Photos, etc.).
    Uses -overwrite_original to prevent backup file clutter.

    Args:
        file_path: Path to the output file
        tag_names: List of tag names to write

    Returns:
        True on success, False on error
    """
    if not tag_names:
        return True

    path_str = str(file_path) if isinstance(file_path, Path) else file_path

    tags = {
        'IPTC:Keywords': tag_names,
        'XMP:Subject': tag_names,
    }

    try:
        with exiftool.ExifToolHelper(executable=EXIFTOOL_PATH) as et:
            et.set_tags(path_str, tags, params=['-overwrite_original'])
        return True
    except Exception as e:
        logger.error(f"Failed to write tags to {path_str}: {e}")
        return False


# Extensions ExifTool cannot write metadata into
UNWRITABLE_EXTENSIONS = {'.avi', '.mkv'}
QUICKTIME_EXTENSIONS = {'.mp4', '.mov', '.m4v'}


def can_write_metadata(file_path: Path | str) -> bool:
    """Whether ExifTool is able to write metadata into this file type."""
    return Path(file_path).suffix.lower() not in UNWRITABLE_EXTENSIONS


def build_timestamp_tags(file_path: Path | str, timestamp: datetime, tz_name: Optional[str] = None) -> dict:
    """
    Build the ExifTool tags for a corrected timestamp.

    Stored timestamps are UTC. EXIF date tags hold local wall-clock time, so
    they are written in tz_name with the matching OffsetTime tags. QuickTime
    date tags are UTC per spec and are written as such.

    Without tz_name the timestamp is written as-is to every tag.
    """
    ext = Path(file_path).suffix.lower()
    fmt = '%Y:%m:%d %H:%M:%S'
    tags = {}

    if ext in QUICKTIME_EXTENSIONS:
        utc_ts = as_utc(timestamp).strftime(fmt) if tz_name else timestamp.strftime(fmt)
        tags['QuickTime:CreateDate'] = utc_ts
        tags['QuickTime:ModifyDate'] = utc_ts
        return tags

    if tz_name:
        local = to_local(timestamp, tz_name)
        offset = format_offset(local)
        tags['EXIF:OffsetTimeOriginal'] = offset
        tags['EXIF:OffsetTimeDigitized'] = offset
    else:
        local = timestamp
    tags['EXIF:DateTimeOriginal'] = local.strftime(fmt)
    tags['EXIF:CreateDate'] = local.strftime(fmt)
    return tags


def write_metadata(
    file_path: Path | str,
    timestamp: datetime = None,
    tag_names: list[str] = None,
    tz_name: Optional[str] = None
) -> bool:
    """
    Write timestamps and/or tags to file metadata in a single operation.

    Args:
        file_path: Path to the output file
        timestamp: Optional datetime (stored UTC) to write to the date tags
        tag_names: Optional list of tags to write to IPTC/XMP keyword fields
        tz_name: IANA zone for the EXIF local-time tags (see build_timestamp_tags)

    Returns:
        True if there was nothing to write or the write succeeded.
        False if the file type is not writable or ExifTool failed.
    """
    path_str = str(file_path) if isinstance(file_path, Path) else file_path
    tags = {}

    if timestamp:
        tags.update(build_timestamp_tags(path_str, timestamp, tz_name))

    if tag_names:
        tags['IPTC:Keywords'] = tag_names
        tags['XMP:Subject'] = tag_names

    if not tags:
        return True

    if not can_write_metadata(path_str):
        logger.warning(f"Metadata not written to {path_str}: file type is not writable by ExifTool")
        return False

    try:
        with exiftool.ExifToolHelper(executable=EXIFTOOL_PATH) as et:
            et.set_tags(path_str, tags, params=['-overwrite_original'])
        return True
    except Exception as e:
        logger.error(f"Failed to write metadata to {path_str}: {e}")
        return False
