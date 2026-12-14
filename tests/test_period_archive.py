from datetime import date, datetime, timezone
import os
import time

from scripts.audit_storage import compress, read_audit
from scripts.period_archive import annual, reports, save, weekly_sources
from scripts.retention import maintain


def item(day):
    return dict(title=day,day=day,body='正文',topic='AI 产业',links=[['来源','https://example.org/'+day]])


def test_cold_audit_round_trip(tmp_path):
    path = tmp_path/'outputs/editorial/2026-01-01/audit.json'
    path.parent.mkdir(parents=True)
    body = '新闻'*1000
    path.write_text(body)
    t = time.time()-90000
    os.utime(path,(t,t))
    compress(tmp_path)
    assert not path.exists()
    assert read_audit(path) == read_audit(path.with_suffix('.json.gz')) == body


def test_cross_year_week_and_retention(tmp_path):
    days = ['2026-12-31','2027-01-01']
    issues = [dict(day=d,week='2026-W53',items=[item(d)]) for d in days]
    rows = weekly_sources(tmp_path,issues,date(2027,1,5))
    assert [x['day'][:7] for x in rows] == ['2027-01','2026-12']
    folder = tmp_path/'outputs/digests'
    folder.mkdir()
    for d in days+['2026-12-30']:
        (folder/f'daily-digest-{d}.md').write_text('test')
    maintain(tmp_path,datetime(2027,1,31,tzinfo=timezone.utc))
    assert not (folder/'daily-digest-2026-12-31.md').exists()
    assert (folder/'daily-digest-2027-01-01.md').exists()
    assert (folder/'daily-digest-2026-12-30.md').exists()
    for n in range(1,9):
        save(tmp_path/f'outputs/weekly/2027-W{n:02}.json',dict(days=[],items=[]))
    for d in days:
        assert (tmp_path/'outputs/weekly/2026-W53.json').exists()
        save(tmp_path/f'outputs/monthly/{d[:7]}.json',dict(days=[d],items=[item(d)],weeks=['2026-W53'],stamp='ok'))
        maintain(tmp_path,datetime(2027,1,31,tzinfo=timezone.utc))
    assert not (tmp_path/'outputs/weekly/2026-W53.json').exists()


def test_year_requires_closed_months_and_is_permanent(tmp_path):
    async def summary(rows, config, annual):
        assert annual and len(rows)==12
        return ['year'],rows[:10]
    for n in range(1,14):
        m = f'2027-{n:02}' if n < 13 else '2028-01'
        save(tmp_path/f'outputs/monthly/{m}.json',dict(stamp='ok',items=[item(m+'-01')]))
    now = datetime(2028,2,1,tzinfo=timezone.utc)
    maintain(tmp_path,now)
    assert len(reports(tmp_path,'monthly','????-??'))==13
    annual(tmp_path,now.date(),summary,None)
    maintain(tmp_path,now)
    assert len(reports(tmp_path,'monthly','????-??'))==12
    assert len(reports(tmp_path,'yearly','????')['2027']['timeline'])==12
