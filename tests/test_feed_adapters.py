import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import requests

from better_morning.sources.feed_adapters import fetch_discovery_feed
from better_morning.sources.rss_fetcher import RSSFetcher


@pytest.mark.parametrize("feed_type,payload,expected_title,expected_link", [
    ("gov_policy", [{"TITLE": "国务院部署稳增长政策", "URL": "https://www.gov.cn/policy.htm", "DOCRELPUBTIME": "2026-11-09"}],
     "国务院部署稳增长政策", "https://www.gov.cn/policy.htm"),
    ("eastmoney", {"code": "1", "data": {"list": [{"title": "A股收评", "url": "https://finance.eastmoney.com/a/1.html", "showTime": "2026-11-09 15:30:00", "summary": "成交额及板块走势"}]}},
     "A股收评", "https://finance.eastmoney.com/a/1.html"),
    ("icbc_announcements", '<script>displayPostingsAndPager(' + json.dumps({"list": [{"title": "临时股东会通知（A股）", "summary": "//v.icbc.com.cn/meeting.pdf", "publishDate": "2026-11-09"}]}) + ')</script>',
     "工商银行：临时股东会通知（A股）", "https://v.icbc.com.cn/meeting.pdf"),
])
def test_discovery_feeds_preserve_source_links_and_publish_dates(monkeypatch, feed_type, payload, expected_title, expected_link):
    response = requests.Response()
    response.status_code = 200
    response._content = (payload if isinstance(payload, str) else json.dumps(payload)).encode()
    monkeypatch.setattr("better_morning.sources.feed_adapters.requests.get", lambda *args, **kwargs: response)

    feed = fetch_discovery_feed("https://example.com/source", feed_type, 15)

    assert feed.entries[0].title == expected_title
    assert feed.entries[0].link == expected_link
    published = RSSFetcher([])._parse_entry_datetime(feed.entries[0])
    expected_date = (
        datetime(2026, 11, 9, 7, 30, tzinfo=timezone.utc)
        if feed_type == "eastmoney"
        else datetime(2026, 11, 8, 16, tzinfo=timezone.utc)
    )
    assert published == expected_date


def test_eastmoney_api_error_is_reported_as_failed_feed(monkeypatch):
    response = MagicMock()
    response.json.return_value = {"code": "0", "message": "unavailable", "data": None}
    monkeypatch.setattr("better_morning.sources.feed_adapters.requests.get", lambda *args, **kwargs: response)

    with pytest.raises(ValueError, match="unavailable"):
        fetch_discovery_feed("https://example.com/source", "eastmoney", 15)
