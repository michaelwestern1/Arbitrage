"""Manual coverage inspection only. Never imports prices into the research engine."""
import math
import os
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests

BOOKS = {'bet365': 'Bet365', 'caesars': 'Caesars', '888sport': '888sport',
         'pinnacle': 'Pinnacle', 'hardrock': 'Hard Rock Bet'}
SPORTS = ('nhl', 'nba', 'nfl')
MARKETS = ('h2h', 'spreads', 'totals')
BASE = 'https://oddslink.app/v1'
MAX_AUDIT_ROWS = 30000


def _timestamp(value):
    try:
        if not isinstance(value, str):
            return None
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _dicts(value):
    return (x for x in value if isinstance(x, dict)) if isinstance(value, list) else ()


def _region_fields(book):
    # Explicit bookmaker metadata is only evidence, never a regional certification.
    return {k: str(book[k])[:100] for k in ('region', 'country', 'country_code', 'province', 'jurisdiction', 'state')
            if isinstance(book.get(k), str)}


def _short_text(value):
    return value.strip()[:200] if isinstance(value, str) else ''


def summarize(sport, data, now, max_age=600, price_rows=None):
    if not isinstance(data, list):
        raise ValueError('Expected fixture array')
    result = []
    for key, name in BOOKS.items():
        row = dict(sport=sport, book=name, key=key, fixtures=0, markets={m: 0 for m in MARKETS},
                   outcomes=0, invalid_outcomes=0, timestamped_markets=0, fresh_markets=0,
                   missing_or_invalid_timestamps=0, stale_or_future_markets=0,
                   region_fields=[], link_hosts=[], region_status='Unverified; audit only')
        seen, regions, hosts = set(), set(), set()
        for fixture in _dicts(data):
            starts = _timestamp(fixture.get('commence_time'))
            if not starts or starts <= now or fixture.get('is_live') is True:
                continue
            for book in _dicts(fixture.get('bookmakers')):
                if book.get('key') != key:
                    continue
                valid_market = False
                for market in _dicts(book.get('markets')):
                    mk = market.get('key')
                    if mk not in MARKETS or market.get('period') not in (None, '', 'full'):
                        continue
                    outcomes = list(_dicts(market.get('outcomes')))
                    if not outcomes:
                        continue
                    valid_market = True
                    row['markets'][mk] += 1
                    # Parse and serialize each market timestamp once, not once per outcome.
                    updated = _timestamp(market.get('last_update'))
                    updated_text = updated.isoformat() if updated else None
                    starts_text = starts.isoformat()
                    captured_text = now.isoformat()
                    # The documented decimal format is used solely for shape checks.
                    for out in outcomes:
                        price = out.get('price')
                        point = out.get('point')
                        valid = (isinstance(price, (float, int)) and not isinstance(price, bool)
                                 and math.isfinite(price) and price > 1 and isinstance(out.get('name'), str)
                                 and bool(out['name'].strip()))
                        if mk != 'h2h':
                            valid = valid and isinstance(point, (float, int)) and not isinstance(point, bool) and math.isfinite(point)
                        row['outcomes' if valid else 'invalid_outcomes'] += 1
                        if valid and price_rows is not None and len(price_rows) < MAX_AUDIT_ROWS:
                            price_rows.append({
                                'sport': sport, 'book': name, 'book_key': key,
                                'fixture_id': _short_text(fixture.get('id')),
                                'home_team': _short_text(fixture.get('home_team')),
                                'away_team': _short_text(fixture.get('away_team')),
                                'commence_time': starts_text, 'market': mk,
                                'outcome': _short_text(out['name']),
                                'point': point if mk != 'h2h' else None,
                                'decimal_price': price,
                                'last_update': updated_text,
                                'captured_at': captured_text,
                                'region_status': 'Unverified; audit only',
                            })
                    if updated is None:
                        row['missing_or_invalid_timestamps'] += 1
                    else:
                        row['timestamped_markets'] += 1
                        seconds = (now - updated).total_seconds()
                        row['fresh_markets' if 0 <= seconds <= max_age else 'stale_or_future_markets'] += 1
                if valid_market:
                    fid = fixture.get('id')
                    if isinstance(fid, str) and fid:
                        seen.add(fid)
                    fields = _region_fields(book)
                    if fields:
                        regions.add(tuple(sorted(fields.items())))
                    link = book.get('link')
                    if isinstance(link, str):
                        try:
                            host = urlsplit(link).hostname
                            if host:
                                hosts.add(host[:150])
                        except ValueError:
                            pass
        row['fixtures'] = len(seen)
        row['region_fields'] = [dict(x) for x in sorted(regions)[:20]]
        row['link_hosts'] = sorted(hosts)[:20]
        result.append(row)
    return result


