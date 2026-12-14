from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import feedparser
import pytest

from better_morning.config import RSSFeed
from better_morning.sources.rss_fetcher import RSSFetcher


@pytest.mark.parametrize("link", [
    "www.pbc.gov.cn/goutongjiaoliu/113456/113469/2026110516113533346/index.html",
    "https://www.pbc.gov.cn/goutongjiaoliu/113456/2986536/www.pbc.gov.cn/goutongjiaoliu/113456/113469/2026110516113533346/index.html",
    "https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/2026110516113533346/index.html",
])
def test_fetch_articles_resolves_pbc_links_without_duplicating_host(tmp_path, monkeypatch, link):
    monkeypatch.chdir(tmp_path)
    fetcher = RSSFetcher(feeds=[RSSFeed(
        url="https://www.pbc.gov.cn/goutongjiaoliu/113456/2986536/index.html",
        name="中国人民银行",
    )])
    feed = feedparser.FeedParserDict({"entries": [feedparser.FeedParserDict({
        "title": "货币政策更新", "link": link, "summary": "政策信息",
    })]})
    monkeypatch.setattr(fetcher, "_fetch_feed_with_retry", lambda *args: feed)

    articles = fetcher.fetch_articles("China Economy Top 15")

    expected = "https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/2026110516113533346/index.html"
    assert len(articles) == 1
    assert str(articles[0].link) == expected
    assert articles[0].id == expected


def test_parse_time_span():
    fetcher = RSSFetcher(feeds=[])

    assert fetcher._parse_time_span("2d") == timedelta(days=2)
    assert fetcher._parse_time_span("1h") == timedelta(hours=1)
    assert fetcher._parse_time_span("30m") == timedelta(minutes=30)


def test_is_article_too_old_handles_naive_datetime():
    fetcher = RSSFetcher(feeds=[])

    cutoff = datetime(2025, 1, 2, tzinfo=timezone.utc)
    article_date = datetime(2025, 1, 1)

    assert fetcher._is_article_too_old(article_date, cutoff) is True


def test_fetch_feed_retries_retryable_parser_error_with_requests():
    fetcher = RSSFetcher(feeds=[])
    failed_feed = feedparser.FeedParserDict(
        {
            "entries": [],
            "bozo": True,
            "bozo_exception": Exception(
                "[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred"
            ),
        }
    )
    parsed_feed = feedparser.FeedParserDict({"entries": [{"title": "ok"}]})
    response = MagicMock()
    response.status_code = 200
    response.content = b"<rss><channel><item><title>ok</title></item></channel></rss>"
    response.raise_for_status.return_value = None

    with patch(
        "better_morning.sources.rss_fetcher.feedparser.parse",
        side_effect=[failed_feed, parsed_feed],
    ), patch("better_morning.sources.rss_fetcher.requests.get", return_value=response) as get:
        feed = fetcher._fetch_feed_with_retry("https://example.com/feed.xml")

    assert feed.entries == [{"title": "ok"}]
    get.assert_called_once()


def test_fetch_articles_filters_old_undated_entry_by_url_date(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fetcher = RSSFetcher(
        feeds=[
            RSSFeed(
                url="https://www.bis.org/doclist/all_pressrels.rss",
                name="BIS",
            )
        ]
    )
    old_entry = feedparser.FeedParserDict(
        {
            "title": "Old appointment",
            "link": "https://www.bis.org/press/p260416a.htm",
            "summary": "old item",
        }
    )
    recent_entry = feedparser.FeedParserDict(
        {
            "title": "Recent wage tracker",
            "link": "https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.pr260729~4ad7508d8a.en.html",
            "summary": "recent item",
        }
    )
    feed = feedparser.FeedParserDict({"entries": [old_entry, recent_entry]})

    monkeypatch.setattr(fetcher, "_fetch_feed_with_retry", lambda *args, **kwargs: feed)
    monkeypatch.setattr(
        "better_morning.sources.rss_fetcher.datetime",
        MagicMock(
            wraps=datetime,
            now=MagicMock(return_value=datetime(2026, 8, 2, tzinfo=timezone.utc)),
        ),
    )

    articles = fetcher.fetch_articles("Finance Top 10", max_age="7d")

    assert [article.title for article in articles] == ["Recent wage tracker"]
    assert articles[0].published_date == datetime(2026, 7, 29, tzinfo=timezone.utc)


def test_fetch_articles_skips_undated_entry_when_max_age_enabled(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fetcher = RSSFetcher(
        feeds=[RSSFeed(url="https://example.com/feed.xml", name="Example")]
    )
    undated_entry = feedparser.FeedParserDict(
        {
            "title": "No date",
            "link": "https://example.com/no-date",
            "summary": "undated item",
        }
    )
    feed = feedparser.FeedParserDict({"entries": [undated_entry]})

    monkeypatch.setattr(fetcher, "_fetch_feed_with_retry", lambda *args, **kwargs: feed)

    assert fetcher.fetch_articles("Test", max_age="7d") == []


def test_chinese_history_does_not_hide_unrelated_icbc_announcements(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fetcher = RSSFetcher([RSSFeed(url="https://example.com/feed.xml")])
    from better_morning.models import Article
    previous = Article(id="old", title="工商银行召开股东大会", link="https://example.com/old", published_date=datetime.now(timezone.utc))
    monkeypatch.setattr(fetcher, "_load_historical_articles", lambda name: [previous])
    feed = feedparser.FeedParserDict({"entries": [feedparser.FeedParserDict({
        "title": "工商银行调整存款利率", "link": "https://example.com/new", "summary": "新公告",
    }), feedparser.FeedParserDict({
        "title": previous.title, "link": "https://example.com/reprint", "summary": "重复公告",
    })]})
    monkeypatch.setattr(fetcher, "_fetch_feed_with_retry", lambda *args: feed)

    assert [a.title for a in fetcher.fetch_articles("China Economy Top 15")] == ["工商银行调整存款利率"]


def test_title_filter_keeps_chinese_market_news_before_feed_limit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fetcher = RSSFetcher([RSSFeed(
        url="https://example.com/feed.xml", include_title_pattern="A股|ETF", max_articles=1,
    )])
    feed = feedparser.FeedParserDict({"entries": [feedparser.FeedParserDict({
        "title": title, "link": f"https://example.com/{index}", "summary": title,
    }) for index, title in enumerate(["美国通胀新闻", "A股三大指数收涨", "ETF资金流入"])]})
    monkeypatch.setattr(fetcher, "_fetch_feed_with_retry", lambda *args: feed)

    assert [a.title for a in fetcher.fetch_articles("China Economy Top 15")] == ["A股三大指数收涨"]
