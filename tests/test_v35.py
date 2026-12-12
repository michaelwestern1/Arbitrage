from datetime import datetime, timedelta, timezone
from app.directory import directory
from app.coverage import PING_BOOKS, parse_ping

NOW = datetime(2026,12,12,4,tzinfo=timezone.utc)

def test_directory_exact_count_and_old_observation():
    d=directory({'pingodds':True},{'pingodds':[('Unibet Ontario','Ontario-labelled'),('Unibet CA','Ontario-labelled'),('Unknown Book','Ontario-labelled')]})
    assert len(d)==35 and all(x['listed_ontario'] for x in d)
    assert 'unibet' not in PING_BOOKS
    assert all(x['id']!='unibet' for x in d)

def test_demo_observation_preserved():
    d=directory({}, {'oddsapi':[('Demo Book A','Simulated')]})
    assert len(d)==36 and not next(b for b in d if b['id']=='demobooka')['listed_ontario']

def test_freshness_categories_and_latest():
    up=NOW+timedelta(hours=2)
    times=[(NOW,up),(NOW-timedelta(minutes=10),up),(NOW-timedelta(minutes=11),up),(NOW+timedelta(seconds=1),up),(None,up),(NOW.replace(tzinfo=None),up),(NOW,NOW),(NOW,None)]
    d=directory({'oddsapi':True},{'oddsapi':[('BetMGM (CA - ON)','Ontario-labelled',u,t) for u,t in times]},now=NOW)
    f=next(b for b in d if b['id']=='betmgm')['sources']['oddsapi']['freshness']
    assert f=={'stored':8,'fresh':2,'stale':1,'future':1,'missing_time':2,'started':1,'unknown_start':1,'latest_update':NOW.isoformat()}

def test_separate_source_counts_and_no_snapshot():
    d=directory({'oddsapi':True,'oddsrelay':True},{'oddsapi':[('BetMGM (CA - ON)','Ontario-labelled',NOW,NOW+timedelta(hours=1))]},now=NOW)
    b=next(b for b in d if b['id']=='betmgm')['sources']
    assert b['oddsapi']['freshness']['fresh']==1
    assert b['oddsrelay']['freshness']['stored']==0
    assert not b['oddsrelay']['returned']

def test_ping_parser_drops_unibet():
    data={'events':[{'event':{'home':{'name':'A'},'away':{'name':'B'}},'markets':[{'key':'h2h','books':[{'key':'unibet','outcomes':[{'name':'home','price_dec':2}]}]}]}]}
    assert parse_ping(data)==[]
