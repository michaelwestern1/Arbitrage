import pytest
from test_v29 import fetch


def replace_ref(a, tid):
    a['teams']=[{'$ref':f'http://sports.core.api.espn.pvt/v2/sports/basketball/leagues/nba/seasons/2027/teams/{tid}?lang=en&region=us'}]


def test_observed_single_conflict():
    def change(tid,p):
        if tid=='17':
            p['athletes'][0]['fullName']='Trey Murphy III'
            replace_ref(p['athletes'][0],'3')
    messages=[]
    rows=fetch(change,messages.append)
    assert len(rows)==359
    assert all(r['name']!='Trey Murphy III' for r in rows)
    assert any('Trey Murphy III' in m and '17, 3' in m for m in messages)


def test_conflict_removed_from_both_rosters():
    def change(tid,p):
        if tid=='17': replace_ref(p['athletes'][0],'3')
        if tid=='3': p['athletes'][0]['id']='17000'
    rows=fetch(change)
    assert len(rows)==358
    assert not any(r['id']=='espn:nba:17000' for r in rows)


@pytest.mark.parametrize('ref',['99','3/extra'])
def test_invalid_single_ref_fails(ref):
    def change(tid,p):
        if tid=='17': replace_ref(p['athletes'][0],ref)
    with pytest.raises(ValueError,match='Conflicting athlete team reference'): fetch(change)


def test_wrong_season_fails():
    def change(tid,p):
        if tid=='17':
            replace_ref(p['athletes'][0],'3')
            p['athletes'][0]['teams'][0]['$ref']=p['athletes'][0]['teams'][0]['$ref'].replace('/2027/','/2026/')
    with pytest.raises(ValueError,match='Conflicting athlete team reference'): fetch(change)


def test_coverage_still_required():
    def change(tid,p):
        if tid=='17':
            for a in p['athletes'][:5]: replace_ref(a,'3')
    with pytest.raises(ValueError,match='Implausible roster size|Insufficient roster coverage'): fetch(change)
