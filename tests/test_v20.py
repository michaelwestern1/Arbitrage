import pytest
from app.combined import team, convert_outcome, combined_research
from test_v13 import NOW, relay, calc
from test_v19 import batch

L='icehockey_nhl'

@pytest.mark.parametrize('raw,canonical',[
    ('CAR Hurricanes','carolina hurricanes'),('Hurricanes','carolina hurricanes'),
    ('Islanders','new york islanders'),('CAL Flames','calgary flames'),
    ('CGY Flames','calgary flames'),('PHI Flyers','philadelphia flyers'),
    ('DET Red Wings','detroit red wings'),('Red Wings','detroit red wings'),
    ('SJ Sharks','san jose sharks'),('San José Sharks','san jose sharks'),
    ('BOS Bruins','boston bruins'),('NJ Devils','new jersey devils'),
    ('CLB Blue Jackets','columbus blue jackets'),('CBJ Blue Jackets','columbus blue jackets'),
    ('MTL Canadiens','montreal canadiens'),('Montréal Canadiens','montreal canadiens'),
    ('PIT Penguins','pittsburgh penguins'),('TB Lightning','tampa bay lightning'),
    ('MIN Wild','minnesota wild'),('WIN Jets','winnipeg jets'),('WPG Jets','winnipeg jets'),
    ('EDM Oilers','edmonton oilers'),('OTT Senators','ottawa senators'),
    ('CHI Blackhawks','chicago blackhawks'),('UTA Mammoth','utah mammoth'),
    ('TOR Maple Leafs','toronto maple leafs'),('VGS Golden Knights','vegas golden knights'),
    ('VGK Golden Knights','vegas golden knights'),('FLA Panthers','florida panthers'),
    ('ANA Ducks','anaheim ducks'),('NY Islanders','new york islanders'),('NY Rangers','new york rangers'),
])
def test_recorded_team_alias(raw,canonical):
    assert team(raw,L)==canonical
    assert convert_outcome({'outcome':raw},L,canonical,'other','h2h')==(canonical,None)

@pytest.mark.parametrize('raw',['New York','NY','CAR Rangers','Home','Away','Carolina Hurricanes regulation','Boston Bruins'])
def test_ambiguous_or_wrong_team_rejected(raw):
    assert convert_outcome({'outcome':raw},L,'carolina hurricanes','new york islanders','h2h') is None

def test_nickname_not_applied_to_other_league():
    assert team('Kings','basketball_nba')=='kings'

def test_event_aliases_and_outcomes_consistent():
    r=relay(names=('TOR Maple Leafs','BOS Bruins'))
    for row in r['rows']: row.update(home='TOR Maple Leafs',away='Bruins')
    d=calc([r]); assert d['matched_events']==1 and d['rejected_prices']==0

def test_signed_spread_aliases():
    d=combined_research([], [batch(['CAR Hurricanes −4.5','Islanders +4.5'],[-4.5,4.5])], now=NOW)
    assert d['candidate_prices']==2 and d['comparison_count']==1 and d['rejected_prices']==0
    assert convert_outcome({'outcome':'CAR Hurricanes -4.5','point':4.5},L,'carolina hurricanes','new york islanders','spreads') is None

def test_diagnostic_samples_per_market():
    r=relay(names=('Unknown','Other'))
    r['rows']*=30
    r['rows']+=batch(['Unknown -4.5','Other +4.5'],[-4.5,4.5])['rows']
    d=combined_research([], [r], now=NOW)
    samples=d['outcome_rejection_samples']
    assert sum(x['market']=='h2h' for x in samples)==50
    assert sum(x['market']=='handicap' for x in samples)==2
    assert d['rejected_prices']==62
