from datetime import timedelta
from test_v13 import calc, relay, NOW


def test_nonpositive_research_comparison_visible():
    d=calc([relay(odds=(1.7,1.75))])
    assert not d['results']
    assert d['comparison_count']==1
    v=d['comparisons'][0]
    assert v['implied_pct']>100
    assert {l['provider'] for l in v['legs']}=={'oddsapi','oddsrelay'}
    assert d['usable_books']==['betmgm','neobet']
    assert d['coverage'][0]['prices']==4


def test_reasons_and_exclusions_distinct():
    d=calc([relay(updated=NOW-timedelta(minutes=11)),relay(league='unmapped')])
    assert d['rejection_reasons']=={'Missing, future or stale timestamp':2}
    assert d['rejected_prices']==2
    assert d['other_exclusions']['Unmapped league']==2
    assert not d['comparisons']


def test_incomplete_market_exclusion():
    d=calc([relay(names=('Toronto',),odds=(2.2,))])
    assert d['other_exclusions']['Incomplete outcome set (prices)']==1
    assert not d['comparisons']
