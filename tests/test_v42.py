import json
from datetime import timedelta
from app.fixture_reference import FixtureReference, parse_schedule
from app.price_audit import audit, AuditHistory
from test_v39 import RAW, asset, NOW, row, batch
from test_v13 import relay, base, NOW as RELAY_NOW


def test_schedule_restore_and_expiry(tmp_path, monkeypatch):
    path=tmp_path/'nfl.cache.json'
    monkeypatch.setattr('app.fixture_reference.fetch',lambda now:parse_schedule(RAW,asset(),now))
    x=FixtureReference(path)
    assert x.refresh(NOW)['cache_state']=='saved'
    y=FixtureReference(path)
    assert y.status(NOW)['cache_state']=='restored'
    assert y.review(batch(row()),NOW)['matched']==1
    assert y.status(NOW+timedelta(hours=25))['state']=='stale'


def test_bad_cache_does_not_restore(tmp_path):
    path=tmp_path/'nfl.cache.json'
    path.write_text('{bad json')
    x=FixtureReference(path)
    assert x.status(NOW)['state']=='not loaded'
    assert x.status(NOW)['cache_state']=='invalid; refresh required'


def test_relay_same_book_audit_deduplicates_and_excludes_unknown_region():
    b=relay(book='BetMGM CA',odds=(2.2,1.7)); h=AuditHistory()
    for _ in range(2):
        r=audit(base(),[b],now=RELAY_NOW,history=h,source='oddsrelay')
        assert r[0]['equal']==1
    assert h.summary()[0]['equal']==1
    b['rows'][0]['odds']=2.1
    assert audit(base(),[b],now=RELAY_NOW,history=h,source='oddsrelay')[0]['different']==1
    assert h.summary()[0]['different']==1
    for x in b['rows']: x['source_region']=None
    assert not audit(base(),[b],now=RELAY_NOW,source='oddsrelay')


def test_summary_omits_audits_without_changing_results(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Config
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        full=c.get('/api/research/comparison').json()
        short=c.get('/api/research/comparison?detail=false').json()
        assert 'propline_price_audit' in full and 'oddsrelay_price_audit' in full
        assert 'propline_price_audit' not in short and 'oddsrelay_price_audit' not in short
        for key in ('results','candidate_prices','matched_events','coverage'): assert full[key]==short[key]
