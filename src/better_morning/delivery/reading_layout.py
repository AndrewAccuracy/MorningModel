"""Email and Markdown views for validated reading guides and article visuals."""

import base64
from html import escape

import markdown2
from bs4 import BeautifulSoup, NavigableString

from better_morning.editorial.reading_guide import ReadingGuide


def image_html(png: bytes, title: str) -> str:
    encoded = base64.b64encode(png).decode("ascii")
    return (f'<img src="data:image/png;base64,{encoded}" alt="{escape(title, quote=True)}" '
            'width="616" style="display:block;width:100%;max-width:616px;height:auto;margin:14px 0;">')


def _reference(guide: ReadingGuide, key: str) -> str:
    story = guide.stories[key]
    return f'<a href="#{story.id}">{escape(story.collection)} · {story.number}</a>'


def highlights_html(guide: ReadingGuide | None) -> str:
    if not guide or not guide.highlights:
        return ""
    rows = "".join(f'<li>{escape(item["text"])} <span class="reading-ref">'
                   f'{_reference(guide, item["story_id"])}</span></li>' for item in guide.highlights)
    return f'<div class="reading-guide"><h2>本期重要变化</h2><ul>{rows}</ul></div>'


def comparisons_html(guide: ReadingGuide | None, collection: str) -> str:
    if not guide:
        return ""
    rows = [item for item in guide.comparisons if guide.stories[item["story_id"]].collection == collection]
    if len(rows) < 2:
        return ""
    body = "".join(f'<tr><td><a href="#{item["story_id"]}">{escape(item["company"])}</a></td>'
                   + ''.join(f'<td>{escape(item[key])}</td>' for key in ("change", "impact"))
                   + '</tr>' for item in rows)
    return ('<div class="company-comparison"><h4>产业变化对照</h4><table><thead><tr>'
            '<th>机构 / 产品</th><th>新变化</th><th>影响</th>'
            f'</tr></thead><tbody>{body}</tbody></table></div>')


def visual_html(visual: dict, guide: ReadingGuide) -> str:
    story = guide.stories[visual["story_id"]]
    has_chart = bool(visual.get("chart_png"))
    columns = (["图中序号"] if has_chart else []) + visual["columns"]
    head = ''.join(f'<th>{escape(column)}</th>' for column in columns)
    rows = []
    for index, row in enumerate(visual["rows"], 1):
        cells = ([str(index)] if has_chart else []) + row
        rows.append('<tr>' + ''.join(f'<td>{escape(cell)}</td>' for cell in cells) + '</tr>')
    chart = image_html(visual["chart_png"], visual["title"]) if has_chart else ""
    unit = f'；图中数值单位：{escape(visual["unit"])}' if has_chart else ""
    return (f'<div class="article-visual"><h5>{escape(visual["title"])}</h5>{chart}'
            f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'
            f'<p class="visual-source">口径 / 条件：{escape(visual["basis"])}{unit}。'
            f' <a href="{escape(story.url, quote=True)}">数据原文</a></p></div>')


def enrich_news_html(content_html: str, collection: str, guide: ReadingGuide | None) -> str:
    if not guide:
        return content_html
    soup = BeautifulSoup(content_html, "html.parser")
    roots = soup.find_all("ol", recursive=False)
    items = [item for root in roots for item in root.find_all("li", recursive=False)]
    by_number = {story.number: story for story in guide.stories.values() if story.collection == collection}
    labels = {"problem": "研究问题", "result": "主要结果", "limitation": "局限"}
    for number, item in enumerate(items, 1):
        story = by_number.get(number)
        if not story:
            continue
        item["id"] = story.id
        markers = next((entry for entry in guide.research if entry["story_id"] == story.id), None)
        if markers and not any(label in item.get_text() for label in ("研究问题：", "主要结果：")):
            for name, label in labels.items():
                quote = markers.get(name)
                if not quote:
                    continue
                for node in list(item.find_all(string=True)):
                    if node.find_parent(["a", "strong", "details"]) or quote not in str(node):
                        continue
                    before, _, after = str(node).partition(quote)
                    marker = soup.new_tag("span", attrs={"class": "research-label"})
                    marker.string = label
                    node.replace_with(NavigableString(before), marker, NavigableString(quote + after))
                    break
            if not markers.get("limitation"):
                note = soup.new_tag("p", attrs={"class": "research-caveat"})
                note.string = "局限：本期摘要未明确说明，仍需结合原文核实适用范围与验证条件。"
                item.append(note)
        for visual in guide.visuals:
            if visual["story_id"] == story.id:
                item.append(BeautifulSoup(visual_html(visual, guide), "html.parser"))
    return str(soup)


