"""Timezone helpers.

Timestamps are stored in the database as naive UTC (SQLite has no timezone
type). These helpers are the single place that converts between that storage
form, timezone-aware UTC, and the user's configured local zone.
"""
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo


def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Return dt as timezone-aware UTC. Naive values are assumed to be UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Return dt as naive UTC, the form stored in the database."""
    aware = as_utc(dt)
    return aware.replace(tzinfo=None) if aware else None


def to_local(dt: Optional[datetime], tz_name: str) -> Optional[datetime]:
    """Convert a stored (naive UTC) or aware datetime to the named zone."""
    aware = as_utc(dt)
    return aware.astimezone(ZoneInfo(tz_name)) if aware else None


def iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """Serialize for the API with an explicit UTC offset.

    Without the offset, browsers parse the string as local time and display
    the UTC digits as if they were local.
    """
    aware = as_utc(dt)
    return aware.isoformat() if aware else None


def format_offset(dt: datetime) -> str:
    """Format an aware datetime's UTC offset as +HH:MM for EXIF OffsetTime tags."""
    offset = dt.utcoffset()
    total = int(offset.total_seconds()) if offset else 0
    sign = '-' if total < 0 else '+'
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{(total % 3600) // 60:02d}"


def resolve_timezone_name(app) -> str:
    """Timezone saved in Settings, falling back to the TIMEZONE config value.

    Must be called inside an application context.
    """
    from app.models import Setting

    default = app.config.get('TIMEZONE', 'UTC')
    setting = Setting.query.filter_by(key='timezone').first()
    if setting and setting.value:
        try:
            ZoneInfo(setting.value)
            return setting.value
        except Exception:
            pass
    return default
