#!/usr/bin/env python3
"""
Report Generator — loads raw JSON, scores, clusters, and renders markdown.

Usage:
    python scripts/report.py --topic "AI regulation" --data-dir data/ --output data/report.md
    python scripts/report.py --topic "AI regulation" --data-dir data/ --format json
"""

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from typing import List, Optional, Dict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.utils.scoring import (
    compute_heat_score,
    compute_heat_index,
    heat_level,
    compute_platform_activity,
    sentiment_distribution,
    PLATFORM_WEIGHTS,
)
from scripts.utils.timeutils import (
    utc_now,
    to_iso,
    window_start,
    relative_time,
    day_bucket,
    day_label,
)
from scripts.utils.text import extract_keywords_from_items


SOURCE_LABELS = {
    "reddit": "Reddit",
    "hackernews": "Hacker News",
    "polymarket": "Polymarket",
    "youtube": "YouTube",
    "bilibili": "Bilibili",
    "twitter": "X/Twitter",
    "web": "Web Search",
    "websupplement": "Web Supplement",
}


def load_raw_data(data_dir: str) -> List[dict]:
    """Load all raw JSON files from the data directory.

    Args:
        data_dir: Path to the data directory containing raw/ subdirectory.

    Returns:
        List of result dicts from each source.
    """
    raw_dir = os.path.join(data_dir, "raw")
    if not os.path.isdir(raw_dir):
        print(f"Warning: Data directory {raw_dir} not found.")
        return []

    results = []
    for filename in sorted(os.listdir(raw_dir)):
        if filename.endswith(".json") and filename != "websupplement.json":
            filepath = os.path.join(raw_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    results.append(data)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Warning: Skipping {filename} — {e}")

    # Load websupplement last (Claude's manual additions)
    ws_path = os.path.join(raw_dir, "websupplement.json")
    if os.path.exists(ws_path):
        try:
            with open(ws_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                # Normalize source to "websupplement"
                if isinstance(data, dict) and "items" in data:
                    data["source"] = "websupplement"
                    data["source_label"] = "Web Supplement"
                    results.append(data)
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Skipping websupplement.json — {e}")

    return results


def score_all_items(results: List[dict]) -> List[dict]:
    """Apply heat scoring to all items across all sources.

    Also computes relevance scores by combining keyword match with
    the topic from each result's query field.

    Args:
        results: List of source result dicts.

    Returns:
        Flattened list of all items with heat_score_raw populated.
    """
    all_items = []
    for result in results:
        source = result.get("source", "unknown")
        collected_at = result.get("collected_at", to_iso(utc_now()))
        for item in result.get("items", []):
            item["_source"] = source
            item["heat_score_raw"] = compute_heat_score(
                item, source, collected_at
            )
            # Basic relevance: score the engagement-based heat
            # More sophisticated relevance would need NLP comparison
            # with the original query
            item["relevance"] = min(
                1.0,
                (item.get("heat_score_raw", 0) / 100.0),
            )
            all_items.append(item)
    return all_items


def build_platform_data(
    results: List[dict],
    scored_items: List[dict],
) -> List[dict]:
    """Build platform summary data for the heat map.

    Args:
        results: Source result dicts.
        scored_items: All scored items.

    Returns:
        List of platform summaries.
    """
    platform_items = defaultdict(list)
    for item in scored_items:
        source = item.get("_source", "unknown")
        platform_items[source].append(item)

    total_heat = sum(
        item.get("heat_score_raw", 0) for item in scored_items
    ) or 1

    platforms = []
    for result in results:
        source = result.get("source", "unknown")
        label = SOURCE_LABELS.get(source, result.get("source_label", source))
        items = platform_items.get(source, [])
        count = len(items)
        avg_heat = (
            round(
                sum(i.get("heat_score_raw", 0) for i in items) / max(count, 1),
                1,
            )
            if items
            else 0
        )
        heat_pct = round(
            sum(i.get("heat_score_raw", 0) for i in items) / total_heat * 100,
            1,
        )
        # Activity bar visualization
        bar_len = min(20, int(heat_pct / 5))
        bar = "█" * bar_len + "░" * (20 - bar_len)

        # Top keywords from this platform's items
        keywords = extract_keywords_from_items(items, top_n=5)
        top_kw = [kw[0] for kw in keywords[:3]]

        error = result.get("error")
        if error and not items:
            status_icon = "❌"
            note = error[:80]
        elif error:
            status_icon = "⚠️"
            note = error[:80]
        else:
            status_icon = "✅"
            note = "OK"

        platforms.append({
            "source": source,
            "label": label,
            "count": count,
            "avg_heat": avg_heat,
            "heat_pct": heat_pct,
            "bar": bar,
            "top_keywords": top_kw,
            "status_icon": status_icon,
            "note": note,
        })

    return platforms


def build_timeline(scored_items: List[dict]) -> List[dict]:
    """Build a day-by-day timeline of top events.

    Args:
        scored_items: All scored items.

    Returns:
        List of daily summaries.
    """
    by_day = defaultdict(list)
    for item in scored_items:
        pub = item.get("published_at", "")
        if pub:
            bucket = day_bucket(pub)
            by_day[bucket].append(item)

    timeline = []
    for day in sorted(by_day.keys(), reverse=True):
        items = sorted(
            by_day[day],
            key=lambda x: x.get("heat_score_raw", 0),
            reverse=True,
        )[:5]  # Top 5 per day

        events = []
        for item in items:
            eng = item.get("engagement", {})
            parts = []
            if eng.get("upvotes"):
                parts.append(f"↑{eng['upvotes']}")
            if eng.get("comments"):
                parts.append(f"💬{eng['comments']}")
            if eng.get("views"):
                parts.append(f"👁{eng['views']}")
            if eng.get("volume"):
                parts.append(f"${eng['volume']:,.0f}")

            sent = item.get("sentiment_label", "neutral")
            sent_map = {"positive": "🟢", "neutral": "⚪", "negative": "🔴"}

            events.append({
                "platform": SOURCE_LABELS.get(item.get("_source", ""), item.get("_source", "")),
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "engagement_summary": " | ".join(parts) if parts else "—",
                "sentiment_emoji": sent_map.get(sent, "⚪"),
            })

        timeline.append({
            "date": day,
            "label": day_label(f"{day}T00:00:00Z"),
            "events": events,
        })

    return timeline[:7]  # Max 7 days


def cluster_opinions(scored_items: List[dict], top_n: int = 15) -> List[dict]:
    """Simple keyword-based opinion clustering.

    Groups top items by shared keywords to identify dominant themes.

    Args:
        scored_items: All scored items.
        top_n: Number of top items to consider.

    Returns:
        List of opinion cluster dicts.
    """
    sorted_items = sorted(
        scored_items,
        key=lambda x: x.get("heat_score_raw", 0),
        reverse=True,
    )
    top_items = sorted_items[:top_n]

    if not top_items:
        return []

    # Extract all keywords
    all_kw = extract_keywords_from_items(top_items, top_n=20)

    # Group items by dominant keyword
    clusters = []
    assigned = set()

    for kw, _ in all_kw[:8]:  # Top 8 keywords form clusters
        cluster_items = []
        for item in top_items:
            if item["id"] in assigned:
                continue
            title = item.get("title", "").lower()
            snippet = item.get("content_snippet", "").lower()
            if kw.lower() in f"{title} {snippet}":
                cluster_items.append(item)
                assigned.add(item["id"])

        if len(cluster_items) >= 2:  # Need at least 2 items for a cluster
            supporters = list(set(
                i.get("author", "")
                for i in cluster_items
                if i.get("sentiment_label") in ("positive", "neutral")
            ))[:3]
            critics = list(set(
                i.get("author", "")
                for i in cluster_items
                if i.get("sentiment_label") == "negative"
            ))[:3]

            # Representative quote: highest-engagement snippet
            best = max(
                cluster_items,
                key=lambda x: x.get("heat_score_raw", 0),
            )
            quote = best.get("content_snippet", "")

            clusters.append({
                "theme": kw.capitalize(),
                "summary": f"{len(cluster_items)} related discussions about '{kw}' across {len(set(i.get('_source', '') for i in cluster_items))} platform(s).",
                "supporters": supporters if supporters else ["Various users"],
                "critics": critics,
                "representative_quote": quote,
                "item_count": len(cluster_items),
            })

    return clusters[:5]


def build_platform_sections(results: List[dict], scored_items: List[dict]) -> List[dict]:
    """Build detailed per-platform sections.

    Args:
        results: Source result dicts.
        scored_items: All scored items.

    Returns:
        List of platform detail sections.
    """
    sections = []
    for result in results:
        source = result.get("source", "unknown")
        label = SOURCE_LABELS.get(source, result.get("source_label", source))
        items = [
            i for i in scored_items
            if i.get("_source") == source
        ]
        if not items:
            continue

        sorted_items = sorted(
            items,
            key=lambda x: x.get("heat_score_raw", 0),
            reverse=True,
        )[:10]

        top_items = []
        for item in sorted_items:
            eng = item.get("engagement", {})
            parts = []
            if eng.get("upvotes"):
                parts.append(f"↑{eng['upvotes']}")
            if eng.get("comments"):
                parts.append(f"💬{eng['comments']}")
            if eng.get("views"):
                # Format large numbers
                v = eng["views"]
                if v >= 1_000_000:
                    parts.append(f"👁{v/1_000_000:.1f}M")
                elif v >= 1_000:
                    parts.append(f"👁{v/1_000:.0f}K")
                else:
                    parts.append(f"👁{v}")
            if eng.get("volume"):
                parts.append(f"${eng['volume']:,.0f}")

            sent = item.get("sentiment_label", "neutral")
            sent_map = {"positive": "🟢", "neutral": "⚪", "negative": "🔴"}

            top_items.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "engagement_str": " | ".join(parts) if parts else "—",
                "sentiment_emoji": sent_map.get(sent, "⚪"),
                "age": relative_time(item.get("published_at", "")),
            })

        # Notable snippets
        snippets = [
            i.get("content_snippet", "")
            for i in sorted_items
            if i.get("content_snippet") and len(i.get("content_snippet", "")) > 50
        ][:3]

        sections.append({
            "label": label,
            "source": source,
            "top_items": top_items,
            "notable_comments": snippets,
        })

    return sections


