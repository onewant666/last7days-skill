"""
Heat score algorithm for cross-platform content ranking.

The algorithm normalizes heterogeneous engagement signals across
platforms into a single comparable "heat score" using four stages:

1. Raw Engagement Score — platform-specific weighted metrics
2. Recency Decay — exponential decay with 36-hour half-life
3. Platform Weight — significance multiplier per platform
4. Log Scaling — compresses viral outliers

The final "Heat Index" (0-100) is a sigmoid-normalized aggregate
of the top items, calibrated for intuitive interpretation.
"""

import math
from typing import List, Optional


# ── Stage A: Platform-specific engagement weights ──────────────────────────

PLATFORM_ENGAGEMENT_WEIGHTS = {
    "reddit":       {"upvotes": 1.0, "comments": 2.0},
    "hackernews":   {"upvotes": 1.5, "comments": 3.0},
    "youtube":      {"views": 0.001, "likes": 1.0, "comments": 2.0},
    "polymarket":   {"volume": 10.0},
    "bilibili":     {"views": 0.001, "likes": 1.0, "comments": 2.0},
    "twitter":      {"likes": 0.5, "shares": 1.5, "comments": 1.0},
    "web":          {"upvotes": 0.5, "comments": 1.0, "shares": 1.5},
    "websupplement":{"upvotes": 0.5, "comments": 1.0, "shares": 1.5},
}


# ── Stage B: Recency decay ─────────────────────────────────────────────────

# Exponential decay half-life in hours
HALF_LIFE_HOURS = 36.0
DECAY_LAMBDA = math.log(2) / HALF_LIFE_HOURS  # ~0.01925 per hour


# ── Stage C: Platform significance weight ──────────────────────────────────

PLATFORM_WEIGHTS = {
    "reddit":       1.0,   # Broad discussion, moderate signal
    "hackernews":   1.2,   # High-signal tech discussion
    "youtube":      0.8,   # Broad reach but lower discussion density
    "polymarket":   0.9,   # Financial skin-in-the-game signal
    "bilibili":     0.7,   # Important for China/Chinese market
    "twitter":      0.85,  # Real-time but noisy
    "web":          0.6,   # Lower confidence, search-based
    "websupplement": 0.6, # Claude-curated, lower confidence
}


def compute_raw_engagement(item: dict, source: str) -> float:
    """Compute the raw engagement score for a single item.

    Args:
        item: Standard item dict with engagement metrics.
        source: Source platform name.

    Returns:
        Raw engagement score (minimum 1.0 for log scaling).
    """
    weights = PLATFORM_ENGAGEMENT_WEIGHTS.get(source, {"upvotes": 1.0})
    engagement = item.get("engagement", {})
    score = 0.0
    for metric, weight in weights.items():
        value = engagement.get(metric)
        if value is not None and value > 0:
            score += float(value) * weight
    return max(score, 1.0)


def compute_recency_weight(
    published_at: str,
    collected_at: Optional[str] = None,
) -> float:
    """Compute recency decay weight for an item.

    Uses exponential decay: weight = e^(-lambda * hours_ago).
    36-hour half-life means an item 36 hours old gets weight 0.5.

    Args:
        published_at: ISO 8601 timestamp of the item.
        collected_at: Reference timestamp (defaults to now).

    Returns:
        Recency weight between ~0.04 (7 days) and 1.0 (now).
    """
    from scripts.utils.timeutils import hours_ago as compute_hours

    hours = compute_hours(published_at, collected_at)
    hours = max(hours, 0)
    return math.exp(-DECAY_LAMBDA * hours)


def compute_heat_score(
    item: dict,
    source: str,
    collected_at: Optional[str] = None,
) -> float:
    """Compute the final heat score for a single item.

    Combines raw engagement, recency decay, and platform weight
    with logarithmic scaling to produce a stable, comparable score.

    Args:
        item: Standard item dict.
        source: Source platform name.
        collected_at: Reference timestamp for recency calculation.

    Returns:
        Heat score (float, typical range 0-200).
    """
    raw = compute_raw_engagement(item, source)
    recency = compute_recency_weight(item.get("published_at", ""), collected_at)
    platform_weight = PLATFORM_WEIGHTS.get(source, 0.5)

    # Log-scale to compress viral outliers
    # log10(1) = 0, log10(10000) = 4
    log_score = math.log10(raw + 1)

    # Combine: log_score * recency * platform_weight * scaling factor
    heat = log_score * recency * platform_weight * 10.0

    return round(heat, 2)


