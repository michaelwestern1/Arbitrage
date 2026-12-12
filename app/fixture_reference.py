"""Independent NFL fixture QA (not price, market or settlement eligibility).
Only schedule fields are retained, from the CC BY 4.0 nflverse release.
"""
import csv
import hashlib
import io
import json
import re
import threading
import os
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from collections import defaultdict, Counter
import requests
from .combined import stamp, team
from .open_roster import CLUBS, get_bytes, API, season_year
from .propline import KEY, BOOK, REGION

LEAGUE = 'americanfootball_nfl'
URL = 'https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv'
ATTRIBUTION = 'nflverse contributors; schedules maintained by Lee Sharpe; CC BY 4.0; filtered and normalized by ArbCanada'
LIMIT = 12_000_000
MAX_AGE = timedelta(days=3)


def parse_schedule(raw, asset, now):
    observed = stamp(asset.get('updated_at'))
    digest = asset.get('digest')
    if (asset.get('name') != 'games.csv' or asset.get('browser_download_url') != URL or
        asset.get('state') != 'uploaded' or not observed or not timedelta(0) <= now-observed <= MAX_AGE or
        type(asset.get('size')) is not int or not 0 < asset['size'] <= LIMIT or
        not isinstance(digest,str) or not re.fullmatch(r'sha256:[a-f0-9]{64}',digest) or
        len(raw) != asset['size'] or 'sha256:'+hashlib.sha256(raw).hexdigest() != digest):
        raise ValueError('Invalid, stale or unverifiable schedule release')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
    fields = {'game_id','season','game_type','gameday','gametime','home_team','away_team','home_score','away_score'}
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or not fields <= set(reader.fieldnames):
        raise ValueError('Schedule schema changed')
    records={}; seen=set(); skipped=0
    for r in reader:
        if None in r or any(r.get(f) is None for f in fields): raise ValueError('Malformed schedule row')
        if r['season'] != str(season_year(now)) or r['game_type'] not in ('REG','WC','DIV','CON','SB'): continue
        eid=r['game_id']
        if not eid or eid in seen: raise ValueError('Duplicate or missing schedule ID')
        seen.add(eid)
        if any(r[k].strip() not in ('','NA') for k in ('home_score','away_score')): continue
        h,a=CLUBS.get(r['home_team']),CLUBS.get(r['away_team'])
        if not h or not a or h==a: skipped+=1; continue
        try:
            local=datetime.strptime(r['gameday']+' '+r['gametime'],'%Y-%m-%d %H:%M')
            eastern=ZoneInfo('America/New_York')
            # Do not infer which kickoff is intended in a DST overlap or gap.
            if local.replace(tzinfo=eastern,fold=0).utcoffset()!=local.replace(tzinfo=eastern,fold=1).utcoffset():
                skipped+=1; continue
            start=local.replace(tzinfo=eastern).astimezone(timezone.utc)
        except ValueError: skipped+=1; continue
        if now < start <= now+timedelta(days=14): records[eid]=(h,a,start)
    if not seen: raise ValueError('Current NFL season missing')
    return {'source_updated_at':observed,'checked_at':now,'records':records,'skipped':skipped}


def fetch(now):
    with requests.Session() as session:
        session.headers['User-Agent']='ArbCanada fixture QA/1.0'
        release=json.loads(get_bytes(session,API+'/releases/tags/schedules'))
        if release.get('tag_name')!='schedules': raise ValueError('Unexpected schedule release')
        assets=[a for a in release.get('assets',[]) if a.get('name')=='games.csv']
        if len(assets)!=1: raise ValueError('Schedule asset unavailable')
        # Validate locator before fetching, regardless of release metadata.
        return parse_schedule(get_bytes(session,URL,LIMIT),assets[0],now)


