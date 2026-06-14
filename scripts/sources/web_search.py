"""
General web search data source via DuckDuckGo / Claude WebSearch.

Primary method: Attempts DuckDuckGo HTML search (no API key needed).
Fallback: Returns empty result for Claude to fill via WebSearch.

This source also serves as a template for adding new search-based sources.
"""

from typing import Optional
from urllib.parse import quote_plus

import requests

from scripts.sources.base import SourcePlugin
from scripts.utils.timeutils import utc_now, to_iso, window_start


class WebSearchSource(SourcePlugin):
    """General web search via DuckDuckGo / Claude WebSearch."""

    platform = "web"
    label = "Web Search"

    MAX_RESULTS = 15

    def search(self, topic: str, days: int = 7) -> dict:
        """Search the web for content matching the topic."""
        items = []

        try:
            ddg_items = self._search_duckduckgo(topic, days)
            items.extend(ddg_items)

            if not items:
                self.set_error(
                    "DuckDuckGo search returned no results. "
                    "Claude should supplement with WebSearch tool.",
                    "empty",
                )
            else:
                self.error = None
                self.error_type = None

        except requests.RequestException as e:
            self.set_error(
                f"DuckDuckGo search failed: {e}. Claude should use WebSearch.",
                "network",
            )
        except Exception as e:
            self.set_error(f"Unexpected error: {e}", "unknown")

        return self.build_result(topic, items, days=days, total_found=len(items))

    def _search_duckduckgo(self, topic: str, days: int) -> list:
        """Search DuckDuckGo HTML and extract results.

        DuckDuckGo's HTML search is more reliable than their (deprecated)
        Instant Answer API for scraping.
        """
        url = "https://html.duckduckgo.com/html/"
        params = {
            "q": f"{topic}",
            "df": "w",  # Past week
        }
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
        }

        resp = requests.get(url, params=params, headers=headers, timeout=(15, 30))
        resp.raise_for_status()

        # Parse HTML results with regex (avoid BeautifulSoup dependency)
        import re

        items = []
        # Match result snippets: <a class="result__a" href="...">title</a>
        # followed by <a class="result__snippet">description</a>
        result_pattern = re.compile(
            r'<a[^>]*class="result__a"[^>]*href="([^"]*)"[^>]*>(.*?)</a>'
            r'.*?<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            re.DOTALL | re.IGNORECASE,
        )

        matches = result_pattern.findall(resp.text)
        now = utc_now()
        idx = 0

        for href, title_html, snippet in matches:
            # Clean title (remove HTML tags)
            title = re.sub(r'<[^>]+>', '', title_html).strip()
            snippet_clean = re.sub(r'<[^>]+>', '', snippet).strip()

            if not title:
                continue

            # DuckDuckGo doesn't give us exact dates in HTML results
            # Use "now" as approximate — the report engine will handle windowing
            published_at = to_iso(now)

            item = self.build_item(
                item_id=f"web-{idx}",
                title=title,
                url=href,
                published_at=published_at,
                engagement={
                    "upvotes": None,
                    "comments": None,
                    "shares": None,
                },
                author=None,
                platform_context={
                    "source": "DuckDuckGo",
                    "raw_url": href,
                },
                content_snippet=snippet_clean,
            )
            items.append(item)
            idx += 1

            if idx >= self.MAX_RESULTS:
                break

        return items
