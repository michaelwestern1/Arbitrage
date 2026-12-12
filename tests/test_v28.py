"""Synthetic source fixtures; never published as runtime data."""
from datetime import datetime, timedelta, timezone
import json
import pytest
from app.roster_import import LEAGUES, BASE, team_catalog, parse_team, fetch_league, publish
from app.roster import Roster
from app.combined import NHL, OTHER_ALIASES

NOW=datetime(2026,12,11,23,tzinfo=timezone.utc)

def clubs(slug):
    league,_=LEAGUES[slug]
    return sorted(set((NHL if slug=='nhl' else OTHER_ALIASES[league]).values()))

def catalog(slug):
    return {'sports':[{'leagues':[{'slug':slug,'teams':[{'team':{'id':str(i+1),'displayName':c}} for i,c in enumerate(clubs(slug))]}]}]}

def payload(slug,tid='1',club=None):
    n={'nba':12,'nhl':23,'nfl':53}[slug]; season=2026 if slug=='nfl' else 2027
    rows=[{'id':str(int(tid)*1000+i),'fullName':f'Test Player {tid} {i}', 'teams':[{'$ref':f'http://sports.core.api.espn.pvt/v2/sports/example/leagues/{slug}/seasons/{season}/teams/{tid}?lang=en'}]} for i in range(n)]
    return {'status':'success','timestamp':NOW.isoformat(),'season':{'year':season},'team':{'id':tid,'displayName':club or clubs(slug)[int(tid)-1]},'athletes':rows if slug=='nba' else [{'position':'group','items':rows}]}

def parse(slug,data):
    return parse_team(data,LEAGUES[slug][0],slug,'1',clubs(slug)[0],NOW,BASE+LEAGUES[slug][1]+'/teams/1/roster')

@pytest.mark.parametrize('slug,n',[('nba',30),('nhl',32),('nfl',32)])
def test_complete_catalog(slug,n):
    assert len(team_catalog(catalog(slug),LEAGUES[slug][0],slug))==n

@pytest.mark.parametrize('slug,n',[('nba',12),('nhl',23),('nfl',53)])
def test_parse_flat_and_grouped(slug,n):
    rows=parse(slug,payload(slug)); assert len(rows)==n
    assert rows[0]['observed_on']=='2026-12-11' and rows[0]['id'].startswith('espn:'+slug+':')
    assert not rows[0]['aliases']

@pytest.mark.parametrize('change',['missing_team','duplicate_team','other_league','unknown_team'])
def test_bad_catalog(change):
    p=catalog('nba'); l=p['sports'][0]['leagues'][0]
    if change=='missing_team': l['teams'].pop()
    elif change=='duplicate_team': l['teams'].append(l['teams'][0])
    elif change=='other_league': l['slug']='wnba'
    else: l['teams'][0]['team']['displayName']='Unknown Franchise'
    with pytest.raises(ValueError): team_catalog(p,LEAGUES['nba'][0],'nba')

@pytest.mark.parametrize('change',['stale','future','missing_timestamp','bad_status','wrong_team','wrong_id','wrong_season','empty','small','duplicate','wrong_reference','missing_name'])
def test_bad_roster(change):
    p=payload('nba')
    if change=='stale': p['timestamp']=(NOW-timedelta(hours=25)).isoformat()
    elif change=='future': p['timestamp']=(NOW+timedelta(seconds=1)).isoformat()
    elif change=='missing_timestamp': p.pop('timestamp')
    elif change=='bad_status': p['status']='error'
    elif change=='wrong_team': p['team']['displayName']='Boston Celtics'
    elif change=='wrong_id': p['team']['id']='99'
    elif change=='wrong_season': p['season']['year']=2026
    elif change=='empty': p['athletes']=[]
    elif change=='small': p['athletes']=p['athletes'][:1]
    elif change=='duplicate': p['athletes'].append(p['athletes'][0])
    elif change=='wrong_reference': p['athletes'][0]['teams'][0]['$ref']='https://example.org/leagues/nba/seasons/2027/teams/2'
    else: p['athletes'][0].pop('fullName')
    with pytest.raises(ValueError): parse('nba',p)

def test_explicit_alias_not_general_suffix_stripping():
    p=payload('nba'); p['athletes'][0]['fullName']='Jaime Jaquez Jr.'; p['athletes'][1]['fullName']='Other Person Jr.'
    rows=parse('nba',p); assert rows[0]['aliases']==['Jaime Jaquez']; assert rows[1]['aliases']==[]

def full_fetch(slug='nba',error=False,dup=False):
    def get(url):
        if url.endswith('?limit=100'): return catalog(slug)
        tid=url.split('/')[-2]
        if error and tid=='2': raise ValueError('source unavailable')
        p=payload(slug,tid)
        if dup and tid=='2': p['athletes'][0]['id']='1000'
        return p
    return fetch_league(slug,get,clock=lambda:NOW,pause=lambda:None)

def test_complete_fetch_and_atomic_publish(tmp_path):
    path=tmp_path/'roster.json'; nhl=parse('nhl',payload('nhl'))
    path.write_text(json.dumps({'schema':1,'players':nhl}))
    rows=full_fetch(); assert len(rows)==360
    publish(path,{'nba':rows}); data=json.loads(path.read_text())
    assert len(data['players'])==383
    status=Roster.load(path).coverage(NOW); d={r['league']:r for r in status['leagues']}
    assert d['basketball_nba']['current_teams']==30 and d['basketball_nba']['current_players']==360
    assert d['icehockey_nhl']['current_teams']==1
    assert d['americanfootball_nfl']['current_players']==0
    assert all(r['current_players']==0 for r in Roster.load(path).coverage(NOW+timedelta(days=3))['leagues'])

@pytest.mark.parametrize('error,dup',[(True,False),(False,True)])
def test_incomplete_fetch_leaves_reference_unchanged(tmp_path,error,dup):
    path=tmp_path/'roster.json'; path.write_text('{"schema":1,"players":[]}'); old=path.read_bytes()
    with pytest.raises(ValueError): publish(path,{'nba':full_fetch(error=error,dup=dup)})
    assert path.read_bytes()==old

def test_partial_publish_refused(tmp_path):
    path=tmp_path/'roster.json'; path.write_text('{"schema":1,"players":[]}'); old=path.read_bytes()
    with pytest.raises(ValueError): publish(path,{'nba':parse('nba',payload('nba'))})
    assert path.read_bytes()==old

def test_duplicate_identity_under_different_names():
    a=parse('nba',payload('nba'))[0]; b=dict(a,name='Conflicting Player')
    roster=Roster([a,b]); assert roster.lookup(a['league'],a['name'],NOW,NOW)[1]=='Ambiguous independent roster identity'