class FixtureReference:
    def __init__(self, cache_path=None):
        self.cache_path=Path(cache_path) if cache_path else None
        self.snapshot=None
        self.lock=threading.Lock()
        self.cache_state='disabled' if self.cache_path is None else 'not loaded'
        self._load_cache()

    def _load_cache(self):
        if self.cache_path is None or not self.cache_path.exists(): return
        try:
            if self.cache_path.stat().st_size>1_000_000: raise ValueError('oversized cache')
            d=json.loads(self.cache_path.read_text())
            if d['version']!=1 or d['source']!=URL: raise ValueError('unexpected cache format')
            checked,updated=stamp(d['checked_at']),stamp(d['source_updated_at'])
            if not checked or not updated or not timedelta(0)<=checked-updated<=MAX_AGE: raise ValueError('invalid timestamps')
            if type(d['skipped']) is not int or d['skipped']<0: raise ValueError('invalid count')
            rows=d['records']; known=set(CLUBS.values()); records={}
            if not isinstance(rows,dict) or len(rows)>500: raise ValueError('invalid records')
            for eid,(h,a,raw_start) in rows.items():
                start=stamp(raw_start)
                if not eid or h not in known or a not in known or h==a or not start or not checked<start<=checked+timedelta(days=14): raise ValueError('invalid fixture')
                records[eid]=(h,a,start)
            self.snapshot={'checked_at':checked,'source_updated_at':updated,'skipped':d['skipped'],'records':records}
            self.cache_state='restored'
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            self.cache_state='invalid; refresh required'

    def _save_cache(self, snapshot):
        if self.cache_path is None: return
        name=None
        try:
            self.cache_path.parent.mkdir(parents=True,exist_ok=True)
            data={'version':1,'source':URL,'checked_at':snapshot['checked_at'].isoformat(),'source_updated_at':snapshot['source_updated_at'].isoformat(),'skipped':snapshot['skipped'],'records':{k:[h,a,t.isoformat()] for k,(h,a,t) in snapshot['records'].items()}}
            with tempfile.NamedTemporaryFile(mode='w',dir=self.cache_path.parent,delete=False) as f:
                name=f.name; json.dump(data,f); f.flush(); os.fsync(f.fileno())
            os.replace(name,self.cache_path); self.cache_state='saved'
        except OSError:
            self.cache_state='write failed; memory only'
        finally:
            if name and os.path.exists(name):
                try: os.unlink(name)
                except OSError: pass

    def refresh_if_needed(self):
        if self.status()['state']=='current': return
        try: self.refresh()
        except Exception: pass  # retain any old snapshot; status continues to report stale or not loaded

    def refresh(self,now=None):
        now=now or datetime.now(timezone.utc)
        if not self.lock.acquire(False): raise ValueError('Schedule check already running')
        try:
            self.snapshot=fetch(now)
            self._save_cache(self.snapshot)
            return self.status(now)
        finally: self.lock.release()
    def status(self,now=None):
        now=now or datetime.now(timezone.utc)
        return self._status(self.snapshot,now)
    def _status(self,s,now):
        valid=bool(s and timedelta(0)<=now-s['source_updated_at']<=MAX_AGE and timedelta(0)<=now-s['checked_at']<=timedelta(hours=24))
        return {'state':'current' if valid else 'stale' if s else 'not loaded',
                'fixtures':sum(r[2]>now for r in s['records'].values()) if valid else 0,
                'checked_at':s['checked_at'].isoformat() if s else None,
                'source_updated_at':s['source_updated_at'].isoformat() if s else None,
                'skipped':s['skipped'] if s else 0,'cache_state':self.cache_state,'source':URL,'attribution':ATTRIBUTION}
    def evaluate(self,batches,now=None):
        """Return public counts plus exact fixture identities for this evaluation."""
        now=now or datetime.now(timezone.utc)
        snapshot=self.snapshot
        status=self._status(snapshot,now)
        groups=defaultdict(set)
        for b in batches:
            if b.get('provider')!='propline': continue
            for r in b.get('rows',[]):
                if r.get('sport')!=LEAGUE or r.get('book_key')!=KEY or r.get('book')!=BOOK or r.get('region')!=REGION: continue
                start=stamp(r.get('commence')); eid=r.get('event_id')
                if eid and start and start>now:
                    groups[str(eid)].add((team(r.get('home',''),LEAGUE),team(r.get('away',''),LEAGUE),start))
        counts=Counter()
        counts['observed']=len(groups)
        if status['state']!='current': return dict(status,**counts), set()
        ref=snapshot['records']; matches={}
        for eid,variants in groups.items():
            if len(variants)!=1: counts['ambiguous']+=1; continue
            h,a,start=next(iter(variants))
            near=[rid for rid,(rh,ra,rs) in ref.items() if (rh,ra)==(h,a) and rs>now and abs(rs-start)<=timedelta(minutes=10)]
            if len(near)==1: matches[eid]=near[0]
            elif near: counts['ambiguous']+=1
            else: counts['unmatched']+=1
        reverse=Counter(matches.values())
        confirmed=set()
        for eid,rid in matches.items():
            counts['matched' if reverse[rid]==1 else 'ambiguous']+=1
            if reverse[rid]==1: confirmed.add((eid,*next(iter(groups[eid]))))
        return dict(status,**counts), confirmed

    def review(self,batches,now=None):
        return self.evaluate(batches,now)[0]
