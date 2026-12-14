"""Source-backed weekly market data and WSJ reading, separate from the Top 15."""

import asyncio
import csv
import io
import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import requests
from bs4 import BeautifulSoup

from better_morning.editorial.llm_summarizer import LLMSummarizer
from better_morning.prompt_security import sanitize_untrusted_text, wrap_untrusted


FRED_SERIES_URL = "https://fred.stlouisfed.org/series/NASDAQCOM"
WSJ_FEEDS = (
    "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain",
    "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness",
    "https://feeds.content.dowjones.io/public/rss/RSSWorldNews",
)
NEW_YORK = ZoneInfo("America/New_York")


@dataclass
class FinanceWeeklyReview:
    market_markdown: str
    reading_markdown: str
    chart_png: bytes | None = None

    @property
    def markdown(self) -> str:
        return f"{self.market_markdown}\n\n{self.reading_markdown}"


def completed_week(as_of: datetime) -> tuple[date, date]:
    """Most recent calendar trading week whose Friday close has passed in New York."""
    local = as_of.astimezone(NEW_YORK)
    monday = local.date() - timedelta(days=local.weekday())
    if local.weekday() < 4 or (local.weekday() == 4 and local.time() < time(16)):
        monday -= timedelta(days=7)
    return monday, monday + timedelta(days=7)


def _get_text(url: str, **params) -> str:
    response = requests.get(url, params=params or None, timeout=25)
    response.raise_for_status()
    return response.text


def parse_closes(text: str, end: date) -> list[tuple[date, float]]:
    values = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            day = date.fromisoformat(row.get("observation_date") or row["DATE"])
            value = float(row["NASDAQCOM"])
        except (KeyError, TypeError, ValueError):
            continue
        if day < end and day.weekday() < 5 and math.isfinite(value) and value > 0:
            values[day] = value
    return sorted(values.items())


def _chart(points: list[tuple[date, float]], baseline: tuple[date, float] | None) -> bytes:
    # Use the noninteractive canvas so scheduled jobs need no display or browser.
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.ticker import StrMethodFormatter

    plotted = ([baseline] if baseline else []) + points
    values = [value for _, value in plotted]
    figure = Figure(figsize=(7.4, 3.2), dpi=150, facecolor="#faf8f4")
    canvas = FigureCanvasAgg(figure)
    ax = figure.subplots()
    ax.set_facecolor("#faf8f4")
    ax.plot(range(len(values)), values, color="#244f6d", linewidth=2, marker="o", markersize=4)
    if baseline:
        ax.axhline(baseline[1], color="#999999", linewidth=0.8, linestyle="--")
    ax.set_xticks(range(len(values)), [day.strftime("%m/%d") for day, _ in plotted])
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_ylabel("Daily close (index points)", fontsize=9)
    ax.set_title("NASDAQ Composite", loc="left", fontsize=12, fontweight="bold")
    ax.grid(axis="y", color="#ddd8d0", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)
    ax.margins(x=0.06, y=0.25)
    ax.annotate(f"{values[-1]:,.2f}", (len(values) - 1, values[-1]),
                xytext=(-4, 12), textcoords="offset points", ha="right", fontsize=9)
    figure.tight_layout(pad=1.5)
    output = io.BytesIO()
    canvas.print_png(output)
    return output.getvalue()


