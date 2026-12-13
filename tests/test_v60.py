"""Offline V60 UI and diagnostic regression tests."""
import json
from pathlib import Path
import shutil
import pytest

playwright = pytest.importorskip('playwright.sync_api')
chrome = shutil.which('chromium') or shutil.which('google-chrome')
pytestmark = pytest.mark.skipif(not chrome, reason='Local Chromium required')
HTML=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
MOCK='''<script>window.calls=[];window.fetch=async(url)=>{window.calls.push(url);let r;if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:[]};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:[],comparisons:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};else throw Error(url);return {ok:true,json:async()=>r}};</script>'''

def setup(page):
    page.set_content(HTML.replace('<script>',MOCK+'<script>',1))
    page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')

def test_edit_odds_and_reset_without_mutating_snapshot():
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page();setup(page)
        page.evaluate('''() => {format='american';window.original={event_name:'Synthetic A @ B',market:'h2h',commence:new Date(Date.now()+3600000).toISOString(),legs:[{outcome:'A',book:'Test A',odds:1+100/154,updated:new Date().toISOString()},{outcome:'B',book:'Test B',odds:2.68,updated:new Date().toISOString()}]};openCalc(original,true)}''')
        assert page.locator('#calcOdds0').input_value()=='-154'
        assert page.locator('#calcOdds1').input_value()=='+168'
        old=page.locator('#calcSummary').inner_text()
        page.locator('#calcOdds0').fill('-155')
        assert page.locator('#calcSummary').inner_text()!=old
        assert 'Manual odds' in page.locator('#calcWarning').inner_text()
        assert page.evaluate('original.legs[0].odds')==1+100/154
        page.locator('#calcOdds1').fill('99')
        assert page.locator('#calcSummary').inner_text()==''
        assert page.locator('#calcOdds1').get_attribute('aria-invalid')=='true'
        page.locator('#calcResetOdds').click()
        assert page.locator('#calcSummary').inner_text()==old
        page.locator('#calcClose').click()
        page.evaluate("format='decimal';openCalc(original,true)")
        page.locator('#calcOdds0').fill('1.67')
        assert 'Manual odds' in page.locator('#calcWarning').inner_text()
        assert page.locator('#calcSummary').inner_text()
        page.locator('#calcOdds0').fill('1')
        assert page.locator('#calcSummary').inner_text()==''
        browser.close()

def test_diagnostics_fallback_no_requests():
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page();setup(page)
        n=page.evaluate('calls.length')
        page.evaluate("document.getElementById('advancedTools').open=true");page.locator('#viewReport').click()
        data=json.loads(page.locator('#reportText').input_value())
        version=page.title().removeprefix('ArbCanada V')
        assert version.isdigit()
        assert data['version']==version and data['candidate_prices']==0
        assert page.locator('#reportDialog').is_visible()
        assert page.evaluate('calls.length')==n
        page.locator('#reportClose').click()
        page.evaluate("() => {URL.createObjectURL=()=>{throw Error('blocked')}}")
        page.evaluate("document.getElementById('advancedTools').open=true");page.locator('#quickReport').click()
        assert page.locator('#reportDialog').is_visible()
        assert 'Download failed' in page.locator('#reportStatus').inner_text()
        browser.close()
