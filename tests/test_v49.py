from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.oddslink_audit import OddsLinkAudit, summarize


def sample(now):
    return [{'id':'test','commence_time':(now+timedelta(days=1)).isoformat(),'bookmakers':[
        {'key':'bet365','region':'CA','link':'https://example.org/private?token=hidden','markets':[
            {'key':'h2h','last_update':now.isoformat(),'outcomes':[{'name':'A','price':2.0},{'name':'B','price':False}]},
            {'key':'totals','last_update':None,'outcomes':[{'name':'Over','price':1.9,'point':4.5}]},
            {'key':'h2h','period':'1h','outcomes':[{'name':'A','price':2.0}]}]}]}]


def test_summary_isolated_and_no_link_secrets():
    now=datetime.now(timezone.utc)
    rows=summarize('nhl',sample(now),now)
    r=rows[0]
    assert r['fixtures']==1 and r['outcomes']==2 and r['invalid_outcomes']==1
    assert r['fresh_markets']==1 and r['missing_or_invalid_timestamps']==1
    assert r['region_status']=='Unverified; audit only' and r['link_hosts']==['example.org']
    assert 'hidden' not in str(rows) and rows[1]['fixtures']==0


def test_manual_only_quota_guard_and_report(tmp_path, monkeypatch):
    monkeypatch.setenv('ODDSLINK_API_KEY','private_test_key')
    calls=[]
    def get(self,path,params=None):
        calls.append(path)
        if path.endswith('/usage'):
            return {'plan':'free','requests_allowance':1000,'requests_used_this_period':0},{'remaining':1000,'cost':0}
        return sample(datetime.now(timezone.utc)),{'remaining':1000-(len(calls)-1),'cost':1}
    monkeypatch.setattr(OddsLinkAudit,'get',get)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        assert c.get('/api/oddslink/validation').json()['configured'] is True
        assert not calls
        assert c.post('/api/oddslink/validation').status_code==403
        r=c.post('/api/oddslink/validation',headers={'X-Arb-Request':'1'})
        assert r.status_code==200 and len(r.json()['rows'])==15 and len(calls)==4
        assert 'private_test_key' not in r.text
        assert c.post('/api/oddslink/validation',headers={'X-Arb-Request':'1'}).status_code==429
        assert len(calls)==4
        reopened = c.get('/api/oddslink/validation').json()['report']
        original = r.json()
        assert reopened.pop('fixture_review')['mode'] == 'audit only'
        assert original.pop('fixture_review')['mode'] == 'audit only'
        assert reopened == original


def test_insufficient_allowance_and_failure_stop(monkeypatch):
    a=OddsLinkAudit(); calls=[]
    def get(path,params=None):
        calls.append(path)
        return {'plan':'free'},{'remaining':2}
    monkeypatch.setattr(a,'get',get)
    assert a.run()['errors'] and len(calls)==1
    calls.clear()
    def failure(path,params=None):
        calls.append(path)
        return ({'plan':'free'},{'remaining':10}) if len(calls)==1 else (None,{'http_status':429})
    monkeypatch.setattr(a,'get',failure)
    assert a.run()['errors'] and len(calls)==2
