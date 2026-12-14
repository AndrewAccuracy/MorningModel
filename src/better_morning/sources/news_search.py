"""Bounded independent news discovery and web lookup, without an extra API key.

Search snippets are leads only. Original pages must be read before publication.
"""

import asyncio
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import feedparser
import requests

from better_morning.editorial.event_models import plain


class NewsSearch:
    def __init__(self, max_results: int = 6):
        self.max_results = max_results

    def _search(self, query: str, news: bool) -> list[dict]:
        endpoint = "https://www.bing.com/news/search" if news else "https://www.bing.com/search"
        params = {"q":query,"format":"rss","mkt":"zh-CN" if re.search(r"[\u4e00-\u9fff]",query) else "en-US"}
        response = requests.get(endpoint, params=params, timeout=15)
        response.raise_for_status()
        if len(response.content) > 2_000_000:
            raise ValueError("Search response exceeded size budget")
        feed = feedparser.parse(response.content)
        if not feed.entries:
            raise ValueError("Search returned no usable results")
        results = []
        for entry in feed.entries[:self.max_results]:
            url = entry.get("link", "")
            parsed = urlparse(url)
            if parsed.hostname and parsed.hostname.endswith("bing.com") and parsed.path == "/news/apiclick.aspx":
                url = parse_qs(parsed.query).get("url", [""])[0]
            parsed = urlparse(url)
            if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
                continue
            published = entry.get("published_parsed") or entry.get("updated_parsed")
            results.append({
                "url": url, "title": plain(entry.get("title", "")),
                "text": plain(entry.get("summary", "")),
                "published_at": datetime(*published[:6], tzinfo=timezone.utc).isoformat() if published else None,
                "channel": "independent_search", "query": query, "read": False,
            })
        return results

    async def search(self, query: str, *, news: bool = True) -> list[dict]:
        return await asyncio.to_thread(self._search, query, news)
