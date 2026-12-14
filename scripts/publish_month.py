"""Refresh the monthly web edition, keeping market dates separate from issue dates."""
import argparse
import asyncio
import calendar
import hashlib
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.publish_week import summarize, fallback, load_env_file, load_global_config
from web.edition import read_issues
from scripts.period_archive import weekly_sources, annual
from scripts.reading_modes import enrich
from better_morning.editorial.finance_weekly import _get_text, parse_closes


def month_market(csv, start, through):
    closes = parse_closes(csv, through + timedelta(days=1))
    prior = [(str(d), v) for d,v in closes if d < start]
    points = [(str(d), v) for d,v in closes if start <= d <= through]
    return dict(chart=points, baseline=prior[-1] if prior else None)


def publish(month, issues, today, csv):
    group = [x for x in issues if x['day'][:7] == month and x['day'] <= str(today)]
    if not group:
        return
    start = date.fromisoformat(month+'-01')
    end = start.replace(day=calendar.monthrange(start.year,start.month)[1])
    through = min(end,today)
    path = ROOT/'outputs/monthly'/f'{month}.json'
    path.parent.mkdir(exist_ok=True,parents=True)
    data = json.loads(path.read_text()) if path.exists() else {}
    if set(data.get('days', [])) - {x['day'] for x in group}:
        return
    rows = [dict(item,day=x['day']) for x in group for item in x['items']
            if item['links'] and item['body']]
    if not rows:
        return
    stamp = hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    if data.get('stamp') != stamp:
        try:
            intro,picks = asyncio.run(summarize(rows,load_global_config(),monthly=True))
            data.update(stamp=stamp,kind='月度主线')
        except Exception as exc:
            print('Monthly extracts:',type(exc).__name__)
            if data.get('stamp'):
                return
            intro,picks = fallback(rows)
            data.update(kind='本月摘编',stamp=None)
        data.update(intro=intro,items=picks)
    market = month_market(csv,start,through)
    if len(market['chart']) >= len(data.get('chart',[])):
        data.update(market)
    data.update(weeks=sorted({x['week'] for x in group}), days=[x['day'] for x in reversed(group)],start=str(start),end=str(through),
                partial=today<=end+timedelta(days=6-end.weekday()),sourceCount=len(rows))
    enrich(data, issues, load_global_config(), monthly=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False))
    tmp.replace(path)
    print(month,data['kind'],len(rows),len(data['items']),len(data['chart']))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--backfill',action='store_true')
    args=parser.parse_args()
    today=datetime.now(ZoneInfo('Asia/Shanghai')).date()
    issues=weekly_sources(ROOT, read_issues(ROOT), today)
    months=sorted({i['day'][:7] for i in issues if i['day'] <= str(today)})
    if not args.backfill:
        months=[m for m in months if m>=str(today.replace(day=1)-timedelta(days=1))[:7]]
    load_env_file(ROOT/".env.local")
    if not months:
        annual(ROOT,today,summarize,load_global_config())
        return

    try:
        csv=_get_text('https://fred.stlouisfed.org/graph/fredgraph.csv',id='NASDAQCOM',
                      cosd=str(date.fromisoformat(months[0]+'-01')-timedelta(days=14)),coed=str(today))
    except Exception as exc:
        print('FRED unavailable:',type(exc).__name__)
        csv=''
    for month in months:
        publish(month,issues,today,csv)
    annual(ROOT,today,summarize,load_global_config())


if __name__=='__main__':
    main()