class OddsLinkAudit:
    def __init__(self, max_age=600):
        self.key = os.environ.get('ODDSLINK_API_KEY', '').strip()
        self.max_age = max_age
        self.lock = threading.Lock()
        self.last = None
        self.last_request = None
        self.next_run = 0.0

    def status(self):
        return {'configured': bool(self.key), 'running': self.lock.locked(), 'report': self.last}

    def get(self, path, params=None):
        if self.last_request is not None:
            time.sleep(max(0, 1.1 - (time.monotonic() - self.last_request)))
        self.last_request = time.monotonic()
        start = time.perf_counter()
        try:
            r = requests.get(BASE + path, params=params, headers={'X-API-Key': self.key, 'Accept': 'application/json'},
                             timeout=(5, 15), allow_redirects=False)
        except requests.RequestException:
            return None, {'error': 'Network request failed or timed out', 'ms': round((time.perf_counter()-start)*1000)}
        meta = {'http_status': r.status_code, 'ms': round((time.perf_counter()-start)*1000)}
        for header, key in [('x-requests-remaining','remaining'), ('x-requests-used','used'), ('x-requests-last','cost')]:
            try:
                v = int(r.headers.get(header, ''))
                if v >= 0: meta[key] = v
            except (ValueError, TypeError):
                pass
        if r.status_code != 200:
            meta['error'] = 'Provider returned HTTP ' + str(r.status_code)
            return None, meta
        try:
            return r.json(), meta
        except ValueError:
            meta['error'] = 'Invalid JSON response'
            return None, meta

    def run(self):
        report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'mode': 'audit only',
                  'account': {}, 'requests': [], 'rows': [], 'not_listed': ['ToonieBet'], 'errors': [],
                  'price_rows': [], 'price_rows_omitted': 0, 'max_age_seconds': self.max_age}
        data, meta = self.get('/account/usage')
        report['requests'].append({'operation': 'account usage', **meta})
        if not isinstance(data, dict):
            report['errors'].append('Account check failed; no fixture requests attempted.')
            return report
        for k in ('requests_allowance','requests_used_this_period','speed_limit_per_second'):
            v = data.get(k)
            if isinstance(v, int) and not isinstance(v, bool) and v >= 0: report['account'][k] = v
        if data.get('plan') in ('free','starter','growth','scale','business','enterprise'):
            report['account']['plan'] = data['plan']
        if _timestamp(data.get('period_resets_at')):
            report['account']['period_resets_at'] = data['period_resets_at']
        remaining = meta.get('remaining')
        if remaining is None and all(k in report['account'] for k in ('requests_allowance','requests_used_this_period')):
            remaining = max(0, report['account']['requests_allowance'] - report['account']['requests_used_this_period'])
        if remaining is None or remaining < len(SPORTS):
            report['errors'].append('At least three confirmed remaining requests are required; no fixture requests attempted.')
            return report
        for sport in SPORTS:
            data, meta = self.get('/sports/'+sport+'/odds', {'bookmakers': ','.join(BOOKS), 'markets': ','.join(MARKETS), 'oddsFormat': 'decimal', 'dateFormat': 'iso'})
            report['requests'].append({'operation': sport, **meta})
            remaining = meta.get('remaining', max(0, remaining-1))
            report['account']['remaining_after'] = remaining
            if data is None:
                report['errors'].append(sport.upper() + ': request failed; stopped without retry.')
                break
            try:
                report['rows'].extend(summarize(sport, data, datetime.now(timezone.utc), self.max_age, report['price_rows']))
                report['price_rows_omitted'] = sum(r['outcomes'] for r in report['rows']) - len(report['price_rows'])
            except (ValueError, OverflowError):
                report['errors'].append(sport.upper() + ': invalid response shape; stopped.')
                break
            if remaining <= 0:
                break
        return report
