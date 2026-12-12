"""Synthetic fixtures, no network or odds calls."""
import csv
import hashlib
import io
import json
from datetime import datetime,timedelta,timezone
import pytest
from app.open_roster import CLUBS, EXPECTED, parse_snapshot, publish_open, season_year
from app.roster import Roster, NFLVERSE_ROOT, NFLVERSE_LICENSE

NOW=datetime(2026,12,11,23,tzinfo=timezone.utc)
FIELDS=['season','team','status','full_name','gsis_id']

def fixture():
    codes={club:code for code,club in CLUBS.items()}
    assert set(codes)==EXPECTED and len(codes)==32
    return [dict(season='2026',team=code,status='ACT',full_name=f'Test Player {i}',gsis_id=f'00-{i:07d}')
            for j,code in enumerate(codes.values()) for i in range(j*30,(j+1)*30)]

def data(rows):
    f=io.StringIO(); writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
    raw=f.getvalue().encode(); asset=dict(name='roster_2026.csv',browser_download_url=NFLVERSE_ROOT+'roster_2026.csv',state='uploaded',updated_at=NOW.isoformat(),digest='sha256:'+hashlib.sha256(raw).hexdigest(),size=len(raw))
    return raw,asset

def parse(rows):
    return parse_snapshot(*data(rows),NOW,report=None)

def test_complete_open_import(tmp_path):
    rows=parse(fixture()); assert len(rows)==960
    assert all(r['license']==NFLVERSE_LICENSE for r in rows)
    path=tmp_path/'open_roster_reference.json'; publish_open(path,rows)
    status=Roster.load_open(path).coverage(NOW)
    assert not status['error']; assert status['leagues'][0]['current_teams']==32
    assert all(r['current_players']==0 for r in Roster.load_open(path).coverage(NOW+timedelta(days=2))['leagues'])

@pytest.mark.parametrize('change',['checksum','size','stale','future','missing_timestamp','wrong_url','wrong_season','missing_digest'])
def test_asset_validation(change):
    raw,asset=data(fixture())
    if change=='checksum': raw=raw.replace(b'Test',b'Fake',1)
    elif change=='size': asset['size']+=1
    elif change=='stale': asset['updated_at']=(NOW-timedelta(hours=25)).isoformat()
    elif change=='future': asset['updated_at']=(NOW+timedelta(seconds=1)).isoformat()
    elif change=='missing_timestamp': asset.pop('updated_at')
    elif change=='wrong_url': asset['browser_download_url']='https://example.org/roster_2026.csv'
    elif change=='wrong_season': asset['name']='roster_2025.csv'
    else: asset.pop('digest')
    with pytest.raises(ValueError): parse_snapshot(raw,asset,NOW,report=None)

@pytest.mark.parametrize('change',['missing_team','unknown_team','wrong_season','too_few_active'])
def test_incomplete_or_wrong_data(change):
    rows=fixture()
    if change=='missing_team': rows=rows[30:]
    elif change=='unknown_team': rows[0]['team']='XX'
    elif change=='wrong_season': rows[0]['season']='2025'
    else:
        for row in rows[:15]: row['status']='UFA'
    with pytest.raises(ValueError): parse(rows)

def test_conflicting_identity_excluded():
    rows=fixture(); rows.append(dict(rows[0],team=rows[30]['team']))
    rows.append(dict(rows[1],status='UFA'))
    rows.append(dict(rows[2],gsis_id='00-9999999'))
    result=parse(rows); assert len(result)==957
    assert not {r['name'] for r in result}&{'Test Player 0','Test Player 1','Test Player 2'}

def test_reject_legacy_file(tmp_path):
    row=dict(parse(fixture())[0],source='https://site.api.espn.com/roster')
    path=tmp_path/'legacy.json'; path.write_text(json.dumps({'schema':1,'players':[row]}))
    assert Roster.load_open(path).error
    assert not Roster.load_open(path).records

def test_do_not_replace_legacy(tmp_path):
    path=tmp_path/'roster_reference.json'; path.write_text('legacy data')
    with pytest.raises(ValueError): publish_open(path,parse(fixture()))
    assert path.read_text()=='legacy data'

def test_season_rollover():
    assert season_year(datetime(2027,1,1,tzinfo=timezone.utc))==2026
    assert season_year(datetime(2027,3,1,tzinfo=timezone.utc))==2027