def generate_cross_platform_analysis(
    scored_items: List[dict],
    platforms: List[dict],
) -> List[dict]:
    """Generate cross-platform consensus and divergence analysis.

    Compares sentiment and keyword patterns across platforms.
    """
    analysis = []

    # Find platforms with opposing sentiment
    platform_sentiments = {}
    for item in scored_items:
        src = item.get("_source", "unknown")
        if src not in platform_sentiments:
            platform_sentiments[src] = {"positive": 0, "neutral": 0, "negative": 0}
        platform_sentiments[src][item.get("sentiment_label", "neutral")] += 1

    # Compare most positive vs most negative platform
    most_positive = None
    most_negative = None
    max_pos_ratio = 0
    max_neg_ratio = 0

    for src, counts in platform_sentiments.items():
        total = max(sum(counts.values()), 1)
        pos_ratio = counts["positive"] / total
        neg_ratio = counts["negative"] / total
        if pos_ratio > max_pos_ratio:
            max_pos_ratio = pos_ratio
            most_positive = (src, pos_ratio)
        if neg_ratio > max_neg_ratio:
            max_neg_ratio = neg_ratio
            most_negative = (src, neg_ratio)

    if most_positive and most_negative and most_positive[0] != most_negative[0]:
        pos_label = SOURCE_LABELS.get(most_positive[0], most_positive[0])
        neg_label = SOURCE_LABELS.get(most_negative[0], most_negative[0])
        analysis.append({
            "title": "Sentiment Divergence",
            "body": (
                f"**{pos_label}** users are notably more positive ({most_positive[1]:.0%} favorable), "
                f"while **{neg_label}** users are more skeptical ({most_negative[1]:.0%} critical). "
                f"This may reflect differences in community norms, expertise levels, or regional perspectives."
            ),
        })

    # Platform concentration note
    top_platform = max(platforms, key=lambda p: p["count"]) if platforms else None
    if top_platform and top_platform["count"] > len(scored_items) * 0.5:
        analysis.append({
            "title": "Platform Concentration",
            "body": (
                f"Discussion is heavily concentrated on **{top_platform['label']}** "
                f"({top_platform['count']}/{len(scored_items)} items, {top_platform['heat_pct']:.0f}% of heat). "
                f"Other platforms have limited coverage — the topic may not have broad cross-platform interest."
            ),
        })

    if not analysis:
        analysis.append({
            "title": "Uniform Distribution",
            "body": "Discussion appears relatively uniform across platforms. No significant divergence detected — the topic generates consistent sentiment across communities.",
        })

    return analysis


