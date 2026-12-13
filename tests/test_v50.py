from datetime import datetime, timezone, timedelta
from pathlib import Path
import shutil
import pytest
from app import oddslink_audit as audit


def test_capture_only_valid_upcoming_full_game_records(monkeypatch):
    now=datetime.now(timezone.utc)
    future=(now+timedelta(days=1)).isoformat()
    old=(now-timedelta(minutes=30)).isoformat()
    fixture={'id':'event1','home_team':'Home','away_team':'Away','commence_time':future,
      'bookmakers':[{'key':'bet365','link':'https://example.org/?secret=do_not_export','markets':[
        {'key':'spreads','last_update':old,'outcomes':[{'name':'Home','price':1.91,'point':-2.5},{'name':'Away','price':2.05,'point':2.5},{'name':'bad','price':False,'point':2.5}]},
        {'key':'h2h','period':'1h','outcomes':[{'name':'Home','price':2}]},
        {'key':'h2h','outcomes':[{'name':'Away','price':2.1}]}
      ]}]}
    result=[]
    coverage=audit.summarize('nba',[fixture,{**fixture,'is_live':True},{**fixture,'commence_time':old}],now,price_rows=result)
    assert len(result)==3 and coverage[0]['outcomes']==3 and coverage[0]['invalid_outcomes']==1
    assert result[0]['point']==-2.5 and result[0]['decimal_price']==1.91
    assert result[0]['last_update']==old and result[2]['last_update'] is None and result[2]['point'] is None
    assert result[0]['home_team']=='Home' and result[0]['away_team']=='Away'
    assert all(x['region_status']=='Unverified; audit only' for x in result)
    assert 'do_not_export' not in str(result)
    monkeypatch.setattr(audit,'MAX_AUDIT_ROWS',1)
    result=[]; summary=audit.summarize('nba',[fixture],now,price_rows=result)
    assert len(result)==1 and summary[0]['outcomes']==3


def test_manual_run_captures_rows_without_more_requests(monkeypatch):
    now=datetime.now(timezone.utc); a=audit.OddsLinkAudit(); calls=[]
    def get(path,params=None):
        calls.append(path)
        if path.endswith('/usage'): return {'plan':'free'}, {'remaining':1000}
        return [{'id':'e','commence_time':(now+timedelta(days=1)).isoformat(),'bookmakers':[{'key':'bet365','markets':[{'key':'h2h','last_update':now.isoformat(),'outcomes':[{'name':'A','price':2}]}]}]}],{'remaining':1001-len(calls)}
    monkeypatch.setattr(a,'get',get)
    a.last=a.run(); assert len(calls)==4 and len(a.last['price_rows'])==3 and a.last['price_rows_omitted']==0
    assert a.status()['report']==a.last and len(calls)==4


def test_browser_record_filters_and_paging_are_local():
    playwright=pytest.importorskip('playwright.sync_api'); chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium required')
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>window.calls=[];window.fetch=async(url)=>{window.calls.push(url);let data;
    if(url==='/api/providers')data={providers:[]};else if(url==='/api/directory')data={books:[]};else if(url==='/api/coverage')data={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))data={results:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};
    else if(url==='/api/oddslink/validation'){const now=new Date().toISOString(),future=new Date(Date.now()+86400000).toISOString();data={configured:true,running:false,report:{checked_at:now,account:{},rows:[{key:'bet365',book:'Bet365',sport:'nba',fixtures:1,markets:{h2h:0,spreads:1,totals:0},outcomes:51,invalid_outcomes:0,fresh_markets:1,missing_or_invalid_timestamps:0,stale_or_future_markets:0,region_fields:[],link_hosts:[]}],price_rows:Array.from({length:51},(_,i)=>({sport:'nba',book:'Bet365',book_key:'bet365',fixture_id:'e',home_team:'Home',away_team:'Away',commence_time:future,market:'spreads',outcome:'Home',point:i===50?-3.5:-2.5,decimal_price:1.91,last_update:now}))}}}else throw Error(url);return{ok:true,json:async()=>data}};</script>'''
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page(accept_downloads=True);page.set_content(html.replace('<script>',mock+'<script>',1))
        page.evaluate("document.getElementById('advancedTools').open=true");page.locator('#oddslinkOpen').click();page.locator('#olPriceTable tbody tr').first.wait_for()
        assert page.locator('#olPriceTable tbody tr').count()==50
        page.locator('#olNext').click();assert page.locator('#olPriceTable tbody tr').count()==1
        page.locator('#olLine').fill('-2.5');assert page.locator('#olPriceTable tbody tr').count()==50
        page.locator('#olSearch').fill('nonexistent');assert page.locator('#olPriceTable tbody tr').count()==0
        page.locator('#olSearch').fill('Away');assert page.locator('#olPriceTable tbody tr').count()==50
        assert '-110' in page.locator('#olPriceTable').inner_text()
        with page.expect_download() as info: page.locator('#oddslinkExport').click()
        assert info.value.suggested_filename=='arbcanada-v51-oddslink-validation.json'
        assert page.evaluate('window.calls.filter(x=>x.includes("oddslink")).length')==1
        browser.close()
