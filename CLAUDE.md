# last7days — Claude Code Auto-Load Context

This file provides reference documentation loaded automatically when the
`last7days` skill is active. It contains API documentation, schema definitions,
and scoring algorithm details that Claude may need during execution.

## Project Structure

```
last7days-skill/
├── SKILL.md              # Main skill instructions
├── CLAUDE.md             # This file — auto-load context
├── scripts/
│   ├── collect.py        # Data collector (parallel API fetcher)
│   ├── report.py         # Report generator (scoring + rendering)
│   ├── sources/
│   │   ├── base.py       # SourcePlugin ABC
│   │   ├── reddit.py     # Reddit (old.reddit.com JSON API)
│   │   ├── hackernews.py # HN (Algolia search_by_date API)
│   │   ├── polymarket.py # Polymarket (Gamma Markets API)
│   │   ├── youtube.py    # YouTube (youtube-search-api)
│   │   ├── bilibili.py   # Bilibili (WBI-signed API)
│   │   ├── twitter.py    # X/Twitter placeholder (use WebSearch)
│   │   └── web_search.py # General web (DuckDuckGo + WebSearch)
│   ├── utils/
│   │   ├── http.py       # HTTP session with retry/backoff
│   │   ├── scoring.py    # Heat score algorithm
│   │   ├── timeutils.py  # Date/time utilities
│   │   ├── text.py       # Keywords, sentiment (VADER)
│   │   └── wbi.py        # Bilibili WBI signing
│   └── templates/
│       └── report.md.j2  # Jinja2 report template
├── data/                 # Runtime output (gitignored)
│   ├── raw/              # Per-source JSON
│   └── report.md         # Generated report
├── requirements.txt
└── pyproject.toml
```

## Standard Item Schema (last7days-item-v1)

Every source produces JSON following this contract:

```json
{
  "id": "Platform-unique ID (string)",
  "title": "Post/video/tweet title (max 120 chars)",
  "url": "Direct URL to content",
  "author": "Author name or null",
  "published_at": "ISO 8601 timestamp (UTC)",
  "platform_context": {
    "subreddit": "r/...",
    "channel": "...",
    "tags": [],
    "...": "Platform-specific fields"
  },
  "engagement": {
    "upvotes": null,
    "comments": null,
    "shares": null,
    "views": null,
    "likes": null,
    "volume": null
  },
  "content_snippet": "First 200 chars or null",
  "sentiment": 0.62,
  "sentiment_label": "positive|neutral|negative|null",
  "relevance": 0.94,
  "heat_score_raw": 2019.0
}
```

## Heat Score Algorithm

### Stage A: Raw Engagement Score
Each platform has custom weights:
- Reddit: upvotes × 1.0 + comments × 2.0
- Hacker News: upvotes × 1.5 + comments × 3.0
- YouTube: views × 0.001 + likes × 1.0 + comments × 2.0
- Polymarket: volume × 10.0
- Bilibili: views × 0.001 + likes × 1.0 + comments × 2.0
- Web/Twitter: upvotes × 0.5 + comments × 1.0 + shares × 1.5

### Stage B: Recency Decay
Exponential decay: `weight = e^(-λ × hours_ago)`
Half-life = 36 hours (λ ≈ 0.01925)

Values: 0h=1.0, 12h=0.79, 24h=0.63, 36h=0.50, 72h=0.25, 168h=0.04

### Stage C: Platform Weight
Reddit=1.0, HN=1.2, YouTube=0.8, Polymarket=0.9, Bilibili=0.7, Twitter=0.85, Web=0.6

### Stage D: Final Score
`heat = log10(raw + 1) × recency × platform_weight × 10`

### Heat Index (0-100)
- 0-20: ❄️ Cold — Minimal discussion
- 21-40: 🌡️ Mild — Niche discussion
- 41-60: 🔥 Warm — Active discussion
- 61-80: 🔥🔥 Hot — Broad, high engagement
- 81-100: 🚀🔥 Viral — Widespread, intense

## Public APIs Reference

### Hacker News (Algolia)
- URL: `https://hn.algolia.com/api/v1/search_by_date`
- Params: `query`, `tags=story`, `numericFilters=created_at_i>{timestamp}`
- Rate limit: 10,000 req/hour, no key needed

### Reddit
- URL: `https://old.reddit.com/search.json`
- Params: `q`, `sort=new`, `t=week`, `limit=25`
- Headers: Custom User-Agent required
- Rate limit: ~60 req/min without auth (generous for our use)

### Polymarket (Gamma API)
- URL: `https://gamma-api.polymarket.com/markets`
- Params: `tag`, `active=true`, `limit=20`
- No authentication required for read-only endpoints

### YouTube (InnerTube via youtube-search-api)
- Library: `youtubesearchpython`
- No API key, uses YouTube's internal API
- Fragile: may break on YouTube updates

### Bilibili (WBI-signed)
- URL: `https://api.bilibili.com/x/web-interface/wbi/search/all/v2`
- Requires WBI signature (see scripts/utils/wbi.py)
- WBI keys refresh every ~24h from nav endpoint

## Error Handling Contract

| error_type | Meaning |
|-----------|---------|
| `network` | Connection failed, DNS error, HTTP 5xx |
| `rate_limit` | HTTP 429 or platform limit |
| `parse` | Response format changed |
| `auth` | Authentication required |
| `timeout` | Request exceeded timeout |
| `empty` | Success but zero results |

## Adding a New Source

1. Create `scripts/sources/newsource.py` extending `SourcePlugin`
2. Set `platform` and `label` class attributes
3. Implement `search(self, topic, days) -> dict`
4. Use `self.build_item()` and `self.build_result()` for output
5. Add to `scripts/sources/__init__.py` and `collect.py`'s `ALL_SOURCES` dict
