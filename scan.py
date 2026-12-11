"""CLI scanner.  Usage:
  export ODDS_API_KEY=...
  python scan.py --sports icehockey_nhl basketball_nba --regions us --min-roi 0.5
  python scan.py --demo          # no API key / no credits needed
"""
import argparse
import os
from datetime import datetime, timedelta, timezone

from arbcanada.engine import Quote, find_arbs
from arbcanada.oddsapi import OddsAPIClient, parse_events


def demo_quotes() -> list[Quote]:
    now = datetime.now(timezone.utc)
    def q(book, outcome, odds):
        return Quote("demo1", "Celtics @ Raptors", "basketball_nba", "h2h", outcome, book, odds, now)
    return [q("BookA", "Toronto Raptors", 2.10), q("BookB", "Toronto Raptors", 1.95),
            q("BookA", "Boston Celtics", 1.80), q("BookB", "Boston Celtics", 2.10)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sports", nargs="+", default=["icehockey_nhl"])
    ap.add_argument("--regions", default="ca")
    ap.add_argument("--bookmakers", default=None, help="comma list; overrides --regions")
    ap.add_argument("--markets", default="h2h")
    ap.add_argument("--stake", type=float, default=100.0)
    ap.add_argument("--min-roi", type=float, default=0.0)
    ap.add_argument("--max-age-min", type=float, default=5.0)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--list-books", action="store_true", help="print bookmaker keys returned for the first sport (costs credits)")
    a = ap.parse_args()

    if a.demo:
        quotes = demo_quotes()
    else:
        key = os.environ.get("ODDS_API_KEY")
        if not key:
            raise SystemExit("Set ODDS_API_KEY (free key at the-odds-api.com) or use --demo")
        client, quotes = OddsAPIClient(key), []
        if a.list_books:
            evs = client.odds(a.sports[0], a.regions, a.markets, a.bookmakers)
            print(sorted({(b["key"], b["title"]) for e in evs for b in e.get("bookmakers", [])}))
            print(f"[credits remaining: {client.remaining}]"); return
        for sport in a.sports:
            quotes += parse_events(client.odds(sport, a.regions, a.markets, a.bookmakers))
        print(f"[credits remaining: {client.remaining}]")

    arbs = find_arbs(quotes, a.stake, a.min_roi, timedelta(minutes=a.max_age_min))
    if not arbs:
        print("No arbitrage opportunities found.")
    for arb in arbs:
        print(f"\n{arb.sport} | {arb.event_name} | {arb.market} | ROI {arb.roi_pct:.2f}% "
              f"(profit ${arb.profit:.2f} on ${arb.total_stake:.0f})")
        for l in arb.legs:
            print(f"   {l.outcome:<24} {l.book:<18} @ {l.odds:<6} stake ${l.stake:.2f}")


if __name__ == "__main__":
    main()
