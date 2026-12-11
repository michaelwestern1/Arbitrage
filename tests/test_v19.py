from datetime import timedelta
import pytest
from app.combined import convert_outcome
from app.coverage import parse_relay
from app.combined import combined_research
from test_v13 import NOW, START

H='carolina hurricanes'; A='new york islanders'; L='icehockey_nhl'

@pytest.mark.parametrize('label,point,expected',[
    ('Carolina Hurricanes −4.5',-4.5,(H,-4.5)),
    ('New York Islanders 4.5',4.5,(A,4.5)),
    ('Carolina Hurricanes −4.5',None,(H,-4.5)),
    ('New York Islanders 4.5',None,None),
    ('New York Islanders 4.5',-4.5,None),
    ('Carolina Hurricanes −4.5',4.5,None),
    ('Carolina Hurricanes',float('inf'),None),
    ('Home -4.5',-4.5,None),
    ('Carolina Hurricanes',True,None),
])
def test_spread_display_format(label,point,expected):
    assert convert_outcome({'outcome':label,'point':point},L,H,A,'spreads')==expected

def batch(labels,points):
    return {'provider':'oddsrelay','rows':parse_relay({'data':[{'id':'synthetic','sport_key':'ice_hockey_nhl','competition_key':'ice_hockey_nhl','home_team':'Carolina Hurricanes','away_team':'New York Islanders','commence_time':START.isoformat(),'bookmakers':[{'key':'synthetic_ca','title':'Synthetic CA','region':'ca','last_read':NOW.isoformat(),'markets':[{'key':'handicap','outcomes':[{'name':label,'point':point,'price':1.9} for label,point in zip(labels,points)]}]}]}]})}

def test_complete_synthetic_alternate_line_processed():
    data=combined_research([], [batch(['Carolina Hurricanes −4.5','New York Islanders 4.5'],[-4.5,4.5])],now=NOW)
    assert data['candidate_prices']==2
    assert data['comparison_count']==1
    assert not data['results']
    assert data['rejected_prices']==0

def test_diagnostic_for_conflicting_and_ambiguous_lines():
    data=combined_research([], [batch(['Carolina Hurricanes −4.5','New York Islanders 4.5'],[4.5,None])],now=NOW)
    assert data['rejected_prices']==2
    assert data['outcome_rejections_by_book_market']==[{'provider':'oddsrelay','market':'handicap','book':'Synthetic CA','count':2}]
    assert len(data['outcome_rejection_samples'])==2
    assert not data['results']

def test_synthetic_two_book_alternate_line_result():
    one=batch(['Carolina Hurricanes −4.5','New York Islanders 4.5'],[-4.5,4.5]); two=batch(['Carolina Hurricanes -4.5','New York Islanders +4.5'],[-4.5,4.5])
    for row,price in zip(one['rows'],(2.2,1.7)): row['odds']=price
    for row,price in zip(two['rows'],(1.7,2.2)): row.update(book='Other Synthetic CA',odds=price)
    one['rows']+=two['rows']
    data=combined_research([], [one],now=NOW)
    assert data['candidate_prices']==4
    assert len(data['results'])==1
    assert data['results'][0]['roi_pct']>0
    assert 'not verified' in data['results'][0]['scope']
