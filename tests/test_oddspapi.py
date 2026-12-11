from datetime import datetime, timedelta, timezone
from arbcanada.oddspapi import PapiClient, parse_board


def board():
    now = datetime.now(timezone.utc)
    def book(a,b):
        return {'bookmakerIsActive':True,'suspended':False,'markets':{'151':{'marketActive':True,'outcomes':{str(k):{'players':{'0':{'price':p,'active':True,'changedAt':now.isoformat()}}} for k,p in [(151,a),(152,b)]}}}}
    return {'fixtureId':'id1','statusId':0,'tournamentId':234,'participant1Name':'A','participant2Name':'B','startTime':(now+timedelta(hours=1)).isoformat(),'bookmakerOdds':{'first':book(2.2,1.8),'second':book(1.8,2.2)}}


def test_parse():
    q = parse_board(board())
    assert len(q)==4 and {x.outcome for x in q}=={'A','B'}
    assert len(parse_board(board(),{'first'}))==2


def test_reject_suspended_incomplete_and_regulation():
    b = board()
    b['bookmakerOdds']['first']['suspended']=True
    del b['bookmakerOdds']['second']['markets']['151']['outcomes']['152']
    assert parse_board(b)==[]
    b=board()
    for bk in b['bookmakerOdds'].values():
        bk['markets']['153']=bk['markets'].pop('151')
    assert parse_board(b)==[]


def test_account():
    class R:
        status_code=200
        def json(self):
            return {'current_subscription_id':'a','subscriptions':[{'subscription_id':'a','is_active':True,'request_limit':250,'request_count':9,'bookmakers':{'first':{}}}]}
    class S:
        def get(self,url,params,timeout):
            assert url.endswith('/account') and params['apiKey']=='fake'
            return R()
    c=PapiClient('fake',S()); c.account()
    assert c.remaining==241 and c.books=={'first'}
