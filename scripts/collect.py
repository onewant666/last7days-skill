#!/usr/bin/env python3
"""
Data Collector — parallel dispatcher for all source plugins.

Usage:
    python scripts/collect.py --topic "AI regulation" --days 7 --output data/
    python scripts/collect.py --topic "AI regulation" --sources reddit,hackernews

The collector fans out to all enabled source plugins in parallel using
ThreadPoolExecutor. Each plugin writes its results as a JSON file.
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional

# Ensure the project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.sources.base import SourcePlugin
from scripts.sources.reddit import RedditSource
from scripts.sources.hackernews import HackerNewsSource
from scripts.sources.polymarket import PolymarketSource
from scripts.sources.youtube import YouTubeSource
from scripts.sources.bilibili import BilibiliSource
from scripts.sources.twitter import TwitterSource
from scripts.sources.web_search import WebSearchSource


# ── Plugin Registry ────────────────────────────────────────────────────────

ALL_SOURCES: dict[str, type] = {
    "reddit": RedditSource,
    "hackernews": HackerNewsSource,
    "polymarket": PolymarketSource,
    "youtube": YouTubeSource,
    "bilibili": BilibiliSource,
    "twitter": TwitterSource,
    "web": WebSearchSource,
}

DEFAULT_SOURCES = ["reddit", "hackernews", "polymarket", "youtube", "bilibili"]
MAX_WORKERS = 5  # Parallel source fetches
SOURCE_TIMEOUT = 60  # Seconds per source


def collect_source(source_class, topic: str, days: int) -> dict:
    """Collect data from a single source.

    Args:
        source_class: SourcePlugin subclass.
        topic: Search query.
        days: Look-back window.

    Returns:
        Schema-compliant result dict.
    """
    try:
        plugin = source_class()
        result = plugin.search(topic, days)
        return result
    except Exception as e:
        # Return a minimal error result
        from scripts.utils.timeutils import utc_now, to_iso, window_start as ws

        now = utc_now()
        return {
            "source": getattr(source_class, "platform", "unknown"),
            "source_label": getattr(source_class, "label", "Unknown"),
            "query": topic,
            "collected_at": to_iso(now),
            "window_start": to_iso(ws(days=days, reference=now)),
            "window_end": to_iso(now),
            "items": [],
            "total_found": 0,
            "error": str(e),
            "error_type": "unknown",
        }


def collect_all(
    topic: str,
    days: int = 7,
    sources: Optional[List[str]] = None,
    output_dir: str = "data",
    parallel: bool = True,
) -> dict:
    """Collect data from all specified sources.

    Args:
        topic: Search query.
        days: Look-back window in days.
        sources: List of source names to use (default: all DEFAULT_SOURCES).
        output_dir: Directory to write JSON results.
        parallel: Use parallel execution.

    Returns:
        Dict mapping source_name -> result dict.
    """
    source_names = sources or DEFAULT_SOURCES
    source_classes = []
    for name in source_names:
        if name in ALL_SOURCES:
            source_classes.append(ALL_SOURCES[name])
        else:
            print(f"Warning: Unknown source '{name}', skipping.")

    raw_dir = os.path.join(output_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)

    results = {}
    start_time = time.time()

    if parallel and len(source_classes) > 1:
        # Parallel collection
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(source_classes))) as executor:
            futures = {
                executor.submit(collect_source, cls, topic, days): cls.platform
                for cls in source_classes
            }
            for future in as_completed(futures):
                platform = futures[future]
                try:
                    result = future.result(timeout=SOURCE_TIMEOUT)
                except Exception as e:
                    result = {
                        "source": platform,
                        "source_label": platform,
                        "query": topic,
                        "items": [],
                        "total_found": 0,
                        "error": f"Timeout or execution error: {e}",
                        "error_type": "timeout",
                    }
                results[platform] = result
                _write_result(result, raw_dir)
    else:
        # Sequential collection
        for cls in source_classes:
            result = collect_source(cls, topic, days)
            results[cls.platform] = result
            _write_result(result, raw_dir)

    elapsed = time.time() - start_time
    _print_summary(results, elapsed)

    return results


def _write_result(result: dict, raw_dir: str):
    """Write a single source result to a JSON file."""
    source = result.get("source", "unknown")
    filepath = os.path.join(raw_dir, f"{source}.json")
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except IOError as e:
        print(f"Error writing {filepath}: {e}")


def _print_summary(results: dict, elapsed: float):
    """Print a human-readable collection summary."""
    print(f"\n{'='*60}")
    print(f"  Data Collection Summary ({elapsed:.1f}s)")
    print(f"{'='*60}")
    total_items = 0
    total_errors = 0

    for platform, result in sorted(results.items()):
        label = result.get("source_label", platform)
        count = len(result.get("items", []))
        error = result.get("error")
        status = "❌" if error and not count else ("⚠️" if error else "✅")
        total_items += count
        if error:
            total_errors += 1
        print(f"  {status} {label:<20} {count:>4} items"
              + (f"  ({error[:50]}...)" if error else ""))

    print(f"{'='*60}")
    print(f"  Total: {total_items} items from {len(results)} sources"
          + (f" ({total_errors} with errors)" if total_errors else ""))
    print(f"{'='*60}\n")


def main():
    parser = argparse.ArgumentParser(
        description="last7days — collect topic data across platforms",
    )
    parser.add_argument(
        "--topic", "-t",
        required=True,
        help="Topic to research",
    )
    parser.add_argument(
        "--days", "-d",
        type=int,
        default=7,
        help="Number of days to look back (default: 7)",
    )
    parser.add_argument(
        "--output", "-o",
        default="data",
        help="Output directory (default: data/)",
    )
    parser.add_argument(
        "--sources", "-s",
        default=",".join(DEFAULT_SOURCES),
        help=f"Comma-separated source names (default: {','.join(DEFAULT_SOURCES)})",
    )
    parser.add_argument(
        "--sequential",
        action="store_true",
        help="Run sources sequentially instead of in parallel",
    )
    args = parser.parse_args()

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]

    print(f"\n🔍 Researching: \"{args.topic}\"")
    print(f"📅 Window: last {args.days} days")
    print(f"📡 Sources: {', '.join(sources)}\n")

    results = collect_all(
        topic=args.topic,
        days=args.days,
        sources=sources,
        output_dir=args.output,
        parallel=not args.sequential,
    )

    # Return exit code 1 if all sources failed
    total_items = sum(len(r.get("items", [])) for r in results.values())
    if total_items == 0:
        print("⚠️  No items found across any source.")
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
