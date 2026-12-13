"""FastAPI backend. Run:  python -m uvicorn app.main:app --reload   (demo mode unless .env says live)."""
from __future__ import annotations

import base64
import binascii
import secrets
import json
import threading
from time import perf_counter, monotonic
from contextlib import asynccontextmanager
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Query, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from arbcanada.engine import Arb, MarketView, Quote, find_arbs, market_views

from .config import Config
from .betinia_audit import BetiniaAudit
from .oddslink_audit import OddsLinkAudit, BOOKS as ODDSLINK_BOOKS
from .oddslink_review import review as review_oddslink
from .sources import CreditsLow, DemoSource, LiveSource, PapiSource
from .store import Store
from .cache_io import atomic_json
from .regions import classify_book
from .coverage import Coverage, CoverageError
from .directory import directory
from .combined import combined_research
from .calculation_cache import CalculationCache, next_boundary
from .price_audit import audit as propline_price_audit, AuditHistory
from .advanced import analyze, market_kind, stamp
from .relay_advanced import analyze_relay
from .roster import Roster, OPEN_PATH
from .roster_refresh import RosterRefresh
from .fixture_reference import FixtureReference
from .league_reference import LeagueReference, NBA, NHL
import os
from .relay_markets import kind
import re
from typing import Optional
from pydantic import BaseModel, Field


def _iso(d):
    return d.isoformat() if d else None


def arb_to_dict(a: Arb) -> dict:
    d = asdict(a)
    d["oldest_quote"], d["commence"] = _iso(a.oldest_quote), _iso(a.commence)
    for l in d["legs"]:
        l["updated"] = l["updated"].isoformat()
    return d


def view_to_dict(v: MarketView) -> dict:
    p0 = v.picks[0]
    return {"event_name": p0.event_name, "sport": p0.sport, "market": p0.market, "commence": _iso(p0.commence),
            "point": abs(p0.point or 0) if p0.market == "spreads" else p0.point,
            "implied_pct": round(v.implied * 100, 2), "edge_pct": round(v.edge_pct, 2),
            "legs": [{"outcome": p.outcome, "point": p.point, "book": p.book, "odds": p.odds, "updated": _iso(p.updated)} for p in v.picks]}


def current_result_rows(rows, now, max_age):
    """Exclude expired presentation records at response time, without altering cached metrics."""
    out = []
    for row in rows:
        start = stamp(row.get('commence'))
        legs = row.get('legs') or []
        if start is None or start <= now or not legs:
            continue
        updates = [stamp(leg.get('updated')) for leg in legs]
        if all(u is not None and timedelta(0) <= now-u <= max_age for u in updates):
            out.append(row)
    return out


def quote_to_json(q: Quote) -> dict:
    return {**asdict(q), "updated": q.updated.isoformat(), "commence": _iso(q.commence)}


def quote_from_json(r: dict) -> Quote:
    return Quote(**{**r, "updated": datetime.fromisoformat(r["updated"]),
                    "commence": datetime.fromisoformat(r["commence"]) if r.get("commence") else None})


class ScanSelection(BaseModel):
    sports: list[str] = Field(min_length=1, max_length=100)
    markets: list[str] = Field(min_length=1, max_length=3)


def selection_values(selection):
    sports = list(dict.fromkeys(selection.sports))
    markets = list(dict.fromkeys(selection.markets))
    if not set(markets) <= {'h2h', 'spreads', 'totals'}:
        raise HTTPException(400, 'Unsupported market selection')
    if 'upcoming' in sports and len(sports) != 1:
        raise HTTPException(400, 'Upcoming must be selected by itself')
    return sports, markets


