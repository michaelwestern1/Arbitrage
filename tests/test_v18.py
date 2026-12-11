import pytest
from app.coverage import Coverage, CoverageError
from app.relay_markets import catalog_keys, raw_keys
from app.relay_advanced import analyze_relay
from test_v16 import pair, NOW, fake_roster


def test_catalog_and_narrow_keys():
    assert catalog_keys({'markets':{'raw':['h2h','player_points','q1_over_under','unknown',{'key':'player_assists'}]}})==['player_assists','player_points','q1_over_under']
    assert raw_keys('raw:player_points,player_assists')==['player_points','player_assists']
    for x in ['raw:','raw:h2h','raw:player_points,player_points','raw:unknown']:
        with pytest.raises(ValueError): raw_keys(x)


def test_public_catalogue(monkeypatch):
    class R:
        status_code=200
        def json(self): return {'markets':{'raw':['player_points','h2h']}}
    def get(url,**kw):
        assert url=='https://api.oddsrelay.io/v2/coverage'
        assert kw['params']=={'region':'ca'} and 'headers' not in kw
        return R()
    monkeypatch.setattr('app.coverage.requests.get',get)
    assert Coverage().market_catalog()==['player_points']


def test_narrow_preview_matches_fetch_and_budget(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'; calls=[]
    def get(p,path,params):
        calls.append(dict(params)); return {'cost':125,'remaining':1000} if params.get('quote') else {'data':[]}
    monkeypatch.setattr(c,'get',get)
    selection='raw:player_points,player_assists'
    assert c.quote_preview('basketball_nba',selection)['cost']==125
    with pytest.raises(CoverageError,match='budget'): c.fetch('oddsrelay','basketball_nba',selection,124)
    assert len(calls)==2 and all(x.get('quote') for x in calls)
    c.fetch('oddsrelay','basketball_nba',selection,125)
    assert calls[-1]['markets']=='player_points,player_assists'
    assert {k:v for k,v in calls[-2].items() if k!='quote'}==calls[-1]
    assert ('oddsrelay','basketball_nba',selection) in c.batches


def test_narrow_comparison_rejects_unrequested_markets():
    rows=pair('Neo.bet CA',2.2,1.7)+pair('FanDuel CA',1.7,2.2)+pair('Neo.bet CA',2.2,1.7,key='player_assists')+pair('FanDuel CA',1.7,2.2,key='player_assists')
    batches=[dict(provider='oddsrelay',summary={'market':'raw:player_points'},rows=rows)]
    r=analyze_relay(batches,now=NOW,market_keys={'player_points','player_assists'},roster=fake_roster())
    assert r['candidate_prices']==4 and {a['market'] for a in r['results']}=={'player_points'}
    assert not analyze_relay(batches,now=NOW,market_keys={'player_assists'})['results']
