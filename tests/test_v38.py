from datetime import timedelta
from copy import deepcopy
from dataclasses import replace
import pytest
from app import propline
from app.coverage import Coverage, CoverageError
from app.price_audit import AuditHistory,audit
from app.propline_review import review
from app.combined import combined_research
from test_v33 import fixture,NOW,SPORT
from test_v34 import ref
from test_v37 import batch


def test_raw_diagnostic_distinguishes_absent_and_filtered():
    d=fixture(); other=deepcopy(d[0]['bookmakers'][0]); other['key']='sport888'; other['markets'][0]['suspended']=True; d[0]['bookmakers'].append(other)
    rows=propline.parse(d,SPORT,'h2h',now=NOW,audit=True)
    by={r['key']:r for r in propline.response_counts(d,rows,['thescorebet','sport888','bet99'],['h2h'])}
    assert by['sport888']['boards']==1 and by['sport888']['raw']==2 and by['sport888']['filtered']==2
    assert by['bet99']['boards']==by['bet99']['raw']==0
    assert by['thescorebet']['accepted']==2


def test_market_catalog_manual(monkeypatch):
    monkeypatch.setenv('PROPLINE_API_KEY','secret-test'); c=Coverage(); calls=[]
    def get(p,path,params):
        calls.append((p,path,params)); return {'sport_key':'hockey_nhl','bookmakers':[{'key':'sport888','game_lines':[{'market':'h2h','period':None,'events':3},{'market':'spreads','period':'p1','events':7}]}]}
    monkeypatch.setattr(c,'get',get)
    assert not c.status()['propline_catalog'] and not calls
    x=c.prop_catalog(SPORT); by={r['key']:r for r in x['rows']}
    assert by['sport888']['present'] and by['sport888']['markets']=={'h2h':3}
    assert not by['bet99']['present'] and not c.batches
    assert calls==[('propline','/v1/coverage/markets',{'sport':'hockey_nhl','days':3})]
    assert c.status()['propline_catalog']==[x]
    with pytest.raises(CoverageError): c.prop_catalog('unknown')
    assert len(calls)==1

@pytest.mark.parametrize('data',[{}, {'sport_key':'football_nfl','bookmakers':[]},{'sport_key':'hockey_nhl','bookmakers':{}}])
def test_bad_catalog(data):
    with pytest.raises(ValueError): propline.market_coverage(data,SPORT)


def test_history_dedup_and_changed_observation():
    h=AuditHistory(); b=batch(); q=ref()
    for _ in range(3): audit(q,[b],now=NOW,history=h)
    assert h.summary()[0]['equal']==1
    b['rows'][0]['odds']=1.5
    audit(q,[b],now=NOW,history=h)
    assert h.summary()[0]['different']==1
    assert not h.summary({'other'})


def test_history_bound():
    h=AuditHistory(limit=1); h.record('a','betmgm',SPORT,True,NOW); h.record('b','betmgm',SPORT,False,NOW)
    assert h.summary()[0]['equal']==0 and h.summary()[0]['different']==1

@pytest.mark.parametrize('league,home,away',[('basketball_nba','Toronto Raptors','Boston Celtics'),('americanfootball_nfl','Buffalo Bills','Miami Dolphins'),('baseball_mlb','Toronto Blue Jays','Boston Red Sox')])
@pytest.mark.parametrize('mk',['h2h','spreads','totals'])
def test_other_league_shape_validation_not_promotion(league,home,away,mk):
    d=fixture(mk); e=d[0]; e.update(sport_key=propline.SPORTS[league],home_team=home,away_team=away)
    if mk!='totals':
        for o,name in zip(e['bookmakers'][0]['markets'][0]['outcomes'],[home,away]): o['name']=name
    rows=propline.parse(d,league,mk,now=NOW)
    qs=[replace(q,event_name=away+' @ '+home,sport=league,outcome=r['outcome']) for q,r in zip(ref(mk),rows)]
    b={'provider':'propline','rows':rows}
    x=review(qs,[b],now=NOW)['leagues'][0]
    assert x['oddsapi_'+mk]==1
    assert not combined_research(qs,[b],now=NOW)['usable_prices_by_source'].get('propline')
