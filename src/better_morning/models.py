"""Shared data models used across the digest pipeline."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, HttpUrl


class Article(BaseModel):
    id: str  # Unique identifier, e.g., link
    title: str
    link: HttpUrl
    source_url: Optional[HttpUrl] = None
    feed_name: Optional[str] = None
    published_date: datetime
    published_date_is_known: bool = True
    summary: Optional[str] = None
    content: Optional[str] = None  # For text-based content
    raw_content: Optional[bytes] = None  # For binary content like PDFs
    content_type: Optional[str] = None  # E.g., 'application/pdf'
    follow_article_links: Optional[bool] = (
        None  # Per-article link following setting from source
    )
    filter_query: Optional[str] = None
    filter_model: Optional[str] = None
    credibility_tier: Optional[int] = None
    readership_tier: Optional[int] = None
