"""
File hashing utilities for duplicate detection.

Provides SHA256 hashing for exact duplicate detection and perceptual hashing
for near-duplicate detection (images and video).
"""
from pathlib import Path
from typing import Optional
import hashlib
import logging
import tempfile

logger = logging.getLogger(__name__)

try:
    from PIL import Image, ImageOps
    import imagehash
    import app.lib.imaging  # noqa: F401 - registers HEIC support
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False
    logger.warning("imagehash not available - perceptual hashing disabled")


def calculate_sha256(file_path: Path | str, chunk_size: int = 65536) -> str:
    """
    Calculate SHA256 hash of file using chunked reading.

    Reads file in chunks to avoid memory issues with large video files.
    Uses hashlib.sha256() with HACL*-backed implementation.

    Args:
        file_path: Path to the file (Path object or string)
        chunk_size: Size of chunks to read (default 64KB)

    Returns:
        Hex digest string (64 characters)

    Raises:
        IOError: If file cannot be read
    """
    path = Path(file_path) if isinstance(file_path, str) else file_path

    sha256 = hashlib.sha256()

    with open(path, 'rb') as f:
        while chunk := f.read(chunk_size):
            sha256.update(chunk)

    return sha256.hexdigest()


VIDEO_EXTENSIONS = {'.mp4', '.mov', '.avi', '.mkv'}

# Positions (fraction of duration) sampled for a video's perceptual hash
VIDEO_HASH_POSITIONS = (0.1, 0.5, 0.9)


def calculate_perceptual_hash(file_path: Path | str) -> Optional[str]:
    """
    Calculate perceptual hash for near-duplicate detection.

    Images: imagehash.phash() (DCT-based), a 16-character hex string, taken
    after applying EXIF orientation.

    Videos: one phash per sampled frame (start, middle, end of the clip)
    concatenated into a 48-character hex string. A single early frame is not
    enough: unrelated clips often open on the same black or title frame. The
    different length also keeps videos from being compared with still images.

    Args:
        file_path: Path to the image or video file (Path object or string)

    Returns:
        Hex string representation of hash, or None if unsupported format or error
    """
    if not IMAGEHASH_AVAILABLE:
        return None

    path = Path(file_path) if isinstance(file_path, str) else file_path

    try:
        if path.suffix.lower() in VIDEO_EXTENSIONS:
            return _video_perceptual_hash(path)

        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            return str(imagehash.phash(img))
    except Exception as e:
        logger.debug(f"Could not calculate perceptual hash for {path.name}: {e}")
        return None


def _video_perceptual_hash(path: Path) -> Optional[str]:
    """Hash frames sampled across the clip. None if any frame is unavailable."""
    from app.lib.thumbnail import extract_video_frame, get_video_duration

    duration = get_video_duration(path)
    if not duration:
        return None

    parts = []
    with tempfile.TemporaryDirectory() as tmpdir:
        for n, position in enumerate(VIDEO_HASH_POSITIONS):
            frame = Path(tmpdir) / f'frame{n}.jpg'
            if not extract_video_frame(path, frame, duration * position, fallback_to_start=False):
                return None
            with Image.open(frame) as img:
                parts.append(str(imagehash.phash(img)))

    return ''.join(parts)
