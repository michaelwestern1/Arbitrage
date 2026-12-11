from datetime import datetime, timedelta, timezone
from dataclasses import replace
from app.combined import combined_research
from app.coverage import parse_relay, Coverage
from arbcanada.engine import Quote

NOW=datetime(2026,12,11,12,tzinfo=timezone.utc)
START=NOW+timedelta(hours=2)

def base(book='BetMGM (CA - ON)', odds=(2.2,1.7), event='a', start=START):
    return [Quote(event,'Boston Bruins @ Toronto Maple Leafs','icehockey_nhl','h2h',out,book,o,NOW,None,start) for out,o in zip(('Toronto Maple Leafs','Boston Bruins'),odds)]

def relay(book='Neo.bet CA', odds=(1.7,2.2), start=START, event='r', league='ice_hockey_nhl', names=('Toronto','Boston'), updated=NOW):
    return {'provider':'oddsrelay','rows':parse_relay({'data':[{'id':event,'competition_key':league,'sport_key':league,'commence_time':start.isoformat(),'home_team':'Toronto','away_team':'Boston','bookmakers':[{'key':'neobet_ca','title':book,'region':'ca','last_read':updated.isoformat(),'markets':[{'key':'h2h','outcomes':[{'name':n,'price':p} for n,p in zip(names,odds)]}]}]}]})}

def calc(batches,quotes=None,**kwargs):
    return combined_research(base() if quotes is None else quotes,batches,now=NOW,**kwargs)

def test_cross_provider_conditional_result():
    d=calc([relay()]); assert d['matched_events']==1 and len(d['results'])==1
    r=d['results'][0]; assert 'not verified' in r['scope']; assert {l['provider'] for l in r['legs']}=={'oddsapi','oddsrelay'}; assert r['roi_pct']>0

def test_same_brand_not_two_books():
    assert not calc([relay(book='BetMGM Ontario')])['results']

def test_stale_excluded():
    assert not calc([relay(updated=NOW-timedelta(minutes=11))])['results']

def test_mismatched_start_or_league_no_merge():
    assert not calc([relay(start=START+timedelta(hours=2))])['results']
    assert not calc([relay(league='ice_hockey_other')])['results']

def test_incomplete_and_unselected_rejected():
    assert not calc([relay(names=('Toronto',),odds=(2.2,))])['results']
    assert not calc([relay()],selected={'betmgm'})['results']
    assert not calc([relay()],sports=set())['results']

def test_relay_only_can_compare_complete_books():
    one=relay(); two=relay(book='BET99 CA',odds=(2.2,1.7)); one['rows']+=two['rows']
    assert len(calc([one],quotes=[])['results'])==1

def test_ambiguous_event_match_refused():
    d=calc([relay()],quotes=base()+base(event='b',start=START+timedelta(minutes=5)))
    assert d['matched_events']==0 and not d['results']

def test_targeted_league_allowed():
    assert Coverage().relay_params('ice_hockey_nhl','h2h')['sports']=='ice_hockey_nhl'

def test_totals_embedded_line_and_different_lines():
    from app.combined import convert_outcome
    assert convert_outcome({'outcome':'Over 5.5 Goals'},'icehockey_nhl','a','b','totals')==('Over',5.5)
    assert convert_outcome({'outcome':'Home -1.5 Goals'},'icehockey_nhl','a','b','spreads') is None

def test_research_endpoint_reads_snapshot_without_fetch(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Config
    def get(self,*args):
        raise AssertionError('read-only route made network call')
    monkeypatch.setattr(Coverage,'get',get)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        res=c.get('/api/research/comparison?books=&sports=icehockey_nhl&markets=h2h')
        assert res.status_code==200 and res.json()['results']==[]

def test_nonmatching_team_rejected():
    r=relay(names=('Toronto','Buffalo'))
    assert not calc([r])['results']
