from datetime import timedelta
from dataclasses import replace
from copy import deepcopy
import pytest
from app.propline_review import review
from app.propline import parse
from app.combined import combined_research
from arbcanada.engine import Quote
from test_v33 import fixture, NOW, SPORT


def prop(mk='h2h'):
    return {'provider':'propline','rows':parse(fixture(mk),SPORT,mk,now=NOW)}


def ref(mk='h2h',eid='base'):
    return [Quote(eid,r['event_name'],SPORT,mk,r['outcome'],'BetMGM (CA - ON)',r['odds'],NOW,r['point'],NOW+timedelta(hours=2)) for r in prop(mk)['rows']]


def check(base,batches,**kw):
    return review(base,batches,now=NOW,**kw)

@pytest.mark.parametrize('mk',['h2h','spreads','totals'])
def test_complete_matching_market_shape(mk):
    x=check(ref(mk),[prop(mk)])['leagues'][0]
    assert x['fixtures']==x['complete_'+mk]==x['oddsapi_matches']==x['oddsapi_'+mk]==1
    assert not combined_research(ref(mk),[prop(mk)],now=NOW)['results']

@pytest.mark.parametrize('change', ['stale','future','started','reversed','wrong_team','bad_price','wrong_book','wrong_region','incomplete','duplicate_price','integer_line'])
def test_held_or_incomplete(change):
    b=prop('spreads' if change=='integer_line' else 'h2h');r=b['rows'][0]
    if change=='stale': r['updated']=(NOW-timedelta(minutes=11)).isoformat()
    if change=='future': r['updated']=(NOW+timedelta(seconds=1)).isoformat()
    if change=='started': r['commence']=NOW.isoformat()
    if change=='reversed': r['home'],r['away']=r['away'],r['home']
    if change=='wrong_team': r['outcome']='Unknown team'
    if change=='bad_price': r['odds']=float('nan')
    if change=='wrong_book': r['book_key']='thescore_us'
    if change=='wrong_region': r['region']='US'
    if change=='incomplete': b['rows'].pop()
    if change=='duplicate_price': b['rows'].append({**r,'odds':2.8})
    if change=='integer_line':
        for r,p in zip(b['rows'],(-1,1)): r['point']=p
    x=check(ref(),[b]); assert all(not d.get('oddsapi_matches') and not d.get('complete_h2h') and not d.get('complete_spreads') for d in x['leagues'])


def test_ambiguous_incomplete_reference_not_silently_ignored():
    x=check(ref()+ref(eid='another')[:1],[prop()])['leagues'][0]
    assert x['oddsapi_ambiguous']==1 and not x.get('oddsapi_matches')


def test_reverse_ambiguity():
    p=prop(); duplicate=deepcopy(p)
    for r in duplicate['rows']: r['event_id']='second'
    x=check(ref(),[p,duplicate])['leagues'][0]
    assert x['oddsapi_ambiguous']==2 and not x.get('oddsapi_matches')


def test_matching_event_different_spread_not_same_shape():
    x=check([replace(q,point=q.point/1.5*2.5) for q in ref('spreads')],[prop('spreads')])['leagues'][0]
    assert x['oddsapi_matches']==1 and not x.get('oddsapi_spreads')


def test_start_tolerance():
    x=check([replace(q,commence=q.commence+timedelta(minutes=11)) for q in ref()],[prop()])['leagues'][0]
    assert not x.get('oddsapi_matches')


def test_book_filters_and_market_filters():
    assert not check(ref(),[prop()],selected={'betmgm'})['leagues']
    assert not check(ref(),[prop()],markets={'spreads'})['leagues']
    assert not check(ref(),[prop()],sports={'basketball_nba'})['leagues']


def test_relay_matching():
    p=prop(); relay={'provider':'oddsrelay','rows':[{**r,'book':'NeoBet','book_key':'neobet_ca','region':'Canadian feed; province unverified','source_region':'ca','competition':'ice_hockey_nhl','sport':'ice_hockey_nhl'} for r in p['rows']]}
    x=check([], [p,relay])['leagues'][0]; assert x['oddsrelay_matches']==x['oddsrelay_h2h']==1
    for r in relay['rows']: r['source_region']='us'
    assert not check([], [p,relay])['leagues'][0].get('oddsrelay_matches')

# Names from the user's reported board; synthetic prices/times/IDs, not archived odds.
EVENTS=[('Montreal Canadiens','Columbus Blue Jackets'),('New Jersey Devils','Boston Bruins'),('Winnipeg Jets','Minnesota Wild'),('Pittsburgh Penguins','Tampa Bay Lightning'),('Florida Panthers','Detroit Red Wings'),('Vegas Golden Knights','Toronto Maple Leafs'),('Edmonton Oilers','Ottawa Senators'),('Utah Mammoth','Chicago Blackhawks'),('Anaheim Ducks','Buffalo Sabres'),('St. Louis Blues','Dallas Stars'),('Washington Capitals','Colorado Avalanche'),('Vancouver Canucks','Los Angeles Kings'),('Nashville Predators','Seattle Kraken')]
@pytest.mark.parametrize('away,home',EVENTS)
def test_reported_team_names(away,home):
    p=prop(); b=[]
    for r,n in zip(p['rows'],(home,away)):
        r.update(home=home,away=away,event_name=away+' @ '+home,outcome=n)
        b.append(Quote('base',r['event_name'],SPORT,'h2h',n,'BetMGM (CA - ON)',2.0,NOW,None,NOW+timedelta(hours=2)))
    x=check(b,[p])['leagues'][0]; assert x['oddsapi_h2h']==1


def test_route_is_read_only(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Config
    from app.coverage import Coverage
    def fail(*a,**kw): raise AssertionError('unexpected provider request')
    monkeypatch.setattr(Coverage,'get',fail)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as c:
        r=c.get('/api/research/comparison')
        assert r.status_code==200 and r.json()['propline_review']['leagues']==[]
