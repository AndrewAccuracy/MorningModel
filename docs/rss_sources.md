# RSS Sources

## AI

- OpenAI News: `https://openai.com/news/rss.xml`
- Anthropic Research (community-maintained index; article links point to Anthropic): `https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_research.xml`
- InfoQ Anthropic: `https://feed.infoq.com/anthropic/`
- Google DeepMind Blog: `https://deepmind.google/blog/rss.xml`
- Meta Engineering AI Research: `https://engineering.fb.com/category/ai-research/feed/`
- Microsoft Research Blog: `https://www.microsoft.com/en-us/research/blog/feed/`
- Hugging Face Blog: `https://huggingface.co/blog/feed.xml`
- TechCrunch AI: `https://techcrunch.com/category/artificial-intelligence/feed/`
- VentureBeat AI: `https://venturebeat.com/category/ai/feed/`
- The Verge: `https://www.theverge.com/rss/index.xml`
- Medium Artificial Intelligence: `https://medium.com/feed/tag/artificial-intelligence`
- Medium Generative AI: `https://medium.com/feed/tag/generative-ai`
- Towards Data Science: `https://towardsdatascience.com/feed`
- Latent Space: `https://www.latent.space/feed`
- Interconnects: `https://www.interconnects.ai/feed`
- One Useful Thing: `https://www.oneusefulthing.org/feed`

## AI Research & Safety

- arXiv Computer Science AI: `https://export.arxiv.org/api/query?search_query=cat:cs.AI&sortBy=submittedDate&sortOrder=descending&max_results=25`
- arXiv Machine Learning: `https://export.arxiv.org/api/query?search_query=cat:cs.LG&sortBy=submittedDate&sortOrder=descending&max_results=25`
- arXiv AI Safety & Alignment: `https://export.arxiv.org/api/query?search_query=all:%22AI%20safety%22+OR+all:alignment+OR+all:%22model%20evaluation%22+OR+all:%22red%20teaming%22&sortBy=submittedDate&sortOrder=descending&max_results=25`
- Journal of Machine Learning Research: `https://www.jmlr.org/jmlr.xml`
- Journal of Artificial Intelligence Research: `https://www.jair.org/index.php/jair/gateway/plugin/WebFeedGatewayPlugin/rss2`
- Alignment Forum: `https://www.alignmentforum.org/feed.xml`
- Medium AI Safety: `https://medium.com/feed/tag/ai-safety`
- Medium Machine Learning Research: `https://medium.com/feed/tag/machine-learning-research`
- Medium LLM: `https://medium.com/feed/tag/llm`
- AI Snake Oil: `https://www.aisnakeoil.com/feed`
- Interconnects: `https://www.interconnects.ai/feed`
- Understanding AI: `https://www.understandingai.org/feed`
- Meta Engineering AI Research: `https://engineering.fb.com/category/ai-research/feed/`
- Microsoft Research Blog: `https://www.microsoft.com/en-us/research/blog/feed/`

## Finance

- Financial Times Markets: `https://www.ft.com/markets?format=rss`
- Financial Times Global Economy: `https://www.ft.com/global-economy?format=rss`
- Wall Street Journal Markets: `https://feeds.content.dowjones.io/public/rss/RSSMarketsMain`
- Wall Street Journal Business: `https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness`
- MarketWatch Top Stories: `https://feeds.content.dowjones.io/public/rss/mw_topstories`
- CNBC Finance: `https://www.cnbc.com/id/10000664/device/rss/rss.html`
- CNBC Top News: `https://www.cnbc.com/id/100003114/device/rss/rss.html`
- BIS Press Releases: `https://www.bis.org/doclist/all_pressrels.rss`
- Federal Reserve Press Releases: `https://www.federalreserve.gov/feeds/press_all.xml`
- Medium Macroeconomics: `https://medium.com/feed/tag/macroeconomics`
- Medium Finance: `https://medium.com/feed/tag/finance`
- Medium Investing: `https://medium.com/feed/tag/investing`
- Apricitas Economics: `https://www.apricitas.io/feed`
- The Overshoot: `https://theovershoot.co/feed`
- Net Interest: `https://www.netinterest.co/feed`
- Noahpinion: `https://www.noahpinion.blog/feed`
- BIS Central Bank Speeches: `https://www.bis.org/doclist/cbspeeches.rss`

