"""Synthetic documented API shapes. No provider requests or credentials."""
from datetime import datetime, timedelta, timezone
from copy import deepcopy
import pytest
from app import propline
from app.coverage import Coverage, CoverageError
from app.directory import directory, ONTARIO_SITES
from app.combined import combined_research

NOW=datetime(2026,12,12,4,tzinfo=timezone.utc)
SPORT='icehockey_nhl'

def fixture(market='h2h'):
    t=(NOW-timedelta(seconds=15)).isoformat()
    start=(NOW+timedelta(hours=2)).isoformat()
    names={'h2h':('Toronto Maple Leafs','Boston Bruins'), 'spreads':('Toronto Maple Leafs','Boston Bruins'),'totals':('Over','Under')}[market]
    points={'h2h':(None,None),'spreads':(-1.5,1.5),'totals':(5.5,5.5)}[market]
    m=dict(key=market,period=None,team=None,suspended_at=None,last_update=t,line_type='main',outcomes=[dict(name=n,point=p,price=o,last_seen_at=t) for n,p,o in zip(names,points,(-120,110))])
    return [dict(id='e1',sport_key='hockey_nhl',home_team='Toronto Maple Leafs',away_team='Boston Bruins',commence_time=start,live=False,bookmakers=[dict(key='thescorebet',title='theScore Bet',markets=[m])])]

def parse(data,market='h2h'):
    return propline.parse(data,SPORT,market,now=NOW)

def test_all_regulated_sites_listed():
    d=directory({'propline':True},{})
    listed=[b for b in d if b['listed_ontario']]
    assert len(ONTARIO_SITES)==len(listed)==35
    by={b['id']:b for b in listed}
    assert by['thescorebet']['sources']['propline']['configured']
    assert not by['thescorebet']['sources']['propline']['returned']
    assert by['stx']['sources']=={} and by['caesars']['sources']=={}
    assert not next(b for b in d if b['id']=='unibet')['listed_ontario']

@pytest.mark.parametrize('market',['h2h','spreads','totals'])
def test_valid_standard_shapes(market):
    rows=parse(fixture(market),market)
    assert len(rows)==2 and rows[0]['odds']==pytest.approx(1+100/120)
    assert rows[1]['odds']==2.1
    assert all(r['book_key']=='thescorebet' and r['region']==propline.REGION and r['sport']==SPORT for r in rows)

@pytest.mark.parametrize('updates',[{'live':True},{'completed':True},{'status':'postponed'},{'sport_key':'hockey_other'},{'commence_time':NOW.isoformat()},{'home_team':''}])
def test_bad_event(updates):
    d=fixture(); d[0].update(updates); assert not parse(d)

@pytest.mark.parametrize('updates',[{'period':'p1'},{'team':'Toronto'},{'suspended_at':NOW.isoformat()},{'suspended':True},{'line_type':'milestone'},{'last_update':(NOW+timedelta(seconds=1)).isoformat()},{'last_update':(NOW-timedelta(minutes=11)).isoformat()},{'last_update':'bad'},{'key':'player_points'}])
def test_bad_market(updates):
    d=fixture(); d[0]['bookmakers'][0]['markets'][0].update(updates); assert not parse(d)

def test_total_scope_required():
    d=fixture('totals'); del d[0]['bookmakers'][0]['markets'][0]['team']; assert not parse(d,'totals')

@pytest.mark.parametrize('updates',[{'last_seen_at':(NOW-timedelta(minutes=1)).isoformat()},{'last_seen_at':None},{'price':1.5},{'price':True},{'price':float('nan')},{'price':None},{'restricted':True},{'suspended':True},{'description':'Player Name'},{'point':1.5}])
def test_bad_outcome(updates):
    d=fixture(); d[0]['bookmakers'][0]['markets'][0]['outcomes'][0].update(updates); assert len(parse(d))==1

def test_other_book_not_accepted_even_if_title_matches():
    d=fixture(); d[0]['bookmakers'][0]['key']='thescore_us'; assert not parse(d)

def test_wrong_schema_fails_closed():
    with pytest.raises(ValueError): parse({'data':fixture()})

def test_fetch_adapter_manual_and_no_billing_from_other_providers(monkeypatch):
    monkeypatch.setenv('PROPLINE_API_KEY','private-test-key')
    c=Coverage(); calls=[]
    def get(p,path,params):
        calls.append((p,path,params)); return fixture()
    monkeypatch.setattr(c,'get',get)
    original=propline.parse
    monkeypatch.setattr(propline,'parse',lambda data,sport,market:original(data,sport,market,now=NOW))
    assert c.status()['batches']==[] and not calls
    s=c.fetch('propline',SPORT,'h2h',0)
    assert calls==[('propline','/v1/sports/hockey_nhl/odds',{'bookmakers':'thescorebet','markets':'h2h','max_age':600})]
    assert s['summary']['prices']==2 and s['summary']['books']==['theScore Bet'] and 'billing' not in s['summary']
    assert 'private-test-key' not in str(c.status())
    assert c.batches[('propline',SPORT,'h2h')]==s
    with pytest.raises(CoverageError): c.fetch('propline',SPORT,'player_points',0)
    with pytest.raises(CoverageError): c.fetch('propline','unknown','h2h',0)
    assert len(calls)==1
    # Not eligible for arbitrage comparison until live format/scope verification.
    assert combined_research([], [{'provider':'propline',**s}],now=NOW)['candidate_prices']==0

def test_get_secret_header_and_quota(monkeypatch):
    monkeypatch.setenv('PROPLINE_API_KEY','private-test-key'); c=Coverage()
    class R:
        status_code=200
        headers={'X-Daily-Remaining':'999','X-Daily-Limit':'1000'}
        def json(self): return []
    def get(url,**kwargs):
        assert url=='https://api.prop-line.com/v1/sports/hockey_nhl/odds'
        assert kwargs['headers']['X-API-Key']=='private-test-key'
        assert 'Authorization' not in kwargs['headers'] and kwargs['allow_redirects'] is False
        assert 'private-test-key' not in str(kwargs['params'])
        return R()
    monkeypatch.setattr('app.coverage.requests.get',get)
    assert c.get('propline','/v1/sports/hockey_nhl/odds',{})==[]
    assert c.quotas['propline']['remaining']=='999'

