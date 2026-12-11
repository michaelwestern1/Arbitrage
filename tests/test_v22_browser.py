"""Optional browser integration test (requires playwright and local Chromium).
Runs against synthetic data; intercepts every request, no external API calls.
"""
from pathlib import Path
import shutil
import pytest

playwright=pytest.importorskip('playwright.sync_api')
CHROME=shutil.which('chromium') or shutil.which('google-chrome')
pytestmark=pytest.mark.skipif(not CHROME,reason='Local Chromium required')


def test_direct_calculator_inputs():
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--no-sandbox'])
        page=browser.new_page()
        page.route('**/*',lambda r:r.abort())
        # set_content on the blank document avoids needing a listening web server.
        page.set_content(html.replace('<script>', '<script>window.fetch=async()=>({ok:true,json:async()=>({})});</script><script>',1))
        page.evaluate('''() => openCalc({event_name:'Synthetic A @ B',market:'h2h',commence:new Date(Date.now()+3600000).toISOString(),legs:[{outcome:'A',book:'Test A',odds:2,updated:new Date().toISOString()},{outcome:'B',book:'Test B',odds:1.6,updated:new Date().toISOString()}]},true)''')
        left,right,total=map(page.locator,['#calcLeg0','#calcLeg1','#calcAmount'])
        assert left.input_value()=='44.44' and right.input_value()=='55.56'
        left.fill('40'); assert left.input_value()=='40' and right.input_value()=='50.00' and total.input_value()=='90.00'
        assert page.locator('#calcSummary').inner_text().find('$80.00')>=0
        right.fill('60'); assert right.input_value()=='60' and left.input_value()=='48.00' and total.input_value()=='108.00'
        total.fill('180'); assert left.input_value()=='80.00' and right.input_value()=='100.00'
        page.locator('#calcRound').check(); assert left.input_value()=='80' and right.input_value()=='100'
        left.fill(''); assert page.locator('#calcSummary').inner_text()=='' and right.input_value()==''
        left.fill('50'); assert right.input_value()=='63' and total.input_value()=='113'
        assert 'Province or market settlement not verified' in page.locator('#calcWarning').inner_text()
        page.locator('#calcClose').click(); assert not page.locator('#calcDialog').is_visible()
        browser.close()
