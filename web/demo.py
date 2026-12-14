"""Serve a fictional Folio edition on loopback without opening the real archive."""
import json
from datetime import date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

OUT = Path(__file__).resolve().parent / "out"
STORIES = [
    ("AI 产业", "【演示刊】离线翻译上线，旧手机也能跑得动吗？",
     "示例团队开放了端侧翻译模型的下载。发布说明只给出安装包大小，尚未列出运行时内存和持续翻译的耗电量。"),
    ("研究与安全", "同一段译文，两种评测结果",
     "研究小组将测试拆成短句和连续对话。短句响应很快，连续对话却出现术语不一致，团队准备公开测试用例。"),
    ("中国经济", "从订单到交付，工厂在等什么",
     "样本工厂的订单增加，出货量暂时没有同步变化。下一期将对照零部件到货记录，区分备货与实际交付。"),
    ("全球金融", "五个收盘点，怎样读一周行情",
     "示意曲线先回落、后反弹。比较周内最高与最低收盘，可以看出仅看首尾两天会忽略哪些波动。"),
    ("AI 产业", "试用者开始记录一小时的真实耗电",
     "首批试用记录给出了设备型号和电量变化。屏幕亮度和网络条件还未统一，暂时无法比较不同设备的能效。"),
]


def sample():
    days = [str(date(2026, 12, 7) + timedelta(days=i)) for i in range(5)]
    stories = [dict(topic=t, title=h, body=b, day=d, links=[["演示来源", f"https://example.org/{i}"]])
               for i, (d, (t, h, b)) in enumerate(zip(days, STORIES))]
    issues = [dict(day=s["day"], week="2026-W50", items=[s],
                   intro=["Folio 演示刊 · 以下内容与行情均为虚构。", s["body"]])
              for s in reversed(stories)]
    chart = list(zip(days, [18220, 18110, 17950, 18180, 18340]))
    sources = [dict(day=s["day"], title=s["title"], url=s["links"][0][1])
               for s in (stories[0], stories[-1])]
    feature = dict(title="离线翻译的成本，藏在下载之后", sources=sources,
                   body="安装包占用的是存储空间。真正开始对话时，模型还要占用运行内存，持续推理也会消耗电量。\n要判断旧手机能否胜任，下一步需要在相同亮度、相同语料下，比较一小时的耗电量与翻译延迟。")
    prior = dict(day="2026-11-30", title="演示团队公布下载体积", url="https://example.org/nov")
    tracking = dict(title="旧手机能否连续翻译一小时？", sources=[prior, sources[-1]],
                    before="团队只给出了下载体积，尚无设备测试。",
                    after="试用者公布了耗电记录，设备之间的测试条件仍有差异。")
    watch = dict(title="下一轮测试能否复现？", body="关注测试语料、设备型号与屏幕亮度是否同时公开。", sources=sources)
    reading = dict(five=stories, features=[feature], watch=[watch])
    weekly = dict(days=days, items=stories, chart=chart, reading=reading)
    monthly = dict(days=days, items=stories, chart=chart, weeks=["2026-W50"], partial=True,
                   end=days[-1], sourceCount=len(stories), reading=dict(reading, tracking=[tracking]))
    return {"/api/issues": issues, "/api/archive": dict(
        weekly={"2026-W50": weekly}, monthly={"2026-12": monthly}, yearly={})}


class Demo(SimpleHTTPRequestHandler):
    responses = sample()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(OUT), **kwargs)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in self.responses:
            return super().do_GET()
        body = json.dumps(self.responses[path], ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    if not (OUT / "index.html").exists():
        raise SystemExit("Build the reader first with sh web/build.sh")
    with ThreadingHTTPServer(("127.0.0.1", 8081), Demo) as server:
        print("Folio demo · http://127.0.0.1:8081/?week=2026-W50", flush=True)
        server.serve_forever()
