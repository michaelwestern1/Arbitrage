from datetime import datetime, timedelta, timezone
from app.advanced import analyze, market_kind
from app.config import Config
from app.sources import LiveSource
from app.main import create_app
from fastapi.testclient import TestClient
from test_v16 import fake_roster
from app.roster import Roster

NOW=datetime.now(timezone.utc)
KEY='player_pass_completions'
def market(key, subject, a, b, point=23.5, updated=NOW):
    return {'key':key,'last_update':updated.isoformat(),'outcomes':[{'name':'Over','description':subject,'price':a,'point':point},{'name':'Under','description':subject,'price':b,'point':point}]}
def event(*markets):
    return {'id':'test','sport_key':'americanfootball_nfl','home_team':'Home','away_team':'Away','commence_time':(NOW+timedelta(hours=3)).isoformat(),'bookmakers':[{'title':n,'markets':m} for n,m in markets]}
A='BetMGM (CA - ON)'; B='BetRivers (CA - ON)'

def test_player_props_same_player_line_and_stat():
    data=event((A,[market(KEY,'Player One',2.2,1.7)]),(B,[market(KEY,'Player One',1.7,2.2)]))
    r=analyze(data,{KEY},now=NOW,roster=fake_roster(NOW,'americanfootball_nfl',club='Home'))
    assert len(r['results'])==1 and r['results'][0]['subject']=='player one'
    assert r['prices']==4 and r['results'][0]['roi_pct']>0

def test_props_never_cross_players_lines_market_keys():
    data=event((A,[market(KEY,'Player One',2.2,1.7)]),(B,[market(KEY,'Player Two',1.7,2.2),market(KEY,'Player One',1.7,2.2,24.5),market('player_pass_attempts','Player One',1.7,2.2)]))
    assert not analyze(data,{KEY,'player_pass_attempts'},now=NOW)['results']

def test_push_stale_non_ontario_and_selection():
    for b,point,updated in [(B,23,NOW),(B,23.5,NOW-timedelta(hours=1)),('FanDuel',23.5,NOW)]:
        data=event((A,[market(KEY,'Player One',2.2,1.7,point)]),(b,[market(KEY,'Player One',1.7,2.2,point,updated)]))
        assert not analyze(data,{KEY},now=NOW)['results']
    data=event((A,[market(KEY,'Player One',2.2,1.7)]),(B,[market(KEY,'Player One',1.7,2.2)]))
    assert not analyze(data,{KEY},{'betmgm'},now=NOW)['results']

def test_alternate_spread_complementary_points():
    key='alternate_spreads_q1'
    def spread(a,b,p): return {'key':key,'last_update':NOW.isoformat(),'outcomes':[{'name':'Home','price':a,'point':p},{'name':'Away','price':b,'point':-p}]}
    data=event((A,[spread(2.2,1.7,-3.5)]),(B,[spread(1.7,2.2,-3.5)]))
    assert len(analyze(data,{key},now=NOW)['results'])==1
    data['bookmakers'][1]['markets']=[spread(1.7,2.2,-4.5)]
    assert not analyze(data,{key},now=NOW)['results']

def test_period_three_way_requires_draw():
    key='h2h_3_way_p1'
    def m(prices): return {'key':key,'last_update':NOW.isoformat(),'outcomes':[{'name':n,'price':p} for n,p in zip(['Home','Away','Draw'],prices)]}
    data=event((A,[m([3.5,2,2])]),(B,[m([2,3.5,3.5])]))
    assert len(analyze(data,{key},now=NOW)['results'])==1
    data['bookmakers'][1]['markets']=[m([2,3.5])]
    assert not analyze(data,{key},now=NOW)['results']

def test_catalog_and_quota(tmp_path):
    cfg=Config(mode='live',api_key='fake',auto_scan=False,db_path=str(tmp_path/'x.db'),require_auth=True,auth_password='safe-test-password-123')
    src=LiveSource(cfg); c=src.client
    def sports(): c.remaining=21; return [{'key':'americanfootball_nfl','active':True}]
    c.sports=sports
    data=event((A,[market(KEY,'Player One',2.2,1.7)]),(B,[market(KEY,'Player One',1.7,2.2)]))
    c.events=lambda sport:[data]; c.event_markets=lambda *a:data
    calls=[]
    def get(*a): calls.append(a); return data
    c.event_odds=get
    auth=('admin','safe-test-password-123'); headers={'X-Arb-Request':'1'}
    with TestClient(create_app(cfg,src,start_scheduler=False)) as t:
        p='sport=americanfootball_nfl&event_id=test'
        assert t.get('/api/advanced/events?sport=americanfootball_nfl',auth=auth).json()['events'][0]['id']=='test'
        assert t.post('/api/advanced/markets?'+p,auth=auth,headers=headers).json()['markets']==[{'key':KEY,'books':2}]
        assert t.post('/api/advanced/scan?'+p+'&markets='+KEY+'%7Cplayer_pass_attempts',auth=auth,headers=headers).status_code==400
        assert not calls
        out=t.post('/api/advanced/scan?'+p+'&markets='+KEY,auth=auth,headers=headers).json()
        assert not out['results'] and out['roster_diagnostics']['No current independent roster reference']==4
        assert len(calls)==1
        assert t.post('/api/advanced/scan?'+p+'&markets=outrights',auth=auth,headers=headers).status_code==400
        assert t.post('/api/advanced/scan?'+p+'&markets='+KEY,auth=auth).status_code==403

def test_market_shape_rules():
    for k in ['h2h_q1','spreads_p1','alternate_totals','totals_h1','team_totals','player_points','batter_hits','pitcher_strikeouts','player_pass_completions']:
        assert market_kind(k)
    for k in ['outrights','h2h_lay','player_goals_scored_over','player_fantasy_points']:
        assert market_kind(k) is None
