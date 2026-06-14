"""
Abstract base class for all data source plugins.

Every source plugin must extend SourcePlugin and implement:
- platform: str — machine name (e.g. "reddit", "hackernews")
- label: str — human-readable name (e.g. "Reddit", "Hacker News")
- search(topic: str, days: int) -> dict — fetch and normalize results

The output contract (last7days-item-v1 schema) is enforced by the base class.
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Optional


class SourcePlugin(ABC):
    """Abstract base for a data source plugin."""

    platform: str = "unknown"
    label: str = "Unknown"
    enabled: bool = True  # Can be disabled via config

    def __init__(self):
        self.error: Optional[str] = None
        self.error_type: Optional[str] = None

    @abstractmethod
    def search(self, topic: str, days: int = 7) -> dict:
        """Fetch results for a topic within the last N days.

        Args:
            topic: The search query string.
            days: Number of days to look back.

        Returns:
            A dict conforming to the last7days-item-v1 schema:
            {
                "source": self.platform,
                "source_label": self.label,
                "query": topic,
                "collected_at": ISO 8601,
                "window_start": ISO 8601,
                "window_end": ISO 8601,
                "items": [...],
                "total_found": int,
                "error": str or None,
                "error_type": str or None,
            }
        """
        ...

    def build_result(
        self,
        topic: str,
        items: list,
        days: int = 7,
        total_found: Optional[int] = None,
    ) -> dict:
        """Build a standardized result envelope from collected items.

        Args:
            topic: Search query.
            items: List of normalized item dicts.
            days: Search window in days.
            total_found: Total items found (may exceed len(items) if truncated).

        Returns:
            A schema-compliant result dict.
        """
        from scripts.utils.timeutils import utc_now, to_iso, window_start as ws

        now = utc_now()
        window_end = to_iso(now)
        window_start = to_iso(ws(days=days, reference=now))

        return {
            "source": self.platform,
            "source_label": self.label,
            "query": topic,
            "collected_at": window_end,
            "window_start": window_start,
            "window_end": window_end,
            "items": items,
            "total_found": total_found if total_found is not None else len(items),
            "error": self.error,
            "error_type": self.error_type,
        }

    def build_item(
        self,
        item_id: str,
        title: str,
        url: str,
        published_at: str,
        engagement: dict,
        author: Optional[str] = None,
        platform_context: Optional[dict] = None,
        content_snippet: Optional[str] = None,
    ) -> dict:
        """Build a standardized item dict.

        Args:
            item_id: Platform-unique identifier.
            title: Post/video/tweet title.
            url: Direct URL to the content.
            published_at: ISO 8601 timestamp.
            engagement: Dict with engagement metrics (upvotes, comments, etc.).
            author: Content author (optional).
            platform_context: Platform-specific metadata (optional).
            content_snippet: First 200 chars of content (optional).

        Returns:
            A schema-compliant item dict.
        """
        from scripts.utils.text import analyze_sentiment, truncate_snippet

        snippet = truncate_snippet(content_snippet or title, max_chars=200)

        # Sentiment
        sentiment_result = analyze_sentiment(f"{title} {content_snippet or ''}")

        return {
            "id": str(item_id),
            "title": title[:120] if title else "",
            "url": url,
            "author": author,
            "published_at": published_at,
            "platform_context": platform_context or {},
            "engagement": {
                "upvotes": engagement.get("upvotes"),
                "comments": engagement.get("comments"),
                "shares": engagement.get("shares"),
                "views": engagement.get("views"),
                "likes": engagement.get("likes"),
                "volume": engagement.get("volume"),
            },
            "content_snippet": snippet,
            "sentiment": sentiment_result["sentiment"],
            "sentiment_label": sentiment_result["sentiment_label"],
            "relevance": None,  # Computed later by the report engine
            "heat_score_raw": None,  # Computed later by scoring.py
        }

    def set_error(self, error: str, error_type: str = "unknown"):
        """Record an error that occurred during collection."""
        self.error = error
        self.error_type = error_type
