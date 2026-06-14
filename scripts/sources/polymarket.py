"""
Polymarket data source via the Gamma Markets API.

Polymarket is a prediction market platform where users trade on event outcomes.
The Gamma API provides public access to market data including:
- Events and their probabilities
- Trading volume (real-money signal)
- Comments and discussion

API: https://gamma-api.polymarket.com
Docs: https://docs.polymarket.com
"""

from typing import Optional

import requests

from scripts.sources.base import SourcePlugin
from scripts.utils.timeutils import utc_now, unix_to_iso, parse_iso


class PolymarketSource(SourcePlugin):
    """Polymarket via Gamma Markets API."""

    platform = "polymarket"
    label = "Polymarket"

    BASE_URL = "https://gamma-api.polymarket.com"
    MAX_EVENTS = 30

    def search(self, topic: str, days: int = 7) -> dict:
        """Search Polymarket for events/markets matching the topic."""
        items = []

        try:
            # Search markets
            markets = self._search_markets(topic)
            # Also search events
            events = self._search_events(topic)

            # Merge and deduplicate
            seen_ids = set()
            all_results = markets + events

            for result in all_results:
                # Filter by recency
                pub_time = result.get("published_at", "")
                if pub_time:
                    try:
                        pub_dt = parse_iso(pub_time)
                        now = utc_now()
                        if (now - pub_dt).days > days:
                            continue
                    except (ValueError, TypeError):
                        pass  # Keep if we can't parse the date

                item_id = result.get("id", "")
                if item_id in seen_ids:
                    continue
                seen_ids.add(item_id)

                # Build engagement from trading volume
                volume = float(result.get("volume", 0) or 0)
                # Polymarket also has liquidity and probability signals
                probability = result.get("probability", 0) or 0

                item = self.build_item(
                    item_id=str(item_id),
                    title=result.get("title", result.get("question", "")),
                    url=result.get("url", f"https://polymarket.com/event/{item_id}"),
                    published_at=result.get("published_at", result.get("created_at", "")),
                    engagement={
                        "volume": volume,
                        "comments": result.get("comment_count", 0),
                    },
                    author=None,
                    platform_context={
                        "probability": probability,
                        "liquidity": result.get("liquidity", 0),
                        "closed": result.get("closed", False),
                        "outcome": result.get("outcome"),
                        "tags": result.get("tags", []),
                    },
                    content_snippet=result.get("description", ""),
                )
                items.append(item)

                if len(items) >= self.MAX_EVENTS:
                    break

            self.error = None
            self.error_type = None

        except requests.RequestException as e:
            self.set_error(f"Network error: {e}", "network")
        except Exception as e:
            self.set_error(f"Unexpected error: {e}", "unknown")

        return self.build_result(topic, items, days=days, total_found=len(items))

    def _search_markets(self, topic: str) -> list:
        """Search Polymarket markets."""
        url = f"{self.BASE_URL}/markets"
        params = {
            "tag": topic,
            "active": "true",
            "limit": 20,
        }
        try:
            resp = requests.get(url, params=params, timeout=(10, 20))
            resp.raise_for_status()
            markets = resp.json()
            if isinstance(markets, list):
                return [
                    {
                        "id": m.get("id"),
                        "title": m.get("question", m.get("title", "")),
                        "url": f"https://polymarket.com/event/{m.get('id')}",
                        "published_at": m.get("createdAt", m.get("created_at", "")),
                        "volume": m.get("volume", 0),
                        "probability": m.get("probability", 0),
                        "liquidity": m.get("liquidity", 0),
                        "closed": m.get("closed", False),
                        "description": m.get("description", ""),
                        "comment_count": m.get("commentCount", 0),
                    }
                    for m in markets
                ]
            return []
        except requests.RequestException:
            return []

    def _search_events(self, topic: str) -> list:
        """Search Polymarket events."""
        url = f"{self.BASE_URL}/events"
        params = {
            "tag": topic,
            "active": "true",
            "limit": 20,
        }
        try:
            resp = requests.get(url, params=params, timeout=(10, 20))
            resp.raise_for_status()
            events = resp.json()
            if isinstance(events, list):
                return [
                    {
                        "id": e.get("id"),
                        "title": e.get("title", ""),
                        "url": f"https://polymarket.com/event/{e.get('id')}",
                        "published_at": e.get("createdAt", e.get("created_at", "")),
                        "volume": e.get("volume", 0),
                        "probability": None,
                        "liquidity": e.get("liquidity", 0),
                        "closed": e.get("closed", False),
                        "description": e.get("description", ""),
                        "comment_count": 0,
                    }
                    for e in events
                ]
            return []
        except requests.RequestException:
            return []
