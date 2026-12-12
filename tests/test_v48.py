import json
import pytest
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.coverage import Coverage
from app.cache_io import atomic_json


def test_batch_cache_roundtrip_and_atomic_failure(tmp_path):
    path=tmp_path/'cache.json'
    data={'version':1,'batches':[{'rows':[{'name':'Montréal','odds':2.1}]},{'rows':[]}]}
    atomic_json(path,data)
    assert json.loads(path.read_text())==data
    with pytest.raises(ValueError):
        atomic_json(path,{'version':1,'batches':[{'rows':[float('nan')]}]})
    assert json.loads(path.read_text())==data


def test_timing_no_extra_calls(tmp_path,monkeypatch):
    monkeypatch.setenv('ODDSRELAY_KEY','test')
    calls=[]
    def get(self,p,path,params):
        calls.append(dict(params))
        if params.get('quote'): return {'cost':10,'remaining':100}
        self.quotas[p]={'cost':'10','remaining':'90'}
        return {'data':[]}
    monkeypatch.setattr(Coverage,'get',get)
    c=Coverage(tmp_path/'snapshot.json')
    r=c.fetch('oddsrelay','ice_hockey_nhl','h2h',10,report_skips=True)
    assert len(calls)==2
    assert set(r['summary']['timing'])=={'quote_ms','network_decode_ms','cache_ms','local_ms','total_ms'}
    assert all(x>=0 for x in r['summary']['timing'].values())


def test_research_stage_timing(tmp_path):
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        a=c.get('/api/research/comparison?detail=false').json()
        b=c.get('/api/research/comparison?detail=false').json()
        assert a['calculation']['cache']=='miss'
        assert b['calculation']['cache']=='hit'
        assert b['calculation']['compute_ms']==0
        assert a['results']==b['results']
        assert all(a['calculation'][k]>=0 for k in ('fixture_ms','cache_lookup_ms','compute_ms','cache_publish_ms','detail_and_roster_ms'))
