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
