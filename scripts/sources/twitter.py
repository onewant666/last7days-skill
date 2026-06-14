"""
X/Twitter data source placeholder.

Twitter/X no longer provides a free public search API. The main approach
is for Claude to use its WebSearch tool (site:x.com or site:twitter.com)
and then write the results to data/raw/websupplement.json.

This module provides a placeholder that produces an empty result with
clear instructions for Claude to fill the gap.
"""

from scripts.sources.base import SourcePlugin


class TwitterSource(SourcePlugin):
    """X/Twitter via Claude WebSearch (no direct API)."""

    platform = "twitter"
    label = "X/Twitter"

    def search(self, topic: str, days: int = 7) -> dict:
        """Twitter search placeholder.

        This source cannot search X/Twitter directly. The SKILL.md
        instructs Claude to use WebSearch for Twitter coverage.

        Returns an empty result with instructions in the error field.
        """
        self.set_error(
            "X/Twitter requires Claude WebSearch (see SKILL.md Phase 2 instructions). "
            "Use WebSearch with queries like: "
            f'"{topic} site:x.com" or "{topic} site:twitter.com"',
            "auth",
        )
        return self.build_result(topic, [], days=days)
