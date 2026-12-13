"""Offline synthetic benchmark; no API requests or live price records."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import platform
import statistics
import sys
import tempfile
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.cache_io import SnapshotWriter, atomic_json
from app.calculation_cache import next_boundary


def workload(n):
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)
    batches = {}
    for j in range(6):
        rows = [{'fixture': f'synthetic-{i//2}', 'source': f'demo-{j}',
                 'outcome': ['A','B'][i % 2], 'odds': 2.0,
                 'updated': (now - timedelta(seconds=i % 60)).isoformat(),
                 'commence': (now + timedelta(minutes=30)).isoformat()}
                for i in range(n*j//6, n*(j+1)//6)]
        batches[('demo', str(j), 'h2h')] = {'rows': rows, 'summary': {'generation': 0}}
    return now, batches


def payload(batches):
    return {'version': 1, 'batches': [{'key': list(k), 'snapshot': v} for k,v in batches.items()]}


def measure(n, rounds):
    now, batches = workload(n)
    elapsed = {'full_serialization_ms': [], 'warm_snapshot_writer_ms': [], 'expiry_boundary_ms': []}
    def timed(name, fn):
        start = perf_counter_ns(); value = fn()
        elapsed[name].append((perf_counter_ns() - start) / 1e6)
        return value
    with tempfile.TemporaryDirectory() as directory:
        plain, warm = Path(directory)/'plain.json', Path(directory)/'warm.json'
        writer = SnapshotWriter()
        writer.save(warm, batches)
        for j in range(rounds):
            for b in batches.values(): b['summary']['generation'] = j+1
            operations = [('full_serialization_ms', lambda: atomic_json(plain, payload(batches))),
                          ('warm_snapshot_writer_ms', lambda: writer.save(warm, batches))]
            if j % 2: operations.reverse()
            for label, fn in operations: timed(label, fn)
            assert json.loads(plain.read_bytes()) == json.loads(warm.read_bytes()) == payload(batches)
            deadline = timed('expiry_boundary_ms', lambda: next_boundary([], batches.values(), now, timedelta(minutes=10)))
            assert deadline == now
        size = warm.stat().st_size
    return {'python': platform.python_version(), 'platform': platform.platform(),
            'records': n, 'rounds': rounds, 'bytes': size,
            'method': 'Warm immutable row serialization vs full atomic JSON write; includes fsync. Synthetic records only.',
            'samples_ms': {k: [round(x, 3) for x in v] for k,v in elapsed.items()},
            'median_ms': {k: round(statistics.median(v), 3) for k,v in elapsed.items()}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records', type=int, default=60000)
    parser.add_argument('--rounds', type=int, default=7)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.records < 6 or args.rounds < 1: parser.error('records >= 6 and rounds >= 1 required')
    result = json.dumps(measure(args.records, args.rounds), indent=2)
    print(result)
    if args.output: args.output.write_text(result+'\n')
