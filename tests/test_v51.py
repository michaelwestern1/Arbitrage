from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.coverage import Coverage, stx_coverage, parse_relay
from app.oddslink_audit import OddsLinkAudit


def test_stx_counts_only_excludes_exchange(monkeypatch):
    now=datetime.now(timezone.utc).isoformat()
    data={'data':[{'id':'fixture','home_team':'A','away_team':'B','sport_key':'ice_hockey_nhl','bookmakers':[
        {'key':'stx_ca','title':'STX','region':'ca','last_read':now,'markets':[{'key':'h2h','outcomes':[{'name':'A','price':2},{'name':'B','price':2}]}]},
        {'key':'betano_ca','title':'Betano CA','region':'ca','last_read':now,'markets':[{'key':'h2h','outcomes':[{'name':'A','price':2}]}]}]}]}
    assert stx_coverage(data)=={'boards':1,'fixtures_with_id':1,'markets':1,'raw_outcomes':2,'status':'exchange audit only'}
    assert [r['book'] for r in parse_relay(data)]==['Betano CA']
    monkeypatch.setenv('ODDSRELAY_KEY','test')
    c=Coverage(); calls=[]
    def get(p,path,params):
        calls.append(params)
        if params.get('quote'):return {'cost':10,'remaining':100}
        c.quotas[p]={'cost':10,'remaining':90};return data
    monkeypatch.setattr(c,'get',get)
    result=c.fetch('oddsrelay','ice_hockey_nhl','h2h',10)
    assert len(calls)==2 and result['summary']['stx_audit']['boards']==1
    assert all(r['book']!='STX' for r in result['rows'])


def test_oddslink_summary_directory_audit_only(tmp_path,monkeypatch):
    monkeypatch.setenv('ODDSLINK_API_KEY','private_test_key')
    monkeypatch.setenv('ODDSRELAY_KEY','test_relay_key')
    calls=[]
    def get(self,path,params=None):
        calls.append(path)
        if path.endswith('/usage'):return {'plan':'free'},{'remaining':1000}
        now=datetime.now(timezone.utc)
        return [{'id':'e','home_team':'A','away_team':'B','commence_time':(now+timedelta(days=1)).isoformat(),'bookmakers':[{'key':'bet365','markets':[{'key':'h2h','last_update':now.isoformat(),'outcomes':[{'name':'A','price':2}]}]}]}],{'remaining':1001-len(calls),'cost':1}
    monkeypatch.setattr(OddsLinkAudit,'get',get)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'demo.db')),start_scheduler=False)) as client:
        books={x['id']:x for x in client.get('/api/directory').json()['books']}
        assert books['bet365']['sources']['oddslink']['audit_only'] and not books['bet365']['sources']['oddslink']['returned']
        assert books['stx']['sources']['oddsrelay']['audit_only']
        assert not calls
        response=client.post('/api/oddslink/validation?summary_only=true',headers={'X-Arb-Request':'1'})
        assert response.status_code==200 and response.json()['stored_records']==3 and 'price_rows' not in response.json()
        assert len(calls)==4
        assert 'private_test_key' not in response.text
        books={x['id']:x for x in client.get('/api/directory').json()['books']}
        assert books['bet365']['sources']['oddslink']['returned'] and books['bet365']['sources']['oddslink']['audit_outcomes']==3
        assert not books['caesars']['sources']['oddslink']['returned']
        assert client.get('/api/oddslink/summary').json()['stored_records']==3
        assert len(calls)==4
        assert client.get('/api/oddslink/validation').json()['report']['price_rows'][0]['region_status']=='Unverified; audit only'


def test_optional_audit_scan_browser():
    import shutil
    from pathlib import Path
    import pytest
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome:pytest.skip('Chromium required')
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>window.calls=[];window.confirm=()=>true;window.fetch=async(url)=>{window.calls.push(url);let data;
    if(url==='/api/providers')data={providers:[]};else if(url==='/api/directory')data={books:[{id:'bet365',name:'Bet365',sources:{oddslink:{configured:true,returned:true,audit_only:true,audit_outcomes:6}}}]};
    else if(url==='/api/coverage')data={providers:[],batches:[{provider:'oddsrelay',sport:'ice_hockey_nhl',market:'h2h',stx_audit:{boards:1,fixtures_with_id:1,markets:1,raw_outcomes:2},fetched_at:new Date().toISOString()}]};
    else if(url.startsWith('/api/research/comparison?'))data={results:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};
    else if(url==='/api/oddslink/validation?summary_only=true')data={errors:[],stored_records:6};else throw Error(url);return{ok:true,json:async()=>data}};</script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page();page.set_content(html.replace('<script>',mock+'<script>',1))
        page.wait_for_function('document.getElementById("loadState").textContent.startsWith("Dashboard updated")')
        assert page.locator('#includeOl').count()==0
        assert page.locator('#sourceButton').inner_text()=='Providers · 1'
        assert page.locator('#sourceButton').get_attribute('title')=='OddsLink'
        assert '+ up to 3 OddsLink requests' in page.locator('#cost').inner_text()
        assert not any('oddslink/validation' in u for u in page.evaluate('window.calls'))
        page.locator('#sourceButton').click()
        assert page.locator('#scan-provider-oddslink').is_checked()
        page.locator('#scan-provider-oddslink').uncheck()
        page.locator('#apply').click()
        assert page.locator('#scan').is_disabled()
        assert '+ up to 3 OddsLink requests' not in page.locator('#cost').inner_text()
        page.locator('#sourceButton').click()
        page.locator('#scan-provider-oddslink').check()
        page.locator('#apply').click()
        page.locator('#scan').click()
        page.wait_for_function('document.getElementById("notice").textContent.startsWith("Scan completed")')
        assert page.evaluate('scanProviders.has("oddslink")')
        assert page.evaluate('window.calls.filter(u=>u.includes("oddslink/validation")).length')==1
        assert not any('/api/coverage/fetch' in u for u in page.evaluate('window.calls'))
        page.evaluate("document.getElementById('advancedTools').open=true");page.locator('#extraCoverage summary').click()
        assert 'STX exchange coverage' in page.locator('#extraCoverageRows').inner_text()
        browser.close()
