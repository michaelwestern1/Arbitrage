from datetime import datetime, timedelta, timezone

import pytest

from arbcanada.engine import Quote, arb_roi_pct, find_arbs, market_views, stakes_for
from arbcanada.oddsapi import parse_events

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
FUTURE = NOW + timedelta(hours=5)


def book(name, prices, market="h2h", sport="nba", ev="e1", age_s=10, point=None, commence=FUTURE):
    """One bookmaker quoting ALL outcomes of a market. prices: {outcome: odds} or {(outcome, point): odds}."""
    out = []
    for k, odds in prices.items():
        o, pt = k if isinstance(k, tuple) else (k, point)
        out.append(Quote(ev, "A @ B", sport, market, o, name, odds, NOW - timedelta(seconds=age_s), pt, commence))
    return out


def test_roi_basic():
    assert arb_roi_pct([2.10, 2.10]) == pytest.approx(5.0, abs=1e-6)
    assert arb_roi_pct([1.90, 1.90]) == 0.0


def test_stakes_equalize_payout():
    odds = [2.2, 2.0]
    s = stakes_for(odds, 100)
    assert sum(s) == pytest.approx(100)
    assert s[0] * odds[0] == pytest.approx(s[1] * odds[1])


def test_finds_cross_book_arb():
    qs = book("A", {"x": 2.10, "y": 1.80}) + book("B", {"x": 1.90, "y": 2.10})
    arbs = find_arbs(qs, now=NOW)
    assert len(arbs) == 1 and {l.book for l in arbs[0].legs} == {"A", "B"}
    assert arbs[0].roi_pct == pytest.approx(5.0, abs=0.01)


def test_no_arb_when_efficient():
    assert find_arbs(book("A", {"x": 1.9, "y": 1.9}) + book("B", {"x": 1.9, "y": 1.9}), now=NOW) == []


def test_same_book_both_sides_ignored():
    assert find_arbs(book("A", {"x": 2.2, "y": 2.2}), now=NOW) == []


def test_stale_quotes_ignored():
    qs = book("A", {"x": 2.10, "y": 1.5}, age_s=900) + book("B", {"x": 1.5, "y": 2.10})
    assert find_arbs(qs, now=NOW) == []


def test_started_games_excluded():
    qs = book("A", {"x": 2.10, "y": 1.5}, commence=NOW - timedelta(minutes=10)) + \
         book("B", {"x": 1.5, "y": 2.10}, commence=NOW - timedelta(minutes=10))
    assert find_arbs(qs, now=NOW) == []
    assert len(find_arbs(qs, now=NOW, exclude_started=False)) == 1


def test_two_way_and_three_way_books_never_mixed():
    # B is 3-way (regulation, with draw); A is 2-way (incl. OT). Mixing them would fake an arb.
    qs = book("A", {"home": 2.5, "away": 1.6}, sport="icehockey_nhl") + \
         book("B", {"home": 1.6, "away": 2.5, "draw": 9.0}, sport="icehockey_nhl")
    assert find_arbs(qs, now=NOW) == []


def test_soccer_needs_draw():
    qs = book("A", {"home": 3.0, "away": 3.0}, sport="soccer_epl") + book("B", {"home": 3.0, "away": 3.0}, sport="soccer_epl")
    assert find_arbs(qs, now=NOW) == []


def test_three_way_real_arb():
    qs = book("A", {"home": 3.6, "draw": 3.0, "away": 2.0}, sport="soccer_epl") + \
         book("B", {"home": 2.0, "draw": 3.6, "away": 3.0}, sport="soccer_epl") + \
         book("C", {"home": 3.0, "draw": 2.0, "away": 3.6}, sport="soccer_epl")
    arbs = find_arbs(qs, now=NOW)
    assert len(arbs) == 1 and len(arbs[0].legs) == 3


def test_spreads_pair_opposite_lines():
    qs = book("A", {("Home", -1.5): 2.10, ("Away", 1.5): 1.5}, market="spreads") + \
         book("B", {("Home", -1.5): 1.5, ("Away", 1.5): 2.10}, market="spreads")
    arbs = find_arbs(qs, now=NOW)
    assert len(arbs) == 1 and arbs[0].point == 1.5


def test_spreads_same_sign_not_paired():
    qs = book("A", {("Home", -1.5): 2.2, ("Away", -1.5): 1.5}, market="spreads") + \
         book("B", {("Home", -1.5): 1.5, ("Away", -1.5): 2.2}, market="spreads")
    assert find_arbs(qs, now=NOW) == []


def test_totals_different_lines_not_mixed():
    qs = book("A", {("Over", 5.5): 2.2, ("Under", 5.5): 1.5}, market="totals") + \
         book("B", {("Over", 6.5): 1.5, ("Under", 6.5): 2.2}, market="totals")
    assert find_arbs(qs, now=NOW) == []


def test_min_roi_filter():
    qs = book("A", {"x": 2.02, "y": 1.5}) + book("B", {"x": 1.5, "y": 2.02})
    assert len(find_arbs(qs, now=NOW)) == 1
    assert find_arbs(qs, now=NOW, min_roi_pct=2.0) == []


def test_rounding_uses_worst_case_payout():
    qs = book("A", {"x": 2.03, "y": 1.5}) + book("B", {"x": 1.5, "y": 2.03})
    a = find_arbs(qs, total_stake=33.33, now=NOW)[0]
    assert a.profit == pytest.approx(min(l.stake * l.odds for l in a.legs) - a.total_stake, abs=0.01)


def test_market_views_report_near_misses():
    qs = book("A", {"x": 1.95, "y": 1.80}) + book("B", {"x": 1.80, "y": 1.95})
    v = market_views(qs, now=NOW)
    assert len(v) == 1 and v[0].implied > 1 and v[0].edge_pct < 0


def test_parse_events():
    ev = [{"id": "e1", "sport_key": "nba", "home_team": "B", "away_team": "A", "commence_time": "2026-12-11T20:00:00Z",
           "bookmakers": [{"key": "bk", "title": "Book", "last_update": "2026-12-11T11:59:00Z",
                           "markets": [{"key": "h2h", "outcomes": [{"name": "A", "price": 2.1}, {"name": "B", "price": 1.8}]}]}]}]
    qs = parse_events(ev)
    assert len(qs) == 2 and qs[0].book == "Book" and qs[0].odds == 2.1 and qs[0].commence.hour == 20
