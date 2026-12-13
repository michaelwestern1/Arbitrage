from pathlib import Path
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.sources import DemoSource


def test_demo_route_auth_and_csp(tmp_path):
    cfg=Config(mode='demo',db_path=str(tmp_path/'t.db'),auth_user='reviewer',auth_password='test-password-1234',require_auth=True)
    with TestClient(create_app(cfg,DemoSource(seed=7),start_scheduler=False)) as c:
        assert c.get('/demo').status_code==401
        r=c.get('/demo',auth=('reviewer','test-password-1234'))
        assert r.status_code==200 and 'Simulated data only' in r.text
        assert "connect-src 'none'" in r.headers['content-security-policy']
        assert 'fetch(' not in r.text


def test_demo_and_optional_relay_toggle(tmp_path):
    import shutil, pytest
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    root=Path(__file__).resolve().parents[1]
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page();requests=[]
        page.on('request',lambda req:requests.append(req.url))
        page.set_content((root/'static/demo.html').read_text())
        assert page.locator('#raw').inner_text()=='14'
        assert page.locator('#accepted').inner_text()=='9'
        assert page.locator('#excluded').inner_text()=='5'
        page.get_by_role('button',name='Data validation',exact=True).click()
        page.locator('#state').select_option('excluded')
        assert page.locator('#rows tr').count()==5
        page.locator('#provider').select_option('Demo Alpha')
        assert page.locator('#rows tr').count()==1
        page.locator('#refresh').click()
        pw.expect(page.locator('#snapshot')).to_contain_text('snapshot 2')
        assert not requests
        browser.close()


def test_relay_toggle_leaves_other_settings_unchanged():
    import shutil, pytest
    pw=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    root=Path(__file__).resolve().parents[1]
    html=(root/'static/index.html').read_text()
    mock='''<script>window.calls=[];window.fetch=async(url)=>{window.calls.push(url);let r;if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:[]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:[],comparisons:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};</script>'''
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox']);page=browser.new_page()
        page.set_content(html.replace('<script>',mock+'<script>',1));page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        page.locator('#sourceButton').click()
        before=page.evaluate('JSON.stringify({off:[...off],sports:[...sports],markets:[...markets],providers:[...scanProviders].sort(),calls:calls.length})')
        import json
        original=json.loads(before)
        page.locator('#relayScanToggle').click()
        assert page.evaluate('scanProviders.has("oddsrelay")') is False
        assert page.evaluate('calls.length')==original['calls']
        page.locator('#relayScanToggle').click()
        assert json.loads(page.evaluate('JSON.stringify({off:[...off],sports:[...sports],markets:[...markets],providers:[...scanProviders].sort(),calls:calls.length})'))==original
        browser.close()
