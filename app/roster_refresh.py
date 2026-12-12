"""Optional, bounded refresh of the approved NFL reference, independent of odds scans."""
import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from .combined import stamp
from .open_roster import fetch, publish_open, season_year
from .roster import Roster, NFLVERSE_ROOT

LOG = logging.getLogger(__name__)
CHECK_SECONDS = 6 * 3600
RETRY_SECONDS = 3600


def recent_snapshot(path, now):
    """Avoid repeated downloads on cold starts with a recently published reference."""
    try:
        payload = json.loads(Path(path).read_text())
        if not isinstance(payload, dict) or payload.get('schema') != 1:
            return False
        rows = payload['players']
        if not rows or any(not Roster.open_record(r) for r in rows):
            return False
        coverage = Roster(rows).coverage(now)
        nfl = next(r for r in coverage['leagues'] if r['league'] == 'americanfootball_nfl')
        if nfl['current_teams'] != 32 or nfl['current_players'] != nfl['players']:
            return False
        observed = {stamp(r.get('source_updated_at')) for r in rows}
        expected = NFLVERSE_ROOT + f'roster_{season_year(now)}.csv'
        return (len(observed) == 1 and None not in observed
                and all(r['source'] == expected for r in rows)
                and timedelta(0) <= now - next(iter(observed)) < timedelta(hours=12))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def download(now):
    with requests.Session() as session:
        session.headers['User-Agent'] = 'ArbCanada open roster refresh/1.0'
        return fetch(session, now)


class RosterRefresh:
    def __init__(self, path, enabled=False, clock=None, fetcher=None):
        self.path = Path(path)
        self.enabled = enabled
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.fetcher = fetcher or download
        self._lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._status = {'enabled': enabled, 'state': 'waiting' if enabled else 'disabled',
                        'last_attempt': None, 'last_success': None, 'next_check': None}

    def _set(self, **values):
        with self._lock:
            self._status.update(values)

    def status(self):
        with self._lock:
            return dict(self._status)

    def check(self, stop):
        if not self.enabled or stop.is_set():
            return CHECK_SECONDS
        if not self._run_lock.acquire(blocking=False):
            return RETRY_SECONDS
        try:
            now = self.clock()
            if recent_snapshot(self.path, now):
                self._set(state='current')
                return CHECK_SECONDS
            self._set(state='refreshing', last_attempt=now.isoformat(), next_check=None)
            try:
                rows = self.fetcher(now)
                if stop.is_set():
                    self._set(state='stopped')
                    return CHECK_SECONDS
                publish_open(self.path, rows)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, requests.RequestException) as exc:
                LOG.warning('Open roster refresh failed (%s); existing reference retained', type(exc).__name__)
                self._set(state='failed; existing reference retained')
                return RETRY_SECONDS
            self._set(state='updated', last_success=self.clock().isoformat())
            return CHECK_SECONDS
        finally:
            self._run_lock.release()

    def run(self, stop):
        while self.enabled and not stop.is_set():
            delay = self.check(stop)
            if stop.is_set():
                break
            self._set(next_check=(self.clock() + timedelta(seconds=delay)).isoformat())
            stop.wait(delay)
        if self.enabled:
            self._set(state='stopped', next_check=None)
