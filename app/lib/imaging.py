"""Shared image-format setup.

Importing this module registers HEIC/HEIF support with Pillow when
pillow-heif is installed, so Image.open() works on iPhone photos everywhere
thumbnails and hashes are produced.
"""
import logging

logger = logging.getLogger(__name__)

HEIF_EXTENSIONS = {'.heic', '.heif'}

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIF_AVAILABLE = True
except ImportError:
    HEIF_AVAILABLE = False
    logger.warning("pillow-heif not available - HEIC files will have no thumbnails or perceptual hashes")
