"""V62 React island, same-origin assets and collapsed diagnostics."""
from pathlib import Path
import shutil
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Config
from app.sources import DemoSource

ROOT = Path(__file__).resolve().parents[1]


def test_ui_assets_are_local_and_authenticated(tmp_path):
    cfg=Config(mode='demo',db_path=str(tmp_path/'t.db'),auth_user='reviewer',auth_password='test-password-1234',require_auth=True)
    with TestClient(create_app(cfg,DemoSource(seed=7),start_scheduler=False)) as client:
        for name in ('react.production.min.js','react-dom.production.min.js','opportunities.js'):
            path='/ui-assets/'+name
            assert client.get(path).status_code==401
            response=client.get(path,auth=('reviewer','test-password-1234'))
            assert response.status_code==200 and 'javascript' in response.headers['content-type']
        assert client.get('/ui-assets/index.html',auth=('reviewer','test-password-1234')).status_code==404


def test_react_render_expiry_and_diagnostics():
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    html=(ROOT/'static/index.html').read_text()
    mock='''<script>
    window.clock=Date.now();Date.now=()=>window.clock;window.calls=[];
    const row=(name,dt)=>({event_name:name,commence:new Date(clock+dt).toISOString(),sport:'icehockey_nhl',market:'h2h',roi_pct:1,legs:[{outcome:'A',book:'Test A',odds:2,updated:new Date(clock).toISOString(),provider:'oddslink',region:'Sample; settlement unverified'},{outcome:'B',book:'Test B',odds:2,updated:new Date(clock).toISOString(),provider:'oddsrelay',region:'Province unverified'}]});
    const data=[row('Synthetic event A',5000),row('Synthetic event B',60000),row('Started event',-1)];
    window.fetch=async(url)=>{window.calls.push(url);let r;
    if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:[]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:data,comparisons:[],candidate_prices:4,matched_events:2,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};
    </script>'''
    # Serve the actual HTML and same-origin assets, rather than testing the fallback.
    assets={n:ROOT/'static'/('vendor' if n.startswith('react') else '')/n for n in ('react.production.min.js','react-dom.production.min.js','opportunities.js')}
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page(); errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
        # Browser environment blocks arbitrary host navigation. Inline the exact
        # same local distributions for this offline DOM regression test.
        content=html.replace('<script>',mock+'<script>',1)
        for name,path in assets.items():
            content=content.replace('<script src="/ui-assets/'+name+'"></script>','<script>'+path.read_text()+'</script>')
        page.route('**/*',lambda r:r.abort());page.set_content(content)
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        assert page.locator('[data-react-row]').count()==2
        assert page.locator('#count').inner_text()=='0 / 2'
        assert 'Started event' not in page.locator('#results').inner_text()
        assert 'Sample; settlement unverified' in page.locator('#results').inner_text()
        assert not page.locator('#quickReport').is_visible()
        page.locator('#toolsButton').click();assert page.locator('#quickReport').is_visible()
        page.locator('#toolsButton').click();assert not page.locator('#quickReport').is_visible()
        page.get_by_role('button',name='Calculator',exact=True).first.click()
        assert page.locator('#calcDialog').is_visible()
        page.evaluate('window.clock+=6000;expireDisplayed()')
        assert not page.locator('#calcDialog').is_visible()
        assert page.locator('[data-react-row]').count()==1
        assert page.locator('#count').inner_text()=='0 / 1'
        assert 'Synthetic event B' in page.locator('#results').inner_text()
        assert page.evaluate('calls.length')==4
        assert not errors
        browser.close()