def generate_insights(
    scored_items: List[dict],
    heat_idx: float,
    platforms: List[dict],
) -> List[dict]:
    """Generate actionable insights for decision-makers.

    Args:
        scored_items: All scored items.
        heat_idx: Overall heat index.
        platforms: Platform summaries.

    Returns:
        List of insight dicts.
    """
    insights = []

    # Insight 1: Overall heat assessment
    level = heat_level(heat_idx)
    if heat_idx >= 60:
        insights.append({
            "title": "High Engagement Window",
            "body": (
                f"With a heat index of {heat_idx}/100, this topic is in a high-engagement phase. "
                f"If you're planning content or research around this, the next 24-48 hours are critical "
                f"before the 36-hour recency decay significantly reduces visibility."
            ),
        })
    elif heat_idx >= 30:
        insights.append({
            "title": "Emerging Discussion",
            "body": (
                f"The topic is gaining traction (heat index: {heat_idx}/100). "
                f"This could be an early signal — monitor over the next few days to see if it accelerates."
            ),
        })
    else:
        insights.append({
            "title": "Early Stage or Niche",
            "body": (
                f"This topic has limited discussion. If you believe it will grow, "
                f"now may be a good time to establish early coverage before it heats up."
            ),
        })

    # Insight 2: Platform strategy
    active_platforms = [p for p in platforms if p["count"] > 0]
    if len(active_platforms) > 1:
        top2 = sorted(active_platforms, key=lambda p: p["heat_pct"], reverse=True)[:2]
        insights.append({
            "title": "Platform Focus Recommendation",
            "body": (
                f"Focus monitoring efforts on **{top2[0]['label']}** ({top2[0]['heat_pct']:.0f}% of discussion heat) "
                f"and **{top2[1]['label']}** ({top2[1]['heat_pct']:.0f}%). "
                f"These two platforms account for the majority of engagement."
            ),
        })

    # Insight 3: Content opportunity
    keywords = extract_keywords_from_items(scored_items, top_n=10)
    if keywords:
        top_kw = [kw[0] for kw in keywords[:3]]
        insights.append({
            "title": "Content Angle Opportunities",
            "body": (
                f"Top discussion themes include: **{', '.join(top_kw)}**. "
                f"Content that addresses these specific angles is more likely to "
                f"resonate with the current conversation."
            ),
        })

    # Insight 4: Risk / caution
    neg_items = [i for i in scored_items if i.get("sentiment_label") == "negative"]
    if len(neg_items) > len(scored_items) * 0.3:
        insights.append({
            "title": "Sentiment Risk Alert",
            "body": (
                f"Over {len(neg_items)/max(len(scored_items),1):.0%} of discussion has negative sentiment. "
                f"If you're planning to engage with this topic, be prepared for skeptical or critical responses."
            ),
        })

    return insights[:5]


