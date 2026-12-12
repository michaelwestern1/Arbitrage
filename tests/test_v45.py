from datetime import datetime,timedelta,timezone
from app.league_reference import LeagueReference, parse, NBA, NHL
from arbcanada.engine import Quote, analyze_markets, market_views, find_arbs
from app.combined import combined_research
from test_v41 import canadian_pair
from test_v34 import NOW
import pytest

@pytest.mark.parametrize('league',[NBA,NHL])
def test_schedule_diagnostics(league):
    now=datetime(2026,12,12,tzinfo=timezone.utc); start=now+timedelta(hours=3)
    if league==NBA:
        payload={'leagueSchedule':{'leagueId':'00','gameDates':[{'games':[{'gameStatus':1,'gameId':'1','gameDateTimeUTC':start.isoformat(),'homeTeam':{'teamTricode':'BOS'},'awayTeam':{'teamTricode':'TOR'}}]}]}}
        h,a='Boston Celtics','Toronto Raptors'
    else:
        payload={'gameWeek':[{'games':[{'gameState':'FUT','gameScheduleState':'OK','gameType':2,'id':1,'startTimeUTC':start.isoformat(),'homeTeam':{'abbrev':'BOS'},'awayTeam':{'abbrev':'TOR'}}]}]}
        h,a='Boston Bruins','Toronto Maple Leafs'
    rows,skipped=parse(league,payload,now); assert skipped==0 and len(rows)==1
    ref=LeagueReference(); ref.snapshots[league]=(now,rows,skipped)
    q=Quote('q',a+' @ '+h,league,'h2h',h,'test',2,now,None,start+timedelta(minutes=10))
    def stats(qs,at): return next(x for x in ref.review(qs,[],at) if x['league']==league and x['provider']=='oddsapi')
    assert stats([q,q],now)['matched']==1
    from dataclasses import replace
    assert stats([q,replace(q,event_id='q2')],now)['ambiguous']==2
    assert stats([replace(q,commence=start+timedelta(minutes=11))],now)['unmatched']==1
    assert stats([q],now+timedelta(hours=13))['state']=='stale'

def test_single_pass_identical():
    start=NOW+timedelta(hours=1)
    quotes=[Quote('1','B @ A','basketball_nba','h2h',side,book,price,NOW,None,start) for side,book,price in [('A','a',2.2),('B','b',2.1),('A','b',1.8),('B','a',1.8)]]
    views,arbs=analyze_markets(quotes,now=NOW)
    assert views==market_views(quotes,now=NOW) and arbs==find_arbs(quotes,now=NOW)

def test_coverage_counts():
    result=combined_research([], [canadian_pair()],now=NOW,canada_first=True)
    assert sum(x['prices'] for x in result['book_market_coverage'])==result['candidate_prices']

def test_routes_no_network(tmp_path,monkeypatch):
    from app.main import create_app
    from app.config import Config
    from fastapi.testclient import TestClient
    def unavailable(*args,**kwargs): raise ValueError('offline')
    monkeypatch.setattr(LeagueReference,'refresh',unavailable)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        assert c.post('/api/reference/league/nba/schedule').status_code==502
        assert c.post('/api/reference/league/mlb/schedule').status_code==404
        result=c.get('/api/research/comparison?detail=true').json()
        assert len(result['league_fixture_reference'])==8
        assert all(x['state']=='not loaded' for x in result['league_fixture_reference'])
