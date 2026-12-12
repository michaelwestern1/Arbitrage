from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import pytest
from app import propline
from app.coverage import Coverage
from app.directory import directory
from app.price_audit import audit
from app.combined import combined_research
from test_v33 import fixture, NOW, SPORT
from test_v34 import ref


def batch(key='betmgm',mk='h2h'):
    data=fixture(mk); data[0]['bookmakers'][0]['key']=key
    return {'provider':'propline','rows':propline.parse(data,SPORT,mk,now=NOW,audit=True)}

@pytest.mark.parametrize('key',list(propline.AUDIT_BOOKS))
def test_documented_key(key):
    b=batch(key); assert len(b['rows'])==2
    assert all((r['book'],r['region'])==propline.AUDIT_BOOKS[key] for r in b['rows'])
    if key!=propline.KEY:
        assert not combined_research(ref(),[b],now=NOW)['usable_prices_by_source'].get('propline')

@pytest.mark.parametrize('key',['bet365','caesars','betway_za','unibet','sxbet','unknown'])
def test_unknown_or_excluded_key(key):
    assert not batch(key)['rows']

@pytest.mark.parametrize('mk',['h2h','spreads','totals'])
def test_same_book(mk):
    b=batch(mk=mk)
    a=next(x for x in audit(ref(mk),[b],now=NOW,sports={SPORT}) if x['book']=='BetMGM')
    assert a['complete']==a['equal']==1 and a['rows']==2

@pytest.mark.parametrize('case,field',[('price','different'),('book','no_reference'),('time','time_gap'),('partial','incomplete'),('ambiguous','ambiguous')])
def test_audit_diagnostics(case,field):
    b=batch(); qs=ref()
    if case=='price': b['rows'][0]['odds']=1.5
    elif case=='book': qs=[replace(q,book='BetRivers (CA - ON)') for q in qs]
    elif case=='time': qs=[replace(q,updated=NOW-timedelta(minutes=4)) for q in qs]
    elif case=='partial': b['rows'].pop()
    elif case=='ambiguous': qs+=ref(eid='other')
    a=next(x for x in audit(qs,[b],now=NOW,sports={SPORT}) if x['book']=='BetMGM')
    assert a[field]==1 and not a.get('equal')


def test_bulk_single_request(monkeypatch):
    monkeypatch.setenv('PROPLINE_API_KEY','test'); c=Coverage(); calls=[]
    d=fixture(); d[0]['bookmakers'][0]['markets'] += fixture('spreads')[0]['bookmakers'][0]['markets']
    other=deepcopy(d[0]['bookmakers'][0]); other['key']='sport888'; d[0]['bookmakers'].append(other)
    def get(p,path,params):
        calls.append(params); return d
    monkeypatch.setattr(c,'get',get)
    original=propline.parse
    monkeypatch.setattr(propline,'parse',lambda data,sport,market,audit=False:original(data,sport,market,now=NOW,audit=audit))
    result=c.fetch('propline',SPORT,'h2h,spreads',0,audit_books=True)
    assert len(calls)==1 and calls[0]['markets']=='h2h,spreads' and 'sport888' in calls[0]['bookmakers']
    assert len(result['rows'])==8 and len(c.batches)==2
    assert all(len(v['rows'])==4 for v in c.batches.values())
    c.fetch('propline',SPORT,'h2h',0,audit_books=True)
    assert len(c.batches)==2


def test_directory_audit_only():
    d={x['name']:x for x in directory({'propline':True},{})}
    assert len(d)==35
    assert d['888 Sport']['sources']['propline']['audit_only']
    assert not d['888 Sport']['sources']['propline']['returned']
    assert not d['Caesars']['sources']
