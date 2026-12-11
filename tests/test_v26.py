from datetime import datetime, timedelta, timezone
import pytest
from app.combined import team, convert_outcome, combined_research
from app.relay_advanced import parse_detail, analyze_relay
from app.coverage import parse_relay
from test_v16 import pair, analyze, NOW
from test_v25 import NBA

@pytest.mark.parametrize('label,expected',[('Celtics','boston celtics'),('Spurs','san antonio spurs'),('Kings','kings')])
def test_recorded_nba_nicknames(label,expected):
    assert team(label,NBA)==expected
    if label!='Kings':
        assert convert_outcome({'outcome':label},NBA,'boston celtics','san antonio spurs','h2h')==(expected,None)
        assert team(label,'icehockey_nhl')==label.lower()

@pytest.mark.parametrize('patch,reason',[
    ({'subject':None},'Missing named subject'),
    ({'subject':'Example'},'Incomplete player name'),
    ({'subject':{'name':'Player One'}},'Invalid structured subject'),
    ({'outcome':'Player Two Over 23.5'},'Conflicting subject names'),
    ({'player_name':'Player Two'},'Conflicting player name metadata'),
    ({'player_team':'Other Team'},'Player team not in fixture'),
    ({'outcome':'Over 23.5 Rebounds'},'Statistic unit conflicts with market key'),
    ({'outcome':'Over 24.5'},'Conflicting numeric lines'),
    ({'point':True},'Invalid numeric line'),
    ({'point':23},'Unsupported or push-capable advanced line'),
    ({'point':'nan'},'Unsupported or push-capable advanced line'),
    ({'outcome':'Yes'},'Unrecognized over/under format'),
])
def test_detailed_rejection(patch,reason):
    row=pair('FanDuel CA',1.9,1.9)[0]; row.update(patch)
    assert parse_detail(row,NBA,'home team','away team','subject')==(None,reason)
    r=analyze([row]); assert r['rejection_reasons']=={reason:1}
    assert r['advanced_rejection_samples'][0]['reason']==reason
    assert r['advanced_rejections_by_market'][0]['count']==1

@pytest.mark.parametrize('patch',[{'player_id':'p2'},{'player_team':'Away Team'}])
def test_conflicting_identity_metadata(patch):
    a=pair('FanDuel CA',1.9,1.9,player_id='p1',player_team='Home Team')
    b=pair('Neo.bet CA',1.9,1.9,player_id='p1',player_team='Home Team')
    for row in b: row.update(patch)
    r=analyze(a+b)
    assert r['candidate_prices']==0
    assert r['rejection_reasons']['Conflicting player identity metadata']==4


def test_same_id_different_names():
    r=analyze(pair('FanDuel CA',1.9,1.9,player_id='p1')+pair('Neo.bet CA',1.9,1.9,player_id='p1',subject='Player Two'))
    assert r['candidate_prices']==0


def test_metadata_counts_not_roster_verification():
    r=analyze(pair('FanDuel CA',1.9,1.9,player_id='p1',player_team='Home Team')+pair('Neo.bet CA',1.9,1.9))
    assert r['candidate_prices']==4
    assert r['advanced_identity_diagnostics']['Parsed player prices without provider player ID']==2
    assert r['advanced_identity_diagnostics']['Parsed player prices with fixture-consistent team metadata']==2


def test_samples_bounded():
    r=analyze([dict(pair('FanDuel CA',1.9,1.9)[0],subject=None) for _ in range(70)])
    assert r['rejection_reasons']['Missing named subject']==70
    assert len(r['advanced_rejection_samples'])==50


def test_team_total_side_separation():
    r=dict(pair('FanDuel CA',1.9,1.9)[0],market='team_total_home',subject='Away Team')
    assert parse_detail(r,NBA,'home team','away team','team')[0] is None
    r['subject']='Home Team'; assert parse_detail(r,NBA,'home team','away team','team')[0] is not None


def test_suffix_stat_separation():
    r=dict(pair('FanDuel CA',1.9,1.9)[0],outcome='Over 23.5 Points')
    assert parse_detail(r,NBA,'home team','away team','subject')[0] is not None
    r['market']='player_assists'; assert parse_detail(r,NBA,'home team','away team','subject')[0] is None


def test_touchdowns_separate_from_point_totals():
    r=dict(pair('FanDuel CA',1.9,1.9)[0],sport='americanfootball_nfl',competition='americanfootball_nfl',market='over_under',outcome='Over 5.5 Touchdowns',point=5.5)
    d=combined_research([], [dict(provider='oddsrelay',rows=[r])],now=NOW)
    assert d['candidate_prices']==0 and d['other_exclusions']['Touchdown totals (distinct from point totals; unsupported)']==1


def test_preserve_optional_player_metadata():
    e=dict(id='event',home_team='Boston Celtics',away_team='San Antonio Spurs',sport_key=NBA,competition_key='basketball_usa_nba_competition',commence_time=(NOW+timedelta(hours=3)).isoformat(),bookmakers=[dict(title='FanDuel CA',region='ca',last_read=NOW.isoformat(),markets=[dict(key='player_points',outcomes=[dict(name='Over 23.5',point=23.5,price=1.9,description='Player One',player_name='Player One',player_id='p1',player_team='Boston Celtics')])])])
    r=parse_relay({'data':[e]})[0]; assert (r['player_id'],r['player_name'],r['player_team'])==('p1','Player One','Boston Celtics')
