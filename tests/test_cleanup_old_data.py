import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts.cleanup_old_data import main, truncate_large_logs


def old_file(root: Path, name: str, content: str = "old data") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    timestamp = (datetime.now(timezone.utc) - timedelta(days=120)).timestamp()
    os.utime(path, (timestamp, timestamp))
    return path


def test_preview_does_not_modify_files_or_history(tmp_path, capsys):
    artifact = old_file(tmp_path, "outputs/digests/daily-digest-2020-01-01.html")
    history = old_file(tmp_path, "history/Test_articles.json", '[{"date": "2020-01-01"}]')
    before = {path: path.read_bytes() for path in (artifact, history)}
    assert main(["--root", str(tmp_path), "--dry-run"]) == 0
    assert all(path.read_bytes() == content for path, content in before.items())
    assert "Would delete" in capsys.readouterr().out


def test_cleanup_expires_artifacts_but_preserves_code_state_and_unknown_subfolders(tmp_path):
    expired = [old_file(tmp_path, name) for name in (
        "daily-digest-2020-01-01.md", "daily-digest-2020-01-01.html",
        "outputs/previews/dry-run-digest-2020-01-01.html",
        "outputs/digests/daily-digest-2020-01-01.md",
        "tmp/old-preview.png", "tmp/generated/render/page.txt", "debug/old.log",
    )]
    protected = [old_file(tmp_path, name) for name in (
        "tmp/build-preview.py", "tmp/notes.pdf", "tmp/pdfs/contest/page.png",
        "config.toml", "history/feedback_memory.json", "history/search_memory.json",
        "history/scheduler_state.json", "history/Test_digest_history.json",
        "history/custom_records.json", "outputs/digests/handwritten-notes.md",
    )]
    fresh = tmp_path / "outputs/digests/daily-digest-2099-01-01.html"
    fresh.write_text("recent")
    main(["--root", str(tmp_path)])
    assert not any(path.exists() for path in expired)
    assert all(path.exists() for path in protected)
    assert fresh.exists()


def test_cleanup_preserves_unparseable_history_records(tmp_path):
    records = [{"date": "2020-01-01"}, {"date": "2099-01-01"}, {"date": "bad"}, "legacy"]
    history = old_file(tmp_path, "history/digest_history.json", json.dumps(records))
    broken = old_file(tmp_path, "history/Broken_articles.json", "not JSON")
    main(["--root", str(tmp_path)])
    assert json.loads(history.read_text()) == records[1:]
    assert broken.read_text() == "not JSON"


def test_cleanup_uses_separate_temp_retention(tmp_path):
    digest = old_file(tmp_path, "outputs/digests/daily-digest-2020-01-01.md")
    temp = old_file(tmp_path, "tmp/preview.html")
    timestamp = (datetime.now(timezone.utc) - timedelta(days=45)).timestamp()
    for path in (digest, temp):
        os.utime(path, (timestamp, timestamp))
    main(["--root", str(tmp_path), "--days", "90", "--temp-days", "30"])
    assert digest.exists()
    assert not temp.exists()


def test_cleanup_does_not_follow_symlinks(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    external = tmp_path / "external"
    target = old_file(external, "daily-digest-2020-01-01.html")
    nested_target = old_file(external, "digests/daily-digest-2020-01-01.html")
    (root / target.name).symlink_to(target)
    (root / "outputs").symlink_to(external, target_is_directory=True)
    (root / "tmp").symlink_to(external, target_is_directory=True)
    (root / "history").symlink_to(external, target_is_directory=True)
    state = old_file(external, "Test_articles.json", '[{"date":"2020-01-01"}]')
    main(["--root", str(root)])
    assert target.exists()
    assert nested_target.exists()
    assert json.loads(state.read_text()) == [{"date": "2020-01-01"}]
    assert (root / target.name).is_symlink()


def test_large_logs_keep_recent_tail_and_preview_is_read_only(tmp_path):
    path = tmp_path / "run-preview.log"
    path.write_bytes(b"old line\n" * 200 + b"recent useful error\n")
    original = path.read_bytes()
    assert truncate_large_logs(tmp_path, 100, dry_run=True) == 1
    assert path.read_bytes() == original
    assert truncate_large_logs(tmp_path, 100) == 1
    assert path.stat().st_size <= 100
    assert path.read_bytes().endswith(b"recent useful error\n")


@pytest.mark.parametrize("argument", ["--days", "--temp-days"])
def test_cleanup_rejects_nonpositive_retention(tmp_path, argument):
    with pytest.raises(SystemExit, match="2"):
        main(["--root", str(tmp_path), argument, "0"])
