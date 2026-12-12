from datetime import datetime, timezone, timedelta
from app.coverage import Coverage
from app.price_audit import AuditHistory
from app.cache_io import atomic_json


def test_snapshot_restore_without_network(tmp_path, monkeypatch):
    monkeypatch.setenv('PROPLINE_API_KEY','test-key')
    path=tmp_path/'snap.cache.json'
    a=Coverage(path)
    now=datetime.now(timezone.utc)
    row={'book':'theScore Bet','region':'Canadian','updated':(now-timedelta(hours=1)).isoformat(),'commence':(now+timedelta(days=1)).isoformat(),'market':'h2h'}
    a.batches['propline','icehockey_nhl','h2h']={'summary':{'sport':'icehockey_nhl','market':'h2h','fetched_at':now.isoformat()},'rows':[row]}
    a._save_cache()
    assert a.cache_state=='saved'
    b=Coverage(path)
    assert b.cache_state=='restored'
    assert b.batches==a.batches
    assert b.quotas=={}
    assert 'test-key' not in path.read_text()
    monkeypatch.delenv('PROPLINE_API_KEY')
    assert Coverage(path).batches=={}


def test_bad_cache_ignored(tmp_path):
    p=tmp_path/'bad.cache.json'; p.write_text('{invalid')
    a=Coverage(p)
    assert not a.batches and a.cache_state=='invalid; refresh required'


def test_audit_restore_bound_and_dedup(tmp_path):
    p=tmp_path/'audit.cache.json'; now=datetime.now(timezone.utc)
    a=AuditHistory(2,p)
    for i in range(3): a.record(str(i),'betmgm','icehockey_nhl',True,now)
    a.flush()
    b=AuditHistory(2,p)
    assert b.cache_state=='restored'
    b.record('2','betmgm','icehockey_nhl',True,now)
    assert b.summary()[0]['equal']==2 and not b.dirty
    b.record('3','betmgm','icehockey_nhl',False,now)
    b.flush()
    assert AuditHistory(2,p).summary()[0]['different']==1


def test_atomic_write_failure_preserves_old_cache(tmp_path):
    p=tmp_path/'x.cache.json'; atomic_json(p,{'old':1})
    import pytest
    with pytest.raises(ValueError): atomic_json(p,{'bad':float('nan')})
    assert p.read_text()=='{"old":1}'