def compute_heat_index(all_items: List[dict], n: int = 20) -> float:
    """Compute the overall topic Heat Index (0-100).

    Aggregates the top N items' heat scores and applies sigmoid
    normalization to produce an intuitive 0-100 score.

    Calibration targets:
    - ~20: mild niche discussion
    - ~50: active community discussion
    - ~80: broad, high-engagement discussion
    - ~95: viral, widespread discussion

    Args:
        all_items: List of items with heat_score_raw computed.
        n: Number of top items to consider for the index.

    Returns:
        Heat index from 0 to 100.
    """
    if not all_items:
        return 0.0

    # Sort by heat score descending
    sorted_items = sorted(
        all_items,
        key=lambda x: x.get("heat_score_raw", 0),
        reverse=True,
    )
    top = sorted_items[:min(n, len(sorted_items))]

    # Average of top N heat scores
    raw_index = sum(item.get("heat_score_raw", 0) for item in top) / len(top)

    # Sigmoid normalization to 0-100
    # Calibrated: raw_index=50 maps to ~50, raw_index=200 maps to ~99
    normalized = 100.0 / (1.0 + math.exp(-0.03 * (raw_index - 50.0)))

    return round(normalized, 1)


def heat_level(index: float) -> dict:
    """Get the heat level category for a given index.

    Args:
        index: Heat index from 0 to 100.

    Returns:
        Dict with 'level' (str), 'emoji' (str), and 'description' (str).
    """
    if index <= 20:
        return {
            "level": "cold",
            "emoji": "❄️",
            "description": "Minimal discussion — topic is dormant or too niche",
        }
    elif index <= 40:
        return {
            "level": "mild",
            "emoji": "🌡️",
            "description": "Niche discussion — limited to specific communities",
        }
    elif index <= 60:
        return {
            "level": "warm",
            "emoji": "🔥",
            "description": "Active discussion — gaining attention in communities",
        }
    elif index <= 80:
        return {
            "level": "hot",
            "emoji": "🔥🔥",
            "description": "Broad discussion — high engagement across platforms",
        }
    else:
        return {
            "level": "viral",
            "emoji": "🚀🔥",
            "description": "Viral discussion — widespread, intense engagement",
        }


def compute_platform_activity(items: List[dict]) -> dict:
    """Compute per-platform activity summary.

    Args:
        items: List of scored items.

    Returns:
        Dict mapping platform -> {count, total_heat, avg_heat, top_keywords}.
    """
    platforms = {}
    for item in items:
        source = item.get("source", "unknown")
        if source not in platforms:
            platforms[source] = {
                "count": 0,
                "total_heat": 0.0,
                "items": [],
            }
        platforms[source]["count"] += 1
        platforms[source]["total_heat"] += item.get("heat_score_raw", 0)
        platforms[source]["items"].append(item)

    result = {}
    for source, data in platforms.items():
        avg_heat = data["total_heat"] / max(data["count"], 1)
        result[source] = {
            "count": data["count"],
            "total_heat": round(data["total_heat"], 2),
            "avg_heat": round(avg_heat, 2),
        }

    return result


def sentiment_distribution(items: List[dict]) -> dict:
    """Compute sentiment distribution across items.

    Args:
        items: List of items with sentiment_label.

    Returns:
        Dict with counts and percentages for positive/neutral/negative.
    """
    total = len(items) or 1
    pos = sum(1 for i in items if i.get("sentiment_label") == "positive")
    neu = sum(1 for i in items if i.get("sentiment_label") == "neutral")
    neg = sum(1 for i in items if i.get("sentiment_label") == "negative")

    return {
        "positive": {"count": pos, "pct": round(pos / total * 100, 1)},
        "neutral": {"count": neu, "pct": round(neu / total * 100, 1)},
        "negative": {"count": neg, "pct": round(neg / total * 100, 1)},
        "total": len(items),
    }
