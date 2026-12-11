from datetime import datetime,timedelta,timezone
from app.coverage import Coverage, CoverageError, parse_relay
from app.relay_advanced import analyze_relay
import pytest
from app.roster import Roster
import json
NOW=datetime.now(timezone.utc)

def row(book,outcome,price,key='player_points',subject='Player One',point=23.5,**extra):
    return dict(book=book,event_id='game',event_name='Away Team @ Home Team',sport='basketball_nba',competition='basketball_nba',home='Home Team',away='Away Team',market=key,outcome=outcome,odds=price,point=point,subject=subject,updated=NOW.isoformat(),commence=(NOW+timedelta(hours=3)).isoformat(),source_region='ca',**extra)

def fake_roster(now=NOW, league='basketball_nba', names=('Player One','Player Two'), club='Home Team'):
    return Roster([dict(league=league,name=n,team=club,id=str(i),observed_on=now.date().isoformat(),source='https://example.invalid/synthetic-test') for i,n in enumerate(names)])

def analyze(rows,**kwargs):
    kwargs.setdefault('roster',fake_roster())
    return analyze_relay([dict(provider='oddsrelay',summary={'market':'all'},rows=rows)],now=NOW,**kwargs)

def pair(book,a,b,**kw): return [row(book,'Over',a,**kw),row(book,'Under',b,**kw)]

def test_props_exact_subject_and_line():
    data=pair('Neo.bet CA',2.2,1.7)+pair('FanDuel CA',1.7,2.2)
    r=analyze(data)
    assert len(r['results'])==1 and r['results'][0]['subject']=='player one'
    assert r['candidate_prices']==4 and len(r['usable_books'])==2
    assert all(l['region']=='Canadian feed; province unverified' for l in r['results'][0]['legs'])
    for kw in [{'subject':'Player Two'},{'point':24.5},{'key':'player_assists'},{'point':23}]:
        assert not analyze(pair('Neo.bet CA',2.2,1.7)+pair('FanDuel CA',1.7,2.2,**kw))['results']

def test_incomplete_duplicate_and_stale():
    assert not analyze(pair('Neo.bet CA',2.2,1.7)+[row('FanDuel CA','Under',2.2)])['results']
    assert not analyze(pair('Neo.bet CA',2.2,1.7)+pair('NeoBet Ontario',1.7,2.2))['results']
    assert not analyze(pair('Neo.bet CA',2.2,1.7)+[{**r,'updated':(NOW-timedelta(hours=1)).isoformat()} for r in pair('FanDuel CA',1.7,2.2)])['results']
    assert not analyze(pair('Neo.bet CA',2.2,1.7)+pair('FanDuel CA',1.7,2.2),selected={'neobet'})['results']

def test_periods_and_alt_lines():
    for k in ['q1_over_under','alternate_totals']:
        r=analyze(pair('Neo.bet CA',2.2,1.7,key=k,subject=None)+pair('FanDuel CA',1.7,2.2,key=k,subject=None))
        assert r['results'] and r['results'][0]['market']==k
    assert not analyze(pair('Neo.bet CA',2.2,1.7,key='q1_over_under',subject=None)+pair('FanDuel CA',1.7,2.2,key='q2_over_under',subject=None))['results']

def test_spreads_require_named_teams_and_complements():
    def lines(book,a,b,other=3.5): return [row(book,'Home Team',a,key='q1_handicap',point=-3.5,subject=None),row(book,'Away Team',b,key='q1_handicap',point=other,subject=None)]
    assert analyze(lines('Neo.bet CA',2.2,1.7)+lines('FanDuel CA',1.7,2.2))['results']
    assert not analyze(lines('Neo.bet CA',2.2,1.7)+lines('FanDuel CA',1.7,2.2,4.5))['results']

def test_named_outcomes_and_unsupported_keys():
    def named(book,a,b): return [row(book,'Player One Over 23.5',a,subject=None),row(book,'Player One Under 23.5',b,subject=None)]
    assert analyze(named('Neo.bet CA',2.2,1.7)+named('FanDuel CA',1.7,2.2))['results']
    assert not analyze(pair('Neo.bet CA',2.2,1.7,key='outrights')+pair('FanDuel CA',1.7,2.2,key='outrights'))['results']

def test_broad_quote_cap_and_batches(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'; calls=[]
    def get(p,path,params):
        calls.append(dict(params));return {'cost':100,'remaining':1000} if params.get('quote') else {'data':[],'meta':{'next_cursor':'more'}}
    monkeypatch.setattr(c,'get',get)
    with pytest.raises(CoverageError): c.fetch('oddsrelay','basketball_nba','all',99)
    assert len(calls)==1 and 'markets' not in calls[0]
    c.fetch('oddsrelay','basketball_nba','h2h',100)
    out=c.fetch('oddsrelay','basketball_nba','all',100)
    assert out['summary']['partial'] and len(c.batches)==1 and ('oddsrelay','basketball_nba','all') in c.batches
    assert 'markets' not in calls[-1]

def test_main_dashboard_includes_advanced_research_only(monkeypatch,tmp_path):
    from app.config import Config
    from app.sources import LiveSource
    from app.main import create_app
    from fastapi.testclient import TestClient
    monkeypatch.setenv('ODDSRELAY_KEY','test-only')
    cfg=Config(mode='live',api_key='test-only',auto_scan=False,db_path=str(tmp_path/'x.db'))
    src=LiveSource(cfg)
    data=pair('Neo.bet CA',2.2,1.7)+pair('FanDuel CA',1.7,2.2)
    def get(self,p,path,params):
        if params.get('quote'): return {'cost':10,'remaining':100}
        event={'id':'game','home_team':'Home Team','away_team':'Away Team','sport_key':'basketball_nba','competition_key':'basketball_nba','commence_time':data[0]['commence'],'bookmakers':[]}
        for book in ['Neo.bet CA','FanDuel CA']:
            event['bookmakers'].append({'title':book,'region':'ca','last_read':NOW.isoformat(),'markets':[{'key':'player_points','outcomes':[{'name':r['outcome'],'description':r['subject'],'point':r['point'],'price':r['odds']} for r in data if r['book']==book]}]})
        return {'data':[event]}
    monkeypatch.setattr(Coverage,'get',get)
    with TestClient(create_app(cfg,src,start_scheduler=False)) as t:
        h={'X-Arb-Request':'1'}
        assert t.post('/api/coverage/fetch?provider=oddsrelay&sport=basketball_nba&market=all&max_tokens=10',headers=h).status_code==200
        result=t.get('/api/research/comparison?markets=relay_all&sports=basketball_nba').json()
        assert result['advanced_prices']==0 and not result['results']
        assert result['unverified_player_coverage'][0]['prices']==4
        assert not t.get('/api/arbs?provider=oddsapi').json()
        assert not t.get('/api/research/comparison?markets=h2h&sports=basketball_nba').json()['results']
