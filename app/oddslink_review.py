"""Stored OddsLink data-quality review. Never produces research candidates."""
from collections import Counter, defaultdict
from datetime import timedelta
from functools import lru_cache
import math
import time
from .combined import team, stamp
from .league_reference import NBA, NHL
from .fixture_reference import LEAGUE as NFL
from .oddslink_audit import BOOKS

LEAGUES = {'nba': NBA, 'nhl': NHL, 'nfl': NFL}
MAX_ISSUE_DETAILS = 200


def review(report, nfl_reference, league_reference, now):
    """Use existing schedule snapshots only; compare identities, never prices."""
    started = time.perf_counter()
    # Reuse repeated identities and timestamps only during this review.
    normalize_team = lru_cache(maxsize=4096)(team)
    parse_stamp = lru_cache(maxsize=8192)(stamp)
    rows = report.get('price_rows', [])
    grouped = defaultdict(lambda: defaultdict(set))
    for r in rows:
        league = LEAGUES.get(r.get('sport'))
        if league and r.get('fixture_id') and r.get('book_key') in BOOKS:
            grouped[r['sport'], r['book_key']][(r['sport'], r['book_key'], r['fixture_id'])].add(
                (normalize_team(r.get('home_team', ''), league), normalize_team(r.get('away_team', ''), league), parse_stamp(r.get('commence_time'))))
    refs = {}
    for sport, league in LEAGUES.items():
        if sport == 'nfl':
            snap = nfl_reference.snapshot
            status = nfl_reference._status(snap, now)
            records = snap['records'] if status['state'] == 'current' else {}
        else:
            snap = league_reference.snapshots.get(league)
            status = league_reference.status(league, now, snap)
            records = snap[1] if status['state'] == 'current' else {}
        index = defaultdict(list)
        for rid, (home, away, start) in records.items():
            if start > now:
                index[home, away].append((rid, start))
        refs[sport] = (status, index)
    checks = {}
    for sport in LEAGUES:
        status, index = refs[sport]
        for book in BOOKS:
            matches = {}
            for key, variants in grouped.get((sport, book), {}).items():
                if len(variants) != 1:
                    checks[key] = 'ambiguous'
                    continue
                home, away, start = next(iter(variants))
                if not home or not away or home == away or not start:
                    checks[key] = 'invalid identity'
                elif start <= now:
                    checks[key] = 'started'
                elif status['state'] != 'current':
                    checks[key] = 'reference unavailable'
                else:
                    near = [rid for rid, t in index[home, away] if abs(t-start) <= timedelta(minutes=10)]
                    if len(near) == 1:
                        matches[key] = near[0]
                    else:
                        checks[key] = 'ambiguous' if near else 'unmatched / outside window'
            reverse = Counter(matches.values())
            for key, rid in matches.items():
                checks[key] = 'matched' if reverse[rid] == 1 else 'ambiguous'
    totals = defaultdict(Counter)
    max_age = report.get('max_age_seconds', 600)
    for key, state in checks.items():
        totals[key[:2]]['fixture '+state] += 1
    market_groups = defaultdict(list)
    issue_details = []
    issue_totals = Counter()

    def issue(key, reason, **details):
        issue_totals[reason] += 1
        if len(issue_details) < MAX_ISSUE_DETAILS:
            issue_details.append({'sport': key[0], 'book': BOOKS[key[1]],
                                  'fixture_id': key[2], 'reason': reason, **details})

    for key, state in checks.items():
        if state != 'matched':
            issue(key, 'fixture ' + state)
    market_counts = defaultdict(Counter)
    timestamp_counts = defaultdict(Counter)
    for r in rows:
        key = (r['sport'], r['book_key'], r['fixture_id'])
        c = totals[key[:2]]
        c['stored outcomes'] += 1
        updated = parse_stamp(r.get('last_update'))
        age = (now-updated).total_seconds() if updated is not None else None
        reason = ('missing / invalid' if age is None else 'future' if age < 0 else
                  'stale' if age > max_age else 'fresh')
        timestamp_counts[key[:2]][reason] += 1
        fresh = reason == 'fresh'
        c['fresh outcomes' if fresh else 'stale / missing / future outcomes'] += 1
        if not fresh:
            issue(key, 'timestamp ' + reason, market=r.get('market'), outcome=r.get('outcome'),
                  point=r.get('point'), last_update=r.get('last_update'),
                  age_seconds=round(age, 2) if age is not None else None)
        if not fresh or checks.get(key) != 'matched':
            continue
        c['fresh outcomes on matched fixtures'] += 1
        # Shape-only review. Never establishes settlement or produces candidates.
        mk = r.get('market')
        market = market_counts[key[:2]]
        league = LEAGUES[key[0]]
        home, away, _ = next(iter(grouped[key[:2]][key]))
        name = str(r.get('outcome') or '').strip()
        point = r.get('point')
        price = r.get('decimal_price')
        side, line = None, None
        numeric_point = isinstance(point, (int, float)) and not isinstance(point, bool) and math.isfinite(point)
        if mk in ('h2h', 'spreads'):
            name = normalize_team(name, league)
            side = 'home' if name == home else 'away' if name == away else None
            if mk == 'spreads':
                if numeric_point and side:
                    line = point if side == 'home' else -point
                else:
                    side = None
            elif point is not None:
                side = None
        elif mk == 'totals' and numeric_point and point > 0:
            side = name.lower() if name.lower() in ('over', 'under') else None
            line = point
        if not side or not (isinstance(price, (int, float)) and not isinstance(price, bool) and math.isfinite(price) and price > 1):
            market['unrecognized / invalid outcomes'] += 1
            issue(key, 'unrecognized / invalid outcome', market=mk, outcome=r.get('outcome'), point=point)
            continue
        market_groups[key + (mk, line)].append(side)
    for key, sides in market_groups.items():
        c = market_counts[key[:2]]
        expected = {'over', 'under'} if key[3] == 'totals' else {'home', 'away'}
        c['line groups'] += 1
        if len(sides) != len(set(sides)):
            c['duplicate-side groups'] += 1
            issue(key, 'duplicate-side group', market=key[3], point=key[4],
                  observed_sides=dict(Counter(sides)), expected_sides=sorted(expected))
        elif set(sides) != expected:
            c['incomplete groups'] += 1
            issue(key, 'incomplete group', market=key[3], point=key[4],
                  observed_sides=dict(Counter(sides)), expected_sides=sorted(expected))
        else:
            c['two-sided shape groups'] += 1
    return {'checked_at': now.isoformat(), 'mode': 'audit only', 'rows': [
        {'sport': sport, 'book': BOOKS[book], 'reference_state': refs[sport][0]['state'],
         'reference_checked_at': refs[sport][0].get('checked_at'), 'counts': dict(counts),
         'timestamp_counts': dict(timestamp_counts[sport, book]),
         'market_shape_counts': dict(market_counts[sport, book])}
        for (sport, book), counts in sorted(totals.items())],
        'issue_details': issue_details, 'issue_totals': dict(issue_totals),
        'issue_details_omitted': sum(issue_totals.values()) - len(issue_details),
        'eligibility': {'mode': 'audit only', 'region_verified': False, 'settlement_verified': False,
                        'reason': 'Independent fixture, freshness and shape checks do not establish jurisdiction or settlement.'},
        'elapsed_ms': round((time.perf_counter()-started)*1000, 2),
        'note': 'Schedule, timestamp and market-shape review only. No market settlement, province, liquidity or price equivalence confirmed.'}
