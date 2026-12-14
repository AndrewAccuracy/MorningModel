from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

from better_morning.editorial.finance_weekly import completed_week, market_review, wsj_candidates, wsj_review


@pytest.mark.parametrize(("timestamp", "start"), [
    ("2026-11-16T07:00:00+08:00", "2026-11-09"),  # Monday in China, Sunday in NY
    ("2026-11-13T15:59:00-05:00", "2026-11-02"),
    ("2026-11-13T16:00:00-05:00", "2026-11-09"),
    ("2026-11-18T12:00:00-05:00", "2026-11-09"),
    ("2026-03-09T07:00:00+08:00", "2026-03-02"),  # daylight saving switch
])
def test_completed_week_uses_new_york_close(timestamp, start):
    beginning, ending = completed_week(datetime.fromisoformat(timestamp))
    assert beginning.isoformat() == start
    assert (ending - beginning).days == 7


def test_market_review_uses_previous_week_close_and_skips_nontrading_data():
    text = """observation_date,NASDAQCOM
2026-11-06,100
2026-11-09,110
2026-11-10,105
2026-11-11,.
2026-11-12,108
2026-11-13,120
2026-11-14,500
2026-11-16,300
"""
    markdown, png = market_review(text, date(2026, 11, 9), date(2026, 11, 16))
    assert "全周较前周最后交易日（2026-11-06）**+20.00 点 / +20.00%**" in markdown
    assert "| 2026-11-09 | 110.00 | +10.00% |" in markdown
    assert "收盘低点 105.00（2026-11-10）" in markdown
    assert "500" not in markdown
    assert "300" not in markdown
    assert "| 2026-11-11" not in markdown
    assert png.startswith(b"\x89PNG\r\n\x1a\n")


def test_market_review_does_not_invent_missing_week_or_baseline():
    start, end = date(2026, 11, 9), date(2026, 11, 16)
    markdown, png = market_review("DATE,NASDAQCOM\n2026-11-06,100", start, end)
    assert "暂未取得" in markdown
    assert png is None
    markdown, _ = market_review("DATE,NASDAQCOM\n2026-11-09,110", start, end)
    assert "缺少前周收盘基准" in markdown
    assert "+0.00%" not in markdown
    assert "尚未更新" in markdown


def feed(entries):
    return '<rss version="2.0"><channel><title>WSJ</title>' + "".join(
        f"<item><title>{title}</title><link>{link}</link><pubDate>{published}</pubDate>"
        f"<description>{summary}</description></item>"
        for title, link, published, summary in entries
    ) + "</channel></rss>"


def test_wsj_candidates_enforce_week_source_and_deduplicate_tracking_links():
    rss = feed([
        ("Rates", "https://www.wsj.com/economy/rates?mod=rss", "Mon, 09 Nov 2026 05:00:00 GMT", "Rates moved."),
        ("Rates", "https://www.wsj.com/economy/rates?mod=home", "Mon, 09 Nov 2026 05:00:00 GMT", "Rates moved on new inflation data."),
        ("Too old", "https://www.wsj.com/old", "Mon, 09 Nov 2026 04:59:59 GMT", "Old."),
        ("Next week", "https://www.wsj.com/next", "Mon, 16 Nov 2026 05:00:00 GMT", "Next."),
        ("Other source", "https://example.com/other", "Tue, 10 Nov 2026 15:00:00 GMT", "Other."),
        ("No date", "https://www.wsj.com/no-date", "bad date", "Missing."),
    ])
    candidates = wsj_candidates([rss], date(2026, 11, 9), date(2026, 11, 16),
                                datetime(2026, 11, 16, 7, tzinfo=ZoneInfo("Asia/Shanghai")))
    assert candidates == [{"title": "Rates", "link": "https://www.wsj.com/economy/rates",
                           "date": "2026-11-09", "snippet": "Rates moved on new inflation data."}]


@pytest.mark.asyncio
async def test_wsj_review_keeps_only_real_unique_links_and_one_sentence():
    summarizer = SimpleNamespace(
        settings=SimpleNamespace(light_model="test-model"),
        _summarize_text_content=AsyncMock(return_value='''{"articles":[
            {"id":1,"summary":"收益率升至4.5%。这是第二句。"},
            {"id":1,"summary":"重复。"},
            {"id":99,"summary":"不存在。"},
            {"id":true,"summary":"无效编号。"}
        ]}'''),
    )
    candidates = [{"title": "Rates", "link": "https://www.wsj.com/economy/rates", "date": "2026-11-12", "snippet": "Yield 4.5%."}]
    result = await wsj_review(candidates, summarizer, date(2026, 11, 9), date(2026, 11, 16))
    assert result.count("https://www.wsj.com/economy/rates") == 1
    assert "收益率升至4.5%。" in result
    assert "第二句" not in result
    assert "不存在" not in result
    assert "可能需要订阅" in result


@pytest.mark.asyncio
async def test_wsj_unavailable_does_not_call_model_or_invent_reading():
    summarizer = SimpleNamespace(_summarize_text_content=AsyncMock())
    result = await wsj_review([], summarizer, date(2026, 11, 9), date(2026, 11, 16))
    assert "未取得" in result
    summarizer._summarize_text_content.assert_not_called()


@pytest.mark.asyncio
async def test_weekly_review_source_failures_preserve_both_status_blocks(monkeypatch):
    import better_morning.editorial.finance_weekly as weekly

    def unavailable(*args, **kwargs):
        raise TimeoutError()

    monkeypatch.setattr(weekly, "_get_text", unavailable)
    summarizer = SimpleNamespace(_summarize_text_content=AsyncMock())
    review = await weekly.build_finance_weekly_review(summarizer, datetime(2026, 11, 16, tzinfo=timezone.utc))
    assert "纳斯达克综合指数" in review.markdown
    assert "华尔街日报" in review.markdown
    assert review.chart_png is None
