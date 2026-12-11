from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.sources import LiveSource, CreditsLow
from arbcanada.engine import Quote, find_arbs
import pytest


def test_catalog_and_reference_isolation(tmp_path):
    cfg=Config(mode='live', api_key='fake', papi_key='', auto_scan=False, db_path=str(tmp_path/'x.db'),require_auth=True,auth_password='safe-test-password-123')
    src=LiveSource(cfg)
    calls=[]
    now=datetime.now(timezone.utc)
    def sports():
        src.client.remaining=480
        return [{'key':'icehockey_nhl','title':'NHL','active':True,'has_outrights':False}, {'key':'basketball_nba','title':'NBA','active':True,'has_outrights':False}, {'key':'futures','active':True,'has_outrights':True}, {'key':'inactive','active':False}]
    def odds(sport,regions,markets,bookmakers):
        calls.append((sport,regions,markets)); src.client.remaining-=len(markets.split(','))
        return [{'id':sport,'sport_key':sport,'home_team':'A','away_team':'B','commence_time':(now+timedelta(hours=3)).isoformat(),'bookmakers':[{'key':'book','title':'BetMGM (CA - ON)' if regions=='ca' else 'FanDuel','last_update':now.isoformat(),'markets':[{'key':'h2h','outcomes':[{'name':'A','price':1.9},{'name':'B','price':1.9}]}]}]}]
    src.client.sports=sports;src.client.odds=odds
    auth=('admin','safe-test-password-123'); headers={'X-Arb-Request':'1'}
    with TestClient(create_app(cfg,src,start_scheduler=False)) as c:
        assert c.get('/api/sports').status_code==401
        assert len(c.get('/api/sports',auth=auth).json()['sports'])==2
        body={'sports':['icehockey_nhl','basketball_nba'],'markets':['h2h','spreads','totals']}
        assert c.post('/api/ontario/scan',json=body,auth=auth).status_code==403
        res=c.post('/api/ontario/scan',json=body,auth=auth,headers=headers).json()
        assert res['error'] is None and res['events']==2 and res['last_selection']==body
        assert len(calls)==2 and all(x[1]=='ca' for x in calls)
        assert res['credits_remaining']==474
        ref=c.post('/api/reference/us',json=body,auth=auth,headers=headers).json()
        assert len(ref['quotes'])==4 and all(x['book']=='FanDuel' for x in ref['quotes'])
        assert c.get('/api/status',auth=auth).json()['book_names']==['BetMGM (CA - ON)']
        assert c.get('/api/history',auth=auth).json()==[]
        assert c.post('/api/ontario/scan',json={'sports':['upcoming','icehockey_nhl'],'markets':['h2h']},auth=auth,headers=headers).status_code==400
        assert c.post('/api/ontario/scan',json={'sports':['icehockey_nhl'],'markets':['player_points']},auth=auth,headers=headers).status_code==400


def test_selection_quota_guard(tmp_path):
    cfg=Config(mode='live',api_key='fake',db_path=str(tmp_path/'quota.db'))
    src=LiveSource(cfg)
    def sports():
        src.client.remaining=21
        return [{'key':'icehockey_nhl','active':True},{'key':'basketball_nba','active':True}]
    src.client.sports=sports
    src.client.odds=lambda *a: pytest.fail('No paid request should be made')
    with pytest.raises(CreditsLow):src.fetch_selection(['icehockey_nhl','basketball_nba'],['h2h'])


def test_push_line_not_counted():
    now=datetime.now(timezone.utc)
    rows=[Quote('e','A @ B','icehockey_nhl','totals',o,b,p,now,6,now+timedelta(hours=1)) for b,prices in [('x',[2.2,1.7]),('y',[1.7,2.2])] for o,p in zip(['Over','Under'],prices)]
    assert find_arbs(rows)==[]
