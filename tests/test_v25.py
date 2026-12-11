"""Observed V24 league identifiers, synthetic event payloads."""
import pytest
from app.combined import resolve_league, combined_research
from app.relay_advanced import analyze_relay
from test_v24 import NBA, NOW, base, batch

KEY='basketball_usa_nba_competition'
ESPORTS=['basketball_nba_esports_battle_4x5_mins_ot_3_mins',
 'basketball_esportsbattle_4x5_mins_ot_3_mins',
 'basketball_european_conference_4x5_mins_ot_3_mins',
 'basketball_european_conference_esports_battle_4x5_mins_ot_3_mins']

@pytest.mark.parametrize('market',['h2h','handicap','over_under'])
def test_observed_nba_key(market):
    b=batch(competition=KEY,market=market)
    assert resolve_league(b['rows'][0],'oddsrelay')==(NBA,'Mapped competition')
    r=combined_research(base(),[b],sports={NBA},now=NOW)
    assert r['candidate_prices']==4 and r['matched_events']==1 and r['rejected_prices']==0
    assert all(c['sport']==NBA for c in r['coverage'])

def test_observed_key_advanced():
    r=analyze_relay([batch(competition=KEY,market='player_points')],sports={NBA},now=NOW,base=base())
    assert r['candidate_prices']==0 and r['unverified_player_coverage'][0]['sport']==NBA and r['unverified_player_coverage'][0]['prices']==2

@pytest.mark.parametrize('sport',ESPORTS)
@pytest.mark.parametrize('comp',['basketball_ebasketball_4x5',KEY])
def test_esports_stays_excluded(sport,comp):
    b=batch(competition=comp,sport=sport)
    assert resolve_league(b['rows'][0],'oddsrelay')[0] is None
    r=combined_research(base(),[b],sports={NBA},now=NOW)
    assert not r['candidate_prices'] and not r['matched_events']
    assert not analyze_relay([batch(competition=comp,sport=sport,market='player_points')],sports={NBA},now=NOW,base=base())['candidate_prices']
