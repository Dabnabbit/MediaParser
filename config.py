"""Application configuration module.

Provides configuration classes for different environments with pathlib-based
paths and timezone handling. Addresses INFRA-04 (hardcoded timezone) and
INFRA-05 (hardcoded paths) at the infrastructure level.
"""
import os
from pathlib import Path
from zoneinfo import ZoneInfo


# Base directories using pathlib
BASE_DIR = Path(__file__).parent.absolute()
# MEDIAPARSER_DATA_DIR moves the database, task queue and storage tree out of
# the checkout (used by the browser smoke test to run against scratch data).
DATA_DIR = Path(os.environ['MEDIAPARSER_DATA_DIR']).absolute() if os.environ.get('MEDIAPARSER_DATA_DIR') else BASE_DIR
INSTANCE_DIR = DATA_DIR / 'instance'
STORAGE_DIR = DATA_DIR / 'storage'


class Config:
    """Base configuration with common settings."""

    # Flask secret key
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'

    # Database configuration
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{INSTANCE_DIR / 'mediaparser.db'}"
    SQLALCHEMY_ENGINE_OPTIONS = {
        'connect_args': {
            'check_same_thread': False,
            'timeout': int(os.environ.get('SQLITE_BUSY_TIMEOUT_MS', 5000)) / 1000
        }
    }
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Storage directories (using pathlib.Path)
    UPLOAD_FOLDER = STORAGE_DIR / 'uploads'
    PROCESSING_FOLDER = STORAGE_DIR / 'processing'
    OUTPUT_FOLDER = Path(os.environ.get('OUTPUT_DIR')) if os.environ.get('OUTPUT_DIR') else STORAGE_DIR / 'output'

    # Timezone configuration (replaces hardcoded -4 offset)
    TIMEZONE = os.environ.get('TIMEZONE', 'America/New_York')

    # Upload size limit per request (default 500 MB, configurable via MAX_UPLOAD_MB env var)
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_UPLOAD_MB', 500)) * 1024 * 1024

    # Phase 2: Processing Configuration
    WORKER_THREADS = None  # None = auto-detect CPU count
    MIN_VALID_YEAR = int(os.environ.get('MIN_VALID_YEAR', 2000))  # Sanity floor for timestamps
    BATCH_COMMIT_SIZE = 10  # Files per database commit
    ERROR_THRESHOLD = float(os.environ.get('ERROR_THRESHOLD', 0.10))  # Halt job if error rate exceeds this

    # Destructive debug endpoints (clear database / clear storage) and their
    # UI. Opt-in only: running in development mode is not enough.
    DEBUG_MODE = os.environ.get('MEDIAPARSER_DEBUG') == '1'

    @classmethod
    def validate_timezone(cls):
        """Validate timezone configuration using zoneinfo."""
        try:
            ZoneInfo(cls.TIMEZONE)
            return True
        except Exception as e:
            raise ValueError(f"Invalid TIMEZONE '{cls.TIMEZONE}': {e}")


class DevelopmentConfig(Config):
    """Development environment configuration."""

    DEBUG = True
    SQLALCHEMY_ECHO = True


class ProductionConfig(Config):
    """Production environment configuration."""

    DEBUG = False


# Configuration dictionary for easy lookup
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
