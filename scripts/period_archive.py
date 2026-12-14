"""Roll up dated weekly selections, including weeks that straddle two months."""
import asyncio
from pathlib import Path
from collections import defaultdict
from datetime import date, timedelta
import json
from tempfile import NamedTemporaryFile

from scripts.reading_modes import select


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp, ensure_ascii=False, separators=(',', ':'))
    Path(tmp.name).replace(path)


def reports(root, kind, pattern):
    files = sorted((root/'outputs'/kind).glob(pattern+'.json'), reverse=True)
    return {p.stem:json.loads(p.read_text()) for p in files if not p.is_symlink()}


def weekly_sources(root, issues, today):
    weeks = reports(root, 'weekly', '????-W??')
    groups = defaultdict(list)
    for issue in issues:
        if issue['day'] <= str(today):
            groups[issue['week']].append(issue)
    for week, group in groups.items():
        start = date.fromisoformat(week+'-1')
        end = start + timedelta(days=6)
        old = weeks.get(week, {})
        if end >= today and not old:
            continue  # Sunday publication owns the open week.
        days = sorted(x['day'] for x in group)
        if old.get('selected') and set(days) <= set(old['days']):
            continue
        if set(old.get('days', [])) - set(days):
            continue  # never replace a week using an expired subset
        picks = select(group, days)
        if not picks:
            continue
        data = dict(week=week, days=days, start=str(start), end=str(end),
                    chart=old.get('chart', []), selected=picks, items=picks[:10],
                    intro=[p['body'] for p in picks[:3]], kind='存档补编')
        save(root/'outputs/weekly'/f'{week}.json', data)
        weeks[week] = data
    by_day = defaultdict(list)
    for week, report in weeks.items():
        for item in report.get('selected', []):
            day = item['day']
            if day in report['days'] and date.fromisoformat(day).strftime('%G-W%V') == week:
                by_day[day].append(item)
    return [dict(day=d, week=date.fromisoformat(d).strftime('%G-W%V'), items=by_day[d])
            for d in sorted(by_day, reverse=True)]


def annual(root, today, summarize, config):
    months = reports(root, 'monthly', '????-??')
    # The site launched in October 2026. Later volumes require all twelve months.
    for year in sorted({m[:4] for m in months if int(m[:4]) < today.year}):
        group = {m:months[m] for m in sorted(months) if m.startswith(year)}
        if any(x.get('partial') or not x.get('items') or not x.get('stamp') for x in group.values()):
            continue
        expected = [f'{year}-{n:02}' for n in range(1,13)]
        if list(group) != expected and year != '2026':
            continue
        if year == '2026' and not set(expected[9:]) <= set(group):
            continue
        path = root/'outputs/yearly'/f'{year}.json'
        if path.exists():
            continue
        rows = [item for m in group.values() for item in m['items']]
        intro, picks = asyncio.run(summarize(rows, config, annual=True))
        chart = [point for m in group.values() for point in m.get('chart', [])]
        timeline = [dict(m['items'][0], topic=k) for k,m in group.items()]
        save(path, dict(year=year, months=list(group), partial=len(group)<12,
                        items=picks, intro=intro, timeline=timeline, chart=chart,
                        baseline=group[expected[0]].get('baseline') if expected[0] in group else None))
