from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app
from app.directory import book_id, directory
from app.coverage import Coverage


def test_catalogue_before_first_scan():
    books = directory({'oddsapi':True, 'oddsrelay':True}, {})
    by_id = {b['id']:b for b in books}
    assert len(by_id)==len(books)
    assert by_id['neobet']['sources']['oddsrelay']['configured']
    assert not by_id['neobet']['sources']['oddsrelay']['returned']
    assert set(by_id['betmgm']['sources'])=={'oddsapi','oddsrelay'}
    assert 'playalberta' not in by_id
    assert book_id('Neo.bet CA') == 'neobet'
    assert book_id('PROLINE (CA - ON)') == 'proline'


def test_observed_feeds_do_not_promote_other_source():
    books=directory({'oddsapi':True,'oddsrelay':True},{'oddsapi':[('BetMGM (CA - ON)','Ontario-labelled')],'oddsrelay':[('BetMGM CA','Canadian feed; province unverified')]})
    b=next(b for b in books if b['id']=='betmgm')
    assert b['sources']['oddsapi']['returned']
    assert b['sources']['oddsrelay']['region']=='Canadian feed; province unverified'
    assert b['sources']['oddsrelay']['names']==['BetMGM CA']


def test_directory_route_and_combined_batches(tmp_path, monkeypatch):
    monkeypatch.setenv('ODDSRELAY_KEY','fake-private-key')
    def get(self,p,path,params):
        if params.get('quote'): return {'cost':2,'remaining':100}
        return {'data':[{'home_team':'A','away_team':'B','sport_key':params['sports'],'bookmakers':[{'key':'neobet_ca','title':'Neo.bet CA','markets':[{'key':'h2h','outcomes':[{'name':'A','price':2.1}]}]}]}]}
    monkeypatch.setattr(Coverage,'get',get)
    cfg=Config(mode='demo',auto_scan=False,db_path=str(tmp_path/'a.db'))
    with TestClient(create_app(cfg,start_scheduler=False)) as c:
        d=c.get('/api/directory').json()
        assert 'fake-private-key' not in str(d)
        assert any(b['id']=='neobet' for b in d['books'])
        assert c.get('/api/coverage/combined').json()=={'batches':[]}
        for sport in ['ice_hockey','soccer']:
            r=c.post('/api/coverage/fetch',params={'provider':'oddsrelay','sport':sport,'market':'h2h','max_tokens':2})
            assert r.status_code==200
        assert len(c.get('/api/coverage/combined').json()['batches'])==2
        d=c.get('/api/directory').json()
        b=next(b for b in d['books'] if b['id']=='neobet')
        assert b['sources']['oddsrelay']['returned']
        assert all('Neo' not in name for name in c.get('/api/status').json()['book_names'])
