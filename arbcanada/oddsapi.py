"""Thin client for The Odds API v4 (https://the-odds-api.com). Free plan = 500 credits/month.

Cost per odds call = number of markets x number of regions (bookmakers filter: every
10 bookmakers counts as one region). /sports is free. Always check `remaining`.
"""
from __future__ import annotations

from datetime import datetime

import requests

from .engine import Quote

BASE = "https://api.the-odds-api.com/v4"


class OddsAPIError(RuntimeError):
    pass


class OddsAPIClient:
    def __init__(self, api_key: str, session: requests.Session | None = None):
        self.key = api_key
        self.http = session or requests.Session()
        self.remaining: int | None = None
        self.used: int | None = None

    def _get(self, path: str, **params):
        params["apiKey"] = self.key
        try:
            r = self.http.get(f"{BASE}{path}", params=params, timeout=15)
        except requests.RequestException:
            raise OddsAPIError("Network request failed") from None
        self.remaining = _int(r.headers.get("x-requests-remaining"), self.remaining)
        self.used = _int(r.headers.get("x-requests-used"), self.used)
        if r.status_code != 200:
            raise OddsAPIError(f"HTTP {r.status_code}: check credentials, quota and request parameters")
        return r.json()

    def sports(self) -> list[dict]:
        """Free endpoint (no credits)."""
        return self._get("/sports")

    def events(self, sport):
        return self._get(f"/sports/{sport}/events", dateFormat="iso")

    def event_markets(self, sport, event_id):
        return self._get(f"/sports/{sport}/events/{event_id}/markets", regions="ca", dateFormat="iso")

    def event_odds(self, sport, event_id, markets):
        return self._get(f"/sports/{sport}/events/{event_id}/odds", regions="ca", markets=','.join(markets), oddsFormat="decimal", dateFormat="iso")

    def odds(self, sport: str, regions: str = "us", markets: str = "h2h",
             bookmakers: str | None = None) -> list[dict]:
        params = dict(markets=markets, oddsFormat="decimal", dateFormat="iso")
        if bookmakers:
            params["bookmakers"] = bookmakers  # overrides regions
        else:
            params["regions"] = regions
        return self._get(f"/sports/{sport}/odds", **params)


def _int(v, default):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def parse_events(events: list[dict]) -> list[Quote]:
    """Flatten Odds API events into Quotes."""
    out: list[Quote] = []
    # Two different bookmaker keys can share a title (e.g. one brand in two regions with different lines).
    # Never merge them: append the key to the label when a title is ambiguous.
    keys_by_title: dict[str, set[str]] = {}
    for ev in events:
        for bk in ev.get("bookmakers", []):
            keys_by_title.setdefault(bk["title"], set()).add(bk["key"])

    def label(bk: dict) -> str:
        return bk["title"] if len(keys_by_title[bk["title"]]) == 1 else f'{bk["title"]} ({bk["key"]})'

    for ev in events:
        name = f'{ev["away_team"]} @ {ev["home_team"]}'
        commence = _ts(ev["commence_time"]) if ev.get("commence_time") else None
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                if mk.get("key") not in {"h2h", "spreads", "totals"}:
                    continue
                outcomes = mk.get("outcomes", [])
                names = {oc.get("name") for oc in outcomes}
                teams = {ev["home_team"], ev["away_team"]}
                if mk["key"] == "totals" and names != {"Over", "Under"}:
                    continue
                if mk["key"] == "spreads" and names != teams:
                    continue
                if mk["key"] == "h2h" and names not in (teams, teams | {"Draw"}):
                    continue
                if mk["key"] == "h2h" and ev["sport_key"].startswith("soccer") and names != teams | {"Draw"}:
                    continue
                updated = _ts(mk.get("last_update") or bk.get("last_update"))
                for oc in outcomes:
                    out.append(Quote(
                        event_id=ev["id"], event_name=name, sport=ev["sport_key"],
                        market=mk["key"], outcome=oc["name"], book=label(bk),
                        odds=float(oc["price"]), updated=updated, point=oc.get("point"),
                        commence=commence,
                    ))
    return out


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))
