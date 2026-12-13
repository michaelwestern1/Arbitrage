"""Local UI controls; all backend calls intercepted. No live provider requests."""
from pathlib import Path
import shutil
import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_v70_navigation_and_terms_worksheet():
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    html=(ROOT/'static/index.html').read_text()
    mock='''<script>window.calls=[];const data=[{event_name:'Sample game',commence:new Date(Date.now()+600000).toISOString(),sport:'icehockey_nhl',market:'h2h',roi_pct:1,implied_pct:100.25,legs:[{outcome:'A',book:'Pinnacle',odds:2,updated:new Date().toISOString(),provider:'oddslink',region:'Unverified'},{outcome:'B',book:'FanDuel CA',odds:2.1,updated:new Date().toISOString(),provider:'oddsrelay',region:'Unverified'}]}];window.fetch=async(url,opts)=>{calls.push([url,opts?.method||'GET']);let r;if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:[{id:'pinnacle',name:'Pinnacle',listed_ontario:true,sources:{}},{id:'fanduel',name:'FanDuel',listed_ontario:true,sources:{}}]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:data,comparisons:data,candidate_prices:2,matched_events:1,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};</script>'''
    content=html.replace('<script>',mock+'<script>',1)
    for name in ('react.production.min.js','react-dom.production.min.js','opportunities.js'):
        path=ROOT/'static'/('vendor' if name.startswith('react') else '')/name
        content=content.replace('<script src="/ui-assets/'+name+'"></script>','<script>'+path.read_text()+'</script>')
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.route('**/*',lambda r:r.abort());page.set_content(content)
        page.wait_for_selector('[data-react-row]')
        assert page.locator('#quickOdds').input_value()=='american'
        assert '+110' in page.locator('#results').inner_text()
        page.locator('#quickOdds').select_option('decimal')
        page.wait_for_function("document.querySelector('#results').textContent.includes('2.10')")
        page.locator('#bookButton').click();assert page.locator('#pickerBody .book-mark, #pickerBody .book-icon').count()==2
        page.locator('#closePicker').click()
        page.wait_for_function("document.getElementById('loadState').textContent.startsWith('Dashboard updated')")
        page.locator('#promoButton').click();assert page.locator('#promoDialog').is_visible()
        before=page.evaluate('calls.length');page.locator('[data-promo-check]').first.check();assert '1 / 5' in page.locator('#promoStatus').inner_text()
        page.locator('#promoType').select_option('refund');assert '0 / 5' in page.locator('#promoStatus').inner_text();assert 'restricted credit' in page.locator('#promoExplanation').inner_text()
        assert page.evaluate('calls.length')==before
        page.locator('#promoClose').click();page.locator('[data-tab=lowhold]').click();page.wait_for_selector('.comparison-leg .book-chip')
        assert page.locator('#results .book-chip').count()==2
        assert all(m=='GET' for _,m in page.evaluate('calls'))
        assert not errors
        browser.close()