## China Economy: policy, industry and A-share markets

- 国家统计局 · 最新发布: `https://www.stats.gov.cn/sj/zxfb/rss.xml`
- 国家统计局 · 数据解读: `https://www.stats.gov.cn/sj/sjjd/rss.xml`
- 中国人民银行 · 新闻: `https://www.pbc.gov.cn/goutongjiaoliu/113456/2986536/index.html`
- 中国新闻网 · 财经: `https://www.chinanews.com.cn/rss/finance.xml`
- 中国新闻网 · 时政: `https://www.chinanews.com.cn/rss/china.xml`
- 中国政府网 · 最新政策: `https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json` (`feed_type = "gov_policy"`; official policy-list data)
- 东方财富 · 证券要闻: `https://finance.eastmoney.com/a/czqyw.html` (the page's public news-list API, `feed_type = "eastmoney"`; full request URL is in the collection)
- 东方财富 · 国内经济: `https://finance.eastmoney.com/a/cgnjj.html` (public news-list API, column 350)
- 东方财富 · 产业经济: `https://finance.eastmoney.com/a/ccjxw.html` (public news-list API, column 355)

国家统计局的两个源均为[官方 RSS](https://www.stats.gov.cn/wzgl/rss/)；同一数据的发布与解读合并去重。中国经济栏目覆盖政策执行、产业经济和A股指数/成交额/板块与资金变化；已移除工商银行专项公司公告来源与优先筛选。以15条独立新闻为目标；候选读取额度提升为目标的5倍，正文生成后检查条数，不足时基于已核实候选重新补选。分类不设硬配额，不用旧闻或传闻凑数。行情注明交易日，区分已发生事实与后续推断。

政策列表和东方财富的三个频道使用官方公开列表或新闻列表API，并非RSS：适配器把原文标题、链接与发布时间交给同一套筛选和历史去重流程。不把整个列表页当成一篇文章。中国经济来源默认只读取文章本身，避免跟随导航链接混入其他日期或主题的正文。

证券要闻额外配置 `include_title_pattern`，在候选名额分配之前保留中国指数、成交/资金、ETF、板块、银行和监管等相关标题，避免综合要闻中的海外消息挤掉A股收评；正文仍须通过相关性和质量筛选。

Anthropic 没有官方 RSS，上述社区索引只用于发现更新，最终引用始终指向 Anthropic 原文。

## Finance weekly review

`weekly_review = true` in `collections/finance_news.toml` adds two supplements after Finance Top 15 without using its 15 news slots:

- **Nasdaq Composite**: [Nasdaq / FRED NASDAQCOM](https://fred.stlouisfed.org/series/NASDAQCOM), daily closing index values (not Nasdaq-100 or QQQ). The latest calendar trading week whose Friday 16:00 New York close has passed is used. Weekly change uses the previous week's last available close, with actual coverage dates shown when observations are missing. The email includes a PNG closing-price curve, a daily table, and the source link; SMTP embeds the PNG using Content-ID so it does not depend on an external image host.
- **WSJ weekly reading**: public Markets, Business and [World News RSS](https://feeds.content.dowjones.io/public/rss/RSSWorldNews). Select 5–8 distinct, useful reports from that week's available feed entries, each with its original WSJ link, publication date and one Chinese sentence. This is a selection from public titles and snippets, not access to paywalled full text or an exhaustive archive. The weekly list does not exclude articles merely because a daily digest already used them.

If a source or summary is unavailable, its supplement shows a short status instead of inventing prices or reporting links. PNG data and weekly supplements are kept out of the deduplication history and future model context.

## Tuning Guidance

If a feed repeatedly fails, duplicates other sources, or produces low-signal stories, move it out before adding more sources.

FT and WSJ feeds are useful high-signal market sources, but their article bodies may be paywalled. The digest should treat their public RSS titles and summaries as signals, then rely on accessible market and official sources for additional detail where needed.

Medium tags can be useful for discovery, but they are noisy and more exposed to low-quality or adversarial content. Keep their `max_articles` values modest and use strict per-feed `filter_query` rules.

Substack/newsletter feeds are useful for analysis and interpretation, but they are still untrusted input. The main pipeline wraps and filters their content before sending it to the LLM.
