"""Canada-first research eligibility; all prices below are synthetic, not live odds."""
from copy import deepcopy
from datetime import timedelta
import pytest
from app.combined import combined_research
from app.propline import AUDIT_BOOKS, KEY
from app.directory import directory
from test_v34 import prop, NOW, SPORT
from test_v40 import sample, ready, LEAGUE, NOW as NFL_NOW


def canadian_pair(mk='h2h', league=SPORT):
    if league==LEAGUE:
        _,b=sample(mk); rows=b[0]['rows']
    else:
        rows=prop(mk)['rows']
        if league=='basketball_nba':
            home,away='Toronto Raptors','Boston Celtics'
            for i,r in enumerate(rows):
                r.update(sport=league,competition=league,home=home,away=away,event_name=away+' @ '+home)
                if mk!='totals': r['outcome']=[home,away][i]
    other=deepcopy(rows)
    for i,r in enumerate(rows): r['odds']=[2.2,1.6][i]
    for i,r in enumerate(other):
        r.update(book=AUDIT_BOOKS['tonybet'][0],book_key='tonybet',region=AUDIT_BOOKS['tonybet'][1],odds=[1.6,2.2][i])
    return {'provider':'propline','rows':rows+other}


@pytest.mark.parametrize('league',[SPORT,'basketball_nba',LEAGUE])
@pytest.mark.parametrize('mk',['h2h','spreads','totals'])
def test_canada_only_results(league,mk):
    b=canadian_pair(mk,league)
    now=NFL_NOW if league==LEAGUE else NOW
    _,matched=ready().evaluate([b],now)
    result=combined_research([], [b], now=now, canada_first=True,nfl_matches=matched)
    assert result['candidate_prices']==4
    assert len(result['results'])==1
    assert {x['book'] for x in result['results'][0]['legs']}=={'theScore Bet','TonyBet'}
    assert 'not verified' in result['results'][0]['scope']
    assert result['results'][0]['roi_pct']>0


@pytest.mark.parametrize('case',['foreign','unknown','fake_region','incomplete','different_line','integer_line','stale','different_delivery','ambiguous','wrong_fixture','negative_edge','only_one_book'])
def test_canada_guardrails(case):
    b=canadian_pair('totals'); rows=b['rows']
    if case in ('foreign','unknown'):
        key='fanduel' if case=='foreign' else 'betway'
        for r in rows[2:]: r.update(book_key=key,book=AUDIT_BOOKS[key][0],region=AUDIT_BOOKS[key][1])
    elif case=='fake_region':
        for r in rows[2:]: r['region']='Ontario-labelled'
    elif case=='incomplete': rows.pop()
    elif case=='different_line':
        for r in rows[2:]: r['point']+=1
    elif case=='integer_line':
        for r in rows: r['point']=5
    elif case=='stale':
        for r in rows[2:]: r['updated']=(NOW-timedelta(minutes=11)).isoformat()
    elif case=='different_delivery': rows[2]['updated']=NOW.isoformat()
    elif case=='ambiguous': rows.extend([{**r,'event_id':'duplicate'} for r in rows[:]])
    elif case=='wrong_fixture': rows[2]['commence']=(NOW+timedelta(hours=3)).isoformat()
    elif case=='negative_edge':
        for r in rows: r['odds']=1.9
    elif case=='only_one_book': del rows[2:]
    assert not combined_research([], [b], now=NOW, canada_first=True)['results']


def test_nfl_still_requires_independent_fixture():
    b=canadian_pair('h2h',LEAGUE)
    assert not combined_research([], [b], now=NFL_NOW, canada_first=True)['results']
    f=ready(); f.snapshot['checked_at']=NFL_NOW-timedelta(hours=25)
    _,matched=f.evaluate([b],NFL_NOW)
    assert not combined_research([], [b], now=NFL_NOW, canada_first=True,nfl_matches=matched)['results']


def test_cross_supplemental_match_without_ontario_reference():
    b=canadian_pair(); relay=deepcopy(b['rows'][2:]); b['rows']=b['rows'][:2]
    for r in relay:
        r.update(event_id='relay1',source_region='ca',region='Canadian feed; province unverified')
    out=combined_research([], [b,{'provider':'oddsrelay','rows':relay}], now=NOW, canada_first=True)
    assert out['matched_events']==1 and len(out['results'])==1
    assert {l['provider'] for l in out['results'][0]['legs']}=={'oddsrelay','propline'}


def test_duplicate_brand_not_counted_as_two_books():
    b=canadian_pair(); relay=deepcopy(b['rows'][2:]); b['rows']=b['rows'][:2]
    for r in relay: r.update(book='theScore Bet Ontario',event_id='relay1',source_region='on',region='Ontario-labelled')
    assert not combined_research([], [b,{'provider':'oddsrelay','rows':relay}], now=NOW, canada_first=True)['results']


def test_directory_new_eligibility():
    d={x['name']:x['sources'].get('propline',{}) for x in directory({'propline':True},{})}
    assert not d['TonyBet']['audit_only'] and not d['Bet99']['audit_only']
    assert d['FanDuel']['audit_only'] and d['Betway']['audit_only']
