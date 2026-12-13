"""Offline UI regression for the simplified navigation and stored comparison view."""
from pathlib import Path
import shutil
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_low_hold_view_is_local_read_only_and_expires():
    pw = pytest.importorskip('playwright.sync_api')
    chrome = shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome:
        pytest.skip('Chromium unavailable')
    html = (ROOT / 'static/index.html').read_text()
    mock = '''<script>
    window.clock=Date.now(); Date.now=()=>clock; window.calls=[];
    const row=(name,implied,dt)=>({event_name:name,commence:new Date(clock+dt).toISOString(),sport:'icehockey_nhl',market:'h2h',implied_pct:implied,roi_pct:1,legs:[{outcome:'A',book:'Pinnacle',odds:2,updated:new Date(clock).toISOString(),provider:'oddslink',region:'Sample; settlement unverified'},{outcome:'B',book:'FanDuel CA',odds:2,updated:new Date(clock).toISOString(),provider:'oddsrelay',region:'Province unverified'}]});
    const data=[row('Higher margin',104.5,60000),row('Lower margin',100.25,5000),row('Negative margin',99,60000),row('Already started',100.1,-1)];
    window.fetch=async(url,options)=>{window.calls.push([url,options?.method||'GET']);let r;
    if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:[]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:[data[2]],comparisons:data,candidate_prices:4,matched_events:3,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};
    </script>'''
    content=html.replace('<script>',mock+'<script>',1)
    for name in ('react.production.min.js','react-dom.production.min.js','opportunities.js'):
        path=ROOT/'static'/('vendor' if name.startswith('react') else '')/name
        content=content.replace('<script src="/ui-assets/'+name+'"></script>','<script>'+path.read_text()+'</script>')
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page(); errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
        page.route('**/*',lambda route:route.abort()); page.set_content(content)
        page.wait_for_selector('[data-react-row]')
        assert page.locator('#results .book-chip').count()==2
        assert 'Pinnacle' in page.locator('#results .book-chip').nth(0).inner_text()
        assert 'FanDuel' in page.locator('#results .book-chip').nth(1).inner_text()
        marks=page.locator('#results .book-mark').all_text_contents()
        assert all(mark in ['PIN','FD'] for mark in marks)
        assert not page.locator('#quickReport').is_visible()
        page.get_by_role('button',name='Low hold',exact=True).click()
        page.wait_for_selector('tr[data-result-scope="research-comparison"]')
        result=page.locator('#results').inner_text()
        assert '0.25%' in result and '4.50%' in result
        assert result.index('Lower margin') < result.index('Higher margin')
        assert 'Negative margin' not in result and 'Already started' not in result
        assert 'settlement unverified' in result
        assert all(method=='GET' for _,method in page.evaluate('calls'))
        page.evaluate('clock+=6000;expireDisplayed()')
        assert 'Lower margin' not in page.locator('#results').inner_text()
        assert 'Higher margin' in page.locator('#results').inner_text()
        assert not errors
        browser.close()
