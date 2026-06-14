"""
Bilibili (B站) data source via the public search API.

Bilibili is China's leading video-sharing platform, strong in tech,
gaming, and pop culture discussions. The public search API requires
WBI signing for most endpoints.

API: https://api.bilibili.com/x/web-interface/wbi/search/all/v2
WBI signing: see scripts/utils/wbi.py
"""

from typing import Optional
from urllib.parse import quote_plus

import requests

from scripts.sources.base import SourcePlugin
from scripts.utils.timeutils import utc_now, unix_to_iso
from scripts.utils.wbi import sign_params


class BilibiliSource(SourcePlugin):
    """Bilibili via WBI-signed public API."""

    platform = "bilibili"
    label = "Bilibili"

    BASE_URL = "https://api.bilibili.com/x/web-interface/wbi/search/all/v2"
    MAX_RESULTS = 25

    def search(self, topic: str, days: int = 7) -> dict:
        """Search Bilibili for videos matching the topic."""
        items = []
        total_found = 0

        try:
            for page in range(1, 4):  # Search up to 3 pages
                page_items = self._search_page(topic, page=page)
                if page_items is None:
                    break
                items.extend(page_items)
                if page == 1 and items:
                    # We don't get exact total from this endpoint easily,
                    # estimate from first page responsiveness
                    total_found = max(len(items), 25)
                if len(items) >= self.MAX_RESULTS:
                    break

            self.error = None
            self.error_type = None

        except requests.RequestException as e:
            self.set_error(f"Network error: {e}", "network")
        except RuntimeError as e:
            self.set_error(f"WBI signing failed: {e}", "auth")
        except Exception as e:
            self.set_error(f"Unexpected error: {e}", "unknown")

        return self.build_result(topic, items[:self.MAX_RESULTS], days=days,
                                 total_found=total_found)

    def _search_page(self, topic: str, page: int = 1) -> Optional[list]:
        """Search a single page of Bilibili results."""
        # Build base params
        params = {
            "keyword": topic,
            "search_type": "video",
            "page": page,
            "page_size": 20,
        }

        # Sign params with WBI
        try:
            signed_params = sign_params(params)
        except RuntimeError:
            # Try unsigned as fallback for simple searches
            signed_params = params

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.bilibili.com/",
            "Origin": "https://www.bilibili.com",
            "Cookie": self._get_cookie(),
        }

        try:
            resp = requests.get(
                self.BASE_URL,
                params=signed_params,
                headers=headers,
                timeout=(10, 20),
            )
            resp.raise_for_status()
            data = resp.json()

            if data.get("code") != 0:
                # API returned an error
                return None

            result = data.get("data", {}).get("result", [])
            if not result:
                return None

            items = []
            for r in result:
                if r.get("result_type") != "video":
                    continue
                for video in r.get("data", [])[:10]:
                    item = self._parse_video(video)
                    if item:
                        items.append(item)
            return items

        except (requests.RequestException, ValueError):
            return None

    def _parse_video(self, video: dict) -> Optional[dict]:
        """Parse a single Bilibili video result."""
        vid = video.get("bvid") or video.get("aid")
        if not vid:
            return None

        title = video.get("title", "").replace('<em class="keyword">', '').replace('</em>', '')
        pubdate = video.get("pubdate", 0)
        published_at = unix_to_iso(pubdate) if pubdate else ""

        url = f"https://www.bilibili.com/video/{vid}"

        return self.build_item(
            item_id=str(vid),
            title=title,
            url=url,
            published_at=published_at,
            engagement={
                "views": video.get("play", 0),
                "comments": video.get("danmaku", 0) + video.get("review", 0),
                "likes": video.get("favorites", 0),
            },
            author=video.get("author", video.get("mid", "")),
            platform_context={
                "bvid": video.get("bvid"),
                "aid": video.get("aid"),
                "duration": video.get("duration"),
                "pic": video.get("pic"),
                "tag": video.get("tag", ""),
                "type": video.get("typename", "video"),
            },
            content_snippet=video.get("description", "") or title,
        )

    def _get_cookie(self) -> str:
        """Build a minimal cookie string for Bilibili API access.

        Without a real logged-in cookie, we provide a basic buvid3.
        Real authentication would require a browser login.
        """
        return "buvid3=last7days-skill; buvid4=last7days-skill;"
