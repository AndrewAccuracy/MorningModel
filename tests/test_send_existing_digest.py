from pathlib import Path

import pytest

from scripts.send_existing_digest import find_latest_digest


def test_latest_digest_finds_new_and_legacy_outputs(tmp_path):
    legacy = tmp_path / "daily-digest-2026-01-01.md"
    legacy.write_text("legacy")
    assert find_latest_digest(tmp_path) == legacy
    directory = tmp_path / "outputs/digests"
    directory.mkdir(parents=True)
    current = directory / legacy.name
    current.write_text("current")
    assert find_latest_digest(tmp_path) == current
    later_legacy = tmp_path / "daily-digest-2026-01-02.md"
    later_legacy.write_text("later")
    assert find_latest_digest(tmp_path) == later_legacy


def test_latest_digest_reports_missing_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        find_latest_digest(tmp_path)
