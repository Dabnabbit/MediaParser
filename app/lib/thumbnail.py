"""Thumbnail generation utility for MediaParser.

Generates thumbnails with EXIF orientation correction using Pillow.
Supports video files via ffmpeg frame extraction.
"""
from pathlib import Path
from typing import Optional, Tuple
import logging
import os
import subprocess

from PIL import Image, ImageOps

from app.lib.imaging import HEIF_EXTENSIONS  # also registers HEIC support

logger = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {'.mp4', '.mov', '.avi', '.mkv'}

# Configurable via environment variables
FFMPEG_TIMEOUT = int(os.environ.get('FFMPEG_TIMEOUT', 30))
JPEG_QUALITY = int(os.environ.get('JPEG_QUALITY', 85))

# Default thumbnail sizes
SIZES = {
    'compact': (100, 100),
    'medium': (150, 150),
    'large': (200, 200),
}


def extract_video_frame(
    video_path: Path,
    output_path: Path,
    seek_seconds: float = 1.0,
    fallback_to_start: bool = True
) -> bool:
    """Extract a single frame from a video file using ffmpeg.

    Args:
        video_path: Path to the video file
        output_path: Path to write the extracted frame (JPEG/PNG)
        seek_seconds: Seconds to seek into the video (avoids black intro frames)
        fallback_to_start: Retry at 0s if the seek fails (e.g. past the end)

    Returns:
        True on success, False on error
    """
    cmd = [
        'ffmpeg', '-y',
        '-ss', str(seek_seconds),
        '-i', str(video_path),
        '-frames:v', '1',
        '-f', 'image2',
        str(output_path),
    ]

    result = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT)
    if result.returncode == 0 and output_path.exists():
        return True

    # If seeking past end of file, retry at 0s
    if seek_seconds > 0 and fallback_to_start:
        cmd[2] = '0'
        result = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT)
        if result.returncode == 0 and output_path.exists():
            return True

    logger.error(
        f"ffmpeg frame extraction failed for {video_path}: "
        f"{result.stderr.decode(errors='replace')[-500:]}"
    )
    return False


def get_video_duration(video_path: Path) -> Optional[float]:
    """Return a video's duration in seconds via ffprobe, or None if unknown."""
    cmd = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT)
        duration = float(result.stdout.decode().strip())
        return duration if duration > 0 else None
    except Exception:
        return None


# Longest edge of the browser-viewable JPEG kept for formats <img> cannot show
PREVIEW_MAX_EDGE = 2560


def generate_thumbnail(
    source_path: Path | str,
    thumb_dir: Path | str,
    size: str | Tuple[int, int] = 'medium',
    file_id: Optional[int] = None
) -> Optional[Path]:
    """Generate thumbnail with EXIF orientation correction.

    Args:
        source_path: Path to source image file
        thumb_dir: Directory to save thumbnails
        size: Size preset ('compact', 'medium', 'large') or (width, height) tuple
        file_id: Optional file ID to use in thumbnail filename

    Returns:
        Path to generated thumbnail, or None on error
    """
    source_path = Path(source_path)
    thumb_dir = Path(thumb_dir)

    # Resolve size
    if isinstance(size, str):
        dimensions = SIZES.get(size, SIZES['medium'])
    else:
        dimensions = size

    try:
        # Ensure thumbnail directory exists
        thumb_dir.mkdir(parents=True, exist_ok=True)

        # Generate thumbnail filename
        if file_id:
            thumb_filename = f"{file_id}_thumb.jpg"
        else:
            thumb_filename = f"{source_path.stem}_thumb.jpg"
        thumb_path = thumb_dir / thumb_filename

        is_video = source_path.suffix.lower() in VIDEO_EXTENSIONS

        if is_video:
            # Extract full-size frame and keep it as the preview image
            preview_filename = f"{file_id}_preview.jpg" if file_id else f"{source_path.stem}_preview.jpg"
            preview_path = thumb_dir / preview_filename
            if not extract_video_frame(source_path, preview_path):
                return None
            img_source = preview_path
        else:
            img_source = source_path

        with Image.open(img_source) as img:
            # CRITICAL: Apply EXIF orientation before any processing
            img = ImageOps.exif_transpose(img)

            # JPEG needs RGB (handles RGBA, P, LA, 16-bit and similar modes)
            if img.mode != 'RGB':
                img = img.convert('RGB')

            # Browsers cannot display HEIC, so keep a full-size JPEG preview
            # alongside the thumbnail (same role as a video's preview frame)
            if source_path.suffix.lower() in HEIF_EXTENSIONS:
                preview_filename = f"{file_id}_preview.jpg" if file_id else f"{source_path.stem}_preview.jpg"
                preview = img.copy()
                preview.thumbnail((PREVIEW_MAX_EDGE, PREVIEW_MAX_EDGE), Image.Resampling.LANCZOS)
                preview.save(thumb_dir / preview_filename, 'JPEG', quality=JPEG_QUALITY)

            # Create thumbnail (maintains aspect ratio)
            img.thumbnail(dimensions, Image.Resampling.LANCZOS)

            # Save with optimization
            img.save(thumb_path, 'JPEG', quality=JPEG_QUALITY, optimize=True)

        return thumb_path

    except Exception as e:
        logger.error(f"Thumbnail generation failed for {source_path}: {e}")
        return None


def get_thumbnail_path(thumb_dir: Path | str, file_id: int) -> Optional[Path]:
    """Get path to existing thumbnail for a file.

    Args:
        thumb_dir: Thumbnail directory
        file_id: File database ID

    Returns:
        Path if thumbnail exists, None otherwise
    """
    thumb_path = Path(thumb_dir) / f"{file_id}_thumb.jpg"
    return thumb_path if thumb_path.exists() else None