def market_html(review, guide: ReadingGuide | None, collection: str) -> str:
    soup = BeautifulSoup(markdown2.markdown(review.market_markdown, extras=["tables"]), "html.parser")
    explanation = next((p for p in soup.find_all("p") if "走势解读" in p.get_text()), None)
    target = explanation or soup.find("table")
    if review.chart_png:
        chart = BeautifulSoup(image_html(review.chart_png, "纳斯达克综合指数一周每日收盘曲线"), "html.parser")
        if target:
            target.insert_before(chart)
        else:
            soup.append(chart)
    context = [] if not guide else [item for item in guide.market_context
                                   if guide.stories[item["story_id"]].collection == collection]
    for item in reversed(context):
        story = guide.stories[item["story_id"]]
        paragraph = BeautifulSoup(f'<p>市场背景：{escape(item["text"])} '
                                  f'<a href="{escape(story.url, quote=True)}">报道依据</a></p>', "html.parser")
        if explanation:
            explanation.insert_after(paragraph)
        elif soup.find("table"):
            soup.find("table").insert_before(paragraph)
        else:
            soup.append(paragraph)
    return f'<div class="weekly-review">{soup}</div>'


def _cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def table_markdown(visual: dict) -> str:
    lines = [f'**{visual["title"]}**', '', '| ' + ' | '.join(map(_cell, visual["columns"])) + ' |',
             '| ' + ' | '.join('---' for _ in visual["columns"]) + ' |']
    lines.extend('| ' + ' | '.join(map(_cell, row)) + ' |' for row in visual["rows"])
    lines.append(f'\n口径 / 条件：{visual["basis"]}')
    return '\n'.join(lines)


def guide_markdown(guide: ReadingGuide | None) -> str:
    if not guide or not guide.highlights:
        return ""
    lines = ['## 本期重要变化', '']
    for entry in guide.highlights:
        story = guide.stories[entry["story_id"]]
        lines.append(f'- {entry["text"]}（[{story.collection} · {story.number}]({story.url})）')
    return '\n\n'.join(lines)


def section_markdown(summary: str, collection: str, guide: ReadingGuide | None) -> str:
    if not guide:
        return summary
    # Indented continuations keep each visual in its original numbered news item.
    import re
    pieces = re.split(r'(?m)^(\d+\.[ \t]+)', summary)
    for position in range(1, len(pieces), 2):
        number = int(pieces[position].split('.')[0])
        story = next((s for s in guide.stories.values() if s.collection == collection and s.number == number), None)
        if not story:
            continue
        markers = next((entry for entry in guide.research if entry['story_id'] == story.id), None)
        if markers and '研究问题：' not in pieces[position + 1]:
            for name, label in [('problem', '研究问题'), ('result', '主要结果'), ('limitation', '局限')]:
                quote = markers.get(name)
                if quote and quote in pieces[position + 1]:
                    pieces[position + 1] = pieces[position + 1].replace(quote, f'\n\n    **{label}**\n    {quote}', 1)
            if not markers.get('limitation'):
                pieces[position + 1] = pieces[position + 1].rstrip() + '\n\n    局限：本期摘要未明确说明，仍需结合原文核实适用范围与验证条件。\n\n'
        for visual in guide.visuals:
            if visual['story_id'] == story.id:
                table = table_markdown(visual)
                pieces[position + 1] = pieces[position + 1].rstrip() + '\n\n' + '\n'.join('    ' + line for line in table.splitlines()) + '\n\n'
    result = ''.join(pieces)
    comparisons = [entry for entry in guide.comparisons if guide.stories[entry['story_id']].collection == collection]
    if len(comparisons) >= 2:
        table = {'title': '产业变化对照', 'columns': ['机构 / 产品', '新变化', '影响'],
                 'rows': [[entry[key] for key in ('company', 'change', 'impact')] for entry in comparisons],
                 'basis': '下列本期报道，保留原文片段；不同条件的测试结果不作横向排名。'}
        result = table_markdown(table) + '\n\n' + result
    return result
