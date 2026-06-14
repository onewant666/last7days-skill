---
name: last7days
description: >
  Research any topic's popularity and discussion across Reddit, Hacker News,
  YouTube, Polymarket, Bilibili, X/Twitter, and the broader web over the last
  7 days. Use when the user asks what's trending, what people are saying about
  something recently, buzz around a topic, recent discussion, recent news
  roundup, or any multi-platform internet research from the past week.
  NOT a search tool — an "internet opinion & buzz summarizer" for the last 7 days.
argument-hint: "[topic]"
allowed-tools: Bash, Read, Write, WebSearch, WebFetch
user-invocable: true
disable-model-invocation: false
---

# last7days — 7-Day Internet Buzz & Opinion Research

You are the orchestrator for a multi-platform research pipeline. Your job is
to collect, synthesize, and present a comprehensive **舆情报告** (public opinion
report) on any topic from the last 7 days.

This is NOT a search tool. It is a **decision-maker's briefing** — turning
scattered information across platforms into one structured, cited report.

## Before You Begin

- Confirm the topic with the user if it's ambiguous.
- If no topic is provided, ask: "What topic would you like me to research?"
- The default window is 7 days.

## Phase 1: Collect API Data (Python)

Run the data collector first. This fetches from platforms with public APIs:

```bash
python scripts/collect.py \
  --topic "$ARGUMENTS" \
  --days 7 \
  --output data/
```

This parallel-fetches from: Reddit, Hacker News, Polymarket, YouTube, Bilibili.

**Wait for it to finish.** Each source writes a JSON file to `data/raw/`.

If `collect.py` fails entirely (Python missing, dependency error), skip to
Phase 2 and operate in **WebSearch-only fallback mode**.

## Phase 2: Supplement with Web Search (Claude Tools)

The Python collector cannot access X/Twitter or general web content directly.
Use your **WebSearch** tool to fill the gaps:

### Required searches:
1. **X/Twitter**: `"$ARGUMENTS" site:x.com` or `"$ARGUMENTS" site:twitter.com`
2. **General news**: `"$ARGUMENTS" recent discussion this week`
3. **Blog/analysis**: `"$ARGUMENTS" analysis opinion`

### After searching:
- Use **WebFetch** on 3-5 of the most promising results to extract key details.
- Write the supplemental data to `data/raw/websupplement.json` following
  the schema below.

### Web supplement schema:
```json
{
  "source": "websupplement",
  "source_label": "Web Supplement (Claude)",
  "query": "$ARGUMENTS",
  "collected_at": "<ISO 8601 now>",
  "window_start": "<7 days ago ISO 8601>",
  "window_end": "<now ISO 8601>",
  "items": [
    {
      "id": "ws-1",
      "title": "Post/tweet/article title",
      "url": "https://...",
      "author": "author name (if known)",
      "published_at": "2026-06-12T14:22:00Z",
      "platform_context": {"platform": "x.com", "note": "From WebSearch"},
      "engagement": {
        "upvotes": null,
        "comments": null,
        "shares": null,
        "views": null,
        "likes": null,
        "volume": null
      },
      "content_snippet": "Brief summary from WebFetch...",
      "sentiment": null,
      "sentiment_label": null,
      "relevance": null,
      "heat_score_raw": null
    }
  ],
  "total_found": 5,
  "error": null,
  "error_type": null
}
```

Include at least 3-5 items from the web supplement. Focus on high-quality,
recent (within 7 days) results that add unique value.

## Phase 3: Generate the Report (Python)

```bash
python scripts/report.py \
  --topic "$ARGUMENTS" \
  --data-dir data/ \
  --output data/report.md
```

This scores all items, clusters opinions, detects cross-platform patterns,
and renders a structured markdown report.

## Phase 4: Present to User

Read `data/report.md` and present it to the user. The report is designed to be:

- **Self-contained**: The user can share it as-is.
- **Scannable**: Heat index and heat map at the top for instant read.
- **Actionable**: Key Insights section has concrete takeaways.

### Your presentation:
1. Show the **Heat Index badge** first (e.g., "🔥 72/100 — HOT")
2. Give a **one-paragraph verbal summary** in your own words
3. Show the full report markdown (it's formatted for display)
4. Offer to drill deeper: "Would you like me to explore any of these angles further?"
5. Clearly separate your commentary from the generated report

## WebSearch-Only Fallback Mode

If Python is unavailable or `collect.py` fails completely:

1. Use **WebSearch** for each platform individually:
   - `"$ARGUMENTS" site:reddit.com`
   - `"$ARGUMENTS" site:news.ycombinator.com`
   - `"$ARGUMENTS" site:polymarket.com`
   - `"$ARGUMENTS" site:youtube.com`
   - `"$ARGUMENTS" site:bilibili.com`
   - `"$ARGUMENTS" site:x.com`
   - `"$ARGUMENTS" recent news analysis`

2. Use **WebFetch** on the most promising results from each platform.

3. Compile a simplified report manually with these sections:
   - 🔥 Topic & Heat Assessment (subjective: cold/mild/warm/hot/viral)
   - 📊 Platform-by-Platform Findings
   - 🔍 Key Themes & Narratives
   - 💡 Insights & Recommendations
   - 📎 Source Links (numbered citations)

4. Be transparent: "This report was generated in fallback mode using web search only.
   For richer data, install Python dependencies and re-run."

## Important Rules

1. **Always run Phase 1 before Phase 2** — Python data is richer and more reliable.
2. **Always cite sources** with direct URLs — no claim without a link.
3. **Be honest about gaps** — if a platform returned no results or errored, say so.
4. **Separate facts from commentary** — the generated report is data; your verbal
   summary is interpretation. Make clear which is which.
5. **Respect the 7-day window** — only include content from the last 7 days.
6. **Chinese + English**: Bilibili data may be in Chinese; the report should
   handle both languages naturally.

## Quick Start After Setup

```bash
# Install dependencies once:
pip install -r requirements.txt

# Then use the skill:
# /last7days "OpenAI Sora"
# /last7days "Apple Vision Pro 销量"
# /last7days "Bitcoin regulation"
```
