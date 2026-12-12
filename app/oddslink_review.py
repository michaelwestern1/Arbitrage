"""Stored OddsLink data-quality review. Never produces research candidates."""
from collections import Counter, defaultdict
from datetime import timedelta
from .combined import team, stamp
from .league_reference import NBA, NHL
from .fixture_reference import LEAGUE as NFL
from .oddslink_audit import BOOKS

LEAGUES = {'nba': NBA, 'nhl': NHL, 'nfl': NFL}


def review(report, nfl_reference, league_reference, now):
    """Use existing schedule snapshots only; compare identities, never prices."""
    rows = report.get('price_rows', [])
    grouped = defaultdict(set)
    for r in rows:
        league = LEAGUES.get(r.get('sport'))
        if league and r.get('fixture_id') and r.get('book_key') in BOOKS:
            grouped[r['sport'], r['book_key'], r['fixture_id']].add(
                (team(r.get('home_team', ''), league), team(r.get('away_team', ''), league), stamp(r.get('commence_time'))))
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
            for key, variants in grouped.items():
                if key[:2] != (sport, book):
                    continue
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
    for r in rows:
        key = (r['sport'], r['book_key'], r['fixture_id'])
        c = totals[key[:2]]
        c['stored outcomes'] += 1
        updated = stamp(r.get('last_update'))
        fresh = updated is not None and 0 <= (now-updated).total_seconds() <= max_age
        c['fresh outcomes' if fresh else 'stale / missing / future outcomes'] += 1
        if fresh and checks.get(key) == 'matched':
            c['fresh outcomes on matched fixtures'] += 1
    return {'checked_at': now.isoformat(), 'mode': 'audit only', 'rows': [
        {'sport': sport, 'book': BOOKS[book], 'reference_state': refs[sport][0]['state'],
         'reference_checked_at': refs[sport][0].get('checked_at'), 'counts': dict(counts)}
        for (sport, book), counts in sorted(totals.items())],
        'note': 'Schedule and timestamp review only. No market settlement, province, liquidity or price equivalence confirmed.'}
