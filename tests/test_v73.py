"""Low Hold reuses the existing simulator without network writes."""
from pathlib import Path
import shutil
import pytest
ROOT=Path(__file__).resolve().parents[1]


def test_low_hold_calculator_both_sources():
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    html=(ROOT/'static/index.html').read_text()
    mock='''<script>
    window.clock=Date.now();Date.now=()=>clock;window.calls=[];
    const make=(name,region)=>({event_name:name,commence:new Date(clock+60000).toISOString(),sport:'icehockey_nhl',market:'h2h',implied_pct:105.26,legs:[{outcome:'A',book:'Demo Book 1',odds:1.9,updated:new Date(clock).toISOString(),provider:'oddsapi',region},{outcome:'B',book:'Demo Book 2',odds:1.9,updated:new Date(clock).toISOString(),provider:'oddsapi',region}]});
    window.fetch=async(url,options)=>{calls.push([url,options?.method||'GET']);let r;
    if(url==='/api/providers')r={providers:[{provider:'oddsapi',configured:true,max_age_seconds:600}]};else if(url==='/api/directory')r={books:[]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/arbs?'))r=[];else if(url.startsWith('/api/closest?'))r=[make('Ontario example','Ontario')];else if(url.startsWith('/api/research/comparison?'))r={results:[],comparisons:[make('Research example','Unverified')],candidate_prices:2,matched_events:1,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};
    </script>'''
    content=html.replace('<script>',mock+'<script>',1)
    for name in ('react.production.min.js','react-dom.production.min.js','opportunities.js'):
        path=ROOT/'static'/('vendor' if name.startswith('react') else '')/name
        content=content.replace('<script src="/ui-assets/'+name+'"></script>','<script>'+path.read_text()+'</script>')
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox']); page=browser.new_page();page.set_default_timeout(5000)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/*',lambda r:r.abort());page.set_content(content)
        page.locator('[data-tab=lowhold]').click()
        for name in ('Ontario example','Research example'):
            button=page.get_by_role('button',name='Calculator for '+name,exact=True);button.wait_for();before=page.evaluate('calls.length');button.click()
            assert page.locator('#calcDialog').is_visible()
            assert name in page.locator('#calcEvent').inner_text()
            assert '-$5.00' in page.locator('#calcSummary').inner_text()
            assert '-5.00%' in page.locator('#calcSummary').inner_text()
            assert page.locator('.calc-loss').count()==2
            page.locator('#calcAmount').fill('200');assert '-$10.00' in page.locator('#calcSummary').inner_text()
            assert page.evaluate('calls.length')==before
            if name=='Research example':
                assert 'Province or market settlement not verified' in page.locator('#calcWarning').inner_text()
                page.evaluate('clock+=61000;expireDisplayed()');assert not page.locator('#calcDialog').is_visible()
            else: page.locator('#calcClose').click()
        assert all(m=='GET' for _,m in page.evaluate('calls'));assert not errors;browser.close()
