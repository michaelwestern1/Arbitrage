"""Offline synthetic multi-sport and completeness regression fixtures.
No live odds, credentials, or paid calls are used.
"""
from datetime import timedelta
from copy import deepcopy
import pytest
from app.combined import team, convert_outcome, combined_research
from app.coverage import Coverage, parse_relay
from app.relay_advanced import parse, analyze_relay
from arbcanada.engine import Quote
from test_v13 import NOW, START, relay, base
from test_v16 import row, pair, fake_roster, NOW as ADV_NOW

@pytest.mark.parametrize('league,alias,canonical',[
 ('basketball_nba','LAL Lakers','los angeles lakers'),
 ('basketball_nba','GSW Warriors','golden state warriors'),
 ('basketball_nba','TOR Raptors','toronto raptors'),
 ('americanfootball_nfl','GB Packers','green bay packers'),
 ('americanfootball_nfl','KC Chiefs','kansas city chiefs'),
 ('americanfootball_nfl','NYJ Jets','new york jets'),
 ('baseball_mlb','NYY Yankees','new york yankees'),
 ('baseball_mlb','TOR Blue Jays','toronto blue jays'),
 ('baseball_mlb','CWS White Sox','chicago white sox'),
])
def test_explicit_aliases(league,alias,canonical):
    assert team(alias,league)==canonical
    assert convert_outcome({'outcome':alias},league,canonical,'other','h2h')==(canonical,None)

@pytest.mark.parametrize('league,alias', [('basketball_nba','Los Angeles'),('americanfootball_nfl','New York'),('baseball_mlb','Chicago'),('basketball_nba','NYJ Jets'),('baseball_mlb','TOR Raptors')])
def test_ambiguous_or_wrong_league_aliases(league,alias):
    assert team(alias,league)==alias.lower()

@pytest.mark.parametrize('league,home,away,label,unit',[
 ('basketball_nba','los angeles lakers','boston celtics','LAL Lakers','Points'),
 ('americanfootball_nfl','green bay packers','chicago bears','GB Packers','Points'),
 ('baseball_mlb','toronto blue jays','new york yankees','TOR Blue Jays','Runs'),
 ('soccer_epl','arsenal','chelsea','Arsenal','Goals'),
])
def test_sport_units_and_conflicts(league,home,away,label,unit):
    assert convert_outcome({'outcome':label+' -1.5 '+unit,'point':-1.5},league,home,away,'spreads')==(home,-1.5)
    wrong='Runs' if unit!='Runs' else 'Points'
    assert convert_outcome({'outcome':label+' -1.5 '+wrong,'point':-1.5},league,home,away,'spreads') is None
    assert convert_outcome({'outcome':label+' -1.5 '+unit,'point':1.5},league,home,away,'spreads') is None
    assert convert_outcome({'outcome':'Over 5.5 '+wrong},league,home,away,'totals') is None
    # V23 adds NFL and synthetic NBA positional support; MLB and soccer remain unsupported.
    expected=(home,-1.5) if league in ('americanfootball_nfl','basketball_nba') else None
    assert convert_outcome({'outcome':'Home -1.5 '+unit,'point':-1.5},league,home,away,'spreads',source='oddsrelay')==expected

@pytest.mark.parametrize('league,rawleague,home,away,h_alias,a_alias',[
 ('basketball_nba','basketball_usa_nba','Los Angeles Lakers','Boston Celtics','LAL Lakers','BOS Celtics'),
 ('americanfootball_nfl','american_football_nfl','Green Bay Packers','Chicago Bears','GB Packers','CHI Bears'),
 ('baseball_mlb','baseball_usa_mlb','Toronto Blue Jays','New York Yankees','TOR Blue Jays','NYY Yankees'),
])
def test_cross_provider_identity_simulated(league,rawleague,home,away,h_alias,a_alias):
    quotes=[Quote('a',away+' @ '+home,league,'h2h',n,'BetMGM (CA - ON)',1.9,NOW,None,START) for n in (home,away)]
    r=relay(odds=(1.9,1.9),league=rawleague,names=(h_alias,a_alias))
    for x in r['rows']: x.update(home=h_alias,away=a_alias,event_name=a_alias+' @ '+h_alias)
    d=combined_research(quotes,[r],now=NOW)
    assert d['matched_events']==1 and d['candidate_prices']==4 and d['rejected_prices']==0


