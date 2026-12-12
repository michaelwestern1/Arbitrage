from datetime import datetime, timedelta, timezone
from app.calculation_cache import CalculationCache, next_boundary
from app.combined import combined_research
from app.propline_review import review
from test_v41 import canadian_pair
from test_v34 import NOW


def test_cache_boundaries_and_snapshot_identity():
    cache = CalculationCache(capacity=2)
    snap = {'rows': []}
    now = datetime.now(timezone.utc)
    result = {'data': [1]}
    cache.put('selection', (snap,), now, now+timedelta(seconds=20), result)
    received = cache.get('selection', (snap,), now+timedelta(seconds=1))
    assert received == result
    received['data'].append(2)
    assert cache.get('selection', (snap,), now+timedelta(seconds=2)) == result
    assert cache.get('new-selection', (snap,), now) is None
    assert cache.get('selection', ({'rows': []},), now) is None
    assert cache.get('selection', (snap,), now+timedelta(seconds=20)) is None


def test_earliest_time_transition():
    age = timedelta(minutes=10)
    for field,value in [('updated',NOW+timedelta(seconds=5)),('updated',NOW-age+timedelta(seconds=5)),('commence',NOW+timedelta(seconds=5))]:
        row = {'updated':(NOW-timedelta(minutes=1)).isoformat(), 'commence':(NOW+timedelta(hours=1)).isoformat()}
        row[field] = value.isoformat()
        assert next_boundary([], [{'rows':[row]}], NOW, age) == NOW+timedelta(seconds=5)


def test_shared_review_same_results():
    b = canadian_pair()
    output = {}
    args = dict(now=NOW, canada_first=True)
    assert combined_research([], [b], review_output=output, **args) == combined_research([], [b], **args)
    assert output == review([], [b], **args)


def test_route_cache_and_selection_invalidation(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Config
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        a = c.get('/api/research/comparison?detail=false').json()
        b = c.get('/api/research/comparison?detail=false').json()
        d = c.get('/api/research/comparison?detail=true').json()
        assert a.pop('calculation')['cache']=='miss'
        assert b.pop('calculation')['cache']=='hit'
        assert d['calculation']['cache']=='hit'
        for k in ('results','candidate_prices','coverage','matched_events'):
            assert a[k]==b[k]==d[k]
        assert c.get('/api/research/comparison?detail=false&min_roi=1').json()['calculation']['cache']=='miss'
