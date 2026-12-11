"""Check your Odds API key and discover real bookmaker keys.
  python check_live.py            # free: validates key, shows credits, lists in-season sports
  python check_live.py --books    # costs ~1 credit: shows which bookmakers answer for your region/sport
"""
import sys

from app.config import Config
from arbcanada.oddsapi import OddsAPIClient, OddsAPIError


def main():
    cfg = Config(mode="demo")
    if "--oddspapi" in sys.argv or ("--oddsapi" not in sys.argv and cfg.provider == "oddspapi"):
        from arbcanada.oddspapi import PapiClient, PapiError
        if not cfg.papi_key:
            raise SystemExit("Set ODDSPAPI_API_KEY in .env")
        c = PapiClient(cfg.papi_key)
        try:
            c.account()
        except PapiError as e:
            raise SystemExit(str(e))
        print(f"OddsPapi key OK. Requests remaining: {c.remaining} of {c.limit}")
        print("Subscription bookmaker slugs (regional availability unverified):")
        print(", ".join(sorted(c.books)))
        return
    if not cfg.api_key:
        raise SystemExit("No ODDS_API_KEY found. Create a .env file (copy .env.example) with your key.")
    c = OddsAPIClient(cfg.api_key)
    try:
        sports = c.sports()
    except OddsAPIError as e:
        raise SystemExit(f"Key rejected or request failed: {e}")
    print(f"Key OK. Credits remaining: {c.remaining} (used: {c.used})")
    keys = [s["key"] for s in sports if s.get("active")]
    print("In-season sport keys:", ", ".join(keys[:25]) or "none")
    if "--books" in sys.argv:
        sport = cfg.sports[0]
        evs = c.odds(sport, cfg.regions, cfg.markets, cfg.bookmakers or None)
        books = sorted({(b["key"], b["title"]) for e in evs for b in e.get("bookmakers", [])})
        print(f"\nBookmakers returned for sport={sport}, regions={cfg.regions} ({len(evs)} events):")
        for k, t in books:
            print(f"  {k:<24} {t}")
        print(f"\nCredits remaining: {c.remaining}")


if __name__ == "__main__":
    main()
