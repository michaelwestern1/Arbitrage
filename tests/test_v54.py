from datetime import datetime, timedelta, timezone
from app.oddslink_review import review
from app.fixture_reference import FixtureReference
from app.league_reference import LeagueReference, NHL, NHL_URL


def test_oddslink_review_no_promotion_and_expired_reference():
    now = datetime.now(timezone.utc)
    future = now+timedelta(hours=3)
    nfl=FixtureReference(); league=LeagueReference()
    league.snapshots[NHL]=(now,{'official':('buffalo sabres','anaheim ducks',future)},0,NHL_URL)
    def row(eid='a', book='pinnacle', updated=now, away='Anaheim Ducks'):
        return {'sport':'nhl','book_key':book,'fixture_id':eid,'home_team':'Buffalo Sabres','away_team':away,'commence_time':future.isoformat(),'last_update':updated.isoformat(),'decimal_price':2.0}
    report={'price_rows':[row(),row(updated=now-timedelta(hours=1)),row('b','bet365'),row('c','caesars',away='Toronto Maple Leafs')], 'max_age_seconds':600}
    result=review(report,nfl,league,now)
    d={x['book']:x['counts'] for x in result['rows']}
    assert d['Pinnacle']['fixture matched']==1
    assert d['Pinnacle']['fresh outcomes on matched fixtures']==1
    assert d['Pinnacle']['stale / missing / future outcomes']==1
    assert d['Bet365']['fixture matched']==1
    assert d['Caesars']['fixture unmatched / outside window']==1
    assert result['mode']=='audit only'
    league.snapshots[NHL]=(now-timedelta(hours=13),league.snapshots[NHL][1],0,NHL_URL)
    result=review(report,nfl,league,now)
    assert all(x['reference_state']=='stale' and x['counts']['fixture reference unavailable']==1 for x in result['rows'])


def test_duplicate_reference_ids_are_ambiguous_per_book():
    now=datetime.now(timezone.utc); t=now+timedelta(days=1)
    nfl=FixtureReference(); league=LeagueReference()
    league.snapshots[NHL]=(now,{'official':('buffalo sabres','anaheim ducks',t)},0,NHL_URL)
    r={'sport':'nhl','book_key':'pinnacle','home_team':'Buffalo Sabres','away_team':'Anaheim Ducks','commence_time':t.isoformat(),'last_update':now.isoformat()}
    result=review({'price_rows':[dict(r,fixture_id='a'),dict(r,fixture_id='b')]},nfl,league,now)
    assert result['rows'][0]['counts']['fixture ambiguous']==2
    assert result['rows'][0]['counts'].get('fresh outcomes on matched fixtures',0)==0


def test_manual_observation_browser_no_network():
    from pathlib import Path
    import shutil
    import pytest
    pwa=pytest.importorskip('playwright.sync_api'); chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium required')
    html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
    mock='''<script>window.calls=[];window.fetch=async(url)=>{window.calls.push(url);let data;
    if(url==='/api/providers')data={providers:[]};else if(url==='/api/directory')data={books:[]};else if(url==='/api/coverage')data={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))data={results:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};
    else if(url==='/api/oddslink/validation')data={configured:true,running:false,report:null};else throw Error(url);return{ok:true,json:async()=>data}};</script>'''
    with pwa.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox'])
        page=browser.new_page(accept_downloads=True)
        storage="<script>window.saved={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>window.saved[k]||null,setItem:(k,v)=>window.saved[k]=v}})</script>"
        page.set_content(html.replace('<script>',storage+mock+'<script>',1));page.evaluate("document.getElementById('advancedTools').open=true");page.locator('#oddslinkOpen').click();page.get_by_text('Manual Ontario observations (local to this browser)',exact=True).click()
        page.locator('#olManualBook').select_option('Pinnacle');page.locator('#olManualNotes').fill('Sample observation only');page.locator('#olManualSave').click()
        assert 'Pinnacle' in page.locator('#olManualHistory').inner_text()
        assert 'Saved locally' in page.locator('#olManualStatus').inner_text()
        assert page.evaluate('window.calls.filter(x=>x.includes("oddslink")).length')==1
        assert 'Sample observation only' in page.evaluate('window.saved["arbcanada.oddslink.manual.v1"]')
        with page.expect_download() as info: page.locator('#olManualExport').click()
        assert info.value.suggested_filename=='arbcanada-v54-manual-observations.json'
        browser.close()
