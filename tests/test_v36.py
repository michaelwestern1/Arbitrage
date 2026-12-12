"""Offline regression cases: synthetic prices only, no external requests."""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import pytest
from app.combined import combined_research
from test_v34 import prop, ref, NOW, SPORT


def result(mk='h2h', change=None):
    p=prop(mk); base=ref(mk)
    # Synthetic prices that make both providers appear in the best pair.
    p['rows'][0]['odds']=2.2
    p['rows'][1]['odds']=1.6
    base=[replace(q,odds=1.6 if i==0 else 2.2) for i,q in enumerate(base)]
    if change: base,p=change(base,p)
    return combined_research(base,[p],now=NOW)


@pytest.mark.parametrize('mk',['h2h','spreads','totals'])
def test_conditional_matched_pair(mk):
    r=result(mk)
    assert r['usable_prices_by_source']['propline']==2
    assert len(r['results'])==1
    a=r['results'][0]
    assert {l['provider'] for l in a['legs']}=={'propline','oddsapi'}
    assert 'Canadian research' in a['scope'] and 'settlement' in a['scope']
    assert 'settlement unverified' in next(l['region'] for l in a['legs'] if l['provider']=='propline')


@pytest.mark.parametrize('case',['missing_base','incomplete_base','different_line','stale','future','wrong_board','wrong_league','reversed','duplicate','conflict','incomplete','mixed_time','ambiguous_reference','ambiguous_prop','started','player','period','integer','negative_total'])
def test_held_markets(case):
    def change(b,p):
        r=p['rows'][0]
        if case=='missing_base': b=[]
        elif case=='incomplete_base': b=b[:1]
        elif case=='different_line': b=[replace(q,point=q.point+1) for q in b]
        elif case=='stale': r['updated']=(NOW-timedelta(minutes=11)).isoformat()
        elif case=='future': r['updated']=(NOW+timedelta(seconds=1)).isoformat()
        elif case=='wrong_board': r['book_key']='thescore_us'
        elif case=='wrong_league': r['sport']='basketball_nba'
        elif case=='reversed': r['home'],r['away']=r['away'],r['home']
        elif case=='duplicate': p['rows'].append({**r,'updated':(NOW-timedelta(seconds=30)).isoformat()})
        elif case=='conflict': p['rows'].append({**r,'odds':2.6})
        elif case=='incomplete': p['rows'].pop()
        elif case=='mixed_time': r['updated']=NOW.isoformat()
        elif case=='ambiguous_reference': b=b+[replace(q,event_id='different') for q in b]
        elif case=='ambiguous_prop': p['rows'] += [{**x,'event_id':'other'} for x in p['rows']]
        elif case=='started': r['commence']=NOW.isoformat()
        elif case=='player': r['player_id']='other'
        elif case=='period': r['period']='1st'
        elif case=='integer':
            for x in p['rows']: x['point']=5
            b=[replace(q,point=5) for q in b]
        elif case=='negative_total':
            for x in p['rows']: x['point']=-5.5
            b=[replace(q,point=-5.5) for q in b]
        return b,p
    out=result('totals' if case in ('different_line','integer','negative_total') else 'h2h',change)
    assert not out['usable_prices_by_source'].get('propline',0)
    assert all(l['provider']!='propline' for a in out['results'] for l in a['legs'])


def test_filter_exclusion():
    out=combined_research(ref(),[prop()],selected={'betmgm'},now=NOW)
    assert not out['usable_prices_by_source'].get('propline')


def test_reference_must_be_ontario_labelled():
    out=combined_research([replace(q,book='BetMGM (US)') for q in ref()],[prop()],now=NOW)
    assert not out['usable_prices_by_source'].get('propline')
