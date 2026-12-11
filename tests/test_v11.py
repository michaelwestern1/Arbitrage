from app.coverage import Coverage, CoverageError, parse_ping, parse_relay
import pytest

def test_ping_filters_us_and_suspended():
    b={'key':'fanduel_on','last_checked':'2026-12-11T12:00:00Z','outcomes':[{'name':'home','price_dec':2.1,'suspended':False},{'name':'away','price_dec':2,'suspended':True}]}
    d={'events':[{'event':{'home':{'name':'A'},'away':{'name':'B'},'league':'icehockey_nhl'},'markets':[{'key':'h2h','books':[b,{**b,'key':'fanduel'}]}]}]}
    rows=parse_ping(d); assert len(rows)==1 and rows[0]['book']=='FanDuel Ontario'

def test_relay_unverified_neobet_and_read_time():
    d={'data':[{'home_team':'A','away_team':'B','sport_key':'ice_hockey','bookmakers':[{'key':'neobet_ca','title':'Neo.bet','last_update':'old','markets':[{'key':'h2h','outcomes':[{'name':'A','price':2.1}]}]}]}]}
    r=parse_relay(d)[0]; assert r['book']=='Neo.bet' and r['updated'] is None and 'unverified' in r['region']

def test_relay_budget_blocks_fetch(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'; calls=[]
    def get(p,path,params):
        calls.append(params); return {'cost':100,'remaining':500}
    monkeypatch.setattr(c,'get',get)
    with pytest.raises(CoverageError): c.fetch('oddsrelay','soccer','h2h',99)
    assert len(calls)==1 and calls[0]['quote']=='true'

def test_relay_partial_page(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'
    def get(p,path,params): return {'cost':10,'remaining':100} if params.get('quote') else {'meta':{'next_cursor':'more'},'data':[]}
    monkeypatch.setattr(c,'get',get)
    assert c.fetch('oddsrelay','soccer','h2h',10)['summary']['partial']
