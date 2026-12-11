from datetime import datetime, timedelta, timezone
from dataclasses import replace
from fastapi.testclient import TestClient
import pytest
from app.config import Config
from app.main import create_app
from app.sources import DemoSource, LiveSource
from arbcanada.engine import market_views


def test_auth_all_routes(tmp_path):
    cfg=Config(mode='demo',db_path=str(tmp_path/'a.db'),auth_user='admin',auth_password='long-password-for-test',require_auth=True)
    with TestClient(create_app(cfg, DemoSource(seed=2),start_scheduler=False)) as c:
        for route in ['/', '/api/providers','/api/status','/api/settings','/api/odds','/api/arbs','/api/closest','/api/history']:
            assert c.get(route).status_code==401
        assert c.post('/api/scan').status_code==401
        assert c.get('/healthz').status_code==200
        assert c.get('/',auth=('admin','wrong')).status_code==401
        auth=('admin','long-password-for-test')
        assert c.get('/',auth=auth).status_code==200
        settings=c.get('/api/settings',auth=auth)
        assert settings.json()['protected'] and cfg.auth_password not in settings.text
        assert c.post('/api/scan',auth=auth).status_code==403
        assert c.post('/api/scan',auth=auth,headers={'X-Arb-Request':'1'}).status_code==200
        assert c.get('/api/status',auth=auth).headers['cache-control']=='no-store'


def test_required_auth_fails_closed():
    with pytest.raises(SystemExit):
        Config(require_auth=True, auth_password='')


def test_cloud_manual_startup(tmp_path):
    cfg=Config(mode='live',api_key='fake',papi_key='',auto_scan=False,db_path=str(tmp_path/'m.db'))
    src=LiveSource(cfg)
    calls=[]
    def fetch():
        calls.append(1)
        return DemoSource(seed=3).fetch()
    src.fetch=fetch
    with TestClient(create_app(cfg,src,start_scheduler=True)) as c:
        assert not calls
        assert c.get('/api/settings').json()['auto_scan'] is False
        assert c.get('/api/status').json()['auto_scan'] is False
        assert c.get('/api/odds').json()==[]
        assert c.post('/api/scan').status_code==200
        assert len(calls)==1


def test_stale_snapshot_not_highlighted(tmp_path):
    cfg=Config(mode='demo',db_path=str(tmp_path/'s.db'),max_age_seconds=60)
    class Source:
        def fetch(self):
            return [replace(q, updated=q.updated-timedelta(hours=1)) for q in DemoSource(seed=1).fetch()]
    with TestClient(create_app(cfg,Source(),start_scheduler=False)) as c:
        assert c.get('/api/arbs').json()==[]
        assert c.get('/api/closest').json()==[]
        e=c.get('/api/odds').json()[0]
        assert e['best']=={} and all(e['rows'][0]['stale'].values())
        assert e['rows'][0]['updated']


def test_future_and_invalid_quotes_excluded():
    q=DemoSource(seed=1).fetch()
    now=datetime.now(timezone.utc)
    assert not market_views([replace(x,updated=now+timedelta(hours=1)) for x in q],now=now)
    assert not market_views([replace(x,odds=float('inf')) for x in q],now=now)