def build_citations(scored_items: List[dict], top_n: int = 20) -> List[dict]:
    """Build a numbered citation index.

    Args:
        scored_items: All scored items.
        top_n: Number of top citations.

    Returns:
        List of citation dicts.
    """
    sorted_items = sorted(
        scored_items,
        key=lambda x: x.get("heat_score_raw", 0),
        reverse=True,
    )[:top_n]

    citations = []
    for item in sorted_items:
        src = item.get("_source", "")
        citations.append({
            "platform": SOURCE_LABELS.get(src, src),
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "published_at": item.get("published_at", ""),
            "heat_score": item.get("heat_score_raw", 0),
            "sentiment_label": item.get("sentiment_label", "neutral"),
        })
    return citations


def load_template() -> Optional[str]:
    """Load the Jinja2 report template."""
    template_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "templates",
        "report.md.j2",
    )
    try:
        with open(template_path, "r", encoding="utf-8") as f:
            return f.read()
    except IOError:
        return None


def render_report(context: dict) -> str:
    """Render the report using Jinja2 template.

    Args:
        context: Template context dict.

    Returns:
        Rendered markdown string.
    """
    template_str = load_template()
    if template_str:
        try:
            from jinja2 import Template
            template = Template(template_str)
            return template.render(**context)
        except ImportError:
            pass

    # Fallback: simple format-based rendering
    return _render_fallback(context)


