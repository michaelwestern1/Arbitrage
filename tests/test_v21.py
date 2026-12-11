import pytest
from app.combined import convert_outcome, combined_research
from test_v19 import batch, H, A, L
from test_v13 import NOW

# Distinct label/point combinations in the V20 diagnostic export, including
# both signs for both sides. Prices in integration fixtures are synthetic.
@pytest.mark.parametrize('label,point,expected',[
    (f'{side} {p:+g} Goals',p,(team,p))
    for side,team,points in [('Away',A,[1.5,2.5,3.5,4.5,-1.5,-2.5]),
                             ('Home',H,[-1.5,-2.5,-3.5,-4.5,1.5,2.5])]
    for p in points
])
def test_recorded_positional_labels(label,point,expected):
    assert convert_outcome({'outcome':label,'point':point,'event_name':'New York Islanders @ Carolina Hurricanes'},L,H,A,'spreads',source='oddsrelay')==expected

@pytest.mark.parametrize('label,point',[
    ('Home -4.5 Goals',4.5),('Away +4.5 Goals',None),
    ('Home 4.5 Goals',4.5),('Home -4.5 Points',-4.5),
    ('Home -4.5 Goals regulation',-4.5),('Away +4.5 Goals',True),
    ('Home -4.5 Goals',float('nan')),('Home',-4.5),
])
def test_reject_ambiguous_positional_lines(label,point):
    assert convert_outcome({'outcome':label,'point':point},L,H,A,'spreads',source='oddsrelay') is None

@pytest.mark.parametrize('source,league,home,away,event',[
    ('pingodds',L,H,A,''),(None,L,H,A,''),
    ('oddsrelay','basketball_nba',H,A,''),
    ('oddsrelay',L,'',A,''),('oddsrelay',L,H,H,''),
    ('oddsrelay',L,H,'unknown',''),
    ('oddsrelay',L,H,A,'Carolina Hurricanes @ New York Islanders'),
])
def test_reject_unverified_position(source,league,home,away,event):
    assert convert_outcome({'outcome':'Home -4.5 Goals','point':-4.5,'event_name':event},league,home,away,'spreads',source=source) is None

@pytest.mark.parametrize('point',[-4.5,4.5,-1.5,1.5])
def test_full_positional_market_round_trip(point):
    b=batch([f'Home {point:+g} Goals',f'Away {-point:+g} Goals'],[point,-point])
    d=combined_research([], [b],now=NOW)
    assert d['candidate_prices']==2 and d['comparison_count']==1 and d['rejected_prices']==0
    assert not d['results']
    assert {l['outcome']:l['point'] for l in d['comparisons'][0]['legs']}=={H:point,A:-point}

@pytest.mark.parametrize('labels,points',[
    (['Home -4.5 Goals','Away +3.5 Goals'],[-4.5,3.5]),
    (['Home -4.5 Goals','Away -4.5 Goals'],[-4.5,-4.5]),
    (['Home -4 Goals','Away +4 Goals'],[-4,4]),
])
def test_incompatible_markets_not_compared(labels,points):
    d=combined_research([], [batch(labels,points)], now=NOW)
    assert not d['results'] and d['comparison_count']==0 and d['candidate_prices']==0

def test_conflicting_same_source_event_orientation():
    b=batch(['Home -4.5 Goals','Away +4.5 Goals'],[-4.5,4.5])
    b['rows'][1].update(home='New York Islanders',away='Carolina Hurricanes')
    d=combined_research([], [b],now=NOW)
    assert d['candidate_prices']==0 and d['comparison_count']==0
