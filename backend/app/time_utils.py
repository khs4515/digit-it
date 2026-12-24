"""Shared UTC time helper (naive UTC datetimes for MySQL DATETIME columns)."""
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