def _render_fallback(context: dict) -> str:
    """Simple fallback report renderer when Jinja2 is unavailable."""
    lines = []
    topic = context.get("topic", "Unknown")
    heat_idx = context.get("heat_index", 0)
    level = context.get("heat_level", {})

    lines.append(f"# 🔥 \"{topic}\" — 7-Day Buzz Report\n")
    lines.append(f"**Heat Index:** {heat_idx}/100 {level.get('emoji', '')} `{level.get('level', 'unknown').upper()}`\n")
    lines.append(f"> {level.get('description', '')}\n")
    lines.append("---\n")

    if context.get("total_items"):
        lines.append(f"## Summary\n\n{context['total_items']} items collected across {len(context.get('sources_used', []))} platforms.\n")

    # Platform table
    platforms = context.get("platforms", [])
    if platforms:
        lines.append("## Platform Activity\n\n")
        lines.append("| Platform | Items | Avg Heat |\n")
        lines.append("|----------|-------|----------|\n")
        for p in platforms:
            lines.append(f"| {p['label']} | {p['count']} | {p['avg_heat']} |\n")
        lines.append("\n")

    # Citations
    citations = context.get("citations", [])
    if citations:
        lines.append("## Top Citations\n\n")
        for i, c in enumerate(citations[:10], 1):
            lines.append(f"{i}. [{c['title'][:100]}]({c['url']}) — Heat: {c['heat_score']}\n")
        lines.append("\n")

    return "".join(lines)


