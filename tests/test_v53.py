from datetime import datetime, timedelta, timezone
from app.betinia_audit import BetiniaAudit, SLUG

class Client:
    def __init__(self, key): self.calls=[]; self.remaining=100
    def account(self): pass
    def get(self, path, **kw):
        self.calls.append((path,kw))
        assert kw['bookmakers']==SLUG
        f={'fixtureId':'f','tournamentId':234,'statusId':0,'startTime':(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),'participant1Name':'Home','participant2Name':'Away'}
        if path=='fixtures': return [f,f]
        o={'players':{'0':{'active':True,'price':2.1,'changedAt':datetime.now(timezone.utc).isoformat()}}}
        return {**f,'bookmakerOdds':{SLUG:{'bookmakerIsActive':True,'suspended':False,'markets':{'151':{'marketActive':True,'outcomes':{'151':o,'152':o}}}}}}

def test_audit_is_bounded_and_danish():
    a=BetiniaAudit('test',client_factory=Client)
    r=a.run()
    assert len(r['rows'])==2 and not r['errors']
    assert r['quota_calls_attempted']==2 and r['remaining_estimate']==98
    assert r['region'].startswith('Denmark')
    assert r['fixtures_sampled']==1

def test_reserve():
    class Low(Client):
        def account(self): self.remaining=21
        def get(self,*args,**kwargs): raise AssertionError('No charged request permitted')
    r=BetiniaAudit('test',client_factory=Low).run()
    assert r['errors'] and r['quota_calls_attempted']==0
