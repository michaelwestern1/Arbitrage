"""Offline NBA league-key regression tests; variants are synthetic unless documented."""
from datetime import timedelta
from dataclasses import replace
import pytest
from app.combined import resolve_league, nba_fixture_index, combined_research, team
from app.relay_advanced import analyze_relay
from app.coverage import parse_relay
from arbcanada.engine import Quote
from test_v13 import NOW, START
NBA='basketball_nba'
H='Boston Celtics'; A='Los Angeles Lakers'

def base(event='nba1',start=START):
    return [Quote(event,A+' @ '+H,NBA,'h2h',t,'BetMGM (CA - ON)',1.9,NOW,None,start) for t in (H,A)]

def event(competition='basketball_usa_nba',sport='basketball_nba',home=H,away=A,start=START,market='h2h'):
    outcomes={'h2h':[{'name':'BOS Celtics','price':1.9},{'name':'LA Lakers','price':1.9}],
      'handicap':[{'name':'Home -2.5 Points','point':-2.5,'price':1.9},{'name':'Away +2.5 Points','point':2.5,'price':1.9}],
      'over_under':[{'name':'Over 210.5 Points','point':210.5,'price':1.9},{'name':'Under 210.5 Points','point':210.5,'price':1.9}],
      'player_points':[{'name':'Over 23.5','point':23.5,'description':'Sample Player','price':1.9},{'name':'Under 23.5','point':23.5,'description':'Sample Player','price':1.9}]}[market]
    return {'id':'relay1','sport_key':sport,'competition_key':competition,'home_team':home,'away_team':away,'commence_time':start.isoformat(),'bookmakers':[{'key':'synthetic_ca','title':'Synthetic CA','region':'ca','last_read':NOW.isoformat(),'markets':[{'key':market,'outcomes':outcomes}]}]}

def batch(**kwargs):
    return {'provider':'oddsrelay','summary':{'market':'all'},'rows':parse_relay({'data':[event(**kwargs)]})}

@pytest.mark.parametrize('comp,sport',[(None,NBA),('basketball_usa_nba',NBA),(' Basketball-USA-NBA ',NBA),('NBA','Basketball'),('basketball_united_states_nba','basketball'),('basketball_usa_nba_regular_season',NBA),('NBA playoffs',NBA),('national basketball association',NBA)])
def test_explicit_mapping(comp,sport):
    assert resolve_league(batch(competition=comp,sport=sport)['rows'][0],'oddsrelay')[0]==NBA

@pytest.mark.parametrize('comp',['basketball','unknown','12345','12345678-abcd-1234-abcd-1234567890ab'])
def test_corroborated_fallback(comp):
    b=batch(competition=comp)
    r=combined_research(base(),[b],sports={NBA},now=NOW)
    assert r['candidate_prices']==4 and r['matched_events']==1
    assert r['league_mapping_diagnostics'][0]['status']=='Corroborated NBA sport fallback'
    assert r['league_mapping_diagnostics'][0]['count']==2
    assert combined_research([], [b],sports={NBA},now=NOW)['candidate_prices']==0

@pytest.mark.parametrize('comp,sport',[('basketball_ncaab',NBA),('basketball_wnba',NBA),('basketball_nba_g_league',NBA),('basketball_nba_summer_league',NBA),('basketball_euroleague',NBA),('basketball_usa_nba','basketball_wnba'),('unknown','basketball'),('unknown','basketball_wnba')])
def test_do_not_override_other_league(comp,sport):
    b=batch(competition=comp,sport=sport)
    r=combined_research(base(),[b],sports={NBA},now=NOW)
    assert r['candidate_prices']==0 and r['matched_events']==0
    d=r['league_mapping_diagnostics'][0]
    assert d['sport_key']==sport and d['competition_key']==comp and d['count']==2

@pytest.mark.parametrize('kwargs,quotes',[
    ({'home':A,'away':H},base()),({'start':START+timedelta(minutes=11)},base()),
    ({},base()+base('nba2',START+timedelta(minutes=5))),({'home':'Unknown Club'},base())])
def test_fallback_requires_unique_ordered_fixture(kwargs,quotes):
    r=combined_research(quotes,[batch(competition='unknown',**kwargs)],sports={NBA},now=NOW)
    assert r['candidate_prices']==0 and not r['matched_events']

@pytest.mark.parametrize('market',['h2h','handicap','over_under'])
def test_nba_full_pipeline(market):
    r=combined_research([], [batch(competition=' Basketball-USA-NBA ',market=market)],sports={NBA},now=NOW)
    assert r['candidate_prices']==2 and r['rejected_prices']==0
    assert r['coverage'][0]['sport']==NBA

@pytest.mark.parametrize('comp',['basketball_usa_nba',' Basketball-USA-NBA ','unknown'])
def test_advanced_uses_same_resolution(comp):
    b=batch(competition=comp,market='player_points')
    r=analyze_relay([b],sports={NBA},now=NOW,base=base())
    assert r['candidate_prices']==0 and r['unverified_player_coverage'][0]['sport']==NBA and r['unverified_player_coverage'][0]['prices']==2
    if comp=='unknown': assert analyze_relay([b],sports={NBA},now=NOW)['candidate_prices']==0

def test_advanced_wrong_competition():
    assert analyze_relay([batch(competition='basketball_wnba',market='player_points')],sports={NBA},now=NOW,base=base())['candidate_prices']==0

@pytest.mark.parametrize('alias,expected',[('LA Lakers','los angeles lakers'),('LA Clippers','los angeles clippers'),('Trail Blazers','portland trail blazers'),('Kings','kings'),('Los Angeles','los angeles')])
def test_nba_aliases(alias,expected):
    assert team(alias,NBA)==expected
