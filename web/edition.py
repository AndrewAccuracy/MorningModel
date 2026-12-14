import json
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

import re
from datetime import date

LINK = re.compile(r'\[([^\]]+)\]\((https?://[^\s)]+)\)')
TOPICS = {'AI': 'AI 产业', 'AI Research & Safety': '研究与安全',
          'China Economy': '中国经济', '中国经济': '中国经济', 'Finance': '全球金融'}


def clean(s):
    return LINK.sub(r'\1', s).replace('**', '').strip()


def parse(path, text=None):
    day = date.fromisoformat(path.stem[-10:])
    if text is None:
        text = path.read_text(encoding='utf8')
    else:
        text = re.sub(r'(?m)^### ', '## ', text)
    items, chart, intro = [], [], []
    for block in re.split(r'(?m)^## ', text)[1:]:
        heading, _, body = block.partition('\n')
        if heading.strip() == '本期重要变化':
            intro = [line.split('（[')[0][2:] for line in body.splitlines() if line.startswith('- ')]
        topic = TOPICS.get(re.sub(r' Top \d+$', '', heading.strip()))
        if not topic:
            continue
        if topic == '全球金融' and '纳斯达克综合指数' in body:
            chart = [[d,float(v.replace(',',''))] for d,v in re.findall(
                r'(?m)^\| (\d{4}-\d\d-\d\d) \| ([\d,.]+) \|',body.split('1. **')[0])]
        for part in re.split(r'(?m)^\d+\. (?=\*\*)',body)[1:]:
            lines = part.split('\n\n')[0].splitlines()
            if len(lines)<2:
                continue
            links = LINK.findall(lines[1])
            summary = '\n'.join(lines[2:] if links or lines[1].startswith('来源') else lines[1:])
            items.append(dict(title=clean(lines[0]),topic=topic,body=clean(summary),links=links))
    details = {}
    for chunk in re.split(r'(?m)^#### ', text.partition('## Detailed Summaries')[2])[1:]:
        title, _, body = chunk.partition('\n')
        details[clean(title)] = clean(body.split('\n### ')[0].split('\n## ')[0])
    for item in items:
        detail = details.get(item['title'], '')
        if detail and detail not in item['body']:
            item['detail'] = detail
    extra = path.with_name(f'weekly-addendum-{day}.md')
    if extra.exists():
        title,_,body=extra.read_text().partition('\n')
        items.append(dict(title=title.lstrip('# '),topic='研究与安全',body=clean(body),links=LINK.findall(body)))
    return dict(day=str(day),week=day.strftime('%G-W%V'),items=items,chart=chart,intro=intro)




def read_issues(root, *, visible_only=False):
    ROOT = root
    (root/'history').mkdir(exist_ok=True)
    result=[]
    with closing(sqlite3.connect(ROOT/'history/reader.sqlite3')) as db, db:
        db.execute('create table if not exists issues(day text primary key, stamp text, data text)')
        for p in sorted((ROOT/'outputs/digests').glob('daily-digest-????-??-??.md'),reverse=True):
            extra=p.with_name('weekly-addendum-'+p.name[-13:])
            stamp=str((p.stat().st_mtime_ns,extra.stat().st_mtime_ns if extra.exists() else 0,Path(__file__).stat().st_mtime_ns))
            row=db.execute('select data from issues where day=? and stamp=?',(p.stem[-10:],stamp)).fetchone()
            if row:
                data=json.loads(row[0])
            else:
                data=parse(p)
                if not data['items']:
                    continue
                db.execute('insert or replace into issues values(?,?,?)',(data['day'],stamp,json.dumps(data,ensure_ascii=False)))
            result.append(data)
        # Full editions take priority. Historical summaries fill missing dates.
        published = {issue['day'] for issue in result}
        try:
            memory = json.loads((ROOT/'history/digest_history.json').read_text(encoding='utf8'))
        except (OSError, ValueError):
            memory = []
        for entry in reversed(memory if isinstance(memory, list) else []):
            if not isinstance(entry, dict) or not isinstance(entry.get('content'), str):
                continue
            try:
                day = date.fromisoformat(entry['date']).isoformat()
            except (KeyError, TypeError, ValueError):
                continue
            if day in published:
                continue
            stamp = 'memory:' + hashlib.sha256(entry['content'].encode()).hexdigest()
            row = db.execute('select data from issues where day=? and stamp=?', (day, stamp)).fetchone()
            if row:
                result.append(json.loads(row[0]))
                published.add(day)
                continue
            data = parse(ROOT/f'outputs/digests/daily-digest-{day}.md', entry['content'])
            if data['items']:
                published.add(day)
                result.append(data)
                db.execute('insert or replace into issues values(?,?,?)',
                           (day, stamp, json.dumps(data, ensure_ascii=False)))
        # Unpublished inputs remain available to the archive generator.
        cutoff = (datetime.now(ZoneInfo('Asia/Shanghai')).date() - timedelta(days=90)).isoformat()
        for day, payload in db.execute('select day,data from issues where day>=?', (cutoff,)):
            if day not in published:
                result.append(json.loads(payload))
    if visible_only:
        first = str(datetime.now(ZoneInfo('Asia/Shanghai')).date() - timedelta(days=30))
        result = [x for x in result if x['day'] >= first]
    return sorted(result, key=lambda issue: issue["day"], reverse=True)
