"""Short-lived, bounded cache for computations over published snapshots.

Callers must replace published snapshot lists rather than mutate them in place.
References are retained to prevent object identity reuse. Time-sensitive eligibility
is never extended: any upcoming quote activation, expiration, or event start
invalidates the cached calculation. No network access or persisted prices here.
"""
from collections import OrderedDict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from threading import Lock
from .combined import stamp


def next_boundary(base, batches, now, max_age):
    deadline = now + timedelta(seconds=60)
    def consider(updated, start):
        nonlocal deadline
        for at in (updated, updated + max_age if updated else None, start):
            if at is not None and at.tzinfo is not None and now <= at < deadline:
                # At equality some validation predicates are inclusive. Recompute.
                deadline = at
    # Repeated outcomes share timestamps and kickoffs. Deduplicate the input
    # pairs before boundary arithmetic; no changes to expiry or activation rules.
    base_pairs = set()
    for q in base:
        u = q.updated if q.updated.tzinfo is not None else None
        base_pairs.add((u, q.commence))
    for updated, start in base_pairs:
        consider(updated, start)
    raw_pairs = set()
    for b in batches:
        for r in b.get('rows', []):
            raw_pairs.add((str(r.get('updated')), str(r.get('commence'))))
    for updated, start in raw_pairs:
        consider(stamp(updated), stamp(start))
    return deadline


class CalculationCache:
    def __init__(self, capacity=4):
        self.capacity = capacity
        self.entries = OrderedDict()
        self.lock = Lock()

    def get(self, key, refs, now):
        identity = (key, tuple(id(x) for x in refs))
        with self.lock:
            entry = self.entries.get(identity)
            if entry is None:
                return None
            held, calculated, deadline, result = entry
            if not calculated <= now < deadline or any(a is not b for a,b in zip(held, refs)):
                self.entries.pop(identity, None)
                return None
            self.entries.move_to_end(identity)
        # The stored value is private and never mutated. Copy outside the lock
        # so another request can look up a different key concurrently.
        return deepcopy(result)

    def put(self, key, refs, now, deadline, result):
        if deadline <= now:
            return
        identity = (key, tuple(id(x) for x in refs))
        snapshot = deepcopy(result)
        with self.lock:
            self.entries[identity] = (tuple(refs), now, deadline, snapshot)
            self.entries.move_to_end(identity)
            while len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
