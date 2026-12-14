"""Optional compact edition for the Mac hosting the reader."""
from html import escape
from pathlib import Path
import re
from urllib.request import ProxyHandler, build_opener


def reader_email(markdown, full_html, day):
    settings = Path("history/reader-url.txt")
    if not settings.is_file():
        return full_html
    base = settings.read_text().strip()
    if not re.fullmatch(r"http://100\.\d+\.\d+\.\d+:8080", base):
        return full_html
    highlights = [escape(line[2:].split("（[")[0]) for line in
                  markdown.partition("## 本期重要变化")[2].split("## ")[0].splitlines()
                  if line.startswith("- ")][:5]
    try:
        with build_opener(ProxyHandler({})).open(base + "/api/issues", timeout=3) as response:
            import json
            issue = next((x for x in json.load(response)
                          if x["day"] == day.strftime("%Y-%m-%d")), None)
            if not issue or not issue["items"]:
                return full_html
    except (OSError, ValueError, KeyError, TypeError):
        return full_html
    items = issue["items"]
    if not highlights:
        highlights = [escape(i["body"].partition("。")[0]) for i in items[:3]]
    blocks = ['<div style="max-width:640px;margin:auto;color:#163342;font:16px/1.75 sans-serif">',
              f'<strong>MorningModel　·　{day:%Y-%m-%d}</strong>',
              '<h1 style="color:#ae431e">早安晨报</h1>',
              f'<div style="padding:18px;background:#f7efe4;font-size:21px"><b>{highlights[0]}</b></div>']
    blocks.extend(f"<p>{text}</p>" for text in highlights[1:3])
    blocks.append("<h2>栏目快讯</h2>")
    for topic in dict.fromkeys(i["topic"] for i in items):
        first = next(i for i in items if i["topic"] == topic)
        blocks.append(f'<p><b style="color:#ae431e">{escape(topic)}</b>　'
                      f'{escape(first["body"].partition("。")[0])}。</p>')
    blocks.append(f'<a href="{base}/?date={day:%Y-%m-%d}">阅读全部 {len(items)} 条新闻（需连接 Tailscale） ↗</a></div>')
    return "".join(blocks)
