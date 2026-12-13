"""V74 planner and diagnostic regressions; no provider network access."""
import json
from pathlib import Path
import shutil
import pytest
from app.combined import combined_research
from test_v19 import batch, NOW
from test_v16 import analyze, pair

HTML=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()


def test_rejection_samples_preserve_context_without_accepting_conflicts():
    d=combined_research([], [batch(['Carolina Hurricanes −4.5','New York Islanders 4.5'],[4.5,None])], now=NOW)
    assert d['rejected_prices']==2 and not d['results']
    example=d['outcome_rejection_samples'][0]
    assert example['league']=='icehockey_nhl' and example['market']=='handicap'
    assert example['home'] and example['away'] and example['reason']=='Unrecognized outcome or line'
    r=analyze([dict(pair('FanDuel CA',1.9,1.9)[0],outcome='Player Two Over 23.5')])
    assert r['candidate_prices']==0 and r['rejection_reasons']=={'Conflicting subject names':1}
    example=r['advanced_rejection_samples'][0]
    assert example['provider']=='oddsrelay' and example['subject']=='Player One' and example['point']=='23.5'


@pytest.fixture
def dashboard():
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    mock='''<script>
    window.confirm=()=>true; window.calls=[];
    window.fetch=async(url,options)=>{calls.push([url,options?.method||'GET']);let data;
    if(url==='/api/providers')data={providers:[]};
    else if(url==='/api/directory')data={books:[{id:'one',name:'One',sources:{oddsrelay:{configured:true}}}]};
    else if(url==='/api/coverage')data={providers:[],batches:[],sports:{oddsrelay:{ice_hockey_nhl:'NHL',basketball_nba:'NBA',american_football_nfl:'NFL',american_football_ncaa:'NCAAF',basketball_ncaab:'NCAAB',soccer:'Soccer'}}};
    else if(url.startsWith('/api/research/comparison?'))data={results:[],comparisons:[],candidate_prices:0,matched_events:0,rejected_prices:1,other_exclusions:{},outcome_rejection_samples:[{outcome:'Synthetic line',reason:'Unrecognized outcome or line'}]};
    else if(url.startsWith('/api/coverage/fetch?'))data={summary:{skipped:true,reason:'Per-scan budget too low: quoted 10 tokens; available budget 0',billing:{quoted_tokens:10,quoted_balance:100}}};
    else throw Error('Unexpected '+url);return {ok:true,json:async()=>data};};</script>'''
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page();page.route('**/*',lambda route:route.abort())
        page.set_content(HTML.replace('<script>',mock+'<script>',1))
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        yield page
        browser.close()


def test_narrow_plan_uses_supported_stats_and_standard_first(dashboard):
    plan=dashboard.evaluate('''()=>{scanProviders=new Set(['oddsrelay']);sports=new Set(['icehockey_nhl','basketball_nba','americanfootball_nfl','americanfootball_ncaaf','basketball_ncaab','soccer_spain_la_liga']);markets=new Set(['h2h','spreads','totals','relay:player_passing_yards','relay:player_threes','relay:player_saves','relay:player_points','relay:p1_h2h','relay:first_half_over_under']);return jobs()}''')
    raw={x['s']:set(x['m'][4:].split(',')) for x in plan if x['m'].startswith('raw:')}
    assert all(x['m'] in ('h2h','spreads','totals') for x in plan[:18])
    assert raw=={'ice_hockey_nhl':{'player_saves','player_points','p1_h2h'},'basketball_nba':{'player_threes','player_points','first_half_over_under'},'american_football_nfl':{'player_passing_yards','first_half_over_under'},'american_football_ncaa':{'first_half_over_under'},'basketball_ncaab':{'first_half_over_under'},'soccer':{'first_half_over_under'}}
    assert dashboard.evaluate("()=>{markets=new Set(['relay_all','h2h']);return jobs().map(x=>x.m)}")==['all']*6


def test_scan_warning_and_diagnostics_fallback(dashboard):
    page=dashboard
    page.evaluate("()=>{scanProviders=new Set(['oddsrelay']);sports=new Set(['icehockey_nhl']);markets=new Set(['h2h','relay:player_saves','relay:player_passing_yards']);$('budget').value=0;controls()}")
    page.locator('#scan').click()
    page.wait_for_function("$('notice').textContent.startsWith('Partial scan completed')")
    requests=page.evaluate("calls.filter(x=>x[0].startsWith('/api/coverage/fetch?')).map(x=>Object.fromEntries(new URLSearchParams(x[0].split('?')[1])))")
    assert [r['market'] for r in requests]==['h2h','raw:player_saves']
    assert all(r['max_tokens']=='0' for r in requests)
    assert '2 OddsRelay requests exceeded' in page.locator('#notice').inner_text()
    assert 'quoted 10 tokens' not in page.locator('#notice').inner_text()
    assert page.locator('#scanIssueRows').text_content().count('quoted 10 tokens')==2
    page.wait_for_function("$('loadState').textContent.startsWith('Dashboard updated')")
    n=page.evaluate('calls.length')
    page.evaluate("()=>{URL.createObjectURL=()=>{throw Error('blocked')};$('advancedTools').open=true}")
    page.locator('#quickReport').click()
    assert page.locator('#reportDialog').is_visible()
    assert 'Download failed' in page.locator('#reportStatus').inner_text()
    report=json.loads(page.locator('#reportText').input_value())
    assert report['version']=='74' and len(report['scan_warnings'])==2
    assert report['outcome_rejection_samples'][0]['outcome']=='Synthetic line'
    assert len(report['scan_billing']['entries'])==2
    page.locator('#reportSelect').click()
    assert page.locator('#reportText').evaluate('(e)=>e.selectionEnd-e.selectionStart')==len(page.locator('#reportText').input_value())
    assert page.evaluate('calls.length')==n
