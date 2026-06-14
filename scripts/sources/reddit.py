"""
Reddit data source via the public JSON API.

Reddit provides a public JSON API at old.reddit.com that works without
authentication for basic read operations. The search endpoint returns
JSON when .json is appended to the URL.

Strategy (three-tier):
1. Search endpoint: old.reddit.com/search.json?q={topic}&sort=new&t=week
2. Subreddit RSS: old.reddit.com/r/{sub}/search.json
3. If all fails, gracefully report the error
"""

from typing import Optional
from urllib.parse import quote_plus

import requests

from scripts.sources.base import SourcePlugin
from scripts.utils.timeutils import utc_now, unix_to_iso


class RedditSource(SourcePlugin):
    """Reddit via old.reddit.com public JSON API."""

    platform = "reddit"
    label = "Reddit"

    BASE_URL = "https://old.reddit.com"
    MAX_RESULTS = 50
    # Subreddits to additionally search for broader coverage
    GENERAL_SUBS = [
        "technology", "science", "worldnews", "news",
        "Futurology", "business", "economics", "China",
        "programming", "MachineLearning", "artificial",
    ]

    def search(self, topic: str, days: int = 7) -> dict:
        """Search Reddit for posts matching the topic."""
        items = []
        seen_ids = set()

        try:
            # Tier 1: Global search
            search_items = self._search_reddit(topic, days)
            for item in search_items:
                if item["id"] not in seen_ids:
                    seen_ids.add(item["id"])
                    items.append(item)

            # Tier 2: Search in general subreddits
            for sub in self.GENERAL_SUBS[:5]:  # Limit to 5 to avoid rate limiting
                sub_items = self._search_subreddit(sub, topic, days)
                for item in sub_items:
                    if item["id"] not in seen_ids:
                        seen_ids.add(item["id"])
                        items.append(item)
                if len(items) >= self.MAX_RESULTS:
                    break

            self.error = None
            self.error_type = None

        except requests.RequestException as e:
            self.set_error(f"Network error: {e}", "network")
        except Exception as e:
            self.set_error(f"Unexpected error: {e}", "unknown")

        return self.build_result(topic, items[:self.MAX_RESULTS], days=days)

    def _search_reddit(self, topic: str, days: int) -> list:
        """Search all of Reddit for the topic."""
        url = f"{self.BASE_URL}/search.json"
        params = {
            "q": topic,
            "sort": "new",
            "t": "week" if days <= 7 else "month",
            "limit": 25,
            "raw_json": 1,
        }
        return self._do_request(url, params)

    def _search_subreddit(self, subreddit: str, topic: str, days: int) -> list:
        """Search within a specific subreddit."""
        url = f"{self.BASE_URL}/r/{subreddit}/search.json"
        params = {
            "q": topic,
            "sort": "new",
            "t": "week" if days <= 7 else "month",
            "limit": 10,
            "restrict_sr": "on",
            "raw_json": 1,
        }
        return self._do_request(url, params)

    def _do_request(self, url: str, params: dict) -> list:
        """Execute a Reddit API request and parse results."""
        headers = {
            "User-Agent": "last7days-skill/1.0 (research tool; contact@example.com)",
            "Accept": "application/json",
        }
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=(15, 30))
            resp.raise_for_status()
            data = resp.json()
            return self._parse_reddit_data(data)
        except requests.RequestException:
            return []

    def _parse_reddit_data(self, data: dict) -> list:
        """Parse Reddit JSON response into standard items."""
        items = []
        children = data.get("data", {}).get("children", [])
        for child in children:
            post = child.get("data", {})
            if post.get("stickied"):
                continue

            created_utc = post.get("created_utc", 0)
            published_at = unix_to_iso(created_utc)

            permalink = post.get("permalink", "")
            url = f"https://old.reddit.com{permalink}" if permalink else post.get("url", "")

            item = self.build_item(
                item_id=post.get("id", ""),
                title=post.get("title", ""),
                url=url,
                published_at=published_at,
                engagement={
                    "upvotes": post.get("ups", 0) or post.get("score", 0),
                    "comments": post.get("num_comments", 0),
                },
                author=post.get("author"),
                platform_context={
                    "subreddit": post.get("subreddit"),
                    "flair": post.get("link_flair_text"),
                    "is_self": post.get("is_self", False),
                    "domain": post.get("domain"),
                },
                content_snippet=post.get("selftext", "") or post.get("title", ""),
            )
            items.append(item)
        return items
