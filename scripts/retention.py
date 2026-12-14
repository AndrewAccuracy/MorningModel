"""Expire only known generated files; retain inputs until the parent has coverage."""
from contextlib import closing
from datetime import date, timedelta
import json
import re
import sqlite3
from scripts.audit_storage import compress
from scripts.period_archive import reports, save


def maintain(root, now, dry=False):
    if any((root/p).is_symlink() for p in ('history','outputs','outputs/weekly','outputs/monthly','outputs/yearly')):
        raise ValueError('Archive directories must be local')
    weeks = reports(root, 'weekly', '????-W??')
    months = reports(root, 'monthly', '????-??')
    years = reports(root, 'yearly', '????')
    cutoff = str(now.date() - timedelta(days=30))
    expired = {i['day'] for week,w in weeks.items() if w.get('items')
               for i in w.get('selected',[]) if i.get('links') and i.get('body')
               and i['day'] in w['days'] and i['day'] < cutoff
               and date.fromisoformat(i['day']).strftime('%G-W%V') == week}
    def remove(p):
        if p.is_file() and not p.is_symlink() and p.resolve() == p:
            print('Would expire' if dry else 'Expiring', p.relative_to(root))
            if not dry:
                p.unlink()
    for day in expired:
        for folder in [root, root/'outputs/digests']:
            for name in (f'daily-digest-{day}.md',f'daily-digest-{day}.html',f'weekly-addendum-{day}.md'):
                remove(folder/name)
    history = root/'history/digest_history.json'
    if history.is_file() and not history.is_symlink():
        entries = json.loads(history.read_text())
        if isinstance(entries,list):
            kept = [x for x in entries if not isinstance(x,dict) or x.get('date') not in expired]
            if not dry and len(entries) != len(kept):
                save(history, kept)
    db = root/'history/reader.sqlite3'
    if not dry and db.is_file() and not db.is_symlink():
        with closing(sqlite3.connect(db,timeout=15)) as conn, conn:
            conn.executemany('delete from issues where day=?', [(d,) for d in expired])
    for week in list(weeks)[8:]:
        days = weeks[week].get('days', [])
        if days and all(months.get(d[:7],{}).get('stamp') and not months[d[:7]].get('partial')
                        and week in months[d[:7]].get('weeks',[]) and d in months[d[:7]]['days']
                        and months[d[:7]].get('items') for d in days):
            for ext in ('.json','.html'):
                remove(root/'outputs/weekly'/(week+ext))
    for month in list(months)[12:]:
        parent = years.get(month[:4],{})
        if month in parent.get('months',[]) and parent.get('items') and parent.get('timeline'):
            remove(root/'outputs/monthly'/(month+'.json'))
    compress(root, dry)
    for name,pattern,age in [
        ('runs',r'\d{4}-\d\d-\d\d-[\w-]+\.(log|exit|stdout|stderr)',30),
        ('editorial',r'audit\.json(\.gz)?|report\.md|evaluation\.json',14),
        ('editorial',r'preview\.(md|html)',7),
        ('previews',r'(dry-run-digest-\d{4}-\d\d-\d\d|\d{4}-W\d\d)\.(md|html|json|png)',7)
    ]:
        folder = root/'outputs'/name
        if folder.is_symlink():
            continue
        for path in folder.rglob('*'):
            if (re.fullmatch(pattern,path.name) and not path.is_symlink()
                    and path.stat().st_mtime < (now-timedelta(days=age)).timestamp()):
                if name == 'editorial' and not (path.parent/'audit.json.gz').exists() and path.name != 'audit.json.gz':
                    if path.parent == folder or not re.search(r'\d{4}-?\d\d-?\d\d',path.parent.name):
                        continue
                remove(path)
