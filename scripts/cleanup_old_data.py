#!/usr/bin/env python3
"""Bound generated data while preserving feedback, scheduler state and source files."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any


GENERATED_SUFFIXES = {
    ".md", ".html", ".json", ".log", ".png", ".jpg", ".svg", ".txt", ".csv",
}
DIGEST_PATTERNS = (
    "daily-digest-*.md", "daily-digest-*.html",
    "dry-run-digest-*.md", "dry-run-digest-*.html",
    "feedback-buttons-preview.html",
)
LOG_NAMES = ("run.log", "run.err.log", "run-preview.log")
LOG_TAIL_BYTES = 512 * 1024


def parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def is_local_file(path: Path, root: Path) -> bool:
    """Never follow a symlink, including one used as a parent directory."""
    relative = path.relative_to(root)
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            return False
    return path.is_file()


def prune_json_list(path: Path, cutoff: datetime, *, dry_run: bool = False) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return 0
    if not isinstance(data, list):
        return 0
    kept = []
    for item in data:
        item_date = None
        if isinstance(item, dict):
            item_date = parse_datetime(item.get("published_date") or item.get("date"))
        if item_date is None or item_date >= cutoff:
            kept.append(item)
    removed = len(data) - len(kept)
    if removed and not dry_run:
        # Use a unique sibling file for atomic replacement without following links.
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            try:
                json.dump(kept, handle, ensure_ascii=False, indent=2)
                handle.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
    return removed


def delete_old_files(
    root: Path, cutoff: datetime, *, temp_cutoff: datetime | None = None, tiered=False, dry_run: bool = False
) -> tuple[int, int]:
    candidates: dict[Path, datetime] = {}
    for directory in (root, root / "outputs/digests", root / "outputs/previews"):
        for pattern in DIGEST_PATTERNS:
            if not tiered or pattern.startswith("dry-run") or pattern == "feedback-buttons-preview.html":
                candidates.update((path, cutoff) for path in directory.glob(pattern))
    editorial_dir = root / "outputs/editorial"
    if not tiered and not editorial_dir.is_symlink():
        for name in ("audit.json", "report.md", "preview.md", "preview.html", "evaluation.json"):
            candidates.update((path, cutoff) for path in editorial_dir.glob(f"*/{name}"))
    # Legacy tmp subfolders can contain source documents from other work.
    # Only its top-level artifacts and the dedicated generated/ subtree expire.
    for name, recursive in (("tmp", False), ("tmp/generated", True), ("debug", True)):
        if tiered and name == "tmp":
            continue
        directory = root / name
        if directory.is_symlink():
            continue
        for path in directory.rglob("*") if recursive else directory.glob("*"):
            if path.suffix.lower() in GENERATED_SUFFIXES:
                candidates[path] = temp_cutoff or cutoff
    removed = reclaimed = 0
    for path, expires in sorted(candidates.items()):
        try:
            if not is_local_file(path, root):
                continue
            stat = path.stat()
            if stat.st_mtime >= expires.timestamp():
                continue
            if dry_run:
                print(f"Would delete: {path.relative_to(root)} ({stat.st_size} bytes)")
            else:
                path.unlink()
            removed += 1
            reclaimed += stat.st_size
        except OSError as error:
            print(f"Cleanup skipped {path}: {error}")
    return removed, reclaimed


def truncate_large_logs(root: Path, max_bytes: int, *, dry_run: bool = False) -> int:
    truncated = 0
    for name in LOG_NAMES:
        path = root / name
        try:
            if not is_local_file(path, root) or path.stat().st_size <= max_bytes:
                continue
            if dry_run:
                print(f"Would trim log: {name}")
            else:
                # Rewrite the same inode so launchd's open log descriptor stays valid.
                with path.open("r+b") as handle:
                    handle.seek(-min(LOG_TAIL_BYTES, max_bytes), 2)
                    tail = handle.read().split(b"\n", 1)[-1]
                    handle.seek(0)
                    handle.write(tail)
                    handle.truncate()
            truncated += 1
        except OSError as error:
            print(f"Cleanup skipped {path}: {error}")
    return truncated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--days", type=int, default=90,
        help="Retention for digest files and dated history records (default: 90).",
    )
    parser.add_argument(
        "--temp-days", type=int, default=30,
        help="Retention for generated tmp/debug files (default: 30).",
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--dry-run", action="store_true",
        help="List planned changes without writing or deleting anything.",
    )
    parser.add_argument("--tiered", action="store_true")
    args = parser.parse_args(argv)
    if args.days < 1 or args.temp_days < 1:
        parser.error("retention days must be positive")
    root = args.root.resolve()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=args.days)
    removed_records = 0
    # Only dated article and digest lists expire; preferences and state remain.
    history_dir = root / "history"
    history_files = {history_dir / "digest_history.json", *history_dir.glob("*_articles.json")}
    if args.tiered:
        import sys
        from zoneinfo import ZoneInfo
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
        from scripts.retention import maintain
        maintain(root, now.astimezone(ZoneInfo("Asia/Shanghai")), args.dry_run)
        history_files.discard(history_dir / "digest_history.json")
    for path in sorted(history_files):
        try:
            if not is_local_file(path, root):
                continue
            removed = prune_json_list(path, cutoff, dry_run=args.dry_run)
            removed_records += removed
            if removed and args.dry_run:
                print(f"Would prune: {path.relative_to(root)} ({removed} dated records)")
        except OSError as error:
            print(f"Cleanup skipped {path}: {error}")
    removed_files, reclaimed = delete_old_files(
        root, cutoff, tiered=args.tiered, temp_cutoff=now - timedelta(days=args.temp_days), dry_run=args.dry_run
    )
    truncated_logs = truncate_large_logs(root, 5 * 1024 * 1024, dry_run=args.dry_run)
    mode = "Cleanup preview" if args.dry_run else "Cleanup complete"
    print(
        f"{mode}: {removed_records} history records, {removed_files} expired files "
        f"({reclaimed / 1024 / 1024:.2f} MiB), {truncated_logs} oversized logs."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
