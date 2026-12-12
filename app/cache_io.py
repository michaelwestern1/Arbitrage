"""Atomic local JSON cache writes; deploy persistence requires durable storage."""
import json
import os
from pathlib import Path
import tempfile


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
            temp = f.name
            # Encode each snapshot separately to use the C encoder without
            # materializing the entire multi-provider cache as one giant string.
            if isinstance(data, dict) and isinstance(data.get('batches'), list):
                f.write('{')
                for i, (key, value) in enumerate(data.items()):
                    if i: f.write(',')
                    f.write(json.dumps(key) + ':')
                    if key == 'batches':
                        f.write('[')
                        for j, batch in enumerate(value):
                            if j: f.write(',')
                            f.write(json.dumps(batch, separators=(',', ':'), allow_nan=False))
                        f.write(']')
                    else:
                        f.write(json.dumps(value, separators=(',', ':'), allow_nan=False))
                f.write('}')
            else:
                json.dump(data, f, separators=(',', ':'), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def read_json(path, max_bytes=128 * 1024 * 1024):
    path = Path(path)
    if path.stat().st_size > max_bytes:
        raise ValueError('oversized cache')
    return json.loads(path.read_text(encoding='utf-8'))


class SnapshotWriter:
    """Reuse serialized immutable row lists, while re-encoding mutable summaries.

    Coverage publishes replacement row lists, never edits published rows. Keep
    strong references to prevent identity reuse; bound retained encoded bytes.
    Preserve version 1 disk format and atomic replacement on every fetch.
    """
    def __init__(self, max_bytes=24 * 1024 * 1024):
        self.max_bytes = max_bytes
        self.encoded = {}

    def save(self, path, batches):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        items = list(batches.items())
        self.encoded = {k:v for k,v in self.encoded.items()
                        if k in batches and v[0] is batches[k]['rows']}
        retained = sum(len(v[1]) for v in self.encoded.values())
        temp = None
        def encode(value):
            return json.dumps(value, separators=(',', ':'), allow_nan=False).encode('utf-8')
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=path.parent, delete=False) as f:
                temp = f.name
                f.write(b'{"version":1,"batches":[')
                for i, (key, snapshot) in enumerate(items):
                    if i: f.write(b',')
                    rows = snapshot['rows']
                    previous = self.encoded.get(key)
                    if previous is not None and previous[0] is rows:
                        payload = previous[1]
                    else:
                        payload = encode(rows)
                        if retained + len(payload) <= self.max_bytes:
                            self.encoded[key] = (rows, payload)
                            retained += len(payload)
                    f.write(b'{"key":'); f.write(encode(list(key)))
                    f.write(b',"snapshot":{')
                    for j, (field, value) in enumerate(snapshot.items()):
                        if j: f.write(b',')
                        f.write(encode(field)); f.write(b':')
                        f.write(payload if field == 'rows' else encode(value))
                    f.write(b'}}')
                f.write(b']}')
                f.flush(); os.fsync(f.fileno())
            os.replace(temp, path)
        finally:
            if temp and os.path.exists(temp): os.unlink(temp)
