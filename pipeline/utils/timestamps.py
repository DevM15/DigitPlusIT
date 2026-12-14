"""Timestamp parsing and timezone conversion helpers."""

from datetime import datetime, timezone


def parse_utc_ts(ts_str: str) -> datetime:
    """Parse an ISO-8601 UTC timestamp string (e.g. '2026-12-07T00:00:00Z') into a UTC datetime."""
    s = ts_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
