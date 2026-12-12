"""Manual nflverse roster snapshot import. No odds requests or account required."""
import argparse
import csv
import hashlib
import io
import json
import re
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from .combined import OTHER_ALIASES, norm, stamp
from .roster import Roster, OPEN_PATH, NFLVERSE_ROOT, NFLVERSE_LICENSE

LEAGUE = 'americanfootball_nfl'
API = 'https://api.github.com/repos/nflverse/nflverse-data'
MAX_BYTES = 4_000_000
# Provider abbreviations, deliberately separate from free-form outcome aliases.
CLUBS = dict(zip('ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LV LAC LA MIA MIN NE NO NYG NYJ PHI PIT SF SEA TB TEN WAS'.split(),
    'Arizona Cardinals;Atlanta Falcons;Baltimore Ravens;Buffalo Bills;Carolina Panthers;Chicago Bears;Cincinnati Bengals;Cleveland Browns;Dallas Cowboys;Denver Broncos;Detroit Lions;Green Bay Packers;Houston Texans;Indianapolis Colts;Jacksonville Jaguars;Kansas City Chiefs;Las Vegas Raiders;Los Angeles Chargers;Los Angeles Rams;Miami Dolphins;Minnesota Vikings;New England Patriots;New Orleans Saints;New York Giants;New York Jets;Philadelphia Eagles;Pittsburgh Steelers;San Francisco 49ers;Seattle Seahawks;Tampa Bay Buccaneers;Tennessee Titans;Washington Commanders'.lower().split(';')))
CLUBS.update({'JAC': CLUBS['JAX'], 'LAR': CLUBS['LA'], 'WSH': CLUBS['WAS']})
EXPECTED = set(OTHER_ALIASES[LEAGUE].values())

def season_year(now):
    return now.year - (now.month < 3)

def asset_info(asset, now):
    name = f'roster_{season_year(now)}.csv'
    url = NFLVERSE_ROOT + name
    if asset.get('name') != name or asset.get('browser_download_url') != url or asset.get('state') != 'uploaded':
        raise ValueError('Unexpected roster asset')
    observed = stamp(asset.get('updated_at'))
    if not observed or not timedelta(0) <= now-observed <= timedelta(hours=24):
        raise ValueError('Roster release is stale, future-dated, or missing its timestamp')
    digest = asset.get('digest')
    if not isinstance(digest,str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', digest):
        raise ValueError('Roster release has no usable SHA-256 digest')
    size = asset.get('size')
    if type(size) is not int or not 0 < size <= MAX_BYTES:
        raise ValueError('Unexpected roster asset size')
    return url, observed, digest[7:], size

def parse_snapshot(raw, asset, now, report=print):
    url, observed, digest, size = asset_info(asset, now)
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('Roster download does not match release metadata')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''))
    required = {'season','team','status','full_name','gsis_id'}
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or not required <= set(reader.fieldnames):
        raise ValueError('Roster CSV schema changed')
    candidates = defaultdict(set); names = defaultdict(set); held = set(); excluded = 0
    for row in reader:
        if None in row or any(row.get(k) is None for k in required):
            raise ValueError('Malformed roster CSV row')
        if row['season'] != str(season_year(now)):
            raise ValueError('Unexpected roster season')
        # The season-level asset includes non-active players. Do not infer eligibility
        # from a historical team or a practice-squad/free-agent listing.
        pid, name = row['gsis_id'].strip(), row['full_name'].strip()
        if row['status'].strip() != 'ACT':
            if re.fullmatch(r'[0-9]{2}-[0-9]{7}',pid): held.add(pid)
            continue
        club = CLUBS.get(row['team'].strip())
        if not club: raise ValueError('Unknown active NFL team abbreviation: '+row['team'])
        if not re.fullmatch(r'[0-9]{2}-[0-9]{7}',pid) or len(norm(name).split()) < 2:
            excluded += 1
            continue
        candidates[pid].add((name,club)); names[norm(name)].add(pid)
    records=[]; ambiguous=0
    for pid, variants in sorted(candidates.items()):
        if pid in held or len(variants)!=1:
            ambiguous += 1; continue
        name,club=next(iter(variants))
        if len(names[norm(name)])!=1:
            ambiguous += 1; continue
        records.append(dict(league=LEAGUE,id='nflverse:gsis:'+pid,name=name,team=club,
            observed_on=observed.date().isoformat(),source=url,aliases=[],license=NFLVERSE_LICENSE,
            source_updated_at=observed.isoformat(),source_sha256=digest))
    counts=Counter(r['team'] for r in records)
    if set(counts)!=EXPECTED or any(not 25 <= n <= 100 for n in counts.values()):
        missing=sorted(c for c in EXPECTED if counts[c]<25)
        raise ValueError('Insufficient or implausible active roster coverage: '+', '.join(missing))
    Roster(records)
    if report: report(f'{len(records)} active player references; {len(counts)}/32 teams; {ambiguous} ambiguous and {excluded} incomplete identities excluded')
    return records

def get_bytes(session,url,limit=MAX_BYTES):
    with session.get(url,timeout=(10,30),stream=True) as r:
        r.raise_for_status()
        out=bytearray()
        for chunk in r.iter_content(65536):
            out.extend(chunk)
            if len(out)>limit: raise ValueError('Response exceeds size limit')
        return bytes(out)

def fetch(session, now):
    release=json.loads(get_bytes(session,API+'/releases/tags/rosters'))
    if release.get('tag_name')!='rosters' or type(release.get('id')) is not int:
        raise ValueError('Unexpected roster release')
    expected=f'roster_{season_year(now)}.csv'
    found=[a for a in release.get('assets',[]) if a.get('name')==expected]
    if not found:
        for page in range(1,12):
            assets=json.loads(get_bytes(session,API+f'/releases/{release["id"]}/assets?per_page=100&page={page}'))
            if not isinstance(assets,list): raise ValueError('Unexpected asset list')
            found.extend(a for a in assets if a.get('name')==expected)
            if found or len(assets)<100: break
    if len(found)!=1: raise ValueError('Current-season roster asset not found uniquely')
    url,*_=asset_info(found[0],now)
    return parse_snapshot(get_bytes(session,url),found[0],now)

def publish_open(path,records):
    path=Path(path)
    if path.name=='roster_reference.json': raise ValueError('Use the separate open_roster_reference.json; legacy data is not replaced')
    if not records or any(not Roster.open_record(r) for r in records): raise ValueError('Unapproved roster records')
    if {r['team'] for r in records}!=EXPECTED: raise ValueError('Incomplete roster coverage')
    Roster(records)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            json.dump({'schema':1,'attribution':'nflverse contributors; CC BY 4.0; normalized and filtered by ArbCanada','players':records},f,ensure_ascii=False,indent=2); f.write('\n')
        tmp.replace(path)
    finally:
        if tmp is not None and tmp.exists(): tmp.unlink()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--league',choices=['nfl','nba','nhl','all'],default='nfl')
    p.add_argument('--output',type=Path,default=OPEN_PATH)
    args=p.parse_args()
    if args.league!='nfl': p.exit(1,'V31 only supports nflverse NFL roster imports; no approved NBA/NHL source yet.\n')
    try:
        with requests.Session() as session:
            session.headers['User-Agent']='ArbCanada open roster import/1.0'
            rows=fetch(session,datetime.now(timezone.utc))
        publish_open(args.output,rows)
        print('Open roster reference saved:',args.output)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,requests.RequestException) as exc:
        p.exit(1,f'Import stopped; existing open reference not replaced: {exc}\n')

if __name__=='__main__': main()
