from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

KIGALI_TZ = ZoneInfo("Africa/Kigali")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def make_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_utc(value: str | datetime | None, fallback: datetime | None = None) -> datetime:
    if isinstance(value, datetime):
        aware = make_aware(value)
        return aware if aware else utc_now()
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    return fallback or utc_now()


def to_kigali(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    aware = make_aware(dt)
    return aware.astimezone(KIGALI_TZ) if aware else None


def parse_any_datetime(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return make_aware(value)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def kigali_iso(value: str | datetime | None) -> str | None:
    dt = parse_any_datetime(value)
    converted = to_kigali(dt)
    return converted.isoformat() if converted else None


def format_kigali(dt: datetime | None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    converted = to_kigali(dt)
    if converted is None:
        return "Never"
    return converted.strftime(fmt)
