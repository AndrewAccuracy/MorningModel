"""Read public policy, market-news and company-announcement lists as feed entries."""

from datetime import datetime, timezone
import json
import re
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import UnicodeDammit
import feedparser
import requests


def fetch_discovery_feed(url: str, feed_type: str, timeout: int) -> feedparser.FeedParserDict:
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
    response.raise_for_status()
    if feed_type == "gov_policy":
        records = response.json()
        fields = ("TITLE", "URL", "DOCRELPUBTIME")
    elif feed_type == "eastmoney":
        payload = response.json()
        if str(payload.get("code")) != "1" or not isinstance(payload.get("data"), dict):
            raise ValueError(f"Market news API failed: {payload.get('message', 'invalid response')}")
        records = payload["data"]["list"]
        fields = ("title", "url", "showTime")
    elif feed_type == "icbc_announcements":
        html = UnicodeDammit(response.content, is_html=True).unicode_markup or ""
        match = re.search(r"displayPostingsAndPager\(\s*(\{)", html)
        if not match:
            raise ValueError("ICBC announcement list was not found")
        payload, _ = json.JSONDecoder().raw_decode(html[match.start(1):])
        records = payload["list"]
        fields = ("title", "summary", "publishDate")
    else:
        raise ValueError(f"Unsupported feed type: {feed_type}")

    entries = []
    title_key, link_key, date_key = fields
    for record in records:
        title = record[title_key]
        if feed_type == "icbc_announcements":
            title = f"工商银行：{title}"
        published = datetime.fromisoformat(record[date_key])
        if published.tzinfo is None:
            published = published.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
        entries.append(feedparser.FeedParserDict({
            "title": title,
            "link": urljoin(url, record[link_key]),
            "summary": record.get("summary", "") if feed_type == "eastmoney" else title,
            "published_parsed": published.astimezone(timezone.utc).timetuple(),
        }))
    return feedparser.FeedParserDict({"entries": entries, "status": response.status_code, "bozo": False})
