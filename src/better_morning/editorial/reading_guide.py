"""Add a reading guide and sourced visual aids without replacing news summaries."""

import io
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import markdown2
from bs4 import BeautifulSoup

from better_morning.models import Article
from better_morning.prompt_security import wrap_untrusted


@dataclass
class Story:
    id: str
    collection: str
    number: int
    title: str
    markdown: str
    text: str
    url: str
    evidence: str


@dataclass
class ReadingGuide:
    stories: dict[str, Story] = field(default_factory=dict)
    highlights: list[dict] = field(default_factory=list)
    comparisons: list[dict] = field(default_factory=list)
    visuals: list[dict] = field(default_factory=list)
    research: list[dict] = field(default_factory=list)
    market_context: list[dict] = field(default_factory=list)


def collect_stories(summaries: dict[str, str], articles: dict[str, list[Article]]) -> dict[str, Story]:
    stories = {}
    for section, (collection, summary) in enumerate(summaries.items()):
        for number, item in enumerate(re.split(r"(?m)^\d+\.[ \t]+", summary)[1:], 1):
            soup = BeautifulSoup(markdown2.markdown(item), "html.parser")
            heading = BeautifulSoup(markdown2.markdown(item.splitlines()[0]), "html.parser")
            title = heading.find("strong")
            title = title.get_text() if title else heading.get_text(" ", strip=True)
            urls = [a.get("href", "") for a in soup.find_all("a")]
            urls = [url for url in urls if urlsplit(url).scheme == "https"]
            if not urls:
                continue
            text = soup.get_text(" ", strip=True)
            evidence = text + "\n" + "\n".join(
                f"{article.title}\n{article.summary or ''}\n" + (
                    f"发布日期：{article.published_date.isoformat()}" if article.published_date_is_known else "原始材料未明确提供发布日期"
                )
                for article in articles.get(collection, []) if str(article.link) in urls
            )
            key = f"story-{section}-{number}"
            stories[key] = Story(key, collection, number, title, item.strip(), text, urls[0], evidence)
    return stories


