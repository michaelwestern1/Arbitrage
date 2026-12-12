"""Local dated roster references, never inferred from odds or automatically refreshed.
A match establishes roster-reference consistency, not game participation or settlement.
"""
from collections import defaultdict
from datetime import date, timedelta, timezone
from pathlib import Path
import json
from urllib.parse import urlparse
from .combined import norm, team

DEFAULT_PATH = Path(__file__).resolve().parent.parent / 'data' / 'roster_reference.json'
OPEN_PATH = DEFAULT_PATH.with_name('open_roster_reference.json')
NFLVERSE_ROOT = 'https://github.com/nflverse/nflverse-data/releases/download/rosters/'
NFLVERSE_LICENSE = 'https://creativecommons.org/licenses/by/4.0/'

class Roster:
    def __init__(self, records=(), error=None):
        self.index=defaultdict(list); self.error=error; self.records=set(); self.by_id=defaultdict(set)
        for r in records:
            if not isinstance(r,dict) or any(not isinstance(r.get(k),str) or not r[k].strip() for k in ('league','name','team','observed_on','source','id')):
                raise ValueError('Invalid roster record')
            league=r['league']; name=norm(r['name']); club=team(r['team'],league)
            observed=date.fromisoformat(r['observed_on']); source=r['source']; pid=str(r['id']).strip()
            if not name or len(name.split())<2 or not club or not pid or urlparse(source).scheme!='https' or not urlparse(source).hostname:
                raise ValueError('Invalid roster record')
            aliases=r.get('aliases',[])
            if not isinstance(aliases,list) or any(not isinstance(a,str) or len(norm(a).split())<2 for a in aliases):
                raise ValueError('Invalid roster alias')
            item=(name,club,observed,source,pid)
            self.records.add((league,item)); self.by_id[(league,pid)].add(item)
            for alias in {name,*(norm(a) for a in aliases)}:
                self.index[(league,alias)].append(item)

    @classmethod
    def load(cls,path=DEFAULT_PATH):
        try:
            payload=json.loads(Path(path).read_text())
            if not isinstance(payload,dict) or payload.get('schema')!=1 or not isinstance(payload.get('players'),list):
                raise ValueError('Invalid roster schema')
            return cls(payload['players'])
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return cls(error='Roster reference unavailable or invalid; player data held for review')

    @staticmethod
    def open_record(r):
        import re
        return (isinstance(r,dict) and r.get('league')=='americanfootball_nfl'
                and isinstance(r.get('source'),str)
                and re.fullmatch(re.escape(NFLVERSE_ROOT)+r'roster_[0-9]{4}\.csv',r['source']) is not None
                and r.get('license')==NFLVERSE_LICENSE
                and isinstance(r.get('id'),str) and re.fullmatch(r'nflverse:gsis:[0-9]{2}-[0-9]{7}',r['id']) is not None)

    @classmethod
    def load_open(cls,path=OPEN_PATH):
        try:
            payload=json.loads(Path(path).read_text())
            if not isinstance(payload,dict) or payload.get('schema')!=1 or not isinstance(payload.get('players'),list):
                raise ValueError('Invalid roster schema')
            rows=payload['players']
            if any(not cls.open_record(r) for r in rows): raise ValueError('Unapproved source')
            return cls(rows)
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return cls(error='Open roster unavailable or invalid; legacy sources are not used')

    def coverage(self,now):
        today=now.astimezone(timezone.utc).date(); groups=defaultdict(list)
        from .combined import NHL, OTHER_ALIASES
        for league,r in self.records: groups[league].append(r)
        for league in ('basketball_nba','icehockey_nhl','americanfootball_nfl'): groups.setdefault(league,[])
        out=[]
        for league,rows in sorted(groups.items()):
            current=[r for r in rows if r[2]<=today<=r[2]+timedelta(days=1)]
            known=NHL if league=='icehockey_nhl' else OTHER_ALIASES.get(league,{})
            out.append(dict(league=league,players=len({r[4] for r in rows}),current_players=len({r[4] for r in current}),current_teams=len({r[1] for r in current}),expected_teams=len(set(known.values())),latest_observation=max((r[2].isoformat() for r in rows),default=None)))
        return dict(leagues=out,error=self.error,as_of=today.isoformat())

    def lookup(self,league,name,now,start):
        # A manually sourced snapshot is short-lived. No future-dated evidence,
        # historical backfill, or reuse beyond the next UTC calendar day.
        today=now.astimezone(timezone.utc).date(); event_day=start.astimezone(timezone.utc).date()
        matches={r for r in self.index.get((league,norm(name)),[]) if r[2]<=today<=r[2]+timedelta(days=1) and r[2]<=event_day<=r[2]+timedelta(days=1)}
        if not matches: return None,'No current independent roster reference'
        identities={(r[0],r[1],r[4]) for r in matches}
        if len(identities)!=1: return None,'Ambiguous independent roster identity'
        entry=max(matches,key=lambda r:(r[2],r[3]))
        same_id={ (r[0],r[1]) for r in self.by_id[(league,entry[4])] if r[2]<=today<=r[2]+timedelta(days=1) and r[2]<=event_day<=r[2]+timedelta(days=1)}
        if len(same_id)!=1: return None,'Ambiguous independent roster identity'
        return entry,None

    def canonical(self,league,name,now,start):
        entry,_=self.lookup(league,name,now,start)
        return entry[0] if entry else norm(name)