def generate_report(
    topic: str,
    data_dir: str = "data",
    output_file: Optional[str] = None,
    format: str = "markdown",
) -> dict:
    """Generate a full research report.

    This is the main entry point for report generation.

    Args:
        topic: The search topic.
        data_dir: Directory containing raw JSON data.
        output_file: Path to write the rendered report.
        format: Output format ("markdown" or "json").

    Returns:
        Report context dict (also saves to output_file if provided).
    """
    start_time = time.time()

    # Load raw data
    results = load_raw_data(data_dir)
    if not results:
        print("⚠️  No data files found. Run collect.py first.")
        context = _empty_context(topic)
        if output_file:
            _save_report(context, output_file, format)
        return context

    # Score all items
    scored_items = score_all_items(results)

    # Filter to window (redundant safety check)
    from scripts.utils.timeutils import is_in_window
    all_scored = [
        i for i in scored_items
        if is_in_window(i.get("published_at", ""), days=7)
    ]
    if not all_scored:
        all_scored = scored_items  # Keep all if filtering removes everything

    # Compute metrics
    heat_idx = compute_heat_index(all_scored)
    level = heat_level(heat_idx)
    platforms = build_platform_data(results, all_scored)
    sentiment_dist = sentiment_distribution(all_scored)
    timeline = build_timeline(all_scored)
    clusters = cluster_opinions(all_scored)
    platform_sections = build_platform_sections(results, all_scored)
    cross_platform = generate_cross_platform_analysis(all_scored, platforms)
    insights = generate_insights(all_scored, heat_idx, platforms)
    citations = build_citations(all_scored)

    # Dominant sentiment
    dominant = "neutral"
    if sentiment_dist["positive"]["pct"] > max(sentiment_dist["neutral"]["pct"], sentiment_dist["negative"]["pct"]):
        dominant = "positive"
    elif sentiment_dist["negative"]["pct"] > max(sentiment_dist["positive"]["pct"], sentiment_dist["neutral"]["pct"]):
        dominant = "negative"

    # Top platform
    top_platform = max(platforms, key=lambda p: p["count"]) if platforms else None

    # Sources used
    sources_used = [p["label"] for p in platforms if p["count"] > 0]

    # Time window
    now = utc_now()
    window_end = to_iso(now)
    window_start_str = to_iso(window_start(days=7, reference=now))

    context = {
        "topic": topic,
        "generated_at": to_iso(now),
        "heat_index": heat_idx,
        "heat_level": level,
        "sources_used": sources_used,
        "total_items": len(all_scored),
        "dominant_sentiment": dominant,
        "sentiment_dist": sentiment_dist,
        "top_platform": top_platform["label"] if top_platform else "N/A",
        "top_platform_items": top_platform["count"] if top_platform else 0,
        "top_platform_avg_heat": top_platform["avg_heat"] if top_platform else 0,
        "platforms": platforms,
        "timeline": timeline,
        "clusters": clusters,
        "platform_sections": platform_sections,
        "cross_platform": cross_platform,
        "insights": insights,
        "citations": citations,
        "window_start": window_start_str,
        "window_end": window_end,
        "elapsed_seconds": round(time.time() - start_time, 1),
        "previous_comparison": None,  # Could be populated with historical data
    }

    # Render and save
    if output_file:
        rendered = render_report(context)
        os.makedirs(os.path.dirname(output_file) or ".", exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(rendered)
        print(f"📄 Report saved to: {output_file}")
        print(f"   Heat Index: {heat_idx}/100 {level['emoji']} {level['level'].upper()}")
        print(f"   Items: {len(all_scored)} from {len(sources_used)} sources")
        print(f"   Time: {context['elapsed_seconds']}s")

    return context


def _empty_context(topic: str) -> dict:
    """Generate an empty report context."""
    now = utc_now()
    return {
        "topic": topic,
        "generated_at": to_iso(now),
        "heat_index": 0.0,
        "heat_level": heat_level(0),
        "sources_used": [],
        "total_items": 0,
        "dominant_sentiment": "neutral",
        "sentiment_dist": sentiment_distribution([]),
        "top_platform": "N/A",
        "top_platform_items": 0,
        "top_platform_avg_heat": 0,
        "platforms": [],
        "timeline": [],
        "clusters": [],
        "platform_sections": [],
        "cross_platform": [],
        "insights": [],
        "citations": [],
        "window_start": to_iso(window_start(days=7, reference=now)),
        "window_end": to_iso(now),
        "elapsed_seconds": 0,
        "previous_comparison": None,
    }


def _save_report(context: dict, output_file: str, format: str = "markdown"):
    """Save report in the specified format."""
    if format == "json":
        with open(output_file, "w", encoding="utf-8") as f:
            # Remove items detail to keep JSON concise; keep citations
            json.dump(context, f, ensure_ascii=False, indent=2, default=str)


def main():
    parser = argparse.ArgumentParser(
        description="last7days — generate research report from collected data",
    )
    parser.add_argument("--topic", "-t", required=True, help="Topic researched")
    parser.add_argument(
        "--data-dir", "-d",
        default="data",
        help="Data directory containing raw/ subdirectory",
    )
    parser.add_argument(
        "--output", "-o",
        default="data/report.md",
        help="Output file path",
    )
    parser.add_argument(
        "--format", "-f",
        default="markdown",
        choices=["markdown", "json"],
        help="Output format",
    )
    args = parser.parse_args()

    generate_report(
        topic=args.topic,
        data_dir=args.data_dir,
        output_file=args.output,
        format=args.format,
    )


if __name__ == "__main__":
    main()
