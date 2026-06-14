"""
YouTube data source via youtube-search-api library.

This uses the `youtube-search-api` Python package which scrapes
YouTube's InnerTube endpoint. No API key is required, but the method
is fragile and may break if YouTube changes its internal API.

Fallback: If youtube-search-api is unavailable, this source will
return an empty result set with an error note. Claude can then
supplement with WebSearch.

Install: pip install youtube-search-api
"""

from typing import Optional

from scripts.sources.base import SourcePlugin


class YouTubeSource(SourcePlugin):
    """YouTube via youtube-search-api (InnerTube scrape)."""

    platform = "youtube"
    label = "YouTube"

    MAX_RESULTS = 20

    def search(self, topic: str, days: int = 7) -> dict:
        """Search YouTube for videos matching the topic.

        Requires youtube-search-api to be installed.
        """
        items = []

        try:
            from youtubesearchpython import VideosSearch
        except ImportError:
            self.set_error(
                "youtube-search-api not installed. Install with: pip install youtube-search-api",
                "auth",
            )
            return self.build_result(topic, items, days=days)

        try:
            search = VideosSearch(topic, limit=self.MAX_RESULTS)
            results = search.result()

            if results and "result" in results:
                for video in results["result"]:
                    item = self._parse_video(video)
                    if item:
                        items.append(item)

            self.error = None
            self.error_type = None

        except Exception as e:
            self.set_error(f"Search failed: {e}", "unknown")

        return self.build_result(topic, items, days=days, total_found=len(items))

    def _parse_video(self, video: dict) -> Optional[dict]:
        """Parse a single YouTube video result."""
        video_id = video.get("id")
        if not video_id:
            return None

        title = video.get("title", "")
        url = f"https://www.youtube.com/watch?v={video_id}"
        published = video.get("publishedTime", "")

        # Convert relative time to ISO (approximate)
        published_at = self._parse_youtube_time(published)

        # Parse view count
        view_count = 0
        views_str = video.get("viewCount", {}).get("text", "0 views")
        try:
            view_count = int(
                views_str.replace("views", "")
                .replace("view", "")
                .replace(",", "")
                .replace(" ", "")
                .strip()
                or 0
            )
        except (ValueError, AttributeError):
            pass

        duration = video.get("duration", "")
        channel = video.get("channel", {}).get("name", "")

        return self.build_item(
            item_id=video_id,
            title=title,
            url=url,
            published_at=published_at,
            engagement={
                "views": view_count,
                "likes": None,  # Not available in basic search
                "comments": None,
            },
            author=channel,
            platform_context={
                "video_id": video_id,
                "duration": duration,
                "channel": channel,
                "thumbnail": video.get("thumbnails", [{}])[0].get("url", "") if video.get("thumbnails") else "",
            },
            content_snippet=video.get("descriptionSnippet", [{}])[0].get("text", "") if video.get("descriptionSnippet") else title,
        )

    def _parse_youtube_time(self, published: str) -> str:
        """Convert YouTube relative time to approximate ISO timestamp.

        YouTube returns strings like "3 days ago", "1 week ago", etc.
        We convert to an approximate ISO timestamp.
        """
        from scripts.utils.timeutils import utc_now, to_iso
        from datetime import timedelta

        now = utc_now()

        if not published:
            return to_iso(now)

        published_lower = published.lower().strip()

        try:
            parts = published_lower.split()
            if len(parts) >= 2:
                num = int(parts[0])
                unit = parts[1]

                if "minute" in unit:
                    delta = timedelta(minutes=num)
                elif "hour" in unit:
                    delta = timedelta(hours=num)
                elif "day" in unit:
                    delta = timedelta(days=num)
                elif "week" in unit:
                    delta = timedelta(weeks=num)
                elif "month" in unit:
                    delta = timedelta(days=num * 30)
                elif "year" in unit:
                    delta = timedelta(days=num * 365)
                else:
                    delta = timedelta(days=1)

                return to_iso(now - delta)
        except (ValueError, IndexError):
            pass

        return to_iso(now - timedelta(days=1))
