from datetime import datetime, timedelta, timezone
from app.oddslink_review import review
from app.fixture_reference import FixtureReference
from app.league_reference import LeagueReference, NHL, NHL_URL


def sample():
    now = datetime.now(timezone.utc)
    start = now + timedelta(hours=3)
    league = LeagueReference()
    league.snapshots[NHL] = (now, {'official': ('buffalo sabres','anaheim ducks',start)}, 0, NHL_URL)
    row = dict(sport='nhl', book_key='pinnacle', fixture_id='f', home_team='Buffalo Sabres', away_team='Anaheim Ducks', commence_time=start.isoformat(), market='totals', outcome='Over', point=5.5, decimal_price=2.0, last_update=now.isoformat())
    return now, league, row


def test_exceptions_identify_incomplete_group_and_stale_record():
    now, league, row = sample()
    stale = dict(row, outcome='Under', last_update=(now-timedelta(seconds=601)).isoformat())
    result = review({'price_rows':[row, stale]}, FixtureReference(), league, now)
    assert result['issue_totals'] == {'timestamp stale':1, 'incomplete group':1}
    stamp, group = result['issue_details']
    assert stamp['age_seconds']==601 and stamp['outcome']=='Under' and stamp['fixture_id']=='f'
    assert group['observed_sides']=={'over':1} and group['expected_sides']==['over','under']
    assert group['point']==5.5 and group['book']=='Pinnacle'
    assert result['eligibility']['mode']=='audit only'
    assert not result['eligibility']['region_verified'] and not result['eligibility']['settlement_verified']


def test_exception_details_bounded_without_losing_counts():
    now, league, row = sample()
    rows = [dict(row,last_update=None) for _ in range(250)]
    result = review({'price_rows':rows}, FixtureReference(), league, now)
    assert result['issue_totals']=={'timestamp missing / invalid':250}
    assert len(result['issue_details'])==200 and result['issue_details_omitted']==50
    assert result['rows'][0]['timestamp_counts']=={'missing / invalid':250}
