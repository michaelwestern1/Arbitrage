from datetime import datetime, timedelta, timezone
from app.oddslink_review import review
from app.fixture_reference import FixtureReference
from app.league_reference import LeagueReference, NHL, NHL_URL


def test_market_shape_and_age_diagnostics():
    now = datetime.now(timezone.utc)
    t = now + timedelta(hours=3)
    league = LeagueReference()
    league.snapshots[NHL] = (now, {'official': ('buffalo sabres','anaheim ducks',t)},0,NHL_URL)
    def row(market, name, point=None, update=now):
        return dict(sport='nhl',book_key='pinnacle',fixture_id='f',home_team='Buffalo Sabres',away_team='Anaheim Ducks',commence_time=t.isoformat(), market=market,outcome=name,point=point,decimal_price=2.0,last_update=update.isoformat() if update else None)
    rows = [row('h2h','Buffalo Sabres'),row('h2h','Anaheim Ducks'),row('spreads','Buffalo Sabres',-1.5),row('spreads','Anaheim Ducks',1.5),row('totals','Over',5.5),row('totals','Under',5.5),row('totals','Over',6.5),row('totals','Over',7.5),row('totals','Over',7.5),row('totals','Under',7.5),row('h2h','Draw'),row('h2h','Buffalo Sabres',update=now-timedelta(hours=1)),row('h2h','Buffalo Sabres',update=None),row('h2h','Buffalo Sabres',update=now+timedelta(seconds=1))]
    result = review({'price_rows':rows},FixtureReference(),league,now)
    r = result['rows'][0]
    assert r['market_shape_counts'] == {'line groups':5,'two-sided shape groups':3,'incomplete groups':1,'duplicate-side groups':1,'unrecognized / invalid outcomes':1}
    assert r['timestamp_counts']=={'fresh':11,'stale':1,'missing / invalid':1,'future':1}
    assert result['mode']=='audit only'
    assert result['elapsed_ms'] >= 0
    assert r['counts']['stored outcomes']==14


def test_spreads_wrong_sign_do_not_form_shape_pair():
    now=datetime.now(timezone.utc); t=now+timedelta(hours=1)
    league=LeagueReference(); league.snapshots[NHL]=(now,{'f':('buffalo sabres','anaheim ducks',t)},0,NHL_URL)
    r=dict(sport='nhl',book_key='pinnacle',fixture_id='a',home_team='Buffalo Sabres',away_team='Anaheim Ducks',commence_time=t.isoformat(),market='spreads',point=1.5,decimal_price=2,last_update=now.isoformat())
    result=review({'price_rows':[dict(r,outcome='Buffalo Sabres'),dict(r,outcome='Anaheim Ducks')]},FixtureReference(),league,now)
    assert result['rows'][0]['market_shape_counts']=={'line groups':2,'incomplete groups':2}
