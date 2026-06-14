# 🔥 last7days — AI Agent Skill: 7-Day Internet Buzz Research

**一句话点评：** 这不是普通搜索工具，更像是一个"过去 7 天互联网舆情总结器"。

让 AI Agent 帮你研究任何话题在最近 7 天内在全网的热度和讨论——从 Reddit、X、YouTube、Hacker News、Polymarket、Bilibili 等平台收集资料，生成一份有依据、有洞察的结构化舆情报告。

## 👥 适用人群

- **做选题的人** — 快速判断一个话题值不值得追
- **做产品调研的人** — 了解市场对某个产品的真实反馈
- **写行业分析的人** — 获取跨平台的综合视角
- **追踪热点事件的人** — 不用手动翻一堆平台

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 作为 Claude Code Skill 使用

将仓库放到 `~/.claude/skills/last7days/` 目录下：

```bash
# 方式一：直接 link
ln -s "$(pwd)" ~/.claude/skills/last7days

# 方式二：复制
cp -r . ~/.claude/skills/last7days/
```

然后在 Claude Code 中使用：

```
/last7days "Apple Vision Pro"
/last7days "AI regulation"
/last7days "Bitcoin ETF"
```

### 3. 命令行直接使用

```bash
# Step 1: 收集数据
python scripts/collect.py --topic "AI regulation" --days 7 --output data/

# Step 2: 生成报告
python scripts/report.py --topic "AI regulation" --data-dir data/ --output data/report.md
```

## 📡 数据源

| 平台 | 方法 | 需要配置 | 可靠性 |
|------|------|---------|--------|
| **Reddit** | old.reddit.com JSON API | 零配置 | 中等 |
| **Hacker News** | Algolia Search API | 零配置 | 高 |
| **Polymarket** | Gamma Markets API | 零配置 | 高 |
| **YouTube** | youtube-search-api 库 | 零配置 | 中等（脆弱） |
| **Bilibili** | WBI 签名公开 API | 零配置 | 中等 |
| **X/Twitter** | Claude WebSearch 补充 | 零配置 | 中等 |
| **通用网页** | DuckDuckGo + Claude WebSearch | 零配置 | 中等 |

## 📊 报告结构

生成的报告是一份完整的**决策者简报**，包含 11 个章节：

1. 🔥 **热度指数** (0-100) — 这个话题有多火？
2. 📊 **舆情概览** — 总讨论量、平台分布、情感倾向
3. 🗺 **热力地图** — 各平台活跃度对比
4. 📈 **讨论趋势** — 按天时间线，标注高峰事件
5. 🔍 **关键观点聚类** — 3-5个主要叙事方向
6. 💬 **平台深度拆解** — 每个平台的 Top 讨论
7. 🔄 **跨平台共识与分歧** — 不同社区的态度差异
8. 🌍 **地域/社区视角** — 中英文社区关注点对比
9. 💡 **关键洞察** — 可行动的分析结论
10. 📎 **引用索引** — 所有来源链接
11. 📐 **方法论说明**

## 🧮 热度算法

热度评分采用四阶段算法，确保 Reddit 的 1500 upvotes 和 YouTube 的 360万播放量可以在同一维度下比较：

1. **原始互动分** — 每个平台独立加权
2. **时间衰减** — 指数衰减，36小时半衰期
3. **平台权重** — 按社区信号质量加权
4. **对数压缩** — 防止病毒内容淹没一切

最终热度指数：0-100 分（cold/mild/warm/hot/viral 五级）

## 🏗 架构

```
last7days-skill/
├── SKILL.md              # Skill 入口规范
├── CLAUDE.md             # 自动加载上下文
├── scripts/
│   ├── collect.py        # 数据采集器（并行调度）
│   ├── report.py         # 报告生成器（评分+渲染）
│   ├── sources/          # 平台适配器
│   │   ├── hackernews.py # HN Algolia API
│   │   ├── reddit.py     # Reddit JSON API
│   │   ├── polymarket.py # Polymarket Gamma API
│   │   ├── youtube.py    # YouTube InnerTube
│   │   ├── bilibili.py   # Bilibili WBI API
│   │   ├── twitter.py    # X/Twitter 占位
│   │   └── web_search.py # DuckDuckGo
│   ├── utils/            # 工具库
│   │   ├── scoring.py    # 热度评分算法
│   │   ├── http.py       # HTTP 重试/退避
│   │   ├── timeutils.py  # 时间工具
│   │   ├── text.py       # 关键词/情感分析
│   │   └── wbi.py        # B站 WBI 签名
│   └── templates/
│       └── report.md.j2  # Jinja2 报告模板
├── data/                 # 运行时输出
├── requirements.txt
└── pyproject.toml
```

## 📝 许可

MIT License

## 🙏 致谢

参考项目：[mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill) — GitHub Trending #1, 28,000+ stars
