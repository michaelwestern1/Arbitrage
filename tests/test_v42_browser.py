from pathlib import Path
import shutil
import pytest

playwright=pytest.importorskip('playwright.sync_api')
CHROME=shutil.which('chromium') or shutil.which('google-chrome')
pytestmark=pytest.mark.skipif(not CHROME,reason='Local Chromium required')


def test_slow_refresh_not_superseded_by_poll():
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>
    window.calls=[]; window.poll=null; window.setInterval=(fn)=>{window.poll=fn;return 1};
    window.fetch=async (url)=>{window.calls.push(url);let data;
      if(url==='/api/providers')data={providers:[]};
      else if(url==='/api/directory')data={books:[]};
      else if(url==='/api/coverage')data={providers:[],batches:[]};
      else if(url.startsWith('/api/research/comparison?'))data=await new Promise(resolve=>window.finish=()=>resolve({results:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}}));
      else throw Error('Unexpected request '+url);
      return {ok:true,json:async()=>data};};
    </script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--no-sandbox'])
        page=browser.new_page();page.route('**/*',lambda r:r.abort());page.set_content(html.replace('<script>',mock+'<script>',1))
        page.wait_for_function('typeof window.finish === "function"')
        page.evaluate('window.poll();window.poll()')
        assert page.evaluate('window.calls.length')==4
        page.evaluate('window.finish()')
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        assert page.locator('#count').inner_text()=='0 / 0'
        browser.close()
