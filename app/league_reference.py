"""Independent public fixture diagnostics; never changes market eligibility.
Only normalized IDs, teams and kickoff times are retained. Manual requests only.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from threading import Lock
import json
import requests
from .combined import NHL_TEAMS, OTHER_TEAMS, team, norm, stamp, resolve_league
from .open_roster import get_bytes

NBA='basketball_nba'; NHL='icehockey_nhl'
NBA_URL='https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json'
NHL_URL='https://api-web.nhle.com/v1/schedule/'
CODES={NBA:{c:norm(name) for row in OTHER_TEAMS[NBA].split(';') for codes,name in [row.split('|')] for c in codes.split() if c not in ('LA','NY')},
       NHL:{c:f'{city} {name}' for city,name,codes in NHL_TEAMS for c in codes.split() if c not in ('LA','NY')}}

def parse(league, payload, now):
    if league==NBA:
        schedule=payload['leagueSchedule']; dates=schedule['gameDates']; field='games'
        if str(schedule.get('leagueId'))!='00': raise ValueError('Not NBA league')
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
                if g.get('gameStatus')!=1: continue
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

class LeagueReference:
    def __init__(self):
        self.snapshots={}; self.locks={l:Lock() for l in CODES}
    def refresh(self,league,now=None):
        now=now or datetime.now(timezone.utc)
        if league not in CODES: raise ValueError('Unsupported league')
        if not self.locks[league].acquire(False): raise ValueError('Schedule check already running')
        try:
            with requests.Session() as session:
                session.headers['User-Agent']='ArbCanada fixture diagnostics/1.0'
                url=NBA_URL if league==NBA else NHL_URL+now.date().isoformat()
                rows,skipped=parse(league,json.loads(get_bytes(session,url,8_000_000)),now)
            self.snapshots[league]=(now,rows,skipped)
            return self.status(league,now)
        finally: self.locks[league].release()
    def status(self,league,now):
        snap=self.snapshots.get(league)
        current=bool(snap and timedelta(0)<=now-snap[0]<=timedelta(hours=12))
        return {'state':'current' if current else 'stale' if snap else 'not loaded', 'checked_at':snap[0].isoformat() if snap else None,'fixtures':sum(t>now for _,_,t in snap[1].values()) if current else 0,'skipped':snap[2] if snap else 0,'source':NBA_URL if league==NBA else NHL_URL}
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
            status=self.status(league,now); snap=self.snapshots.get(league); index=defaultdict(list)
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
