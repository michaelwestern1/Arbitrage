import json
import pytest
from app.cache_io import SnapshotWriter


def test_reuses_rows_but_updates_metadata_and_replaces_removed_batches(tmp_path):
    path = tmp_path / 'cache.json'
    writer = SnapshotWriter()
    a = ('oddsrelay','league','h2h')
    b = ('propline','league','h2h')
    rows = [{'odds': 2.1, 'book': 'Montréal'}]
    batches = {a: {'rows': rows, 'summary': {'n':1}}}
    writer.save(path,batches)
    original = writer.encoded[a][1]
    batches[a]['summary']['n'] = 2
    batches[b] = {'rows':[{'odds':2.2}], 'summary': {}}
    writer.save(path,batches)
    assert writer.encoded[a][1] is original
    assert json.loads(path.read_text()) == {'version':1,'batches':[{'key':list(k),'snapshot':v} for k,v in batches.items()]}
    batches[a]['rows'] = [{'odds':3}]
    del batches[b]
    writer.save(path,batches)
    assert writer.encoded[a][1] is not original and b not in writer.encoded
    assert json.loads(path.read_text())['batches'][0]['snapshot']==batches[a]


def test_atomic_failure_and_bounded_memory(tmp_path):
    path=tmp_path/'cache.json'
    writer=SnapshotWriter(max_bytes=1)
    k=('oddsrelay','x','h2h')
    writer.save(path,{k:{'summary':{},'rows':[{'odds':2.1}]}})
    assert not writer.encoded
    before=path.read_bytes()
    with pytest.raises(ValueError):
        writer.save(path,{k:{'summary':{},'rows':[{'odds':float('nan')}]}})
    assert path.read_bytes()==before
    assert list(tmp_path.iterdir())==[path]
