"""Independent public fixture diagnostics; never changes market eligibility.
Only normalized IDs, teams and kickoff times are retained. No odds requests.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from threading import Lock
from pathlib import Path
from zoneinfo import ZoneInfo
from .cache_io import atomic_json, read_json
import json
import requests
from .combined import NHL_TEAMS, OTHER_TEAMS, team, norm, stamp, resolve_league
from .open_roster import get_bytes

NBA='basketball_nba'; NHL='icehockey_nhl'
NBA_URL='https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json'
NHL_URL='https://api-web.nhle.com/v1/schedule/'
NBA_ALT='https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json'
ESPN_URL='https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard'
SOURCES={NBA:(NBA_URL,NBA_ALT,ESPN_URL),NHL:(NHL_URL,)}
REFRESH_AGE=timedelta(hours=6)
MAX_AGE=timedelta(hours=12)
CODES={NBA:{c:norm(name) for row in OTHER_TEAMS[NBA].split(';') for codes,name in [row.split('|')] for c in codes.split() if c not in ('LA','NY')},
       NHL:{c:f'{city} {name}' for city,name,codes in NHL_TEAMS for c in codes.split() if c not in ('LA','NY')}}

def parse(league, payload, now):
    if league==NBA:
        schedule=payload['leagueSchedule']; dates=schedule['gameDates']; field='games'
        if str(schedule.get('leagueId')) not in ('00','0'): raise ValueError('Not NBA league')
    elif league==NHL:
        dates=payload['gameWeek']; field='games'
    else: raise ValueError('Unsupported league')
    if not isinstance(dates,list) or not dates: raise ValueError('Missing schedule dates')
    rows={}; skipped=0; seen=0
    for date in dates:
        if not isinstance(date[field],list): raise ValueError('Invalid game list')
        for g in date[field]:
            seen+=1
            if league==NBA:
                if str(g.get('gameStatus'))!='1' or g.get('postponedStatus') in ('P','C'): continue
                eid=g.get('gameId'); start=stamp(g.get('gameDateTimeUTC')); code='teamTricode'
            else:
                if g.get('gameState') not in ('FUT','PRE') or g.get('gameScheduleState')!='OK' or g.get('gameType') not in (2,3): continue
                eid=g.get('id'); start=stamp(g.get('startTimeUTC')); code='abbrev'
            h=CODES[league].get(g.get('homeTeam',{}).get(code)); a=CODES[league].get(g.get('awayTeam',{}).get(code))
            if not eid or not start or not h or not a or h==a: skipped+=1; continue
            if not now<start<=now+timedelta(days=7): continue
            k=str(eid); item=(h,a,start)
            if k in rows and rows[k]!=item: raise ValueError('Conflicting game IDs')
            rows[k]=item
    # Empty upcoming window may be legitimate but a completely empty payload is not evidence.
    if not seen: raise ValueError('No schedule games returned')
    return rows,skipped

def parse_espn(payloads,now):
    """Daily NBA scoreboards: only schedule fields, no prices or other metadata."""
    rows={}; skipped=0
    for payload in payloads:
        if not any(x.get('slug')=='nba' for x in payload['leagues']):
            raise ValueError('Unexpected ESPN league')
        events=payload['events']
        if not isinstance(events,list): raise ValueError('Invalid ESPN events')
        for e in events:
            status=e['status']['type']
            if status.get('state')!='pre' or status.get('name')!='STATUS_SCHEDULED' or status.get('completed') is not False: continue
            if e.get('season',{}).get('type') not in (2,3): continue
            competitions=e['competitions']
            if len(competitions)!=1: skipped+=1; continue
            c=competitions[0]; sides={}
            for competitor in c['competitors']:
                side=competitor.get('homeAway'); club=competitor.get('team',{})
                canonical=CODES[NBA].get(club.get('abbreviation')) or norm(club.get('displayName',''))
                if side in sides: sides={}; break
                sides[side]=canonical
            h,a=sides.get('home'),sides.get('away'); t=stamp(c.get('date')); eid=e.get('id')
            if not eid or not t or h==a or h not in CODES[NBA].values() or a not in CODES[NBA].values(): skipped+=1; continue
            if not now<t<=now+timedelta(days=7): continue
            key=str(eid); row=(h,a,t)
            if key in rows and rows[key]!=row: raise ValueError('Conflicting ESPN event IDs')
            rows[key]=row
    return rows,skipped


def error_reason(exc):
    # Only fixed descriptions and HTTP status codes are exposed to clients.
    if isinstance(exc,requests.HTTPError):
        return 'HTTP '+str(exc.response.status_code) if exc.response is not None else 'HTTP error'
    if isinstance(exc,requests.Timeout): return 'request timed out'
    if isinstance(exc,requests.ConnectionError): return 'connection failed'
    if isinstance(exc,requests.RequestException): return 'request failed'
    if isinstance(exc,json.JSONDecodeError): return 'invalid JSON'
    if isinstance(exc,(ValueError,KeyError,TypeError,AttributeError,IndexError)): return 'invalid schedule schema or data'
    return 'unexpected schedule error'


def fetch_schedule(league,now):
    errors=[]
    with requests.Session() as session:
        session.headers.update({'User-Agent':'ArbCanada fixture diagnostics/1.0','Accept':'application/json'})
        for url in SOURCES[league]:
            try:
                if url==ESPN_URL:
                    first=now.astimezone(ZoneInfo('America/New_York')).date()
                    last=(now+timedelta(days=7)).astimezone(ZoneInfo('America/New_York')).date()
                    payloads=[]
                    for offset in range((last-first).days+1):
                        day=first+timedelta(days=offset)
                        payloads.append(json.loads(get_bytes(session,url+'?dates='+day.strftime('%Y%m%d')+'&limit=100',2_000_000)))
                    rows,skipped=parse_espn(payloads,now)
                else:
                    request_url=url+now.date().isoformat() if league==NHL else url
                    rows,skipped=parse(league,json.loads(get_bytes(session,request_url,8_000_000)),now)
                if not rows and skipped: raise ValueError('No valid fixtures')
                # A season CDN that returns no games in the window may be obsolete;
                # consult another source rather than reporting a misleading current zero.
                if league==NBA and url!=ESPN_URL and not rows: raise ValueError('No upcoming fixtures in CDN window')
                return rows,skipped,url,errors
            except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
                name='ESPN daily scoreboard' if url==ESPN_URL else 'NBA alternate CDN' if url==NBA_ALT else 'NBA CDN' if league==NBA else 'NHL schedule'
                errors.append(name+': '+error_reason(exc))
    raise ValueError('; '.join(errors))


class LeagueReference:
    def __init__(self,cache_path=None,auto_enabled=False):
        self.snapshots={}; self.locks={l:Lock() for l in CODES}
        self.cache_path=Path(cache_path) if cache_path else None
        self.auto_enabled=auto_enabled
        self.cache_states={l:'not loaded' if self.cache_path else 'disabled' for l in CODES}
        self.errors={}; self.attempts={}; self.notes={}
        for league in CODES: self._load(league)
    def _path(self,league):
        return self.cache_path.with_name(self.cache_path.name+'.'+league+'.json')
    def _load(self,league):
        if not self.cache_path or not self._path(league).exists(): return
        try:
            d=read_json(self._path(league),1_000_000)
            if d['version']!=1 or d['league']!=league or d['source'] not in SOURCES[league]: raise ValueError('Invalid source')
            checked=stamp(d['checked_at']); skipped=d['skipped']; raw=d['rows']; rows={}
            if not checked or type(skipped) is not int or skipped<0 or not isinstance(raw,dict) or len(raw)>500: raise ValueError('Invalid cache')
            for eid,(h,a,t) in raw.items():
                start=stamp(t)
                if not eid or h==a or h not in CODES[league].values() or a not in CODES[league].values() or not start or not checked<start<=checked+timedelta(days=7): raise ValueError('Invalid fixture')
                rows[eid]=(h,a,start)
            self.snapshots[league]=(checked,rows,skipped,d['source']); self.cache_states[league]='restored'
        except (OSError,ValueError,KeyError,TypeError,AttributeError): self.cache_states[league]='invalid; refresh required'
    def _save(self,league,snap):
        if not self.cache_path: return
        checked,rows,skipped,source=snap
        try:
            atomic_json(self._path(league),{'version':1,'league':league,'source':source,'checked_at':checked.isoformat(),'skipped':skipped,'rows':{k:[h,a,t.isoformat()] for k,(h,a,t) in rows.items()}})
            self.cache_states[league]='saved'
        except OSError: self.cache_states[league]='write failed; memory only'
    def refresh(self,league,now=None):
        now=now or datetime.now(timezone.utc)
        if league not in CODES: raise ValueError('Unsupported league')
        if not self.locks[league].acquire(False): raise ValueError('Schedule check already running')
        self.attempts[league]=now
        try:
            try: rows,skipped,source,notes=fetch_schedule(league,now)
            except ValueError as exc:
                self.errors[league]=str(exc); raise
            snap=(now,rows,skipped,source)
            self.snapshots[league]=snap; self.errors.pop(league,None); self.notes[league]=notes
            self._save(league,snap)
            return self.status(league,now)
        finally: self.locks[league].release()
    def refresh_if_needed(self,league,now=None):
        now=now or datetime.now(timezone.utc)
        snap=self.snapshots.get(league); attempt=self.attempts.get(league)
        if snap and timedelta(0)<=now-snap[0]<REFRESH_AGE: return
        if attempt and timedelta(0)<=now-attempt<timedelta(minutes=30): return
        try: self.refresh(league,now)
        except Exception: pass # retain old snapshot; status shows failure/staleness
    def run(self,league,stop):
        while not stop.is_set():
            self.refresh_if_needed(league)
            if stop.wait(300): break
    def status(self,league,now,snap=None):
        if snap is None: snap=self.snapshots.get(league)
        current=bool(snap and timedelta(0)<=now-snap[0]<=MAX_AGE)
        return {'state':'current' if current else 'stale' if snap else 'not loaded', 'checked_at':snap[0].isoformat() if snap else None,'fixtures':sum(t>now for _,_,t in snap[1].values()) if current else 0,'skipped':snap[2] if snap else 0,'source':snap[3] if snap and len(snap)>3 else SOURCES[league][0], 'cache_state':self.cache_states[league], 'auto_enabled':self.auto_enabled, 'refreshing':self.locks[league].locked(), 'last_error':self.errors.get(league), 'fallback_notes':self.notes.get(league,[]), 'last_attempt':self.attempts[league].isoformat() if league in self.attempts else None}
    def review(self,base,batches,now):
        groups=defaultdict(set)
        from .combined import teams_from_name
        def add(src,league,eid,h,a,start):
            if league in CODES and eid and start and start>now:
                groups[(league,src,str(eid))].add((team(h,league),team(a,league),start))
        for q in base:
            if q.commence and q.commence.tzinfo:
                h,a=teams_from_name(q.event_name); add('oddsapi',q.sport,q.event_id,h,a,q.commence)
        for b in batches:
            for r in b.get('rows',[]):
                league,_=resolve_league(r,b['provider'])
                if league in CODES: add(b['provider'],league,r.get('event_id'),r.get('home'),r.get('away'),stamp(r.get('commence')))
        out=[]
        for league in CODES:
            snap=self.snapshots.get(league); status=self.status(league,now,snap); index=defaultdict(list)
            if status['state']=='current':
                for eid,(h,a,t) in snap[1].items():
                    if t>now: index[h,a].append((eid,t))
            for src in ('oddsapi','oddsrelay','propline','pingodds'):
                counts=Counter(); matches=[]
                for (l,p,eid),variants in groups.items():
                    if (l,p)!=(league,src): continue
                    counts['observed']+=1
                    if status['state']!='current': continue
                    if len(variants)!=1: counts['ambiguous']+=1; continue
                    h,a,t=next(iter(variants)); near=[rid for rid,rt in index[h,a] if abs(rt-t)<=timedelta(minutes=10)]
                    if len(near)==1: matches.append(near[0])
                    else: counts['ambiguous' if near else 'unmatched']+=1
                reverse=Counter(matches)
                counts['matched']=sum(v==1 for v in reverse.values()); counts['ambiguous']+=sum(v for v in reverse.values() if v>1)
                out.append(dict(status,league=league,provider=src,**counts))
        return out
