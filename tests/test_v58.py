from datetime import datetime, timedelta, timezone
from app.oddslink_review import review
from app.fixture_reference import FixtureReference
from app.league_reference import LeagueReference, NHL, NHL_URL
from app.oddslink_audit import OddsLinkAudit, BOOKS
from app.combined import combined_research
from app.config import Config
from app.main import create_app
from fastapi.testclient import TestClient


def sample():
    now = datetime.now(timezone.utc)
    start = now + timedelta(hours=3)
    refs = LeagueReference()
    refs.snapshots[NHL] = (now, {'official': ('buffalo sabres','anaheim ducks',start)}, 0, NHL_URL)
    rows = []
    for key, book in BOOKS.items():
        for outcome in ('Buffalo Sabres', 'Anaheim Ducks'):
            rows.append(dict(sport='nhl', book=book, book_key=key, fixture_id='f-'+key,
                home_team='Buffalo Sabres', away_team='Anaheim Ducks', commence_time=start.isoformat(),
                market='h2h', outcome=outcome, point=None, decimal_price=2.0, last_update=now.isoformat()))
    return now, refs, rows


def test_five_books_research_only_and_selection():
    now, refs, rows = sample()
    eligible = []
    review({'price_rows':rows}, FixtureReference(), refs, now, eligible=eligible)
    batch = {'provider':'oddslink','rows':[r for _,r in eligible]}
    assert len(eligible)==10
    assert not combined_research([], [batch], now=now)['candidate_prices']
    result = combined_research([], [batch], now=now, canada_first=True)
    assert result['usable_books']==['888sport','bet365','caesars','hardrockbet','pinnacle']
    assert result['candidate_prices']==10
    assert result['usable_prices_by_source']=={'oddslink':10}
    assert combined_research([], [batch], selected={'pinnacle'}, now=now, canada_first=True)['usable_books']==['pinnacle']
    assert all('settlement unverified' in r['region'] for r in batch['rows'])


def test_gate_rejects_stale_duplicate_incomplete_foreign_and_truncated():
    now, refs, rows = sample()
    eligible=[]
    bad = [dict(rows[0], last_update=(now-timedelta(minutes=11)).isoformat()), rows[1], rows[2], rows[2], rows[3], rows[4], rows[6],rows[7],rows[8],rows[9]]
    report={'price_rows':bad,'rows':[{'sport':'nhl','key':'pinnacle','region_fields':[{'country':'US'}]}]}
    review(report,FixtureReference(),refs,now,eligible=eligible)
    # Only the complete, fresh, non-conflicting market survives.
    assert len(eligible)==2 and len({r['book_key'] for _,r in eligible})==1
    eligible=[]
    review({'price_rows':rows,'price_rows_omitted':1},FixtureReference(),refs,now,eligible=eligible)
    assert eligible==[]
    review({'price_rows':rows},FixtureReference(),LeagueReference(),now,eligible=eligible)
    assert eligible==[]
    review({'price_rows':rows},FixtureReference(),refs,now+timedelta(minutes=11),eligible=eligible)
    assert eligible==[]


def test_api_opt_in_local_research_and_raw_view(tmp_path, monkeypatch):
    now, refs, rows = sample()
    monkeypatch.setenv('ODDSLINK_RESEARCH_ENABLED','1')
    monkeypatch.setenv('ODDSLINK_API_KEY','test_key')
    orig=LeagueReference.__init__
    def init(self,*args,**kwargs):
        orig(self,*args,**kwargs); self.snapshots.update(refs.snapshots)
    monkeypatch.setattr(LeagueReference,'__init__',init)
    calls=[]
    def run(self):
        calls.append(1)
        return {'price_rows':rows,'rows':[], 'max_age_seconds':600}
    monkeypatch.setattr(OddsLinkAudit,'run',run)
    with TestClient(create_app(Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'d.db')),start_scheduler=False)) as c:
        path='/api/research/comparison?detail=false&books=pinnacle'
        assert c.get(path).json()['oddslink_eligible_outcomes']==0
        assert not calls
        assert c.post('/api/oddslink/validation',headers={'X-Arb-Request':'1'}).json()['research_eligible_outcomes']==10
        result=c.get(path).json()
        assert result['usable_prices_by_source']=={'oddslink':2}
        assert result['oddslink_eligible_outcomes']==10
        assert c.get(path).json()['calculation']['cache']=='hit'
        b=c.get('/api/coverage/combined').json()['batches']
        assert sum(len(x['rows']) for x in b if x['provider']=='oddslink')==10
        assert not next(x for x in c.get('/api/directory').json()['books'] if x['id']=='pinnacle')['sources']['oddslink']['audit_only']
        assert len(calls)==1
