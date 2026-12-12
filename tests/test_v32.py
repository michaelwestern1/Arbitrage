"""Offline tests for the optional roster refresh, using generated roster fixtures."""
import json
import threading
from datetime import timedelta
from pathlib import Path
import pytest
from app.roster_refresh import RosterRefresh, recent_snapshot, CHECK_SECONDS, RETRY_SECONDS
from app.open_roster import publish_open
from app.roster import Roster
from test_v31 import fixture, parse, NOW

@pytest.fixture
def records():
    return parse(fixture())

@pytest.fixture
def target(tmp_path):
    return tmp_path/'open_roster_reference.json'


def test_missing_file_refresh(target,records):
    calls=[]
    ref=RosterRefresh(target,True,lambda:NOW,lambda now:calls.append(now) or records)
    assert ref.check(threading.Event())==CHECK_SECONDS
    assert calls==[NOW]
    assert len(Roster.load_open(target).records)==960
    assert ref.status()['state']=='updated'
    assert ref.status()['last_success']==NOW.isoformat()


def test_recent_file_not_downloaded(target,records):
    publish_open(target,records)
    ref=RosterRefresh(target,True,lambda:NOW,lambda _:pytest.fail('unnecessary download'))
    assert ref.check(threading.Event())==CHECK_SECONDS
    assert ref.status()['state']=='current'
    assert ref.status()['last_attempt'] is None


def test_old_file_refreshed(target,records):
    publish_open(target,records)
    calls=[]
    later=NOW+timedelta(hours=13)
    ref=RosterRefresh(target,True,lambda:later,lambda now:calls.append(now) or records)
    assert not recent_snapshot(target,later)
    ref.check(threading.Event())
    assert calls==[later]


def test_failed_refresh_preserves_file(target,records):
    publish_open(target,records); before=target.read_bytes()
    def fail(_): raise ValueError('invalid remote data')
    later=NOW+timedelta(days=3)
    ref=RosterRefresh(target,True,lambda:later,fail)
    assert ref.check(threading.Event())==RETRY_SECONDS
    assert target.read_bytes()==before
    assert ref.status()['state'].startswith('failed')
    assert ref.status()['last_success'] is None
    assert Roster.load_open(target).coverage(later)['leagues'][0]['current_players']==0


def test_invalid_replacement_keeps_file(target,records):
    publish_open(target,records); before=target.read_bytes()
    ref=RosterRefresh(target,True,lambda:NOW+timedelta(hours=13),lambda _:records[:1])
    assert ref.check(threading.Event())==RETRY_SECONDS
    assert target.read_bytes()==before


def test_disabled_never_downloads(target):
    ref=RosterRefresh(target,False,lambda:NOW,lambda _:pytest.fail('disabled'))
    ref.check(threading.Event())
    assert not target.exists() and ref.status()['state']=='disabled'


def test_shutdown_during_download_does_not_publish(target,records):
    stop=threading.Event()
    def fetcher(_): stop.set(); return records
    ref=RosterRefresh(target,True,lambda:NOW,fetcher)
    ref.check(stop)
    assert not target.exists() and ref.status()['state']=='stopped'


def test_concurrent_checks_do_not_overlap(target,records):
    ref=RosterRefresh(target,True,lambda:NOW,lambda _:pytest.fail('concurrent download'))
    ref._run_lock.acquire()
    try: assert ref.check(threading.Event())==RETRY_SECONDS
    finally: ref._run_lock.release()


@pytest.mark.parametrize('change',['legacy','wrong_season','future','missing_timestamp','incomplete'])
def test_bad_snapshot_not_considered_recent(target,records,change):
    if change=='legacy': records[0]['source']='https://site.api.espn.com/roster'
    elif change=='wrong_season':
        for r in records: r['source']=r['source'].replace('2026','2025')
    elif change=='future':
        for r in records: r['source_updated_at']=(NOW+timedelta(seconds=1)).isoformat()
    elif change=='missing_timestamp': records[0].pop('source_updated_at')
    else: records=records[:1]
    target.write_text(json.dumps({'schema':1,'players':records}))
    assert not recent_snapshot(target,NOW)


def test_status_endpoint_no_network_in_demo(monkeypatch,tmp_path,records):
    from fastapi.testclient import TestClient
    from app.config import Config
    from app.sources import DemoSource
    from app.main import create_app
    path=tmp_path/'open_roster_reference.json'; publish_open(path,records)
    monkeypatch.setenv('ARB_ROSTER_PATH',str(path)); monkeypatch.setenv('ARB_ROSTER_AUTO_REFRESH','1')
    monkeypatch.setattr('app.roster_refresh.download',lambda _:pytest.fail('demo refresh'))
    cfg=Config(mode='demo',db_path=str(tmp_path/'test.db'))
    with TestClient(create_app(cfg,DemoSource(seed=7),start_scheduler=False)) as client:
        status=client.get('/api/roster/status').json()
        assert status['refresh']['enabled'] is False
        assert status['leagues'][0]['players']==960


def test_imported_player_lookup_and_expiration(target,records):
    publish_open(target,records)
    roster=Roster.load_open(target)
    r=records[0]
    entry,reason=roster.lookup(r['league'],r['name'],NOW,NOW+timedelta(hours=1))
    assert reason is None and entry[1]==r['team'] and entry[4]==r['id']
    for league in ('basketball_nba','icehockey_nhl'):
        assert roster.lookup(league,r['name'],NOW,NOW)[0] is None
    assert roster.lookup(r['league'],r['name'],NOW,NOW+timedelta(days=3))[0] is None


def test_wrong_schema_refreshes(target,records):
    target.write_text(json.dumps({'schema':2,'players':records}))
    assert not recent_snapshot(target,NOW)