def market_review(text: str, start: date, end: date) -> tuple[str, bytes | None]:
    heading = f"#### 纳斯达克综合指数 · 一周总览\n\n交易周：{start}—{end - timedelta(days=3)}（美东日期）。"
    closes = parse_closes(text, end)
    points = [(day, value) for day, value in closes if day >= start]
    if not points:
        return f"{heading}\n\n本周收盘数据暂未取得。\n\n[数据来源：Nasdaq / FRED]({FRED_SERIES_URL})", None
    prior = [(day, value) for day, value in closes if day < start]
    baseline = prior[-1] if prior else None
    last_day, last = points[-1]
    lines = [heading, f"截至 {last_day} 收盘 **{last:,.2f} 点**。"]
    if baseline:
        delta = last - baseline[1]
        label = "全周" if last_day == end - timedelta(days=3) else "已取得数据区间"
        lines.append(f"{label}较前周最后交易日（{baseline[0]}）**{delta:+,.2f} 点 / {delta / baseline[1] * 100:+.2f}%**。")
    else:
        lines.append("缺少前周收盘基准，暂不计算周涨跌幅。")
    high_day, high = max(points, key=lambda point: point[1])
    low_day, low = min(points, key=lambda point: point[1])
    lines.append(f"本周已取得的收盘高点 {high:,.2f}（{high_day}），收盘低点 {low:,.2f}（{low_day}）。")
    if last_day < end - timedelta(days=3):
        lines.append(f"数据目前截至 {last_day}；未包含的日期可能为休市或尚未更新，不补写行情。")
    daily_changes = []
    previous_value = baseline[1] if baseline else None
    for day, value in points:
        if previous_value is not None:
            daily_changes.append((day, (value / previous_value - 1) * 100))
        previous_value = value
    if daily_changes:
        strongest_day, strongest = max(daily_changes, key=lambda point: abs(point[1]))
        last_change = daily_changes[-1][1]
        drawdown = (last / high - 1) * 100
        lines.append(
            f"**走势解读：** 已取得的每日收盘数据中，变化幅度最大的是 {strongest_day}（{strongest:+.2f}%）。"
            f"最后一个交易日较上次收盘 {last_change:+.2f}%，期末收盘较周内收盘高点 {drawdown:+.2f}%。"
            "曲线反映收盘价格路径，市场驱动仍需结合下方报道判断，不能仅凭涨跌推断资金流向或未来走势。"
        )
    table = ["| 交易日（美东） | 收盘点位 | 较上次收盘 |", "| --- | ---: | ---: |"]
    previous = baseline[1] if baseline else None
    for day, value in points:
        change = f"{(value / previous - 1) * 100:+.2f}%" if previous else "—"
        table.append(f"| {day} | {value:,.2f} | {change} |")
        previous = value
    lines.append("\n".join(table))
    lines.append(f"[数据来源：Nasdaq / FRED · NASDAQCOM]({FRED_SERIES_URL})。曲线为每日收盘点位，虚线为前周收盘；高低点均为收盘值。")
    return "\n\n".join(lines), _chart(points, baseline)


def wsj_candidates(feeds: list[str], start: date, end: date, as_of: datetime) -> list[dict]:
    lower = datetime.combine(start, time(), NEW_YORK)
    upper = min(datetime.combine(end, time(), NEW_YORK), as_of)
    candidates = {}
    for text in feeds:
        for entry in feedparser.parse(text).entries:
            try:
                published = parsedate_to_datetime(entry.get("published", ""))
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError, IndexError):
                continue
            parts = urlsplit(entry.get("link", ""))
            if parts.scheme != "https" or parts.hostname not in {"wsj.com", "www.wsj.com"}:
                continue
            if not lower <= published < upper:
                continue
            link = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            title = sanitize_untrusted_text(entry.get("title", ""), max_chars=300)
            if not title:
                continue
            snippet = BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True)
            candidate = {"title": title, "link": link, "date": published.astimezone(NEW_YORK).date().isoformat(),
                         "snippet": sanitize_untrusted_text(snippet, max_chars=1200)}
            if link not in candidates or len(candidate["snippet"]) > len(candidates[link]["snippet"]):
                candidates[link] = candidate
    return sorted(candidates.values(), key=lambda item: item["date"], reverse=True)[:100]


