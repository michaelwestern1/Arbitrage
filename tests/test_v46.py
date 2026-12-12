from datetime import datetime,timedelta,timezone
import json
import threading
import requests
import pytest
from app import league_reference as lr

NOW=datetime(2026,12,12,18,tzinfo=timezone.utc)
START=NOW+timedelta(hours=3)

def nba_payload():
    return {'leagueSchedule':{'leagueId':'00','gameDates':[{'games':[{'gameStatus':1,'gameId':'1','gameDateTimeUTC':START.isoformat(),'homeTeam':{'teamTricode':'BOS'},'awayTeam':{'teamTricode':'TOR'}}]}]}}

def espn_payload(events=None):
    return {'leagues':[{'slug':'nba'}],'events':events if events is not None else [{'id':'espn-1','season':{'type':2},'status':{'type':{'state':'pre','name':'STATUS_SCHEDULED','completed':False}},'competitions':[{'date':START.isoformat(),'competitors':[{'homeAway':'home','team':{'abbreviation':'BOS'}},{'homeAway':'away','team':{'abbreviation':'TOR'}}]}]}]}

def test_alternate_cdn(monkeypatch):
    seen=[]
    def get(session,url,limit):
        seen.append(url)
        if url==lr.NBA_URL:
            r=requests.Response();r.status_code=403;raise requests.HTTPError(response=r)
        return json.dumps(nba_payload()).encode()
    monkeypatch.setattr(lr,'get_bytes',get)
    rows,skipped,source,notes=lr.fetch_schedule(lr.NBA,NOW)
    assert seen==[lr.NBA_URL,lr.NBA_ALT] and source==lr.NBA_ALT
    assert len(rows)==1 and skipped==0 and notes==['NBA CDN: HTTP 403']

def test_espn_fallback(monkeypatch):
    seen=[]
    def get(session,url,limit):
        seen.append(url)
        if url in (lr.NBA_URL,lr.NBA_ALT): raise requests.Timeout()
        return json.dumps(espn_payload() if 'dates=20261212' in url else espn_payload([])).encode()
    monkeypatch.setattr(lr,'get_bytes',get)
    rows,skipped,source,notes=lr.fetch_schedule(lr.NBA,NOW)
    assert source==lr.ESPN_URL and len(rows)==1 and skipped==0 and len(notes)==2
    assert len(seen)==10 and all('limit=100' in u for u in seen[2:])

def test_cache_restore_and_stale(tmp_path,monkeypatch):
    monkeypatch.setattr(lr,'fetch_schedule',lambda league,now:({ '1':('boston celtics','toronto raptors',START)},0,lr.NBA_ALT,[]))
    path=tmp_path/'schedules'; ref=lr.LeagueReference(path,auto_enabled=True)
    assert ref.refresh(lr.NBA,NOW)['cache_state']=='saved'
    restored=lr.LeagueReference(path,auto_enabled=True)
    status=restored.status(lr.NBA,NOW)
    assert status['cache_state']=='restored' and status['source']==lr.NBA_ALT and status['fixtures']==1
    assert restored.status(lr.NBA,NOW+timedelta(hours=13))['state']=='stale'
    ref._path(lr.NBA).write_text('{oops')
    assert lr.LeagueReference(path).status(lr.NBA,NOW)['cache_state']=='invalid; refresh required'

def test_automatic_refresh_and_retry(monkeypatch):
    calls=[]
    def fetch(league,now):
        calls.append(now)
        if len(calls)>1: raise ValueError('NBA CDN: HTTP 403')
        return {'1':('boston celtics','toronto raptors',START)},0,lr.NBA_URL,[]
    monkeypatch.setattr(lr,'fetch_schedule',fetch)
    ref=lr.LeagueReference(auto_enabled=True)
    ref.refresh_if_needed(lr.NBA,NOW)
    ref.refresh_if_needed(lr.NBA,NOW+timedelta(hours=5))
    ref.refresh_if_needed(lr.NBA,NOW+timedelta(hours=6))
    ref.refresh_if_needed(lr.NBA,NOW+timedelta(hours=6,minutes=5))
    assert len(calls)==2
    assert ref.status(lr.NBA,NOW+timedelta(hours=6))['last_error']=='NBA CDN: HTTP 403'
    assert ref.status(lr.NBA,NOW+timedelta(hours=6))['state']=='current'
    ref.refresh_if_needed(lr.NBA,NOW+timedelta(hours=6,minutes=30))
    assert len(calls)==3

def test_worker_runs_immediately(monkeypatch):
    ref=lr.LeagueReference(auto_enabled=True); stop=threading.Event(); seen=[]
    def refresh(league): seen.append(league); stop.set()
    monkeypatch.setattr(ref,'refresh_if_needed',refresh)
    ref.run(lr.NHL,stop)
    assert seen==[lr.NHL]

def test_bad_espn_data_fails_closed():
    with pytest.raises(ValueError): lr.parse_espn([{'leagues':[{'slug':'wnba'}],'events':[]}],NOW)
    payload=espn_payload(); payload['events'][0]['status']['type']['name']='STATUS_POSTPONED'
    assert lr.parse_espn([payload],NOW)==({},0)
