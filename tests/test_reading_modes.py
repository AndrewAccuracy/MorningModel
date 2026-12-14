from scripts.reading_modes import select, validate, enrich


def issue(day):
    return dict(day=day, items=[
        dict(title=f'{day}-{topic}-{i}', topic=topic, body='正文',
             links=[['来源', f'https://example.org/{day}/{topic}/{i}']])
        for topic in ['AI 产业', '研究与安全', '中国经济', '全球金融'] for i in range(8)
    ])


def test_balanced_days_and_url_deduplication():
    issues = [issue('2026-12-05'), issue('2026-12-04')]
    issues[0]['items'][1]['links'] = issues[0]['items'][0]['links']
    rows = select(issues, [i['day'] for i in issues])
    assert len({x['links'][0][1] for x in rows}) == len(rows) == 24
    assert rows[0]['day'] != rows[1]['day']
    assert sum(x['topic'] == '研究与安全' for x in rows) == 5


def test_tracking_requires_both_periods_and_valid_indices():
    rows = select([issue('2026-12-05')], ['2026-12-05'])
    note = dict(title='主题', body='正文', ids=[0])
    tracking = dict(title='比较', before='之前', after='现在')
    result = validate(dict(five=[note, dict(note, ids=[1]), dict(note, ids=[-1])],
                           features=[note], tracking=[dict(tracking, ids=ids)
                           for ids in ([0], [1], [0, 1])]), rows, 1, False)
    assert len(result['five']) == len(result['tracking']) == 1
    assert len(result['tracking'][0]['sources']) == 2


def test_budget_failure_keeps_picks(monkeypatch):
    from types import SimpleNamespace
    def fail(*args):
        raise RuntimeError('quota')
    monkeypatch.setattr('scripts.reading_modes.reserve_daily_model_call', fail)
    data = dict(start='2026-11-30', days=['2026-12-05'], reading={'old': True})
    enrich(data, [issue('2026-12-05')], SimpleNamespace(
        editorial_settings=SimpleNamespace(max_model_calls_per_day=1)))
    assert len(data['selected']) == 24
    assert 'reading' not in data
