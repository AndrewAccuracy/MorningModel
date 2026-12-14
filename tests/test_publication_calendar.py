import json
import sys
from datetime import date, datetime, timezone
from types import SimpleNamespace

from scripts import publish_week, run_if_due


def test_shanghai_calendar_does_not_drift_after_slow_run(tmp_path, monkeypatch):
    # Previous issue finished at 07:30 Shanghai. Next issue begins at 06:00.
    state = tmp_path / "history/scheduler_state.json"
    state.parent.mkdir()
    state.write_text(json.dumps({"last_success_at":"2026-12-12T23:30:00+00:00"}))
    monkeypatch.setattr(sys, "argv", ["scheduler", "--root", str(tmp_path), "--calendar-day", "--", "fake"])
    monkeypatch.setattr(run_if_due, "utc_now", lambda: datetime(2026,12,13,22,tzinfo=timezone.utc))
    calls = []
    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(run_if_due.subprocess, "run", run)
    assert run_if_due.main() == run_if_due.main() == 0
    assert calls == [["fake"]]


def test_week_boundary_and_duplicate_delivery(tmp_path, monkeypatch):
    monkeypatch.setattr(publish_week,"ROOT",tmp_path)
    class Sunday(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2027,1,3,20,tzinfo=tz)
    monkeypatch.setattr(publish_week,"datetime",Sunday)
    monkeypatch.setattr(sys,"argv",["weekly","--send"])
    folder=tmp_path/"outputs/digests"
    folder.mkdir(parents=True)
    for day in ["2026-12-27","2027-01-03","2027-01-04"]:
        (folder/f"daily-digest-{day}.md").write_text(
            f"## AI Top 5\n\n1. **{day}**\n来源：([test](https://example.org))\n新闻。")
    monkeypatch.setattr(publish_week,"load_global_config",
        lambda:SimpleNamespace(output_settings=SimpleNamespace(recipient_email_env="test")))
    monkeypatch.setattr(publish_week,"get_secret",lambda *_:"test@example.org")
    monkeypatch.setattr(publish_week,"_get_text",lambda *_a,**_k:
        "DATE,NASDAQCOM\n2026-12-24,9\n2026-12-28,10\n2026-12-31,11\n2027-01-04,12")
    sent=[]
    def send(self,subject,html,*args,**kwargs):
        sent.append(html)
        return True
    monkeypatch.setattr(publish_week.DocumentGenerator,"send_via_email",send)
    publish_week.main()
    publish_week.main()
    assert len(sent)==1 and sent[0].count("data:image/png;base64,")==1
    report=json.loads((tmp_path/"outputs/weekly/2026-W53.json").read_text())
    assert report["days"]==["2027-01-03"]
    assert report["chart"]==[["2026-12-28",10],["2026-12-31",11]]


def test_month_uses_previous_close_and_excludes_future_rows():
    from scripts.publish_month import month_market
    csv = "DATE,NASDAQCOM\n2026-10-30,120\n2026-11-02,110\n2026-11-03,115\n2026-11-04,130\n"
    data = month_market(csv, date(2026,11,1), date(2026,11,3))
    assert data["baseline"] == ("2026-10-30",120)
    assert data["chart"] == [("2026-11-02",110),("2026-11-03",115)]


def test_web_only_week_never_sends(tmp_path, monkeypatch):
    monkeypatch.setattr(publish_week,"ROOT",tmp_path)
    monkeypatch.setattr(sys,"argv",["weekly","--web","--preview-date","2026-12-13"])
    monkeypatch.setattr(publish_week,"load_global_config",lambda:None)
    monkeypatch.setattr(publish_week,"market",lambda start:([],"",None))
    folder=tmp_path/"outputs/digests"
    folder.mkdir(parents=True)
    (folder/"daily-digest-2026-12-10.md").write_text(
        "## AI Top 5\n\n1. **示例**\n来源：([test](https://example.org))\n新闻。")
    publish_week.main()
    assert (tmp_path/"outputs/weekly/2026-W50.json").exists()
    assert not (tmp_path/"outputs/weekly/2026-W50.sent").exists()
