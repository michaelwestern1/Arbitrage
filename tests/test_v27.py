"""Roster audit with recorded name variant, otherwise synthetic odds and fixtures."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
import pytest
from app.roster import Roster, DEFAULT_PATH
from app.relay_advanced import analyze_relay
from app.advanced import analyze
from app.relay_markets import compatible_player_stat
from test_v16 import pair
from test_v15 import event,market,A,B,KEY,NOW as NFL_NOW

NOW=datetime(2026,12,11,23,tzinfo=timezone.utc)
START=NOW+timedelta(hours=23)
NBA='basketball_nba'

def ref(**changes):
    return dict(league=NBA,name='Jaime Jaquez Jr.',aliases=['Jaime Jaquez'],id='nba:1631170',team='Milwaukee Bucks',observed_on='2026-12-11',source='https://www.nba.com/player/1631170/bio')|changes

def rows(name='Jaime Jaquez',embedded='Jaime Jaquez Jr.',home='Memphis Grizzlies',away='Milwaukee Bucks',key='player_points',**changes):
    r=pair('BetRivers CA',1.9,1.9,key=key,subject=name,point=13.5)
    for row,side in zip(r,('Over','Under')):
        row.update(home=home,away=away,event_name=f'{away} @ {home}',event_id='synthetic-game',updated=NOW.isoformat(),commence=START.isoformat(),outcome=f'{embedded}: {side} 13.5 Points')
        row.update(changes)
    return r

def run(r,roster=None,now=NOW):
    return analyze_relay([dict(provider='oddsrelay',summary={'market':'all'},rows=r)],now=now,roster=roster)

def test_recorded_alias_matches_dated_reference():
    d=run(rows(),Roster.load(DEFAULT_PATH))
    assert d['candidate_prices']==2 and not d['rejection_reasons']
    e=d['comparisons'][0]['roster_reference']
    assert e['name']=='jaime jaquez jr' and e['team']=='milwaukee bucks' and e['observed_on']=='2026-12-11'
    assert e['source'].startswith('https://www.nba.com/')

@pytest.mark.parametrize('name,embedded',[('Other Player','Other Player'),('Jaime Jaquez Sr.','Jaime Jaquez Sr.'),('Jaime Jaquez Junior','Jaime Jaquez Junior')])
def test_unknown_names_held(name,embedded):
    d=run(rows(name,embedded),Roster([ref()]))
    assert not d['candidate_prices'] and not d['comparisons'] and not d['results']
    assert d['unverified_player_coverage'][0]['prices']==2

@pytest.mark.parametrize('day',['2026-12-08','2026-12-12'])
def test_stale_future_reference_is_not_used(day):
    d=run(rows('Jaime Jaquez Jr.','Jaime Jaquez Jr.'),Roster([ref(observed_on=day)]))
    assert not d['candidate_prices'] and d['unverified_player_coverage'][0]['prices']==2

def test_future_event_outside_reference_window():
    d=run(rows('Jaime Jaquez Jr.','Jaime Jaquez Jr.',commence=(NOW+timedelta(days=3)).isoformat()),Roster([ref()]))
    assert not d['candidate_prices'] and d['unverified_player_coverage'][0]['prices']==2

def test_wrong_fixture_team_excluded():
    d=run(rows(home='Boston Celtics',away='San Antonio Spurs'),Roster([ref()]))
    assert not d['candidate_prices'] and d['rejection_reasons']['Roster reference team not in fixture']==2

def test_provider_team_conflicts_with_reference():
    d=run(rows(player_team='Memphis Grizzlies'),Roster([ref()]))
    assert not d['candidate_prices'] and d['rejection_reasons']['Provider team conflicts with roster reference']==2

def test_ambiguous_roster_identity_not_used():
    d=run(rows('Jaime Jaquez Jr.','Jaime Jaquez Jr.'),Roster([ref(),ref(id='other',team='Memphis Grizzlies')]))
    assert not d['candidate_prices'] and d['rejection_reasons']['Ambiguous independent roster identity']==2

def test_conflicting_names_remain_rejected():
    d=run(rows(embedded='Jaime Jaquez Sr.'),Roster([ref()]))
    assert d['rejection_reasons']['Conflicting subject names']==2

def test_roster_load_invalid_or_missing(tmp_path):
    p=tmp_path/'roster.json'
    assert Roster.load(p).error
    p.write_text(json.dumps({'schema':1,'players':[ref(name={})]}))
    assert Roster.load(p).error
    d=run(rows('Jaime Jaquez Jr.','Jaime Jaquez Jr.'),Roster.load(p))
    assert d['unverified_player_coverage'][0]['prices']==2 and not d['results']

@pytest.mark.parametrize('league,key,ok',[(NBA,'player_points',True),(NBA,'player_goals',False),('icehockey_nhl','player_assists',True),('icehockey_nhl','player_rebounds',False),('americanfootball_nfl','player_receptions',True),('americanfootball_nfl','player_points',False),('baseball_mlb','player_hits',True),('baseball_mlb','player_assists',False)])
def test_league_stat_classification(league,key,ok):
    assert compatible_player_stat(league,key)==ok

def test_unclassified_stat_excluded():
    d=run(rows(key='player_goals'),Roster([ref()]))
    assert d['rejection_reasons']['Player statistic not classified for league']==2

def test_no_roster_default_applies_to_event_level_provider():
    d=analyze(event((A,[market(KEY,'Player One',1.9,1.9)]),(B,[market(KEY,'Player One',1.9,1.9)])),{KEY},now=NFL_NOW)
    assert not d['prices'] and not d['results'] and not d['comparisons']
    assert d['roster_diagnostics']['No current independent roster reference']==4
