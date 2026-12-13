from pathlib import Path
import shutil
import pytest

playwright=pytest.importorskip('playwright.sync_api')
CHROME=shutil.which('chromium') or shutil.which('google-chrome')
pytestmark=pytest.mark.skipif(not CHROME,reason='Local Chromium required')


def test_scan_progress_and_summary_budget():
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>
    window.confirm=()=>true; window.calls=[];
    window.fetch=async(url,options)=>{window.calls.push(url);let data;
      if(url==='/api/providers')data={providers:[{provider:'oddsapi',mode:'live'}]};
      else if(url==='/api/directory')data={books:[{id:'one',name:'One',sources:{oddsapi:{configured:true},oddsrelay:{configured:true}}}]};
      else if(url==='/api/coverage')data={providers:[],batches:[],sports:{oddsrelay:{ice_hockey_nhl:'NHL'}}};
      else if(url.startsWith('/api/arbs?'))data=[];
      else if(url.startsWith('/api/research/comparison?'))data={results:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};
      else if(url.startsWith('/api/ontario/scan'))data=await new Promise(resolve=>window.finishOntario=()=>resolve({}));
      else if(url.startsWith('/api/coverage/fetch?'))data=await new Promise(resolve=>window.finishSupplemental=()=>resolve({summary:{prices:1,books:['One'],billing:{quoted_tokens:10,quoted_balance:100,actual_tokens:10}}}));
      else throw Error('Unexpected '+url);
      return {ok:true,json:async()=>data};};
    </script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--no-sandbox'])
        page=browser.new_page();page.set_content(html.replace('<script>',mock+'<script>',1))
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        page.locator('#scan').click()
        page.wait_for_function('typeof window.finishOntario==="function" && typeof window.finishSupplemental==="function"')
        assert '0/2' in page.locator('#notice').inner_text()
        assert page.locator('#scanProgress').is_visible()
        page.evaluate('window.finishSupplemental()')
        page.wait_for_function('document.getElementById("scanProgress").value===1')
        page.evaluate('window.finishOntario()')
        page.wait_for_function('document.getElementById("notice").textContent.startsWith("Scan completed")')
        calls=page.evaluate('window.calls')
        assert sum('/api/coverage/fetch?' in u and 'summary_only=true' in u for u in calls)==1
        assert not any('/api/coverage/quote?' in u for u in calls)
        assert page.locator('#billingPanel').evaluate('(el)=>el.open') is False
        browser.close()


def test_comparison_details_deferred_and_export():
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>
    window.calls=[];
    window.fetch=async(url)=>{window.calls.push(url);let data;
      if(url==='/api/providers')data={providers:[]};
      else if(url==='/api/directory')data={books:[]};
      else if(url==='/api/coverage')data={providers:[],batches:[]};
      else if(url.startsWith('/api/research/comparison?')){data={results:[],comparisons:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{},usable_books:[],coverage:[]};if(url.includes('detail=true'))data.book_market_coverage=[{book:'test',provider:'oddsrelay',sport:'icehockey_nhl',market:'h2h',events:1,prices:2}]}
      else throw Error('Unexpected '+url);
      return {ok:true,json:async()=>data};};
    </script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--no-sandbox'])
        page=browser.new_page(accept_downloads=True);page.set_content(html.replace('<script>',mock+'<script>',1))
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        page.locator('[data-tab=closest]').click()
        page.get_by_text('Data quality and coverage',exact=True).wait_for()
        assert not any('detail=true' in u for u in page.evaluate('window.calls'))
        page.get_by_text('Data quality and coverage',exact=True).click()
        page.get_by_text('Eligible price coverage by book, league and market (1 rows)').wait_for()
        with page.expect_download() as info:
            page.get_by_text('Download diagnostic report',exact=True).click()
        version=page.title().removeprefix('ArbCanada V')
        assert version.isdigit()
        assert info.value.suggested_filename==f'arbcanada-v{version}-diagnostics.json'
        import json
        assert json.loads(Path(info.value.path()).read_text())['version']==version
        browser.close()


def test_quick_diagnostics_while_full_report_pending():
    import json
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>
    window.calls=[];
    window.fetch=async(url)=>{window.calls.push(url);let data;
      if(url==='/api/providers')data={providers:[]};
      else if(url==='/api/directory')data={books:[]};
      else if(url==='/api/coverage')data={providers:[],batches:[]};
      else if(url.startsWith('/api/research/comparison?')){if(url.includes('detail=true'))await new Promise(()=>{});data={results:[],comparisons:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{},usable_books:[],coverage:[]};}
      else throw Error('Unexpected '+url);
      return {ok:true,json:async()=>data};};
    </script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--no-sandbox'])
        page=browser.new_page(accept_downloads=True);page.set_content(html.replace('<script>',mock+'<script>',1))
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        page.locator('[data-tab=closest]').click()
        page.get_by_text('Data quality and coverage',exact=True).click()
        page.get_by_text('Loading diagnostics from stored snapshots…',exact=True).wait_for()
        with page.expect_download() as info:
            page.evaluate("document.getElementById('advancedTools').open=true");page.locator('#quickReport').click()
        report=json.loads(Path(info.value.path()).read_text())
        assert report['kind'].startswith('quick') and report['candidate_prices']==0
        assert not any('/api/coverage/fetch' in url for url in page.evaluate('window.calls'))
        browser.close()
