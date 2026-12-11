from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.sources import LiveSource, PapiSource
from arbcanada.engine import Quote


def test_separate_providers(tmp_path):
    cfg = Config(mode='live', api_key='test-a', papi_key='test-b', db_path=str(tmp_path/'dual.db'))
    a, b = LiveSource(cfg), PapiSource(cfg)
    now = datetime.now(timezone.utc)
    def q(book, outcome, price):
        return Quote('same-id', 'A @ B', 'icehockey_nhl', 'h2h', outcome, book, price, now, None, now+timedelta(hours=1))
    def fetch_a():
        a.client.remaining, a.client.used = 499, 1
        return [q('Betano (CA - ON)','A',2.2),q('Betano (CA - ON)','B',1.7),q('BetMGM (CA - ON)','A',1.7),q('BetMGM (CA - ON)','B',2.2)]
    def fetch_b():
        b.client.remaining, b.client.used, b.client.limit = 247, 3, 250
        return [q('betano','A',1.8),q('betano','B',1.8),q('betmgm','A',1.9),q('betmgm','B',1.9)]
    a.fetch, b.fetch = fetch_a, fetch_b
    with TestClient(create_app(cfg, start_scheduler=False, provider_sources={'oddsapi':a,'oddspapi':b})) as c:
        ps=c.get('/api/providers').json()
        assert ps['default']=='oddsapi'
        states={s['provider']:s for s in ps['providers']}
        assert states['oddsapi']['credits_remaining']==499 and states['oddspapi']['credits_remaining']==247
        assert states['oddsapi']['poll_seconds']==7200 and states['oddspapi']['poll_seconds']==43200
        assert {r['region'] for r in states['oddsapi']['book_regions']}=={'ontario'}
        assert {r['region'] for r in states['oddspapi']['book_regions']}=={'brand'}
        assert len(c.get('/api/arbs?provider=oddsapi').json())==1
        assert c.get('/api/arbs?provider=oddspapi').json()==[]
        assert c.get('/api/arbs?provider=both').status_code==404
        assert len(c.get('/api/history?provider=oddsapi').json())==1
        assert c.get('/api/history?provider=oddspapi').json()==[]
        c.post('/api/scan?provider=oddspapi')
        assert c.get('/api/status?provider=oddsapi').json()['scans']==1
        assert c.get('/api/status?provider=oddspapi').json()['scans']==2
    # Distinct cache and database names prevent collisions; quota survives restart.
    app=create_app(cfg,start_scheduler=False,provider_sources={'oddsapi':a,'oddspapi':b})
    a.client.remaining=b.client.remaining=None
    with TestClient(app) as c:
        assert c.get('/api/status?provider=oddsapi').json()['credits_remaining']==499
        assert c.get('/api/status?provider=oddspapi').json()['credits_remaining']==247
        assert c.get('/api/status?provider=oddsapi').json()['scans']==0


def test_only_one_key_configured(tmp_path):
    cfg=Config(mode='live',api_key='',papi_key='test-b',db_path=str(tmp_path/'single.db'))
    b=PapiSource(cfg)
    b.fetch=lambda: []
    with TestClient(create_app(cfg,start_scheduler=False,provider_sources={'oddspapi':b})) as c:
        assert c.get('/api/providers').json()['default']=='oddspapi'
        assert c.get('/api/status?provider=oddsapi').status_code==404
