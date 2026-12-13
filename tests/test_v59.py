from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import pytest
from app.main import current_result_rows, create_app
from app.config import Config
from fastapi.testclient import TestClient


def test_response_time_guard():
    now = datetime.now(timezone.utc)
    age = timedelta(minutes=10)
    def row(start, updated):
        return {'commence': start.isoformat() if start else None, 'legs': [{'updated': updated.isoformat() if updated else None}]}
    valid = row(now+timedelta(seconds=1), now-age)
    data = [valid, row(now,now), row(now+age,now-age-timedelta(seconds=1)), row(now+age,now+timedelta(seconds=1)), row(None,now), row(now+age,None)]
    assert current_result_rows(data,now,age)==[valid]
    assert len(data)==6
    assert current_result_rows(data,now+timedelta(seconds=1),age)==[data[3]]


def test_directory_danish_audit_only(tmp_path, monkeypatch):
    monkeypatch.setenv('ODDSPAPI_AUDIT_API_KEY','test_key')
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'d.db')),start_scheduler=False)) as c:
        b=next(x for x in c.get('/api/directory').json()['books'] if x['id']=='betinia')
        assert b['sources']['betinia_dk']['audit_only']
        assert not b['sources']['betinia_dk']['returned']


def test_display_expiration_without_refresh():
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome:pytest.skip('Chromium required')
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>
    window.clock=Date.now();Date.now=()=>window.clock;window.calls=[];
    const row=(name,dt,update)=>({event_name:name,commence:new Date(clock+dt).toISOString(),sport:'icehockey_nhl',market:'h2h',roi_pct:1,legs:[{outcome:'A',book:'Test A',odds:2,updated:new Date(clock+update).toISOString()},{outcome:'B',book:'Test B',odds:2,updated:new Date(clock+update).toISOString()}]});
    const data=[row('Already started',-1,0),row('Soon expires',5000,0),row('Old quote',60000,-599000),row('Future update',60000,1)];
    window.fetch=async(url)=>{window.calls.push(url);let r;
    if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:[]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:data,comparisons:[],candidate_prices:8,matched_events:4,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};
    </script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page();page.set_content(html.replace('<script>',mock+'<script>',1))
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        assert page.locator('#count').inner_text()=='0 / 2'
        assert 'Already started' not in page.locator('#results').inner_text()
        assert 'Future update' not in page.locator('#results').inner_text()
        page.evaluate('window.clock+=2000;expireDisplayed()')
        assert page.locator('#count').inner_text()=='0 / 1'
        page.get_by_text('Calculator',exact=True).click()
        assert page.locator('#calcDialog').is_visible()
        page.evaluate('window.clock+=4000;expireDisplayed()')
        assert not page.locator('#calcDialog').is_visible()
        assert page.locator('#count').inner_text()=='0 / 0'
        assert page.evaluate('window.calls.length')==4
        browser.close()
