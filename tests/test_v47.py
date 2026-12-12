from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.coverage import Coverage


def test_summary_only_quote_once_and_budget_skip(tmp_path, monkeypatch):
    monkeypatch.setenv('ODDSRELAY_KEY','test')
    calls=[]
    def get(self,p,path,params):
        calls.append(dict(params))
        if params.get('quote'):
            return {'cost':10,'remaining':100}
        self.quotas[p]={'cost':'10','remaining':'90'}
        return {'data':[]}
    monkeypatch.setattr(Coverage,'get',get)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'test.db')),start_scheduler=False)) as c:
        args=dict(provider='oddsrelay',sport='ice_hockey_nhl',market='h2h',summary_only=True,max_tokens=9)
        skipped=c.post('/api/coverage/fetch',params=args).json()
        assert skipped['summary']['skipped'] and len(calls)==1
        assert c.get('/api/coverage/combined').json()=={'batches':[]}
        args['max_tokens']=10
        ok=c.post('/api/coverage/fetch',params=args).json()
        assert set(ok)=={'summary'} and len(calls)==3
        assert ok['summary']['billing']['quoted_tokens']==10
        assert ok['summary']['billing']['quoted_balance']==100
        assert ok['summary']['billing']['actual_tokens']==10
        assert len(c.get('/api/coverage/combined').json()['batches'])==1


def test_detailed_audit_cache(tmp_path):
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        a=c.get('/api/research/comparison?detail=true').json()
        b=c.get('/api/research/comparison?detail=true').json()
        assert a['audit_calculation_cache']=='miss'
        assert b['audit_calculation_cache']=='hit'
        for key in ('propline_price_audit','oddsrelay_price_audit','results','coverage'):
            assert a[key]==b[key]
        assert c.get('/api/research/comparison?detail=true&min_roi=1').json()['audit_calculation_cache']=='miss'
