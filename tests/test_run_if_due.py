import json
import os
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from scripts.run_if_due import acquire_lock, is_due, load_state, main, parse_datetime, release_lock, save_state


def test_parse_datetime_handles_iso_utc():
    parsed = parse_datetime("2026-04-21T01:02:03+00:00")
    assert parsed == datetime(2026, 4, 21, 1, 2, 3, tzinfo=timezone.utc)


def test_is_due_without_success_timestamp():
    due, reason = is_due({}, datetime(2026, 4, 21, tzinfo=timezone.utc), timedelta(days=5))
    assert due is True
    assert "no previous" in reason


def test_is_due_after_interval_elapsed():
    now = datetime(2026, 4, 21, tzinfo=timezone.utc)
    state = {"last_success_at": "2026-04-15T00:00:00+00:00"}
    due, reason = is_due(state, now, timedelta(days=5))
    assert due is True
    assert "due since" in reason


def test_is_due_exactly_at_interval_boundary():
    now = datetime(2026, 4, 20, tzinfo=timezone.utc)
    state = {"last_success_at": "2026-04-15T00:00:00+00:00"}
    due, reason = is_due(state, now, timedelta(days=5))
    assert due is True
    assert "due since" in reason


def test_is_not_due_before_interval_elapsed():
    now = datetime(2026, 4, 21, tzinfo=timezone.utc)
    state = {"last_success_at": "2026-04-18T00:00:00+00:00"}
    due, reason = is_due(state, now, timedelta(days=5))
    assert due is False
    assert "next due" in reason


def test_failed_scheduled_run_stays_paused_until_forced():
    now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
    state = {"last_success_at": "2026-11-28T00:00:00+00:00",
             "last_finished_at": "2026-12-04T06:00:00+00:00", "last_exit_code": 1}
    due, reason = is_due(state, now, timedelta(days=5))
    assert due is False
    assert "automatic runs paused" in reason
    assert is_due(state, now, timedelta(days=5), force=True)[0] is True
    assert is_due(state, now + timedelta(days=30), timedelta(days=5))[0] is False


def test_successful_forced_run_resumes_scheduler(tmp_path, monkeypatch):
    state_file = tmp_path / "history" / "scheduler_state.json"
    save_state(state_file, {"last_exit_code": 1, "last_success_at": "2026-01-01T00:00:00+00:00"})
    command = MagicMock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr("scripts.run_if_due.subprocess.run", command)
    monkeypatch.setattr(sys, "argv", ["run_if_due.py", "--root", str(tmp_path),
                                   "--force", "--", "./run.sh", "--execute"])
    assert main() == 0
    assert load_state(state_file)["last_exit_code"] == 0
    command.assert_called_once()


def test_state_round_trip(tmp_path):
    path = tmp_path / "history" / "scheduler_state.json"
    state = {"last_success_at": "2026-04-21T00:00:00+00:00"}
    save_state(path, state)
    assert json.loads(path.read_text(encoding="utf-8")) == state
    assert load_state(path) == state


def test_dead_process_lock_is_recovered_immediately(tmp_path, monkeypatch):
    path = tmp_path / "scheduler.lock"
    path.write_text("pid=999999999\n", encoding="utf-8")
    monkeypatch.setattr("scripts.run_if_due.process_is_running", lambda pid: False)

    assert acquire_lock(path, datetime.now(timezone.utc), timedelta(hours=8))
    assert path.read_text(encoding="utf-8").startswith(f"pid={os.getpid()}\n")
    release_lock(path)
    assert not path.exists()


def test_active_process_lock_is_preserved(tmp_path):
    path = tmp_path / "scheduler.lock"
    path.write_text(f"pid={os.getpid()}\n", encoding="utf-8")

    assert not acquire_lock(path, datetime.now(timezone.utc) + timedelta(days=1), timedelta(hours=8))
    assert path.exists()
