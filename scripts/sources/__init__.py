from scripts.sources.base import SourcePlugin
from scripts.sources.reddit import RedditSource
from scripts.sources.hackernews import HackerNewsSource
from scripts.sources.polymarket import PolymarketSource
from scripts.sources.youtube import YouTubeSource
from scripts.sources.bilibili import BilibiliSource
from scripts.sources.twitter import TwitterSource
from scripts.sources.web_search import WebSearchSource

__all__ = [
    "SourcePlugin",
    "RedditSource",
    "HackerNewsSource",
    "PolymarketSource",
    "YouTubeSource",
    "BilibiliSource",
    "TwitterSource",
    "WebSearchSource",
]
