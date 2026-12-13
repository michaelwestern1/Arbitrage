"""V40 offline regression tests; all prices are synthetic."""
from datetime import timedelta
from dataclasses import replace
from copy import deepcopy
import pytest
from app.combined import combined_research
from app.fixture_reference import FixtureReference
from app.propline import BOOK, KEY, REGION, parse, SPORTS
from arbcanada.engine import Quote
from test_v33 import fixture
from test_v39 import ready, NOW, LEAGUE


def sample(mk='h2h'):
    d=fixture(mk); e=d[0]; start=NOW+timedelta(hours=24)
    # Reference schedule's 2026-12-13 13:00 Eastern kickoff.
    e.update(sport_key=SPORTS[LEAGUE],id='nfl1',home_team='Miami Dolphins',away_team='Buffalo Bills',commence_time=start.isoformat())
    m=e['bookmakers'][0]['markets'][0]; t=(NOW-timedelta(seconds=15)).isoformat(); m['last_update']=t
    for i,o in enumerate(m['outcomes']):
        if mk!='totals': o['name']=[e['home_team'],e['away_team']][i]
        o['last_seen_at']=t; o['price']=[120,-166][i]
        if mk=='totals': o['point']=45.5
        if mk=='spreads': o['point']=[-3.5,3.5][i]
    rows=parse(d,LEAGUE,mk,now=NOW)
    assert len(rows)==2
    q=[Quote('on1',r['event_name'],LEAGUE,mk,r['outcome'],'BetMGM (CA - ON)',[1.6,2.2][i],NOW,r['point'],start) for i,r in enumerate(rows)]
    return q,[{'provider':'propline','rows':rows}]

@pytest.mark.parametrize('mk',['h2h','spreads','totals'])
def test_nfl_independent_and_ontario_shapes_allow_conditional_only(mk):
    q,b=sample(mk); stats,matched=ready().evaluate(b,NOW)
    assert stats['matched']==1 and len(matched)==1
    r=combined_research(q,b,now=NOW,nfl_matches=matched)
    assert r['usable_prices_by_source']['propline']==2
    assert len(r['results'])==1
    assert {l['provider'] for l in r['results'][0]['legs']}=={'oddsapi','propline'}
    assert 'not verified' in r['results'][0]['scope']

@pytest.mark.parametrize('case',['unloaded','stale','missing_ontario','foreign_ontario','wrong_fixture','ambiguous','different_line','audit_board','mixed_time','incomplete','started'])
def test_nfl_guardrails(case):
    q,b=sample('totals'); f=ready()
    if case=='unloaded': f=FixtureReference()
    if case=='stale': f.snapshot['checked_at']=NOW-timedelta(hours=25)
    if case=='missing_ontario': q=[]
    if case=='foreign_ontario': q=[replace(x,book='BetMGM (US)') for x in q]
    if case=='wrong_fixture':
        for r in b[0]['rows']: r['commence']=(NOW+timedelta(hours=25)).isoformat()
        q=[replace(x,commence=NOW+timedelta(hours=25)) for x in q]
    if case=='ambiguous': b[0]['rows'] += [{**r,'event_id':'duplicate'} for r in b[0]['rows']]
    if case=='different_line': q=[replace(x,point=46.5) for x in q]
    if case=='audit_board':
        for r in b[0]['rows']: r.update(book='FanDuel',book_key='fanduel',region='US catalogue; audit only')
    if case=='mixed_time': b[0]['rows'][0]['updated']=NOW.isoformat()
    if case=='incomplete': b[0]['rows'].pop()
    if case=='started':
        for r in b[0]['rows']: r['commence']=NOW.isoformat()
    _,matched=f.evaluate(b,NOW)
    out=combined_research(q,b,now=NOW,nfl_matches=matched)
    assert not out['usable_prices_by_source'].get('propline')
    assert not out['results']


def test_independent_match_bound_to_signature():
    q,b=sample(); _,matched=ready().evaluate(b,NOW)
    for r in b[0]['rows']:
        r['commence']=(NOW+timedelta(hours=24,minutes=1)).isoformat()
    assert not combined_research(q,b,now=NOW,nfl_matches=matched)['usable_prices_by_source'].get('propline')


def test_dashboard_provider_selection_and_empty_diagnostics():
    from pathlib import Path
    import shutil
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Local Chromium required')
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page()
        page.route('**/*',lambda r:r.abort())
        page.set_content(html.replace('<script>', '<script>window.fetch=async()=>({ok:true,json:async()=>({})});</script><script>',1))
        page.evaluate('''() => {
            directory=[{id:'thescorebet',name:'theScore Bet',sources:{propline:{configured:true}}}];
            scanProviders=new Set(['propline']); sports=new Set(['americanfootball_nfl']);
            coverage={sports:{propline:{americanfootball_nfl:'football_nfl'}},batches:[{provider:'propline',sport:'americanfootball_nfl',market:'h2h',prices:10}]};
            status={book_regions:[]}; controls();
            showArbs([],{results:[],matched_events:0,candidate_prices:0,rejected_prices:0,other_exclusions:{'PropLine no complete matching Ontario-labelled shape':10},nfl_fixture_reference:{state:'not loaded'}});
        }''')
        assert page.locator('#sourceButton').inner_text()=='Providers · 1'
        assert page.locator('#sourceButton').get_attribute('title')=='PropLine'
        page.get_by_text('Why no research results?',exact=True).click()
        assert 'The Odds API is not selected' in page.locator('#results').inner_text()
        assert 'NFL independent schedule is not current' in page.locator('#results').inner_text()
        assert 'Stored supplemental snapshots' in page.locator('#results').inner_text()
        page.get_by_role('button',name='Review scan providers').click()
        assert page.locator('#picker').is_visible()
        assert page.locator('#pickerTitle').inner_text()=='Scan providers'
        browser.close()