def test_reverse_orientation_not_joined():
    r=relay()
    for x in r['rows']: x.update(home='Boston',away='Toronto',event_name='Toronto @ Boston')
    d=combined_research(base(),[r],now=NOW)
    assert d['matched_events']==0 and not d['results']


def test_conflicting_duplicate_excludes_book_market():
    r=relay(odds=(1.9,1.9)); duplicate=deepcopy(r['rows'][0]); duplicate['odds']=2.3; r['rows'].append(duplicate)
    d=combined_research([], [r],now=NOW)
    assert d['candidate_prices']==0
    assert d['other_exclusions']['Conflicting same-time quote (market prices)']==2


def test_duplicate_and_newer_quote():
    r=relay(odds=(1.9,1.9)); r['rows'].append(deepcopy(r['rows'][0]));
    assert combined_research([], [r],now=NOW)['candidate_prices']==2
    newer=deepcopy(r['rows'][0]); newer['odds']=1.8; newer['updated']=(NOW+timedelta(seconds=1)).isoformat(); r['rows'].append(newer)
    d=combined_research([], [r],now=NOW+timedelta(seconds=1)); assert d['candidate_prices']==2
    assert next(l['odds'] for l in d['comparisons'][0]['legs'] if l['outcome']=='toronto maple leafs')==1.8

@pytest.mark.parametrize('offset',[-601,1])
def test_stale_and_future_quotes_excluded(offset):
    d=combined_research([], [relay(updated=NOW+timedelta(seconds=offset))],now=NOW)
    assert d['candidate_prices']==0 and d['rejected_prices']==2

@pytest.mark.parametrize('subject,embedded,expected',[
 ('José Example','Jose Example','jose example'),
 ('Player One Jr.','Player One Jr','player one jr'),
 ('Player One Jr.','Player One',None),
 ('J. Example','John Example',None),
 ('Player One','Player Two',None),
])
def test_player_identity(subject,embedded,expected):
    r={'outcome':embedded+' Over 2.5','subject':subject,'point':2.5}
    got=parse(r,'basketball_nba','a','b','player')
    assert (got[2] if got else None)==expected


def test_player_market_and_period_separation():
    a=pair('Neo.bet CA',1.9,1.9,key='player_points')+pair('FanDuel CA',1.9,1.9,key='player_assists')
    d=analyze_relay([{'provider':'oddsrelay','summary':{'market':'all'},'rows':a}],now=ADV_NOW,roster=fake_roster(ADV_NOW))
    assert len(d['comparisons'])==2 and all(len({l['book'] for l in v['legs']})==1 for v in d['comparisons'])


def test_pagination_flags_retained_per_batch(monkeypatch):
    c=Coverage(); c.keys['oddsrelay']='fake'; calls=[]
    def get(p,path,params):
        calls.append(dict(params))
        if params.get('quote'): return {'cost':10,'remaining':1000}
        if params['markets']=='h2h': return {'data':[],'meta':{'next_cursor':'next'}}
        return {'data':[{}]*100,'meta':{}}
    monkeypatch.setattr(c,'get',get)
    c.fetch('oddsrelay','basketball_nba','h2h',10)
    c.fetch('oddsrelay','basketball_nba','totals',10)
    batches={x['market']:x for x in c.status()['batches']}
    assert batches['h2h']['partial'] and batches['h2h']['page_status']=='more pages reported'
    assert batches['totals']['page_events']==100 and 'unknown' in batches['totals']['page_status']
    assert len(calls)==4 and not any('cursor' in x for x in calls)
