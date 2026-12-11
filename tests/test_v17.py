from app.coverage import Coverage, CoverageError, quote_check, token_count
import pytest

@pytest.mark.parametrize('value',[None,-1,3.5,'bad',True,float('inf')])
def test_invalid_token_values(value):
    assert token_count(value) is None

def test_budget_balance_diagnostics():
    assert quote_check({'cost':1600,'remaining':49315},1500)[0]=='budget'
    assert quote_check({'cost':1600,'remaining':1000},2000)[0]=='balance'
    assert quote_check({'cost':None,'remaining':1000},1500)[0]=='invalid_cost'
    assert quote_check({'cost':100,'remaining':None},1500)[0]=='invalid_balance'
    assert quote_check({'cost':1600,'remaining':'unlimited'},1500)[0]=='budget'
    assert quote_check({'cost':100,'remaining':'unlimited'},1500)[0]=='ok'

def test_preview_does_not_fetch_and_receipt(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'; calls=[]
    def get(p,path,params):
        calls.append(dict(params))
        if params.get('quote'):
            c.quotas[p]={'cost':'0','remaining':'49315'}
            return {'cost':1600,'remaining':49315,'rate_card':'test'}
        c.quotas[p]={'cost':'125','remaining':'49190'}
        return {'data':[]}
    monkeypatch.setattr(c,'get',get)
    assert c.quote_preview('ice_hockey_nhl','all')['cost']==1600
    assert len(calls)==1
    with pytest.raises(CoverageError,match='Per-scan budget too low: quoted 1,600 tokens'):
        c.fetch('oddsrelay','ice_hockey_nhl','all',1500)
    assert len(calls)==2 and all(x.get('quote') for x in calls)
    r=c.fetch('oddsrelay','ice_hockey_nhl','all',1600)
    assert r['summary']['billing']=={'quoted_tokens':1600,'actual_tokens':125,'remaining':'49190','rate_card':'test'}
    assert len(calls)==4 and 'quote' not in calls[-1]

def test_missing_actual_cost_is_unknown(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'
    def get(p,path,params):
        if params.get('quote'):
            c.quotas[p]={'cost':'0','remaining':'1000'}
            return {'cost':10,'remaining':1000}
        return {'data':[]}
    monkeypatch.setattr(c,'get',get)
    assert c.fetch('oddsrelay','ice_hockey_nhl','all',10)['summary']['billing']['actual_tokens'] is None

def test_quote_preview_rejects_concurrent_provider_request():
    c=Coverage(); c.lock.acquire()
    try:
        with pytest.raises(CoverageError,match='already running'):
            c.quote_preview('ice_hockey_nhl','all')
    finally: c.lock.release()