def _normalized(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def _text(value, evidence: str, limit: int = 250) -> bool:
    return (isinstance(value, str) and 0 < len(value) <= limit
            and not (set(_numbers(value)) - _numbers(evidence)))


def _copied(value, evidence: str) -> bool:
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d[\d,]*(?:\.\d+)?%?", value):
        number = re.escape(_normalized(value).replace(",", ""))
        return bool(re.search(r"(?<![\d.])" + number + r"(?![\d.])", _normalized(evidence).replace(",", "")))
    return (isinstance(value, str) and 0 < len(value) <= 160
            and (value == "本期材料未披露" or _normalized(value) in _normalized(evidence)))


def _quoted_basis(value, evidence: str) -> bool:
    if not isinstance(value, str) or not 8 <= len(value) <= 220:
        return False
    # A caption may join several exact source clauses while omitting unrelated clauses.
    clauses = [part.strip() for part in re.split(r"[，、；。;]", value) if part.strip()]
    return bool(clauses) and all(_normalized(part) in _normalized(evidence) for part in clauses)


def validate_guide(data: dict, stories: dict[str, Story]) -> ReadingGuide:
    guide = ReadingGuide(stories=stories)
    if not isinstance(data, dict):
        data = {}
    for name, limit in [("highlights", 5), ("market_context", 2)]:
        values = data.get(name, [])
        if not isinstance(values, list):
            continue
        used = set()
        for value in values:
            if not isinstance(value, dict) or value.get("story_id") not in stories:
                continue
            story = stories[value["story_id"]]
            if story.id in used:
                continue
            if not _text(value.get("text"), story.evidence, 220):
                continue
            entry = {"story_id": story.id, "text": value["text"]}
            if name == "market_context" and "finance" not in story.collection.lower():
                continue
            getattr(guide, name).append(entry)
            used.add(story.id)
            if len(getattr(guide, name)) == limit:
                break

    for value in data.get("comparisons", []) if isinstance(data.get("comparisons"), list) else []:
        if not isinstance(value, dict) or value.get("story_id") not in stories:
            continue
        story = stories[value["story_id"]]
        if "ai" not in story.collection.lower() or any(word in story.collection.lower() for word in ("research", "safety")):
            continue
        if all(_copied(value.get(key), story.evidence) for key in ("company", "change", "impact")):
            guide.comparisons.append(value)
        if len(guide.comparisons) == 5:
            break

    used_visuals = set()
    for value in data.get("visuals", []) if isinstance(data.get("visuals"), list) else []:
        if not isinstance(value, dict) or value.get("story_id") not in stories:
            continue
        story = stories[value["story_id"]]
        columns, rows = value.get("columns"), value.get("rows")
        if story.id in used_visuals or value.get("kind") not in {"table", "bar", "line", "timeline"}:
            continue
        if not isinstance(columns, list) or not 2 <= len(columns) <= 4 or not all(isinstance(c, str) and 0 < len(c) <= 35 for c in columns):
            continue
        if not isinstance(rows, list) or not 2 <= len(rows) <= 6:
            continue
        verified_rows = [row for row in rows if isinstance(row, list) and len(row) == len(columns)
                   and all(_copied(cell, story.evidence) or (
                       index == 0 and value["kind"] == "table" and _text(cell, story.evidence, 35)
                   ) for index, cell in enumerate(row))]
        if len(verified_rows) < 2:
            continue
        if not _text(value.get("title"), story.evidence, 80) or not _quoted_basis(value.get("basis"), story.evidence):
            continue
        rows = verified_rows
        visual = dict(value, rows=rows, collection=story.collection)
        if value["kind"] in {"bar", "line"}:
            # Plot only two-column, comparable observations with a stated unit and basis.
            unit = value.get("unit")
            if len(columns) != 2 or not _copied(unit, story.evidence) or unit == "本期材料未披露":
                continue
            if not all(re.fullmatch(r"[+-]?\d[\d,]*(?:\.\d+)?%?", row[1]) for row in rows):
                continue
            if value["kind"] == "line":
                try:
                    dates = [date.fromisoformat(row[0]) for row in rows]
                    if dates != sorted(set(dates)):
                        continue
                except ValueError:
                    continue
            visual["chart_png"] = comparison_chart(rows, value["kind"], unit)
        guide.visuals.append(visual)
        used_visuals.add(story.id)
        if len(guide.visuals) == 8:
            break

    for value in data.get("research", []) if isinstance(data.get("research"), list) else []:
        if not isinstance(value, dict) or value.get("story_id") not in stories:
            continue
        story = stories[value["story_id"]]
        if not any(word in story.collection.lower() for word in ("research", "safety")):
            continue
        markers = {}
        for name in ("problem", "result", "limitation"):
            quote = value.get(name, "")
            if isinstance(quote, str) and len(quote) >= 8 and quote in story.text and quote not in story.title:
                markers[name] = quote
        if markers:
            guide.research.append({"story_id": story.id, **markers})

    # A model outage must leave a usable guide and all original stories intact.
    selected = list(stories.values())
    by_section = list({story.collection: story for story in reversed(selected)}.values())
    fallback = by_section + [story for story in selected if story not in by_section]
    if len(guide.highlights) < min(3, len(selected)):
        guide.highlights = [{"story_id": story.id, "text": story.title} for story in fallback[:5]]
    return guide


def comparison_chart(rows: list[list[str]], kind: str, unit: str) -> bytes:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    values = [float(row[1].replace(",", "").rstrip("%")) for row in rows]
    figure = Figure(figsize=(7.4, 2.7), dpi=150, facecolor="#faf8f4")
    canvas = FigureCanvasAgg(figure)
    ax = figure.subplots()
    ax.set_facecolor("#faf8f4")
    positions = list(range(len(rows)))
    if kind == "bar":
        ax.bar(positions, values, color="#315d75", width=0.55)
    else:
        ax.plot(positions, values, color="#315d75", marker="o", linewidth=2)
    # Chinese keys use the numbered legend table when the runtime has no CJK fonts.
    labels = [row[0] if row[0].isascii() and len(row[0]) <= 28 else f"#{index + 1}"
              for index, row in enumerate(rows)]
    ax.set_xticks(positions, labels, fontsize=9)
    ax.set_ylabel(f"Reported value ({unit})" if unit.isascii() else "Reported value", fontsize=9)
    ax.grid(axis="y", color="#ddd8d0", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.margins(y=0.25)
    for position, value in zip(positions, values):
        ax.annotate(f"{value:g}", (position, value), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=9)
    figure.tight_layout(pad=1.2)
    buffer = io.BytesIO()
    canvas.print_png(buffer)
    return buffer.getvalue()


async def build_reading_guide(summarizer, summaries, articles, as_of: datetime) -> ReadingGuide:
    stories = collect_stories(summaries, articles)
    if not stories:
        return ReadingGuide()
    source_data = [{"id": story.id, "section": story.collection, "title": story.title,
                    "displayed_text": story.text, "verified_facts": story.evidence[:4200]}
                   for story in stories.values()]
    prompt = f"本期生成日期（北京时间）：{as_of.astimezone(ZoneInfo('Asia/Shanghai')).date()}。\n" + """你是日报阅读编辑。原始新闻正文会完整保留，你只添加阅读导览和确实有帮助的表达。
只使用以下本期材料，不得外查、补写事实或编造数字。返回JSON对象，结构如下：
{
 "highlights":[{"story_id":"...","text":"一句本期重要变化"}],
 "comparisons":[{"story_id":"...","company":"原文机构片段","change":"原文变化片段","impact":"原文影响片段"}],
 "visuals":[{"story_id":"...","kind":"table或bar或line或timeline","title":"图表标题","columns":["列名","列名"],"rows":[["原文片段","原文数值或片段"],["原文片段","原文数值或片段"]],"unit":"图中数值的共同单位","basis":"原文中说明统计口径/测试条件的片段"}],
 "research":[{"story_id":"...","problem":"displayed_text中问题开始的原文片段","result":"displayed_text中结果开始的原文片段","limitation":"displayed_text中局限开始的原文片段，没有则空串"}],
 "market_context":[{"story_id":"财经新闻id","text":"一句与本周市场有关的有据背景或不确定性"}]
}
要求：
1. highlights共3–5条，覆盖不同板块。只整理本期已发生的重要变化，不生成文末观察、后续关注、未来阅读线索或待办清单。
2. comparisons仅AI产业，选3–5个有比较价值的不同公司/产品，company/change/impact必须逐字摘录原文短片段，不得改写。不同条件的benchmark不可横向排名。
3. visuals按新闻实际需要选3–8个，不按配额凑图。政策用调整前/后/生效时间/对象表，未披露字段写“本期材料未披露”；宏观数据用统计期/指标/数值/同比环比口径表；财报/模型用可比数据表；多个事件用日期/事件时间线。
4. 每张表2–4列、2–6行，首列可以是“发布主体”等概括标签；其余单元格必须是原文连续短片段，最长160字，不改写日期、不补连接词。例：原文“同比分别增长7.1%和7.2%”，数值格只填“7.1%”或“7.2%”，口径格填原文“同比”。basis摘录原文一小段统计口径/测试条件，不要改写。禁止混用日期、同比环比、累计单月、指标、币种、测试集和模型版本。
5. 优先检查AI产业、研究栏是否有同一基准的前后代可比得分，在确实合适时选1–2张bar，不能让政策数据表挤掉有用的模型图。只有原文明确提供同一指标、同一单位、同一条件下至少两个可比数值时，才选bar。rows严格两列：原文对象名、纯数值字符串；unit逐字摘取原文单位（例如%），数值不要附中文单位。line只用于至少两个有真实ISO日期的同口径时间观察。数据不足保留表格，不补零、不估算、不把单个孤立数字画图。模型图的basis必须注明测试条件/基准。
6. research覆盖研究栏每条新闻。每个标记摘取displayed_text内对应内容开头连续8–60字，便于在原有正文上加阅读标记，不能重写/缩短正文；未提局限用空串。
7. market_context最多2句，只引用财经新闻已披露事实。明确区分市场背景与已证实驱动，不得把同时发生写成因果，不提供买卖建议。
8. 所有story_id必须来自输入；不要在任何字段生成链接或HTML。只输出JSON。
9. 摘录不得丢失归属和限定：厂商声称、媒体转述、未经独立核验、特定合作方测试等必须在亮点、对比行和图表basis中保留。优先摘录displayed_text中已有的完整限定片段；若短片段无法保留限定，放弃该对比或图表。表格包含不同单位时unit留空，不要把共同单位强加给不适用的行。
""" + wrap_untrusted("current digest facts", json.dumps(source_data, ensure_ascii=False))
    result = await summarizer._summarize_text_content("", prompt, summarizer.settings.light_model,
                                                     title="Weekly reading guide", timeout=180)
    try:
        match = re.search(r"\{.*\}", result, re.DOTALL)
        data = json.loads(match.group(0) if match else result)
    except (ValueError, TypeError):
        print("Reading guide unavailable; keeping original news and source-linked navigation.")
        data = {}
    return validate_guide(data, stories)
