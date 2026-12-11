"""Recorded NFL input-format regressions and synthetic settlement/identity checks.
The recorded fixture contains labels and lines, not live prices or API credentials.
"""
from pathlib import Path
import json
import pytest
from app.combined import convert_outcome, combined_research, team, OTHER_TEAMS
from app.coverage import parse_relay
from test_v13 import NOW, START

NFL='americanfootball_nfl'
H='cincinnati bengals'; A='kansas city chiefs'
ROWS=json.loads(Path(__file__).with_name('v23_nfl_examples.json').read_text())

@pytest.mark.parametrize('r',ROWS,ids=[f"{i}-{r['market']}-{r['outcome']}" for i,r in enumerate(ROWS)])
def test_recorded_nfl_input(r):
    h,a=r['home'].lower(),r['away'].lower()
    if r['market']=='spreads':
        expected=h if r['outcome'].startswith('Home ') else a
    else:
        # Every recorded moneyline label includes the unique nickname.
        expected,=[t for t in (h,a) if t.split()[-1]==r['outcome'].lower().split()[-1]]
    assert convert_outcome({**r,'event_name':r['away']+' @ '+r['home']},NFL,h,a,r['market'],source='oddsrelay')==(expected,r['point'])

@pytest.mark.parametrize('full',[row.split('|')[1] for row in OTHER_TEAMS[NFL].split(';')])
def test_all_nfl_nicknames(full):
    assert team(full.split()[-1],NFL)==full.lower()

@pytest.mark.parametrize('outcome,point,source,home,away,event',[
    ('Home -2.5 Goals',-2.5,'oddsrelay',H,A,''),
    ('Home -2.5 Points',2.5,'oddsrelay',H,A,''),
    ('Home -2.5 Points',None,'oddsrelay',H,A,''),
    ('Home 2.5 Points',2.5,'oddsrelay',H,A,''),
    ('Home -2.5 Points regulation',-2.5,'oddsrelay',H,A,''),
    ('Home -2.5 Points',-2.5,'pingodds',H,A,''),
    ('Home -2.5 Points',-2.5,'oddsrelay',H,H,''),
    ('Home -2.5 Points',-2.5,'oddsrelay',H,'unknown',''),
    ('Home -2.5 Points',-2.5,'oddsrelay',H,A,'Cincinnati Bengals @ Kansas City Chiefs'),
    ('Away -2.5 Points',True,'oddsrelay',H,A,''),
    ('Away -2.5 Points',float('inf'),'oddsrelay',H,A,''),
])
def test_position_safeguards(outcome,point,source,home,away,event):
    assert convert_outcome({'outcome':outcome,'point':point,'event_name':event},NFL,home,away,'spreads',source=source) is None

@pytest.mark.parametrize('label',['New York','Los Angeles','NY','LA','KC','Giants Rams'])
def test_ambiguous_labels_not_guessed(label):
    assert team(label,NFL)==label.lower()
    assert convert_outcome({'outcome':label},NFL,'new york giants','los angeles rams','h2h') is None


def batch(labels,points,league='american_football_nfl',home='Cincinnati Bengals',away='Kansas City Chiefs'):
    return {'provider':'oddsrelay','rows':parse_relay({'data':[{'id':'synthetic','sport_key':league,'competition_key':league,'home_team':home,'away_team':away,'commence_time':START.isoformat(),'bookmakers':[{'key':'synthetic_ca','title':'Synthetic CA','region':'ca','last_read':NOW.isoformat(),'markets':[{'key':'handicap','outcomes':[{'name':label,'point':point,'price':1.9} for label,point in zip(labels,points)]}]}]}]})}

@pytest.mark.parametrize('p',[-10.5,-2.5,-0.5,0.5,2.5,10.5])
def test_nfl_complete_pair(p):
    d=combined_research([], [batch([f'Home {p:+g} Points',f'Away {-p:+g} Points'],[p,-p])],now=NOW)
    assert d['rejected_prices']==0 and d['candidate_prices']==2 and d['comparison_count']==1
    assert {l['outcome']:l['point'] for l in d['comparisons'][0]['legs']}=={H:p,A:-p}

@pytest.mark.parametrize('p',[-10,-3,0,3,10])
def test_integer_push_lines_still_excluded(p):
    d=combined_research([], [batch([f'Home {p:+g} Points',f'Away {-p:+g} Points'],[p,-p])],now=NOW)
    assert d['rejected_prices']==0 and d['candidate_prices']==0 and not d['results']
    assert d['other_exclusions']['Unsupported or push-capable line']==2

@pytest.mark.parametrize('points',[(2.5,2.5),(2.5,-3.5)])
def test_incompatible_lines_not_paired(points):
    d=combined_research([], [batch([f'Home {points[0]:+g} Points',f'Away {points[1]:+g} Points'],points)],now=NOW)
    assert d['candidate_prices']==0 and not d['results']

@pytest.mark.parametrize('p',[-7.5,7.5])
def test_nba_synthetic_positional_pair(p):
    d=combined_research([], [batch([f'Home {p:+g} Points',f'Away {-p:+g} Points'],[p,-p],league='basketball_usa_nba',home='Los Angeles Lakers',away='Boston Celtics')],now=NOW)
    assert d['rejected_prices']==0 and d['candidate_prices']==2
    assert {l['outcome']:l['point'] for l in d['comparisons'][0]['legs']}=={'los angeles lakers':p,'boston celtics':-p}