def _markdown_text(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", text)


async def wsj_review(candidates: list[dict], summarizer: LLMSummarizer, start: date, end: date) -> str:
    heading = f"#### 华尔街日报 · 一周精选\n\n报道区间：{start}—{end - timedelta(days=1)}（美东日期，截止本次生成时）。"
    if not candidates:
        return f"{heading}\n\n本期未取得该周可核实的 WSJ 报道，暂不列出精选。"
    prompt = (
        "你是国际财经周报编辑。只根据下方WSJ公开标题和RSS摘要，选5至8篇本周最值得读的不同事件；"
        "不足则如实少选。优先全球经济、央行利率、市场走势、科技产业、地缘与贸易的实质变化，"
        "排除生活方式、纯观点和重复事件。每篇用一句中文概括已披露的事实及有依据的关注点，"
        "不得假装读过付费全文，不补写摘要没有的细节或数字。只返回JSON："
        '{"articles":[{"id":1,"summary":"一句中文。"}]}。id对应以下候选编号，不输出链接或其他文字。\n'
        + wrap_untrusted("WSJ public RSS candidates", json.dumps(
            [{"id": index, **item} for index, item in enumerate(candidates, 1)], ensure_ascii=False))
    )
    result = await summarizer._summarize_text_content(
        "", prompt, summarizer.settings.light_model, title="WSJ weekly reading", timeout=90,
    )
    try:
        match = re.search(r"\{.*\}", result, re.DOTALL)
        selected = json.loads(match.group(0) if match else result)["articles"]
        if not isinstance(selected, list):
            raise ValueError("articles must be a list")
    except (ValueError, KeyError, TypeError):
        return f"{heading}\n\nWSJ 精选摘要本次未能生成，待下次更新。"
    lines, used, titles = [], set(), set()
    for item in selected:
        if not isinstance(item, dict):
            continue
        index, summary = item.get("id"), item.get("summary")
        if type(index) is not int or not 1 <= index <= len(candidates) or index in used:
            continue
        if not isinstance(summary, str) or not summary.strip():
            continue
        article = candidates[index - 1]
        normalized_title = re.sub(r"\W", "", article["title"]).lower()
        if normalized_title in titles:
            continue
        summary = " ".join(sanitize_untrusted_text(summary, max_chars=240).split())
        # Keep exactly one sentence, without splitting decimal numbers.
        summary = re.split(r"(?<=[。！？])|(?<=[.!?])\s+", summary, maxsplit=1)[0]
        lines.append(f"- **[{_markdown_text(article['title'])}]({article['link']})**（{article['date']}）：{_markdown_text(summary)}")
        used.add(index)
        titles.add(normalized_title)
        if len(lines) == 8:
            break
    if not lines:
        return f"{heading}\n\nWSJ 精选摘要本次未能生成，待下次更新。"
    return f"{heading}\n\n" + "\n\n".join(lines) + "\n\n基于 WSJ 公开标题与 RSS 摘要整理；原文可能需要订阅。"


async def build_finance_weekly_review(summarizer: LLMSummarizer, as_of: datetime) -> FinanceWeeklyReview:
    start, end = completed_week(as_of)
    results = await asyncio.gather(
        asyncio.to_thread(_get_text, "https://fred.stlouisfed.org/graph/fredgraph.csv",
                          id="NASDAQCOM", cosd=(start - timedelta(days=14)).isoformat(),
                          coed=(end - timedelta(days=1)).isoformat()),
        *(asyncio.to_thread(_get_text, url) for url in WSJ_FEEDS),
        return_exceptions=True,
    )
    for index, result in enumerate(results):
        if isinstance(result, Exception):
            print(f"Weekly review source {index + 1} unavailable: {type(result).__name__}")
    market, chart = market_review(results[0] if isinstance(results[0], str) else "", start, end)
    candidates = wsj_candidates([text for text in results[1:] if isinstance(text, str)], start, end, as_of)
    reading = await wsj_review(candidates, summarizer, start, end)
    return FinanceWeeklyReview(market, reading, chart)
