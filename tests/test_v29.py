from datetime import datetime, timezone
import pytest
from app.roster_import import fetch_league, LEAGUES
from test_v28 import catalog, payload, NOW

def fetch(change, report=None):
    def get(url):
        if url.endswith('?limit=100'): return catalog('nba')
        tid=url.split('/')[-2]; p=payload('nba',tid)
        change(tid,p)
        return p
    return fetch_league('nba',get,clock=lambda:NOW,pause=lambda:None,report=report)

def multi(a,tid):
    a['teams'].append({'$ref':f'http://sports.core.api.espn.pvt/v2/sports/basketball/leagues/nba/seasons/2027/teams/{tid}?lang=en&region=us'})

def test_observed_multi_team_quarantined():
    def change(tid,p):
        if tid=='13':
            a=p['athletes'][0]; a['fullName']='Carson Cooper'; multi(a,'29')
    messages=[]; rows=fetch(change,messages.append)
    assert len(rows)==359 and all(r['name']!='Carson Cooper' for r in rows)
    assert any('Carson Cooper' in m and '13, 29' in m for m in messages)

def test_quarantined_identity_removed_globally():
    def change(tid,p):
        if tid=='13': multi(p['athletes'][0],'29')
        if tid=='29': p['athletes'][0]['id']='13000'
    rows=fetch(change); assert len(rows)==358
    assert not any(r['id']=='espn:nba:13000' for r in rows)

@pytest.mark.parametrize('other',['99','1/extra','1?foo=bar'])
def test_unknown_or_malformed_reference_still_fails(other):
    # third input includes a query in the team token; use an unknown league instead
    def change(tid,p):
        if tid=='13':
            multi(p['athletes'][0],other)
            if '?' in other: p['athletes'][0]['teams'][-1]['$ref']=p['athletes'][0]['teams'][-1]['$ref'].replace('/nba/','/wnba/')
    with pytest.raises(ValueError,match='Conflicting athlete team reference'): fetch(change)

def test_quarantine_cannot_erase_team_coverage():
    def change(tid,p):
        if tid=='13':
            for a in p['athletes'][:5]: multi(a,'29')
    with pytest.raises(ValueError,match='Implausible roster size|Insufficient roster coverage'): fetch(change)

def test_post_global_quarantine_coverage():
    def change(tid,p):
        if tid=='13':
            for a in p['athletes'][:4]: multi(a,'29')
        if tid=='29':
            multi(p['athletes'][0],'13')
            for i,a in enumerate(p['athletes'][1:5]): a['id']=str(13000+i)
    with pytest.raises(ValueError,match='Insufficient roster coverage'): fetch(change)