class Scanner:
    def __init__(self, cfg: Config, source=None, store: Store | None = None):
        self.cfg = cfg
        self.source = source or (DemoSource() if cfg.mode == "demo" else (PapiSource(cfg) if cfg.provider == "oddspapi" else LiveSource(cfg)))
        Path(cfg.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.store = store or Store(cfg.db_path)
        self.quotes: list[Quote] = []
        self.views: list[MarketView] = []
        self.seen: set = set()
        self.lock = threading.Lock()
        self.last_scan: str | None = None
        self.fetched_at: datetime | None = None
        self.cache = Path(cfg.db_path + (".oddspapi" if cfg.provider == "oddspapi" else "") + ".cache.json")
        self.error: str | None = None
        self.scans = 0
        self.quota_at = None
        self.last_selection = None

    @property
    def max_age(self) -> timedelta:
        return timedelta(seconds=self.cfg.max_age_seconds)

    # ---- lifecycle
    def startup(self):
        """Live mode: reuse a recent cached fetch so server restarts don't burn API credits."""
        if self.cfg.mode == "live" and self._load_cache():
            self._refresh_views()
            return
        self.scan_once()

    def _save_cache(self):
        atomic_json(self.cache,{"fetched_at": self.last_scan, "provider": self.cfg.provider, "config": self._cache_config(),
                                          "quotes": [quote_to_json(q) for q in self.quotes], "quota": self._quota_snapshot(), "last_selection": self.last_selection})

    def _cache_config(self):
        return [self.cfg.provider, self.cfg.sports, self.cfg.markets, self.cfg.regions, self.cfg.bookmakers, self.cfg.papi_books, self.cfg.papi_max_fixtures]

    def _load_cache(self) -> bool:
        try:
            d = json.loads(self.cache.read_text())
            if d.get("config") != self._cache_config():
                return False
            fetched = datetime.fromisoformat(d["fetched_at"])
            if (datetime.now(timezone.utc) - fetched).total_seconds() >= self.cfg.poll_seconds:
                return False
            self.quotes = [quote_from_json(r) for r in d["quotes"]]
            self.fetched_at, self.last_scan = fetched, d["fetched_at"]
            self.last_selection = d.get("last_selection")
            quota = d.get("quota", {})
            if hasattr(self.source, "client") and quota:
                c = self.source.client
                c.remaining, c.used = quota.get("remaining"), quota.get("used")
                if hasattr(c, "limit"):
                    c.limit = quota.get("limit")
                self.quota_at = quota.get("at")
            return True
        except Exception:
            return False

    def _refresh_views(self):
        self.views = market_views(self.quotes, self.max_age)

    def _quota_snapshot(self):
        c = getattr(self.source, "client", None)
        if c is None:
            return {}
        return {"remaining": c.remaining, "used": c.used, "limit": getattr(c, "limit", 500), "at": self.quota_at}

    def scan_once(self, selection=None):
        if not self.lock.acquire(blocking=False):
            return
        try:
            try:
                if selection is not None:
                    sports, markets = selection
                    quotes = self.source.fetch_selection(sports, markets, 'ca')
                else:
                    quotes = self.source.fetch()
                self.quota_at = datetime.now(timezone.utc).isoformat()
                self.error = None
            except CreditsLow as e:
                self.error = "Paused to protect API credits: reserve would be exceeded."
                self.quota_at = datetime.now(timezone.utc).isoformat()
                return
            except Exception as e:  # network / API errors must not kill the scheduler
                self.error = f"Fetch failed ({type(e).__name__}). Check credentials, quota and network."
                self.quota_at = datetime.now(timezone.utc).isoformat()
                return
            self.last_selection = {"sports": selection[0], "markets": selection[1]} if selection else None
            self.quotes, self.scans = quotes, self.scans + 1
            self.fetched_at = datetime.now(timezone.utc)
            self.last_scan = self.fetched_at.isoformat()
            if self.cfg.mode == "live":
                try: self._save_cache()
                except (OSError, ValueError, TypeError): self.error = "Snapshot cache write failed; data retained in memory."
            self._refresh_views()
            current = set()
            for a in self.arbs(100.0, 0.0):
                sig = (a.event_id, a.market, a.point, tuple((l.book, l.odds) for l in a.legs))
                current.add(sig)
                if sig not in self.seen:  # log each distinct opportunity once
                    self.store.add(self.last_scan, arb_to_dict(a))
            self.seen = current
        finally:
            self.lock.release()

    # ---- queries
    def _only(self, books: set[str] | None) -> list[Quote]:
        return self.quotes if books is None else [q for q in self.quotes if q.book in books]

    def closest(self, limit: int, books: set[str] | None = None) -> list[MarketView]:
        views = market_views(self._only(books), self.max_age)
        return views[:limit]

    def arbs(self, stake: float, min_roi: float | None = None, books: set[str] | None = None) -> list[Arb]:
        return find_arbs(self._only(books), stake, self.cfg.min_roi if min_roi is None else min_roi,
                         self.max_age)

    def odds_table(self, books: set[str] | None = None) -> list[dict]:
        """Every fetched price, grouped per event/market: one row per bookmaker."""
        ev: dict[tuple, dict] = {}
        for q in self._only(books):
            e = ev.setdefault((q.event_id, q.market), {
                "event_name": q.event_name, "sport": q.sport, "market": q.market,
                "commence": _iso(q.commence), "rows": {}})
            label = q.outcome + (f" {q.point:+g}" if q.point is not None else "")
            e["rows"].setdefault(q.book, {})[label] = {"odds": q.odds, "updated": q.updated.isoformat()}
        out = []
        now = datetime.now(timezone.utc)
        for e in ev.values():
            cols = sorted({l for r in e["rows"].values() for l in r})
            fresh = {c: [b for b in e["rows"] if c in e["rows"][b] and
                     timedelta(0) <= now - datetime.fromisoformat(e["rows"][b][c]["updated"]) <= self.max_age] for c in cols}
            best = {c: max(fresh[c], key=lambda b: e["rows"][b][c]["odds"]) for c in cols if fresh[c]}
            started = bool(e["commence"] and datetime.fromisoformat(e["commence"]) <= datetime.now(timezone.utc))
            out.append({**{k: e[k] for k in ("event_name", "sport", "market", "commence")}, "started": started,
                        "columns": cols, "best": {} if started else best,
                        "rows": [{"book": b, "odds": {c: r[c]["odds"] for c in r}, "updated": {c: r[c]["updated"] for c in r}, "stale": {c: b not in fresh[c] or started for c in r}} for b, r in sorted(e["rows"].items())]})
        return sorted(out, key=lambda x: (x["commence"] or "", x["event_name"]))

    def status(self) -> dict:
        events = {(q.event_id) for q in self.quotes}
        started = {q.event_id for q in self.quotes if q.commence and q.commence <= datetime.now(timezone.utc)}
        self._refresh_views()
        s = {"provider": self.cfg.provider, "quota_limit": None, "mode": self.cfg.mode, "last_scan": self.last_scan, "scans": self.scans, "error": self.error,
             "poll_seconds": self.cfg.poll_seconds, "auto_scan": self.cfg.auto_scan, "max_age_seconds": self.cfg.max_age_seconds, "credit_reserve": self.cfg.credit_reserve, "configured_sports": self.cfg.sports, "configured_markets": self.cfg.markets,
             "last_selection": self.last_selection, "books": len({q.book for q in self.quotes}), "book_names": sorted({q.book for q in self.quotes}),
             "book_regions": [classify_book(b, self.cfg.provider) for b in sorted({q.book for q in self.quotes})],
             "events": len(events), "started_skipped": len(started), "quotes": len(self.quotes),
             "markets_checked": len(self.views),
             "closest_implied_pct": round(self.views[0].implied * 100, 2) if self.views else None,
             "credits_remaining": None, "credits_used": None, "est_credits_per_month": None, "quota_checked_at": self.quota_at, "busy": self.lock.locked()}
        if isinstance(self.source, (LiveSource, PapiSource)):
            c = self.source.client
            s["credits_remaining"], s["credits_used"] = c.remaining, c.used
            s["quota_limit"] = getattr(c, "limit", 500)
            s["est_credits_per_month"] = int(self.source.credits_per_scan() * 30 * 86400 / max(self.cfg.poll_seconds, 1))
        return s


def create_app(cfg: Optional[Config] = None, source=None, start_scheduler: bool = True,
               provider_sources=None) -> FastAPI:
    cfg = cfg or Config()
    scanners = {}
    if cfg.mode == "demo" or source is not None:
        scanners[cfg.provider] = Scanner(cfg, source)
    else:
        # A configured key enables its provider. Never join quotes across providers.
        for name, key, seconds in (("oddsapi", cfg.api_key, cfg.oddsapi_poll_seconds),
                                   ("oddspapi", cfg.papi_key, cfg.papi_poll_seconds)):
            if not key or key.startswith("paste_"):
                continue
            pc = replace(cfg, provider=name, poll_seconds=seconds,
                         db_path=cfg.db_path + "." + name + ".db")
            if name == "oddspapi":
                pc.sports, pc.markets = ["icehockey_nhl"], "h2h"
            scanners[name] = Scanner(pc, (provider_sources or {}).get(name))
    if not scanners:
        raise SystemExit("Live mode needs at least one valid API key in .env")
    default = "oddsapi" if "oddsapi" in scanners else next(iter(scanners))
    scanner = scanners[default]
    stop = threading.Event()
    workers = []
    roster_path = os.environ.get("ARB_ROSTER_PATH") or OPEN_PATH
    roster_refresh = RosterRefresh(roster_path, enabled=(cfg.mode == "live" and source is None
        and provider_sources is None and start_scheduler and os.environ.get("ARB_ROSTER_AUTO_REFRESH") == "1"))

    fixture_reference = FixtureReference(os.environ.get("ARB_NFL_SCHEDULE_CACHE") or cfg.db_path + ".nfl.cache.json")

    league_auto = (cfg.mode == "live" and source is None and provider_sources is None and start_scheduler
                   and os.environ.get("ARB_LEAGUE_SCHEDULE_AUTO_REFRESH", "1") == "1")
    league_reference = LeagueReference(os.environ.get("ARB_LEAGUE_SCHEDULE_CACHE") or cfg.db_path + ".league.cache", auto_enabled=league_auto)

    def roster_coverage(roster=None):
        roster = roster if roster is not None else Roster.load_open(roster_path)
        return {**roster.coverage(datetime.now(timezone.utc)), "refresh": roster_refresh.status()}

    def loop(sc):
        sc.startup()
        while not stop.wait(sc.cfg.poll_seconds):
            sc.scan_once()

    @asynccontextmanager
    async def lifespan(_):
        stop.clear()
        if not cfg.auto_scan and cfg.mode == "live":
            for sc in scanners.values():
                sc._load_cache()
        elif start_scheduler:
            for sc in scanners.values():
                worker = threading.Thread(target=loop, args=(sc,), daemon=True)
                workers.append(worker)
                worker.start()
        else:
            for sc in scanners.values():
                sc.startup()
        if roster_refresh.enabled:
            refresh_worker = threading.Thread(target=roster_refresh.run, args=(stop,), daemon=True)
            refresh_worker.start()
        if (cfg.mode == 'live' and source is None and provider_sources is None and start_scheduler
                and (os.environ.get('PROPLINE_API_KEY') or (oddslink_research and oddslink.key)) and os.environ.get('ARB_NFL_SCHEDULE_AUTO_REFRESH','1')=='1'):
            def nfl_loop():
                while not stop.is_set():
                    fixture_reference.refresh_if_needed()
                    if stop.wait(1800): break
            threading.Thread(target=nfl_loop,daemon=True).start()
        if league_auto:
            for league in (NBA,NHL):
                threading.Thread(target=league_reference.run,args=(league,stop),daemon=True).start()
        try:
            yield
        finally:
            stop.set()

    app = FastAPI(title="ArbCanada V62", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.url.path == "/healthz" and request.method == "GET":
            return PlainTextResponse("ok")
        if cfg.auth_password:
            header = request.headers.get("authorization", "")
            valid = False
            try:
                scheme, payload = header.split(" ", 1)
                user, password = base64.b64decode(payload, validate=True).decode("utf-8").split(":", 1)
                valid = (scheme.lower() == "basic" and
                         secrets.compare_digest(user.encode(), cfg.auth_user.encode()) and
                         secrets.compare_digest(password.encode(), cfg.auth_password.encode()))
            except (ValueError, UnicodeError, binascii.Error):
                pass
            if not valid:
                return PlainTextResponse("Authentication required", 401, headers={"WWW-Authenticate": 'Basic realm="ArbCanada", charset="UTF-8"', "Cache-Control": "no-store"})
            if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Arb-Request") != "1":
                return PlainTextResponse("Missing same-origin request header", 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/healthz")
    def health():
        return PlainTextResponse("ok")

    app.state.scanner = scanner
    app.state.scanners = scanners

    def pick(provider):
        name = provider or default
        if name not in scanners:
            raise HTTPException(404, "Provider not configured")
        return scanners[name]

    def parse_books(books):
        return None if books is None else {b for b in books.split("|") if b}

    oddslink = OddsLinkAudit(cfg.max_age_seconds)
    # Explicit user-requested inclusion in live mode. Can be disabled without fetching.
    oddslink_research = os.environ.get("ODDSLINK_RESEARCH_ENABLED", "1" if cfg.mode == "live" else "0") == "1"

    def oddslink_report_with_review(report):
        if report is None:
            return None
        eligible = [] if oddslink_research else None
        review = review_oddslink(report, fixture_reference, league_reference, datetime.now(timezone.utc), eligible=eligible)
        if oddslink_research:
            review['mode'] = 'conditional research review'
            review['eligibility'] = {**review['eligibility'], 'mode':'conditional research',
                'regional_evidence':'User-reported Ontario sample matches',
                'reason':'Independent fixture, freshness and shape checks do not establish provider-certified jurisdiction or settlement.'}
        return {**report, 'mode':'conditional research' if oddslink_research else report.get('mode','audit only'),
                'fixture_review': review, 'research_enabled': oddslink_research,
                'research_eligible_outcomes': len(eligible or [])}

    @app.get('/api/oddslink/validation')
    def oddslink_status():
        status = oddslink.status()
        return {**status, 'report': oddslink_report_with_review(status['report'])}

    @app.get('/api/oddslink/summary')
    def oddslink_summary():
        report = oddslink.last or {}
        return {'configured': bool(oddslink.key), 'running': oddslink.lock.locked(),
                'checked_at': report.get('checked_at'), 'account': report.get('account', {}),
                'rows': report.get('rows', []), 'errors': report.get('errors', []),
                'stored_records': len(report.get('price_rows', [])), 'research_enabled': oddslink_research}

    @app.post('/api/oddslink/validation')
    def oddslink_validate(request: Request, summary_only: bool = False):
        if request.headers.get('X-Arb-Request') != '1':
            raise HTTPException(403, 'Missing same-origin request header')
        if not oddslink.key:
            raise HTTPException(400, 'ODDSLINK_API_KEY is not configured')
        if not oddslink.lock.acquire(blocking=False):
            raise HTTPException(409, 'Validation already running')
        try:
            if monotonic() < oddslink.next_run:
                raise HTTPException(429, 'Wait at least 60 seconds between validation runs')
            oddslink.next_run = monotonic() + 60
            oddslink.last = oddslink.run()
            return oddslink_summary() if summary_only else oddslink_report_with_review(oddslink.last)
        finally:
            oddslink.lock.release()

    betinia = BetiniaAudit(os.environ.get('ODDSPAPI_AUDIT_API_KEY', ''), cfg.credit_reserve, cfg.max_age_seconds)

    @app.get('/api/betinia/audit')
    def betinia_status():
        return betinia.status()

    @app.post('/api/betinia/audit')
    def betinia_run(request: Request):
        if request.headers.get('X-Arb-Request') != '1':
            raise HTTPException(403, 'Missing same-origin request header')
        if not betinia.key:
            raise HTTPException(400, 'ODDSPAPI_AUDIT_API_KEY is not configured')
        if not betinia.lock.acquire(blocking=False):
            raise HTTPException(409, 'Audit already running')
        try:
            if monotonic() < betinia.next_run:
                raise HTTPException(429, 'Wait 60 seconds between audits')
            betinia.next_run = monotonic() + 60
            betinia.last = betinia.run()
            return betinia.last
        finally:
            betinia.lock.release()

    @app.get("/api/settings")
    def settings():
        return {"protected": bool(cfg.auth_password), "auto_scan": cfg.auto_scan,
                "max_age_seconds": cfg.max_age_seconds, "credit_reserve": cfg.credit_reserve,
                "providers": [{"name": sc.cfg.provider, "poll_seconds": sc.cfg.poll_seconds,
                               "sports": sc.cfg.sports, "markets": sc.cfg.markets} for sc in scanners.values()]}

    @app.get("/api/providers")
    def providers():
        return {"default": default, "providers": [sc.status() for sc in scanners.values()]}

    @app.get("/api/arbs")
    def arbs(stake: float = Query(100, gt=0, le=1_000_000), min_roi: float = Query(0.0, ge=0),
             books: Optional[str] = None, provider: Optional[str] = None):
        sc = pick(provider)
        rows = [arb_to_dict(a) for a in sc.arbs(stake, min_roi, parse_books(books))]
        return current_result_rows(rows, datetime.now(timezone.utc), sc.max_age)

    @app.get("/api/closest")
    def closest(limit: int = Query(25, ge=1, le=200), books: Optional[str] = None, provider: Optional[str] = None):
        sc = pick(provider)
        rows = [view_to_dict(v) for v in sc.closest(limit, parse_books(books))]
        return current_result_rows(rows, datetime.now(timezone.utc), sc.max_age)

    @app.get("/api/odds")
    def odds(books: Optional[str] = None, provider: Optional[str] = None):
        return pick(provider).odds_table(parse_books(books))

    @app.get("/api/status")
    def status(provider: Optional[str] = None):
        return pick(provider).status()

    @app.post("/api/scan")
    def scan(provider: Optional[str] = None):
        sc = pick(provider)
        sc.scan_once()
        return sc.status()

    @app.get('/api/sports')
    def sports_catalog():
        sc = pick('oddsapi')
        if not isinstance(sc.source, LiveSource):
            return {'sports': [{'key': k, 'title': k, 'group': 'Demo'} for k in sorted({q.sport for q in sc.quotes})]}
        if not sc.lock.acquire(blocking=False):
            raise HTTPException(409, 'Scan in progress')
        try:
            data = sc.source.client.sports()
            sc.quota_at = datetime.now(timezone.utc).isoformat()
            return {'sports': [{'key': x['key'], 'title': x.get('title', x['key']), 'group': x.get('group', '')}
                               for x in data if x.get('active') and not x.get('has_outrights')]}
        except Exception:
            raise HTTPException(502, 'Could not load sport catalogue') from None
        finally:
            sc.lock.release()

    @app.post('/api/ontario/scan')
    def scan_ontario(selection: ScanSelection):
        sc = pick('oddsapi')
        if not isinstance(sc.source, LiveSource):
            raise HTTPException(400, 'Live Ontario provider required')
        if sc.lock.locked():
            raise HTTPException(409, 'Scan in progress')
        sc.scan_once(selection_values(selection))
        return sc.status()

    @app.post('/api/reference/us')
    def reference_us(selection: ScanSelection):
        # Research-only. The data never enters the Ontario scanner or history.
        sc = pick('oddsapi')
        if not isinstance(sc.source, LiveSource):
            raise HTTPException(400, 'Live provider required')
        sports, markets = selection_values(selection)
        if not sc.lock.acquire(blocking=False):
            raise HTTPException(409, 'Scan in progress')
        try:
            rows = sc.source.fetch_selection(sports, markets, 'us')
            sc.quota_at = datetime.now(timezone.utc).isoformat()
            return {'quotes': [quote_to_json(q) for q in rows], 'region': 'US reference only',
                    'credits_remaining': sc.source.remaining}
        except CreditsLow:
            raise HTTPException(409, 'API quota reserve would be exceeded') from None
        except Exception:
            raise HTTPException(502, 'US reference fetch failed') from None
        finally:
            sc.lock.release()

    @app.get("/api/history")
    def history(limit: int = Query(50, ge=1, le=500), provider: Optional[str] = None):
        return pick(provider).store.recent(limit)

    persist = cfg.mode == 'live'
    coverage = Coverage(cfg.db_path + '.supplemental.cache.json' if persist else None)
    audit_history = AuditHistory(cache_path=cfg.db_path + '.propline-audit.cache.json' if persist else None)
    relay_audit_history = AuditHistory(cache_path=cfg.db_path + '.oddsrelay-audit.cache.json' if persist else None)

    @app.get('/api/coverage')
    def coverage_status():
        return coverage.status()

    @app.get('/api/directory')
    def book_directory():
        observed = {}
        if 'oddsapi' in scanners:
            sc = scanners['oddsapi']
            observed['oddsapi'] = [(q.book, 'Ontario-labelled' if classify_book(q.book,'oddsapi')['region']=='ontario' else 'Simulated', q.updated, q.commence) for q in sc.quotes if classify_book(q.book,'oddsapi')['region'] in ('ontario','demo')]
        for (p, _, _), snap in list(coverage.batches.items()):
            observed.setdefault(p, []).extend((r['book'],r['region'],r.get('updated'),r.get('commence')) for r in snap['rows'])
        books = directory({'oddsapi':'oddsapi' in scanners, **{p:bool(k) for p,k in coverage.keys.items()}},observed,max_age=timedelta(seconds=cfg.max_age_seconds))
        # Directory describes configured feeds, not current research eligibility.
        if oddslink.key:
            report = oddslink.last or {}
            by_name = {name.lower().replace(' ', ''): key for key, name in ODDSLINK_BOOKS.items()}
            for book in books:
                key = by_name.get(book['name'].lower().replace(' ', ''))
                if key:
                    count = sum(r['outcomes'] for r in report.get('rows', []) if r['key'] == key)
                    book['sources']['oddslink'] = {'configured': True, 'returned': count > 0,
                        'audit_only': not oddslink_research, 'region': 'User-reported Ontario sample match; settlement unverified' if oddslink_research else 'Region unverified; audit only', 'audit_outcomes': count,
                        'freshness': {}}
        if betinia.key:
            book = next(b for b in books if b['id'] == 'betinia')
            count = len((betinia.last or {}).get('rows', []))
            book['sources']['betinia_dk'] = {'configured': True, 'returned': count > 0,
                'audit_only': True, 'region': 'Denmark; audit only', 'audit_outcomes': count, 'freshness': {}}
        if coverage.keys.get('oddsrelay'):
            stx = next((b for b in books if b['id'] == 'stx'), None)
            if stx:
                counts = [v['summary'].get('stx_audit', {}) for (p, _, _), v in list(coverage.batches.items()) if p == 'oddsrelay']
                stx['sources']['oddsrelay'] = {'configured': True, 'returned': any(x.get('boards', 0) for x in counts),
                    'audit_only': True, 'region': 'Exchange catalogue; coverage unverified', 'freshness': {}}
        return {'books': books}

    @app.get('/api/roster/status')
    def roster_status():
        return roster_coverage()

    @app.get('/api/coverage/combined')
    def coverage_combined():
        batches = [{'provider':p, **snap} for (p, _, _), snap in list(coverage.batches.items())]
        report = oddslink.last
        if oddslink_research and oddslink.key and report:
            eligible = []
            review_oddslink(report, fixture_reference, league_reference, datetime.now(timezone.utc), eligible=eligible)
            for league in (NHL, NBA, 'americanfootball_nfl'):
                rows = [r for _,r in eligible if r['sport']==league]
                if rows:
                    batches.append({'provider':'oddslink','summary':{'sport':league},'rows':rows})
        return {'batches':batches}

    calculation_cache = CalculationCache()
    audit_calculation_cache = CalculationCache()
    audit_calculation_lock = threading.Lock()
    empty_quotes = []

    @app.get('/api/research/comparison')
    def research_comparison(books: Optional[str] = None, sports: Optional[str] = None,
                            markets: Optional[str] = None, min_roi: float = Query(0, ge=0), detail: bool = True):
        started = perf_counter()
        base = scanners.get('oddsapi')
        base_quotes = base.quotes if base else empty_quotes
        snapshot_items = list(coverage.batches.items())
        batches = [{'provider':p, **snap} for (p, _, _), snap in snapshot_items]
        refs = (base_quotes, *(snap for _,snap in snapshot_items))
        selected, leagues, chosen_markets = parse_books(books), parse_books(sports), parse_books(markets)
        now = datetime.now(timezone.utc)
        max_age = timedelta(seconds=cfg.max_age_seconds)
        nfl_status, nfl_matches = fixture_reference.evaluate(batches, now)
        ol_report = oddslink.last
        ol_eligible = []
        if oddslink_research and oddslink.key and ol_report:
            review_oddslink(ol_report, fixture_reference, league_reference, now, eligible=ol_eligible)
            if ol_eligible:
                batches.append({'provider':'oddslink', 'rows':[r for _,r in ol_eligible]})
            refs += (ol_report, fixture_reference.snapshot, league_reference.snapshots.get(NHL), league_reference.snapshots.get(NBA))
        fixture_ms = (perf_counter()-started)*1000
        def frozen(value): return None if value is None else frozenset(value)
        key = (tuple(k for k,_ in snapshot_items), frozen(selected), frozen(leagues), frozen(chosen_markets), min_roi, max_age, frozenset(nfl_matches), tuple((i,r["event_id"],r["commence"]) for i,r in ol_eligible))
        cache_lookup_start=perf_counter()
        cached = calculation_cache.get(key, refs, now)
        cache_lookup_ms=(perf_counter()-cache_lookup_start)*1000
        hit = cached is not None
        compute_ms=0
        boundary_ms=0
        deadline=None
        if hit:
            result, reviewed = cached
        else:
            reviewed = {}
            compute_start=perf_counter()
            result = combined_research(base_quotes, batches, selected, leagues, chosen_markets,
                                       max_age, now=now, min_roi=min_roi, nfl_matches=nfl_matches,
                                       canada_first=True, review_output=reviewed)
            compute_ms=(perf_counter()-compute_start)*1000
            boundary_start=perf_counter()
            deadline=next_boundary(base_quotes,batches,now,max_age)
            calculation_cache.put(key, refs, now, deadline, (result,reviewed))
            boundary_ms=(perf_counter()-boundary_start)*1000
        result["oddslink_research_enabled"] = oddslink_research
        result["oddslink_eligible_outcomes"] = len(ol_eligible)
        core_seconds = perf_counter()-started
        if detail:
            result['league_fixture_reference']=league_reference.review(base_quotes,batches,now)
            result['propline_review']=reviewed
            # Audits depend on snapshot identity, selection, and the same time boundaries
            # as the core calculation. Keep the league status live separately.
            with audit_calculation_lock:
                audit = audit_calculation_cache.get(key, refs, now)
                audit_hit = audit is not None
                if audit is None:
                    audit = {
                        'propline_price_audit': propline_price_audit(base_quotes,batches,selected,leagues,chosen_markets,max_age,now=now,history=audit_history),
                        'oddsrelay_price_audit': propline_price_audit(base_quotes,batches,selected,leagues,chosen_markets,max_age,now=now,history=relay_audit_history,source='oddsrelay'),
                    }
                    audit_history.flush(); relay_audit_history.flush()
                    audit_calculation_cache.put(key, refs, now, deadline if deadline is not None else next_boundary(base_quotes,batches,now,max_age), audit)
                result.update(audit)
                result['propline_audit_history']=audit_history.summary(selected,leagues)
                result['oddsrelay_audit_history']=relay_audit_history.summary(selected,leagues)
                result['audit_cache_state']={'propline':audit_history.cache_state,'oddsrelay':relay_audit_history.cache_state}
            result['audit_calculation_cache']='hit' if audit_hit else 'miss'
        result['nfl_fixture_reference']=nfl_status
        roster=Roster.load_open(roster_path)
        result['roster_reference_coverage']=roster_coverage(roster)
        narrow={m[6:] for m in (chosen_markets or set()) if m.startswith('relay:') and kind(m[6:])}
        if chosen_markets and ('relay_all' in chosen_markets or narrow):
            extra = analyze_relay(batches, selected, leagues, timedelta(seconds=cfg.max_age_seconds), min_roi=min_roi, market_keys=None if 'relay_all' in chosen_markets else narrow, base=base_quotes, roster=roster)
            result['results'] = sorted(result['results']+extra['results'], key=lambda x:-x['roi_pct'])
            result['comparisons'] = sorted(result['comparisons']+extra['comparisons'], key=lambda x:x['implied_pct'])[:200]
            result['candidate_prices'] += extra['candidate_prices']
            result['usable_books'] = sorted(set(result['usable_books'])|set(extra['usable_books']))
            result['coverage'] += extra['coverage']
            result['rejection_reasons'].update(extra['rejection_reasons'])
            result['rejected_prices'] += sum(extra['rejection_reasons'].values())
            result['advanced_prices'] = extra['candidate_prices']
            for field in ('advanced_rejections_by_market','advanced_rejection_samples','advanced_identity_diagnostics','roster_diagnostics','roster_samples','unverified_player_coverage'):
                result[field] = extra[field]
        response_now = datetime.now(timezone.utc)
        for field in ('results', 'comparisons'):
            result[field] = current_result_rows(result[field], response_now, max_age)
        result['calculation'] = {'cache': 'hit' if hit else 'miss', 'core_ms':round(core_seconds*1000,1), 'total_ms':round((perf_counter()-started)*1000,1), 'fixture_ms':round(fixture_ms,1),'cache_lookup_ms':round(cache_lookup_ms,1),'compute_ms':round(compute_ms,1),'cache_publish_ms':round(boundary_ms,1),'detail_and_roster_ms':round((perf_counter()-started-core_seconds)*1000,1)}
        return result

    # Advanced requests are explicit, scoped to one event and guarded by confirmed quota.
    def advanced_source(sport, event_id=None):
        sc = pick('oddsapi')
        if not isinstance(sc.source, LiveSource):
            raise HTTPException(400, 'Live Ontario provider required')
        if not re.fullmatch(r'[a-z0-9_]{1,80}', sport) or (event_id is not None and not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', event_id)):
            raise HTTPException(400, 'Invalid sport or event')
        return sc

    @app.get('/api/advanced/events')
    def advanced_events(sport: str):
        sc = advanced_source(sport)
        if not sc.lock.acquire(False): raise HTTPException(409, 'Scan in progress')
        try:
            active = {x['key'] for x in sc.source.client.sports() if x.get('active') and not x.get('has_outrights')}
            if sport not in active: raise HTTPException(400, 'Choose an active league')
            events = sc.source.client.events(sport)
            now = datetime.now(timezone.utc)
            return {'events': [dict(id=e['id'], event_name=e['away_team']+' @ '+e['home_team'], commence=e['commence_time']) for e in events if stamp(e.get('commence_time')) and stamp(e['commence_time'])>now], 'remaining':sc.source.remaining}
        except HTTPException: raise
        except Exception: raise HTTPException(502, 'Event catalogue unavailable') from None
        finally: sc.lock.release()

    @app.post('/api/advanced/markets')
    def advanced_markets(sport: str, event_id: str):
        sc = advanced_source(sport,event_id)
        if not sc.lock.acquire(False): raise HTTPException(409, 'Scan in progress')
        try:
            c=sc.source.client; c.sports()
            if c.remaining is None or c.remaining-1 < sc.cfg.credit_reserve: raise HTTPException(400, 'Credit reserve would be exceeded')
            data=c.event_markets(sport,event_id)
            found={}
            for b in data.get('bookmakers',[]):
                if classify_book(b.get('title',''),'oddsapi')['region']!='ontario': continue
                for m in b.get('markets',[]):
                    k=m.get('key','')
                    if market_kind(k): found.setdefault(k,set()).add(b['title'])
            return {'markets':[dict(key=k,books=len(v)) for k,v in sorted(found.items())], 'remaining':c.remaining}
        except HTTPException: raise
        except Exception: raise HTTPException(502, 'Advanced market catalogue unavailable') from None
        finally:
            sc.quota_at=datetime.now(timezone.utc).isoformat(); sc.lock.release()

    @app.post('/api/advanced/scan')
    def advanced_scan(sport: str, event_id: str, markets: str, books: Optional[str] = None):
        sc = advanced_source(sport,event_id)
        keys=set(markets.split('|'))
        if not keys or len(keys)>30 or not all(market_kind(k) for k in keys): raise HTTPException(400, 'Select 1–30 supported advanced markets')
        if not sc.lock.acquire(False): raise HTTPException(409, 'Scan in progress')
        try:
            c=sc.source.client; c.sports()
            if c.remaining is None or c.remaining-len(keys)<sc.cfg.credit_reserve: raise HTTPException(400, 'Credit reserve would be exceeded')
            data=c.event_odds(sport,event_id,sorted(keys))
            result=analyze(data,keys,parse_books(books),sc.cfg.max_age_seconds, roster=Roster.load_open(roster_path))
            return {**result,'remaining':c.remaining,'fetched_at':datetime.now(timezone.utc).isoformat()}
        except HTTPException: raise
        except Exception: raise HTTPException(502, 'Advanced odds request failed') from None
        finally:
            sc.quota_at=datetime.now(timezone.utc).isoformat(); sc.lock.release()

    @app.get('/api/coverage/snapshot')
    def coverage_snapshot(provider: str):
        return coverage.snapshots.get(provider, {'summary': None, 'rows': []})

    @app.get('/api/coverage/markets')
    def coverage_markets():
        try: return {'markets':coverage.market_catalog()}
        except Exception: raise HTTPException(502, 'OddsRelay market catalogue unavailable') from None

    @app.post('/api/reference/league/{league}/schedule')
    def refresh_league_schedule(league: str):
        target={'nba':NBA,'nhl':NHL}.get(league)
        if not target: raise HTTPException(404,'Unsupported league')
        try: return league_reference.refresh(target)
        except Exception:
            status=league_reference.status(target,datetime.now(timezone.utc))
            reason=status.get('last_error') or ('Schedule check already running' if status.get('refreshing') else 'Schedule reference unavailable or invalid')
            raise HTTPException(502,reason+'; no eligibility changed') from None

    @app.post('/api/reference/nfl/schedule')
    def refresh_nfl_schedule():
        try: return fixture_reference.refresh()
        except Exception: raise HTTPException(502,'NFL schedule reference unavailable, stale, or invalid; no eligibility changed') from None

    @app.post('/api/coverage/propline/catalog')
    def propline_catalog(sport: str):
        try: return coverage.prop_catalog(sport)
        except CoverageError as e: raise HTTPException(400,str(e)) from None
        except Exception: raise HTTPException(502,'PropLine coverage catalogue unavailable') from None

    @app.post('/api/coverage/quote')
    def coverage_quote(sport: str, market: str = 'h2h'):
        try:
            q = coverage.quote_preview(sport, market)
            return {k:q.get(k) for k in ('cost','remaining','rate_card')}
        except CoverageError as e:
            raise HTTPException(400, str(e)) from None
        except Exception:
            raise HTTPException(502, 'Could not quote provider request') from None

    @app.post('/api/coverage/fetch')
    def coverage_fetch(provider: str, sport: str, market: str = 'h2h', max_tokens: int = Query(0, ge=0, le=50000), audit_books: bool = False, summary_only: bool = False):
        try:
            if summary_only:
                result = coverage.fetch(provider, sport, market, max_tokens, audit_books=audit_books, report_skips=True)
                return {'summary': result['summary']}
            return coverage.fetch(provider, sport, market, max_tokens, audit_books=True) if audit_books else coverage.fetch(provider, sport, market, max_tokens)
        except CoverageError as e:
            raise HTTPException(400, str(e)) from None
        except Exception:
            raise HTTPException(502, 'Trial fetch failed: check key, provider filters and response schema') from None

    @app.get("/ui-assets/{name}")
    def ui_asset(name: str):
        root = Path(__file__).parent.parent / "static"
        files = {
            "react.production.min.js": root / "vendor" / "react.production.min.js",
            "react-dom.production.min.js": root / "vendor" / "react-dom.production.min.js",
            "opportunities.js": root / "opportunities.js",
        }
        if name not in files:
            raise HTTPException(404, "Unknown UI asset")
        return FileResponse(files[name], media_type="application/javascript")

    @app.get("/demo")
    def portfolio_demo():
        return FileResponse(Path(__file__).parent.parent / "static" / "demo.html", headers={"Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'"})

    @app.get("/")
    def index():
        return FileResponse(Path(__file__).parent.parent / "static" / "index.html")

    return app


app = create_app()
