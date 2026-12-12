"""Explicit local import from ESPN's public sports-data endpoints (not odds APIs).
Endpoint contracts are unofficial. Abort a selected league on missing or inconsistent data.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import tempfile
import time

import requests
from .combined import NHL, OTHER_ALIASES, norm, team, stamp
from .roster import Roster, DEFAULT_PATH

LEAGUES = {'nba': ('basketball_nba','basketball/nba'),
           'nhl': ('icehockey_nhl','hockey/nhl'),
           'nfl': ('americanfootball_nfl','football/nfl')}
BASE = 'https://site.api.espn.com/apis/site/v2/sports/'
LIMIT = 2_000_000

def canonical_club(name, league):
    if not isinstance(name,str): raise ValueError('Missing team name')
    value=team(name,league)
    # ESPN uses LA Clippers in some responses; the known league-scoped alias
    # table already resolves this. Do not accept unknown franchise names.
    known=set((NHL if league=='icehockey_nhl' else OTHER_ALIASES[league]).values())
    if value not in known: raise ValueError('Unknown franchise: '+str(name))
    return value

def team_catalog(payload, league, slug):
    sports=payload['sports']
    leagues=[l for s in sports for l in s['leagues'] if l.get('slug')==slug]
    if len(leagues)!=1: raise ValueError('Unexpected league catalog')
    entries=leagues[0]['teams']; result={}
    for item in entries:
        t=item['team']; tid=t['id']; name=canonical_club(t['displayName'],league)
        if not isinstance(tid,str) or not re.fullmatch(r'[0-9]{1,12}',tid) or tid in result or name in result.values():
            raise ValueError('Duplicate or invalid team identifier')
        result[tid]=name
    expected=set((NHL if league=='icehockey_nhl' else OTHER_ALIASES[league]).values())
    if set(result.values())!=expected: raise ValueError('Incomplete or unexpected franchise catalog')
    return result

def parse_team(payload, league, slug, team_id, club, now, source, quarantine=None, known_ids=None):
    if payload.get('status')!='success': raise ValueError('Roster response did not report success')
    observed=stamp(payload.get('timestamp'))
    if not observed or not timedelta(0)<=now-observed<=timedelta(hours=24):
        raise ValueError('Roster source timestamp missing, stale or future')
    t=payload['team']
    if str(t['id'])!=team_id or canonical_club(t['displayName'],league)!=club:
        raise ValueError('Roster team does not match requested franchise')
    season=payload['season']['year']
    current_year=now.year+(1 if slug in ('nba','nhl') and now.month>=7 else 0)
    if type(season) is not int or season!=current_year: raise ValueError('Unexpected roster season')
    athletes=payload['athletes']; rows=[]
    if not isinstance(athletes,list) or not athletes: raise ValueError('Empty roster')
    for a in athletes:
        if not isinstance(a,dict): raise ValueError('Invalid athlete entry')
        if 'items' in a:
            if not isinstance(a['items'],list): raise ValueError('Invalid roster group')
            rows.extend(a['items'])
        else: rows.append(a)
    records=[]; seen=set()
    for a in rows:
        if not isinstance(a,dict): raise ValueError('Invalid athlete entry')
        pid=a.get('id'); name=a.get('fullName')
        if not isinstance(pid,str) or not re.fullmatch(r'[0-9]{1,15}',pid) or not isinstance(name,str) or len(norm(name).split())<2 or pid in seen:
            raise ValueError('Missing or duplicate player identity')
        seen.add(pid)
        # When present, athlete team references must support the same team and league.
        refs=a.get('teams')
        if refs is not None:
            expected=f'/leagues/{slug}/seasons/{season}/teams/{team_id}'
            if not isinstance(refs,list) or not refs or any(not isinstance(r,dict) or not str(r.get('$ref','')).split('?')[0].rstrip('/').endswith(expected) for r in refs):
                # A known but different same-season team is ambiguous too,
                # even when it is the only reference. Never choose a club by
                # order or infer a transfer from inconsistent metadata.
                pattern = rf'/leagues/{re.escape(slug)}/seasons/{season}/teams/([0-9]{{1,12}})$'
                matches = [re.search(pattern, str(r.get('$ref','')).split('?')[0].rstrip('/'))
                           if isinstance(r,dict) else None for r in refs] if isinstance(refs,list) else []
                ids = {m.group(1) for m in matches if m is not None}
                if (quarantine is not None and matches and all(matches)
                        and known_ids is not None
                        and (ids<=set(known_ids) or (slug=='nfl' and team_id in ids and len(ids)>1))
                        and ids != {team_id}):
                    key=f'espn:{slug}:{pid}'
                    prior=quarantine.get(key)
                    # Retain all observed conflicting IDs, including the roster
                    # endpoint's requested team, for diagnostic review.
                    quarantine[key] = (name, tuple(sorted(ids | {team_id} | (set(prior[1]) if prior else set()))))
                    continue
                raise ValueError(f'Conflicting athlete team reference: {name}; {club}; expected {expected}; received {refs!r}')
        aliases=[]
        # Only the single previously independently documented name variant.
        if league=='basketball_nba' and norm(name)=='jaime jaquez jr': aliases=['Jaime Jaquez']
        records.append(dict(league=league,id=f'espn:{slug}:{pid}',name=name,team=club,
                            observed_on=observed.astimezone(timezone.utc).date().isoformat(),source=source,aliases=aliases))
    if len(records)<{'nba':8,'nhl':15,'nfl':25}[slug] or len(records)>150:
        raise ValueError('Implausible roster size; review source')
    return records

def get_json(session,url):
    with session.get(url,timeout=(8,20),allow_redirects=False,stream=True) as response:
        if response.status_code!=200: raise ValueError(f'Roster HTTP {response.status_code}')
        chunks=[]; size=0
        for part in response.iter_content(65536):
            size+=len(part)
            if size>LIMIT: raise ValueError('Roster response exceeds size limit')
            chunks.append(part)
        return json.loads(b''.join(chunks))

def fetch_league(slug, get, clock=lambda:datetime.now(timezone.utc), pause=lambda:time.sleep(.25), report=None):
    league,path=LEAGUES[slug]; root=BASE+path+'/teams'
    catalog=team_catalog(get(root+'?limit=100'),league,slug); records=[]; seen=set(); quarantine={}
    for tid,club in sorted(catalog.items()):
        pause(); url=root+'/'+tid+'/roster'
        rows=parse_team(get(url),league,slug,tid,club,clock(),url,quarantine,catalog)
        records.extend(rows)
    # A quarantined identity must not re-enter through a different team roster.
    held_names={norm(name) for name,_ in quarantine.values()}
    records=[r for r in records if r['id'] not in quarantine and norm(r['name']) not in held_names
             and not any(norm(a) in held_names for a in r.get('aliases',[]))]
    counts=Counter(r['team'] for r in records)
    minimum={'nba':8,'nhl':15,'nfl':25}[slug]
    if any(counts[c]<minimum for c in catalog.values()):
        raise ValueError('Insufficient roster coverage after quarantining ambiguous players')
    for r in records:
        if r['id'] in seen: raise ValueError('Player listed on multiple franchises; review source before importing')
        seen.add(r['id'])
    if report is not None:
        for pid,(name,ids) in sorted(quarantine.items()):
            report(f'Quarantined {name} ({pid}): conflicting team IDs {", ".join(ids)}')
        report(f'{len(quarantine)} ambiguous player identities quarantined; {len(catalog)} franchises checked')
    Roster(records) # validate before allowing publication
    return records

def publish(path, replacements):
    path=Path(path); existing=[]
    if path.exists():
        payload=json.loads(path.read_text())
        if payload.get('schema')!=1 or not isinstance(payload.get('players'),list): raise ValueError('Existing roster file is invalid')
        existing=payload['players']; Roster(existing)
    leagues={LEAGUES[s][0] for s in replacements}
    merged=[r for r in existing if r['league'] not in leagues]
    for slug,records in replacements.items():
        league=LEAGUES[slug][0]
        if not records or any(r['league']!=league for r in records): raise ValueError('Incomplete replacement')
        expected=set((NHL if league=='icehockey_nhl' else OTHER_ALIASES[league]).values())
        if {team(r['team'],league) for r in records}!=expected: raise ValueError('Incomplete franchise coverage')
        merged.extend(records)
    Roster(merged)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,delete=False) as f:
            tmp=Path(f.name); json.dump({'schema':1,'players':merged},f,ensure_ascii=False,indent=2); f.write('\n')
        tmp.replace(path)
    finally:
        if tmp is not None and tmp.exists(): tmp.unlink()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--league',choices=(*LEAGUES,'all'),default='nba')
    p.add_argument('--output',type=Path,default=DEFAULT_PATH)
    args=p.parse_args(); slugs=list(LEAGUES) if args.league=='all' else [args.league]
    try:
        with requests.Session() as session:
            session.headers['User-Agent']='ArbCanada roster reference import/1.0'
            replacements={}
            for slug in slugs:
                print(f'Checking {slug.upper()} roster references...',flush=True)
                replacements[slug]=fetch_league(slug,lambda url:get_json(session,url),report=lambda msg:print(msg,flush=True))
                print(f'{len(replacements[slug])} records retrieved (not published yet)',flush=True)
        publish(args.output,replacements)
        print('Roster reference saved:',args.output)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,requests.RequestException) as exc:
        p.exit(1,f'Import stopped; existing reference not replaced: {exc}\n')

if __name__=='__main__': main()
