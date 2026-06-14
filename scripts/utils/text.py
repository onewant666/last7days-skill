"""
Text analysis utilities for keyword extraction and sentiment analysis.

Provides:
- Keyword extraction from text (simple TF-based approach)
- Sentiment analysis via VADER lexicon (English) and keyword-based approach (Chinese)
- Text normalization and snippet extraction
"""

import re
import math
from collections import Counter
from typing import List, Tuple, Optional

try:
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    _vader = SentimentIntensityAnalyzer()
    HAS_VADER = True
except ImportError:
    _vader = None
    HAS_VADER = False


# Simple stop words for keyword extraction
STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "can", "shall", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "through", "during",
    "before", "after", "above", "below", "between", "and", "but", "or",
    "nor", "not", "so", "yet", "both", "either", "neither", "each", "every",
    "all", "any", "few", "more", "most", "other", "some", "such", "no",
    "only", "own", "same", "than", "too", "very", "just", "because",
    "about", "this", "that", "these", "those", "it", "its", "he", "she",
    "they", "them", "we", "you", "i", "my", "your", "his", "her", "our",
    "their", "me", "us", "who", "what", "which", "when", "where", "how",
    "if", "then", "also", "now", "here", "there",
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
    "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
    "没有", "看", "好", "自己", "这", "他", "她", "它", "们", "那", "些",
    "什么", "怎么", "哪", "吗", "吧", "呢", "啊", "哦", "嗯",
}


def tokenize(text: str) -> List[str]:
    """Simple tokenization: split on non-alphanumeric characters.

    Handles both English words and Chinese characters (treating each
    Chinese character as a separate token for simplicity).
    """
    # Extract English words (2+ chars) and Chinese characters
    words = re.findall(r'[a-zA-Z]{2,}', text.lower())
    chinese = re.findall(r'[一-鿿]+', text)
    # For Chinese, split into individual characters but keep compounds
    ch_tokens = []
    for chunk in chinese:
        if len(chunk) <= 2:
            ch_tokens.append(chunk)
        else:
            # Keep as bigrams for better meaning
            for i in range(len(chunk) - 1):
                ch_tokens.append(chunk[i:i+2])
    return words + ch_tokens


def extract_keywords(
    text: str,
    top_n: int = 10,
    min_length: int = 2,
) -> List[Tuple[str, float]]:
    """Extract top-N keywords from text using TF scoring.

    Args:
        text: Input text to analyze.
        top_n: Number of keywords to return.
        min_length: Minimum token length.

    Returns:
        List of (keyword, score) tuples sorted by descending score.
    """
    tokens = [t for t in tokenize(text) if t not in STOP_WORDS and len(t) >= min_length]
    if not tokens:
        return []

    total = len(tokens)
    counter = Counter(tokens)

    # TF score normalized by total tokens
    keywords = [(word, count / total) for word, count in counter.most_common(top_n)]
    return keywords


def extract_keywords_from_items(
    items: List[dict],
    top_n: int = 15,
) -> List[Tuple[str, float]]:
    """Extract aggregate keywords from a list of items.

    Combines titles and content snippets, weighting by engagement.
    """
    combined = []
    for item in items:
        title = item.get("title", "")
        snippet = item.get("content_snippet", "")
        text = f"{title} {snippet}"
        # Weight by heat score if available
        weight = item.get("heat_score_raw", 1.0)
        repeat = max(1, min(int(math.log10(weight + 1) * 3), 10))
        for _ in range(repeat):
            combined.append(text)
    return extract_keywords(" ".join(combined), top_n=top_n)


def analyze_sentiment(text: str) -> dict:
    """Analyze sentiment of text.

    Uses VADER for English text if available, with a simple fallback.

    Args:
        text: Text to analyze.

    Returns:
        Dict with keys: sentiment (-1.0 to 1.0), label (positive/neutral/negative).
    """
    if HAS_VADER and _vader:
        scores = _vader.polarity_scores(text)
        compound = scores["compound"]
    else:
        compound = _simple_sentiment(text)

    if compound >= 0.05:
        label = "positive"
    elif compound <= -0.05:
        label = "negative"
    else:
        label = "neutral"

    return {
        "sentiment": round(compound, 4),
        "sentiment_label": label,
    }


# Simple positive/negative word lists for fallback sentiment
_POSITIVE_WORDS = {
    "good", "great", "awesome", "excellent", "amazing", "love", "best",
    "fantastic", "wonderful", "happy", "exciting", "impressive", "nice",
    "beautiful", "brilliant", "outstanding", "superb", "perfect",
    "bullish", "up", "moon", "🚀", "🔥", "💪", "👍", "😍", "😊",
    "好", "棒", "优秀", "厉害", "牛", "赞", "喜欢", "支持", "看好",
    "不错", "精彩", "完美", "期待", "利好",
}
_NEGATIVE_WORDS = {
    "bad", "terrible", "awful", "horrible", "worst", "hate", "poor",
    "disappointing", "sad", "boring", "ugly", "stupid", "broken", "fail",
    "bearish", "down", "crash", "dump", "😡", "👎", "😢", "🤮",
    "差", "糟糕", "垃圾", "烂", "恶心", "失望", "讨厌", "反对",
    "不好", "不行", "坑", "骗", "利空", "崩",
}
_NEGATION_WORDS = {
    "not", "no", "never", "neither", "hardly", "barely", "doesn't",
    "isn't", "wasn't", "won't", "can't", "don't",
    "不", "没", "无", "非", "别",
}


def _simple_sentiment(text: str) -> float:
    """Simple word-count based sentiment fallback.

    Returns a value between -1.0 (negative) and 1.0 (positive).
    """
    tokens = set(tokenize(text.lower()))
    pos_count = len(tokens & _POSITIVE_WORDS)
    neg_count = len(tokens & _NEGATIVE_WORDS)
    # Check for negations near negative/positive words
    negations = tokens & _NEGATION_WORDS
    if negations:
        # If negations present, flip weak signals
        pass  # Simple version — just count

    total = pos_count + neg_count
    if total == 0:
        return 0.0
    return (pos_count - neg_count) / total


def truncate_snippet(text: str, max_chars: int = 200) -> str:
    """Truncate text to max_chars, breaking at word boundaries."""
    if not text:
        return ""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars - 3].rstrip()
    return truncated + "..."
