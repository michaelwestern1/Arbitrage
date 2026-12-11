"""OddsPapi v4 adapter. NHL full-game winner only; no cross-provider merging."""
from __future__ import annotations
from datetime import datetime, timezone
import math
import time
import requests
from .engine import Quote

BASE = 'https://api.oddspapi.io/v4'

class PapiError(RuntimeError):
    pass

class PapiClient:
    def __init__(self, key, session=None):
        self.key = key
        self.http = session or requests.Session()
        self.remaining = self.used = self.limit = None
        self.books = None
        self.last = {}

    def get(self, path, **params):
        wait = {'account': 1.1, 'fixtures': 2.1, 'odds': .6}.get(path, 1.1)
        if path in self.last:
            time.sleep(max(0, wait - (time.monotonic() - self.last[path])))
        self.last[path] = time.monotonic()
        try:
            r = self.http.get(f'{BASE}/{path}', params={**params, 'apiKey': self.key}, timeout=30)
            if r.status_code != 200:
                raise PapiError(f'OddsPapi {path}: HTTP {r.status_code} (check key, plan and quota)')
            return r.json()
        except (requests.RequestException, ValueError):
            raise PapiError(f'OddsPapi {path}: network or response error') from None

    def account(self):
        data = self.get('account')
        sub = next((s for s in data.get('subscriptions', []) if s.get('subscription_id') == data.get('current_subscription_id') and s.get('is_active')), None)
        if not sub:
            raise PapiError('No active OddsPapi subscription found')
        self.limit, self.used = int(sub['request_limit']), int(sub['request_count'])
        self.remaining = max(0, self.limit - self.used)
        self.books = set(sub.get('bookmakers', {}))
        return sub


def ts(value):
    try:
        d = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return d if d.tzinfo else None
    except (TypeError, ValueError, AttributeError):
        return None


def parse_board(board, allowed=None):
    """Market 151 / outcomes 151,152: winner including OT and shootout."""
    if board.get('statusId') != 0 or board.get('tournamentId') != 234:
        return []
    start = ts(board.get('startTime'))
    home, away = board.get('participant1Name'), board.get('participant2Name')
    if not start or not home or not away or home == away or not board.get('fixtureId'):
        return []
    out = []
    for slug, book in board.get('bookmakerOdds', {}).items():
        if allowed is not None and slug not in allowed:
            continue
        if book.get('bookmakerIsActive') is not True or book.get('suspended') is not False:
            continue
        market = book.get('markets', {}).get('151', {})
        if market.get('marketActive') is not True:
            continue
        pair = []
        for outcome, name in [('151', home), ('152', away)]:
            p = market.get('outcomes', {}).get(outcome, {}).get('players', {}).get('0', {})
            if p.get('active') is not True or p.get('exchangeMeta') is not None:
                break
            updated = ts(p.get('changedAt'))
            try:
                price = float(p.get('price'))
            except (TypeError, ValueError):
                break
            if not updated or not math.isfinite(price) or price <= 1:
                break
            pair.append(Quote('papi:' + board['fixtureId'], f'{away} @ {home}', 'icehockey_nhl', 'h2h', name, slug, price, updated, None, start))
        if len(pair) == 2:
            out.extend(pair)
    return out
