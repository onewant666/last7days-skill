"""
Date/time utilities for the 7-day research window.

All times are UTC. Provides functions to:
- Compute the 7-day window boundaries
- Parse and format ISO 8601 timestamps
- Calculate relative time strings (e.g. "3 hours ago")
- Filter items to the configured time window
"""

from datetime import datetime, timedelta, timezone
from typing import Optional


def utc_now() -> datetime:
    """Return the current time in UTC."""
    return datetime.now(timezone.utc)


def window_start(days: int = 7, reference: Optional[datetime] = None) -> datetime:
    """Compute the start of the N-day window.

    Args:
        days: Number of days to look back (default 7).
        reference: Reference point (defaults to now).

    Returns:
        A timezone-aware UTC datetime representing the window start.
    """
    ref = reference or utc_now()
    return ref - timedelta(days=days)


def to_iso(dt: datetime) -> str:
    """Format a datetime as ISO 8601 string with Z suffix."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    """Parse an ISO 8601 string to a UTC datetime.

    Handles formats with and without 'Z' or timezone offset.
    """
    s = s.strip()
    # Handle Z suffix
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def unix_to_iso(ts: float) -> str:
    """Convert a Unix timestamp (seconds) to ISO 8601 string."""
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return to_iso(dt)


def hours_ago(published_at: str, reference: Optional[str] = None) -> float:
    """Calculate how many hours ago a timestamp was.

    Args:
        published_at: ISO 8601 timestamp of the item.
        reference: Reference timestamp (defaults to now).

    Returns:
        Hours elapsed as a float.
    """
    pub = parse_iso(published_at)
    ref = parse_iso(reference) if reference else utc_now()
    delta = ref - pub
    return delta.total_seconds() / 3600.0


def relative_time(published_at: str) -> str:
    """Generate a human-readable relative time string.

    Examples:
        "2 hours ago", "1 day ago", "3 days ago", "just now"
    """
    hours = hours_ago(published_at)
    if hours < 0:
        return "future"
    if hours < 1:
        minutes = int(hours * 60)
        return f"{minutes}min ago" if minutes > 0 else "just now"
    if hours < 24:
        return f"{int(hours)}h ago"
    days = hours / 24
    if days < 7:
        return f"{int(days)}d ago"
    weeks = days / 7
    return f"{int(weeks)}w ago"


def is_in_window(
    published_at: str,
    days: int = 7,
    reference: Optional[str] = None,
) -> bool:
    """Check if a timestamp falls within the N-day window.

    Args:
        published_at: ISO 8601 timestamp to check.
        days: Window size in days.
        reference: Reference point ISO timestamp (defaults to now).

    Returns:
        True if the timestamp is within the window.
    """
    pub = parse_iso(published_at)
    ref = parse_iso(reference) if reference else utc_now()
    start = ref - timedelta(days=days)
    return start <= pub <= ref


def day_bucket(published_at: str) -> str:
    """Return the date bucket (YYYY-MM-DD) for a timestamp.

    Useful for grouping items by day in timeline views.
    """
    dt = parse_iso(published_at)
    return dt.strftime("%Y-%m-%d")


def day_label(published_at: str) -> str:
    """Return a human-readable day label relative to today.

    Examples: "Today", "Yesterday", "3 days ago", "Mon, Jun 10"
    """
    dt = parse_iso(published_at)
    now = utc_now()
    diff_days = (now.date() - dt.date()).days

    if diff_days == 0:
        return "Today"
    elif diff_days == 1:
        return "Yesterday"
    elif diff_days < 7:
        return f"{diff_days} days ago"
    else:
        return dt.strftime("%a, %b %d")
