"""Odds sources: a simulator (demo) and The Odds API (live, credit-guarded)."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from arbcanada.engine import Quote
from arbcanada.oddsapi import OddsAPIClient, parse_events


class CreditsLow(RuntimeError):
    pass


class DemoSource:
    """Fictional books and fair odds with noise; occasionally produces arbs."""
    BOOKS = ["Demo Book 1", "Demo Book 2", "Demo Book 3", "Demo Book 4", "Demo Book 5", "Demo Book 6"]
    GAMES = [("icehockey_nhl", "Maple Leafs", "Bruins", 0.52), ("icehockey_nhl", "Canadiens", "Rangers", 0.45),
             ("basketball_nba", "Raptors", "Celtics", 0.38), ("basketball_nba", "Lakers", "Knicks", 0.50),
             ("americanfootball_nfl", "Bills", "Chiefs", 0.47), ("baseball_mlb", "Blue Jays", "Yankees", 0.49)]

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)
        self.remaining = None

    def fetch(self) -> list[Quote]:
        now, out = datetime.now(timezone.utc), []
        for i, (sport, home, away, p_home) in enumerate(self.GAMES):
            p = min(0.9, max(0.1, p_home + self.rng.uniform(-0.02, 0.02)))
            for book in self.BOOKS:
                margin = self.rng.uniform(1.02, 1.07)
                for name, prob in ((home, p), (away, 1 - p)):
                    odds = 1 / (prob * margin) * self.rng.uniform(0.95, 1.07)
                    out.append(Quote(f"demo{i}", f"{away} @ {home}", sport, "h2h", name,
                                     book, round(max(1.05, odds), 2), now, None, now + timedelta(hours=3 + i)))
        return out


class LiveSource:
    def __init__(self, cfg):
        self.cfg = cfg
        self.client = OddsAPIClient(cfg.api_key)

    @property
    def remaining(self):
        return self.client.remaining

    def credits_per_scan(self) -> int:
        n_markets = len(self.cfg.markets.split(","))
        if self.cfg.bookmakers:
            regions = -(-len(self.cfg.bookmakers.split(",")) // 10)
        else:
            regions = len(self.cfg.regions.split(","))
        return len(self.cfg.sports) * n_markets * regions

    def fetch_selection(self, sports, markets, regions="ca", bookmakers=None):
        # Validate against active catalogue; no arbitrary paths or unsupported markets.
        catalog = self.client.sports()
        available = {x['key'] for x in catalog if x.get('active') and not x.get('has_outrights')}
        if not sports or len(sports) > 100 or not set(sports) <= available | {'upcoming'}:
            raise ValueError('Select active non-outright sports from the catalogue')
        if not markets or not set(markets) <= {'h2h', 'spreads', 'totals'}:
            raise ValueError('Unsupported market')
        n_regions = -(-len(bookmakers.split(',')) // 10) if bookmakers else len(regions.split(','))
        cost = len(sports) * len(markets) * n_regions
        if self.client.remaining is None or self.client.remaining - cost < self.cfg.credit_reserve:
            raise CreditsLow('Insufficient confirmed quota')
        out = []
        for sport in sports:
            if self.client.remaining is None or self.client.remaining - len(markets)*n_regions < self.cfg.credit_reserve:
                raise CreditsLow('Insufficient confirmed quota')
            out += parse_events(self.client.odds(sport, regions, ','.join(markets), bookmakers))
        return out

    def fetch(self) -> list[Quote]:
        return self.fetch_selection(self.cfg.sports, self.cfg.markets.split(','), self.cfg.regions,
                                    self.cfg.bookmakers or None)


class PapiSource:
    def __init__(self, cfg):
        from arbcanada.oddspapi import PapiClient
        self.cfg = cfg
        self.client = PapiClient(cfg.papi_key)

    def credits_per_scan(self):
        return 1 + self.cfg.papi_max_fixtures  # conservative upper bound

    def fetch(self):
        from arbcanada.oddspapi import parse_board, ts, PapiError
        self.client.account()  # free; actual subscription quota, not an assumed plan
        if self.client.remaining - self.credits_per_scan() < self.cfg.credit_reserve:
            raise CreditsLow('OddsPapi request reserve would be exceeded')
        allowed = {x.strip() for x in self.cfg.papi_books.split(',') if x.strip()} or None
        if allowed and self.client.books is not None and not allowed <= self.client.books:
            raise PapiError('Configured bookmaker slugs are not all included in the active subscription')
        now = datetime.now(timezone.utc)
        fixtures = self.client.get('fixtures', tournamentId=234, **{'from': now.isoformat(), 'to': (now + timedelta(days=2)).isoformat()}, statusId=0, hasOdds='true', language='en')
        # Count fixtures conservatively, even if the provider treats this endpoint as free.
        self.client.remaining -= 1
        upcoming = {f['fixtureId']: ts(f.get('startTime')) for f in fixtures if f.get('fixtureId') and f.get('statusId') == 0}
        ids = sorted((k for k,v in upcoming.items() if v and v > now), key=lambda k: upcoming[k])[:self.cfg.papi_max_fixtures]
        out = []
        for fid in ids:
            if self.client.remaining <= self.cfg.credit_reserve:
                break
            board = self.client.get('odds', fixtureId=fid, language='en', verbosity=3, oddsFormat='decimal')
            self.client.remaining -= 1
            if board.get('fixtureId') == fid:
                out.extend(parse_board(board, allowed))
        self.client.account()
        return out
