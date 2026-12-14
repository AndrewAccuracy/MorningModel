"""Locations and UTF-8 writes for generated local digests."""

from datetime import datetime
from pathlib import Path


DIGEST_DIR = Path("outputs/digests")
PREVIEW_DIR = Path("outputs/previews")


def save_digest_files(
    markdown: str, html: str, date: datetime, *, preview: bool = False
) -> tuple[Path, Path]:
    directory = PREVIEW_DIR if preview else DIGEST_DIR
    directory.mkdir(parents=True, exist_ok=True)
    prefix = "dry-run-digest" if preview else "daily-digest"
    stem = f"{prefix}-{date:%Y-%m-%d}"
    markdown_path = directory / f"{stem}.md"
    html_path = directory / f"{stem}.html"
    markdown_path.write_text(markdown, encoding="utf-8")
    html_path.write_text(html, encoding="utf-8")
    return markdown_path, html_path
