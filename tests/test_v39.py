import hashlib
from datetime import datetime, timedelta, timezone
from copy import deepcopy
import pytest
from app.fixture_reference import FixtureReference, parse_schedule, URL, LEAGUE
from app.propline import KEY, BOOK, REGION

NOW=datetime(2026,12,12,18,tzinfo=timezone.utc)
RAW=b'game_id,season,game_type,gameday,gametime,home_team,away_team,home_score,away_score\n2026_14_BUF_MIA,2026,REG,2026-12-13,13:00,MIA,BUF,NA,NA\n'

def asset(raw=RAW):
    return dict(name='games.csv',browser_download_url=URL,state='uploaded',updated_at=NOW.isoformat(),size=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest())

def row(eid='x',home='Miami Dolphins',away='Buffalo Bills',start='2026-12-13T18:10:00+00:00'):
    return dict(sport=LEAGUE,book_key=KEY,book=BOOK,region=REGION,event_id=eid,home=home,away=away,commence=start)

def batch(*rows): return [{'provider':'propline','rows':rows}]

def ready():
    x=FixtureReference(); x.snapshot=parse_schedule(RAW,asset(),NOW); return x

def test_schedule_utc_and_match():
    x=ready(); assert x.status(NOW)['fixtures']==1
    assert x.review(batch(row()),NOW)['matched']==1
    assert x.review(batch(row(),row()),NOW)['matched']==1

@pytest.mark.parametrize('change',[{'digest':'sha256:'+'0'*64},{'updated_at':'2026-12-01T00:00:00Z'},{'size':1},{'browser_download_url':'https://other.invalid'},{'updated_at':'2027-01-01T00:00:00Z'}])
def test_reject_metadata(change):
    with pytest.raises(ValueError): parse_schedule(RAW,dict(asset(),**change),NOW)

def test_unmatched_and_ambiguous():
    x=ready()
    assert x.review(batch(row(home='Buffalo Bills',away='Miami Dolphins')),NOW)['unmatched']==1
    assert x.review(batch(row(start='2026-12-13T18:11:00Z')),NOW)['unmatched']==1
    assert x.review(batch(row(),row(eid='y')),NOW)['ambiguous']==2
    assert x.review(batch(row(),row(home='Buffalo Bills')),NOW)['ambiguous']==1

def test_stale_and_unloaded():
    assert FixtureReference().review(batch(row()),NOW)['state']=='not loaded'
    result=ready().review(batch(row()),NOW+timedelta(hours=25))
    assert result['state']=='stale' and 'matched' not in result

def test_refresh_failure_retains_previous(monkeypatch):
    x=ready(); original=x.snapshot
    def fail(now): raise ValueError('network')
    monkeypatch.setattr('app.fixture_reference.fetch',fail)
    with pytest.raises(ValueError): x.refresh(NOW)
    assert x.snapshot is original

def test_nonapproved_board_ignored():
    r=row(); r['region']='US'; assert ready().review(batch(r),NOW)['observed']==0
