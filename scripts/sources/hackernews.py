"""
Hacker News data source via the Algolia Search API.

The Algolia HN Search API is free, requires no authentication, and has a
10,000 requests/hour rate limit. It provides full-text search over
stories, comments, and polls with date filtering.

API: https://hn.algolia.com/api/v1/search_by_date
Docs: https://hn.algolia.com/api
"""

import math
from typing import Optional

import requests

from scripts.sources.base import SourcePlugin
from scripts.utils.timeutils import (
    utc_now,
    unix_to_iso,
    day_bucket,
    relative_time,
)


class HackerNewsSource(SourcePlugin):
    """Hacker News via Algolia Search API."""

    platform = "hackernews"
    label = "Hacker News"

    BASE_URL = "https://hn.algolia.com/api/v1/search_by_date"
    MAX_HITS_PER_PAGE = 50  # HN API max
    MAX_PAGES = 3  # Fetch up to 150 results

    def search(self, topic: str, days: int = 7) -> dict:
        """Search HN for stories matching the topic."""
        items = []
        total_found = 0

        try:
            now = utc_now()
            # HN uses Unix timestamps in seconds
            created_after = now.timestamp() - (days * 86400)
            created_after_i = math.floor(created_after)

            # Fetch first page to get total count
            first_page = self._fetch_page(topic, created_after_i, page=0)
            if first_page is None:
                return self.build_result(topic, items, days=days)

            total_found = first_page.get("nbHits", 0)
            hits = first_page.get("hits", [])
            items.extend(self._parse_hits(hits))

            # Fetch additional pages if available
            total_pages = min(first_page.get("nbPages", 1), self.MAX_PAGES)
            for page in range(1, total_pages):
                page_data = self._fetch_page(topic, created_after_i, page=page)
                if page_data is None:
                    break
                hits = page_data.get("hits", [])
                items.extend(self._parse_hits(hits))

            self.error = None
            self.error_type = None

        except requests.RequestException as e:
            self.set_error(f"Network error: {e}", "network")
        except Exception as e:
            self.set_error(f"Unexpected error: {e}", "unknown")

        return self.build_result(topic, items, days=days, total_found=total_found)

    def _fetch_page(self, topic: str, created_after_i: int, page: int = 0) -> Optional[dict]:
        """Fetch a single page of HN search results."""
        params = {
            "query": topic,
            "tags": "story",  # Only stories, not comments
            "numericFilters": f"created_at_i>{created_after_i}",
            "hitsPerPage": self.MAX_HITS_PER_PAGE,
            "page": page,
        }
        try:
            resp = requests.get(self.BASE_URL, params=params, timeout=(10, 20))
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException:
            return None

    def _parse_hits(self, hits: list) -> list:
        """Convert Algolia hits to the standard item schema."""
        items = []
        for hit in hits:
            published_at = hit.get("created_at") or unix_to_iso(hit.get("created_at_i", 0))
            title = hit.get("title", "")
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"

            item = self.build_item(
                item_id=hit.get("objectID", ""),
                title=title,
                url=url,
                published_at=published_at,
                engagement={
                    "upvotes": hit.get("points", 0),
                    "comments": hit.get("num_comments", 0),
                },
                author=hit.get("author"),
                platform_context={
                    "story_id": hit.get("story_id"),
                    "comment_text": hit.get("comment_text"),
                },
                content_snippet=hit.get("story_text") or title,
            )
            items.append(item)
        return items
