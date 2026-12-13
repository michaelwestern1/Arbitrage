from datetime import datetime, timedelta, timezone
from app.stx_review import inspect_stx
from app.coverage import parse_relay
from app.calculation_cache import next_boundary

NOW=datetime(2026,12,12,tzinfo=timezone.utc)

def test_stx_metadata_presence_only():
    data={'data':[{'id':'e','bookmakers':[{'key':'stx_ca','commissionRate':0,'last_read':NOW.isoformat(),'markets':[{'key':'h2h','outcomes':[{'name':'A','price':2,'backPrice':2,'availableLiquidity':5},{'name':'B','price':2,'layPrice':2,'suspended':True,'last_update':(NOW+timedelta(seconds=1)).isoformat()}]}]},{'key':'other','markets':[]}]}]}
    result=inspect_stx(data,NOW)
    assert result['boards']==1 and result['outcomes']==2
    assert result['back_present']==result['lay_present']==result['liquidity_present']==1
    assert result['commission_present']==2 and result['suspended_outcomes']==1
    assert result['timestamp_future']==result['timestamp_not_future']==1
    assert result['field_names']['commission']==['board.commissionrate']
    assert not parse_relay(data)

def test_old_schema_no_exchange_semantics_inferred():
    data={'data':[{'bookmakers':[{'key':'stx_ca','markets':[{'outcomes':[{'price':2,'name':'A','side':'home'}]}]}]}]}
    result=inspect_stx(data,NOW)
    assert result['outcomes']==result['timestamp_missing_or_invalid']==1
    assert not any(result[k+'_present'] for k in ['back','lay','liquidity','commission','direction'])

def test_boundary_dedup_keeps_activation_expiration_and_kickoff():
    max_age=timedelta(minutes=10)
    rows=[{'updated':(NOW-max_age+timedelta(seconds=5)).isoformat(),'commence':(NOW+timedelta(minutes=2)).isoformat()}]*500
    assert next_boundary([], [{'rows':rows}],NOW,max_age)==NOW+timedelta(seconds=5)
    rows.append({'updated':(NOW+timedelta(seconds=2)).isoformat(),'commence':None})
    assert next_boundary([], [{'rows':rows}],NOW,max_age)==NOW+timedelta(seconds=2)
    rows.append({'updated':None,'commence':NOW.isoformat()})
    assert next_boundary([], [{'rows':rows}],NOW,max_age)==NOW
