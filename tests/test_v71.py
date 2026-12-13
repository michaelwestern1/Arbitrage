"""Offline UI and icon tests. The source harness uses React 16, not the Vite build."""
from pathlib import Path
import base64
import json
import shutil
import sys
import importlib.util
import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_icon_retry_preserves_cache_and_checks_only_missing(tmp_path,monkeypatch):
    spec=importlib.util.spec_from_file_location('icon_retry',ROOT/'scripts/fetch_book_icons.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    # Generate real valid PNG in memory without network dependencies.
    import struct,zlib
    def chunk(k,d):return struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d)&0xffffffff)
    raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',32,32,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+b'\xff\x00\x00'*32)*32))+chunk(b'IEND',b'')
    monkeypatch.setattr(mod,'ROOT',tmp_path);target=tmp_path/'icons.json';monkeypatch.setattr(mod,'TARGET',target)
    monkeypatch.setattr(mod,'DOMAINS',{'bet365':'www.on.bet365.ca','ballybet':'play.ballybet.ca'})
    target.write_text(json.dumps({'bet365':mod.data_uri(raw)}));calls=[]
    monkeypatch.setattr(mod,'fetch',lambda host:calls.append(host) or (raw if host=='ballybet.ca' else None))
    monkeypatch.setattr(mod,'fetch_url',lambda url:None);monkeypatch.setattr(sys,'argv',['fetch_book_icons.py'])
    mod.main();data=json.loads(target.read_text());assert set(data)=={'bet365','ballybet'};assert 'www.on.bet365.ca' not in calls
    assert data['bet365']==mod.data_uri(raw)


def test_react_filter_source_and_dashboard(tmp_path):
    pw=pytest.importorskip('playwright.sync_api');chrome=shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome: pytest.skip('Chromium unavailable')
    html=(ROOT/'static/index.html').read_text()
    source=(ROOT/'frontend/src/opportunities.js').read_text()
    # Exercise the actual component source with local React 16 via an adapter.
    # This does not certify React 19, Tailwind compilation, or Vite bundling.
    source='\n'.join(x for x in source.splitlines() if not x.startswith('import '))
    source='''const createRoot=node=>({render:v=>ReactDOM.render(v,node),unmount:()=>ReactDOM.unmountComponentAtNode(node)});const flushSync=fn=>fn();const bookIcons={};const utilityCSS='';\n'''+source
    mock='''<script>window.calls=[];const demoBooks=[{id:'pinnacle',name:'Pinnacle',listed_ontario:true,sources:{oddslink:{configured:true,returned:true,region:'Unverified',freshness:{fresh:2}}}},{id:'fanduel',name:'FanDuel',listed_ontario:true,sources:{oddsrelay:{configured:false,returned:false}}},{id:'ballybet',name:'Bally Bet',listed_ontario:true,sources:{}}];window.fetch=async(url,opts)=>{calls.push([url,opts?.method||'GET']);let r;if(url==='/api/providers')r={providers:[]};else if(url==='/api/directory')r={books:demoBooks};else if(url==='/api/coverage')r={providers:[],batches:[]};else if(url.startsWith('/api/research/comparison?'))r={results:[],comparisons:[],candidate_prices:0,matched_events:0,rejected_prices:0,other_exclusions:{}};else if(url==='/api/coverage/markets')r={markets:['player_points']};else throw Error(url);return {ok:true,json:async()=>r}};</script>'''
    html=html.replace('<script>',mock+'<script>',1)
    # Ensure the harness works even when modern activation removed vendor tags.
    vendors=''
    for name in ('react.production.min.js','react-dom.production.min.js'):
        html=html.replace('<script src="/ui-assets/'+name+'"></script>','')
        vendors+='<script>'+(ROOT/'static/vendor'/name).read_text()+'</script>'
    html=html.replace('<script src="/ui-assets/opportunities.js"></script>',vendors+'<script>'+source+'</script>')
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chrome,headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844});page.set_default_timeout(6000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/*',lambda r:r.abort());page.set_content(html)
        page.wait_for_function("document.getElementById('loadState').textContent.startsWith('Dashboard updated')")
        assert page.evaluate('ArbFrontendVersion')=='71';page.locator('#bookButton').click();assert page.locator('.filter-react').count()==1;assert page.locator('.feed-detail').count()==0
        assert 'Fresh stored prices' in page.locator('#pickerBody').inner_text();assert 'Feed not configured' in page.locator('#pickerBody').inner_text()
        page.get_by_label('Feed details').check();assert 'OddsLink' in page.locator('.feed-detail').first.inner_text();page.get_by_label('Search sportsbooks').fill('FanDuel');assert page.locator('.filter-choice').count()==1
        page.get_by_role('checkbox',name='FanDuel').uncheck();assert '2 selected' in page.locator('.picker-actions').inner_text()
        page.get_by_role('button',name='None',exact=True).click();assert '0 selected' in page.locator('.picker-actions').inner_text()
        page.get_by_role('button',name='All',exact=True).click();assert '3 selected' in page.locator('.picker-actions').inner_text()
        page.get_by_label('Search sportsbooks').fill('absent');assert 'No matches' in page.locator('#pickerBody').inner_text()
        page.locator('#back').click();page.locator('#pickerBody').get_by_role('button',name='Leagues').click();assert page.locator('.filter-react').count()==1;page.get_by_label('Search leagues').fill('NHL');assert page.get_by_role('checkbox',name='NHL').is_checked()
        page.locator('#back').click();page.locator('#pickerBody').get_by_role('button',name='Markets').click();page.wait_for_selector('.filter-react');page.get_by_role('button',name='Standard only').click();assert '3 selected' in page.locator('.picker-actions').inner_text()
        page.locator('#closePicker').click();
        if page.locator('#sportsQuick').count():
            page.locator('#sportsQuick').click();assert page.locator('#pickerTitle').inner_text()=='Leagues';page.locator('#apply').click()
            page.locator('#marketsQuick').click();assert page.locator('#pickerTitle').inner_text()=='Markets';page.locator('#apply').click()
        assert all(m=='GET' for _,m in page.evaluate('calls'));assert not errors;browser.close()
