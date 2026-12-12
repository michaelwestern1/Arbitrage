"""Core arbitrage maths. Decimal odds only. No network, no side effects."""
from __future__ import annotations

from dataclasses import dataclass
import math
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class Quote:
    event_id: str
    event_name: str
    sport: str
    market: str
    outcome: str
    book: str
    odds: float            # decimal
    updated: datetime      # timezone-aware
    point: float | None = None   # spread/total line; None for moneyline
    commence: datetime | None = None  # game start


@dataclass
class Leg:
    outcome: str
    book: str
    odds: float
    stake: float
    updated: datetime
    point: float | None = None


@dataclass
class Arb:
    event_id: str
    event_name: str
    sport: str
    market: str
    point: float | None
    legs: list[Leg]
    roi_pct: float       # based on rounded (real-world) stakes
    profit: float        # worst-case profit after rounding stakes to cents
    total_stake: float
    oldest_quote: datetime
    commence: datetime | None = None


@dataclass
class MarketView:
    """Best-price combination for one market, arb or not (for diagnostics)."""
    picks: list[Quote]
    implied: float       # sum of 1/odds; < 1.0 means arbitrage

    @property
    def edge_pct(self) -> float:
        return (1.0 / self.implied - 1.0) * 100


def implied_sum(odds: list[float]) -> float:
    return sum(1.0 / o for o in odds)


def arb_roi_pct(odds: list[float]) -> float:
    s = implied_sum(odds)
    return (1.0 / s - 1.0) * 100 if s < 1 else 0.0


def stakes_for(odds: list[float], total: float) -> list[float]:
    s = implied_sum(odds)
    return [total * (1.0 / o) / s for o in odds]


def _build(picks: list[Quote], total_stake: float) -> Arb | None:
    # Integer lines can push, and positive profit is not guaranteed on a push.
    if picks[0].market in {"spreads", "totals"} and any(
        p.point is None or not math.isclose(abs(p.point) % 1, 0.5, abs_tol=1e-9) for p in picks
    ):
        return None
    odds = [p.odds for p in picks]
    if arb_roi_pct(odds) <= 0 or len({p.book for p in picks}) < 2:
        return None
    stakes = [round(s, 2) for s in stakes_for(odds, total_stake)]
    spent = sum(stakes)
    profit = min(s * o for s, o in zip(stakes, odds)) - spent  # worst case after rounding
    if profit <= 0:
        return None
    legs = [Leg(p.outcome, p.book, p.odds, s, p.updated, p.point) for p, s in zip(picks, stakes)]
    p0 = picks[0]
    return Arb(p0.event_id, p0.event_name, p0.sport, p0.market,
               abs(p0.point or 0) if p0.market == "spreads" else p0.point,
               legs, round(profit / spent * 100, 3), round(profit, 2), round(spent, 2),
               min(p.updated for p in picks), p0.commence)


def _candidates(quotes: list[Quote], now: datetime, max_age: timedelta | None,
                exclude_started: bool = True) -> list[list[Quote]]:
    """Every complete set of best prices that covers all outcomes of one market.

    Validation rules (each prevents a class of fake arbs):
    - stale quotes are dropped; games that already started are dropped (in-play odds move fast)
    - books are only combined if they quote the SAME set of outcomes (a 3-way home/draw/away
      book is never mixed with a 2-way book)
    - soccer moneylines need all 3 outcomes
    - spreads pair team A at +x with team B at -x; totals pair Over/Under on the same line
    """
    sport = {q.event_id: q.sport for q in quotes}
    shape: dict[tuple, set[str]] = {}
    for q in quotes:
        shape.setdefault((q.event_id, q.market, q.book), set()).add(q.outcome)

    best: dict[tuple, Quote] = {}
    groups: dict[tuple, set] = {}
    for q in quotes:
        if not math.isfinite(q.odds) or q.odds <= 1.0 or q.updated.tzinfo is None or q.updated > now:
            continue
        if max_age is not None and now - q.updated > max_age:
            continue
        if exclude_started and q.commence is not None and (q.commence.tzinfo is None or q.commence <= now):
            continue
        sig = frozenset(shape[(q.event_id, q.market, q.book)])
        k = (q.event_id, q.market, sig, q.outcome, q.point)
        if k not in best or q.odds > best[k].odds:
            best[k] = q
        groups.setdefault((q.event_id, q.market, sig), set()).add(q.point)

    out: list[list[Quote]] = []
    for (ev, mk, sig), pts in groups.items():
        outs = sorted(sig)
        need = 3 if (mk == "h2h" and sport[ev].startswith("soccer")) else 2
        if len(outs) < need:
            continue
        if mk == "spreads":
            if len(outs) != 2:
                continue
            a, b = outs
            for p in {abs(x) for x in pts if x is not None}:
                for sign in ((1, -1) if p else (1,)):
                    qa, qb = best.get((ev, mk, sig, a, sign * p)), best.get((ev, mk, sig, b, -sign * p))
                    if qa and qb:
                        out.append([qa, qb])
        else:
            for pt in pts:
                picks = [best.get((ev, mk, sig, o, pt)) for o in outs]
                if all(picks):
                    out.append(picks)  # type: ignore[arg-type]
    return out


def find_arbs(quotes: list[Quote], total_stake: float = 100.0, min_roi_pct: float = 0.0,
              max_age: timedelta | None = timedelta(minutes=5), now: datetime | None = None,
              exclude_started: bool = True) -> list[Arb]:
    now = now or datetime.now(timezone.utc)
    arbs = [a for c in _candidates(quotes, now, max_age, exclude_started)
            if (a := _build(c, total_stake)) and a.roi_pct >= min_roi_pct]
    return sorted(arbs, key=lambda a: a.roi_pct, reverse=True)


def market_views(quotes: list[Quote], max_age: timedelta | None = timedelta(minutes=5),
                 now: datetime | None = None, exclude_started: bool = True) -> list[MarketView]:
    """All comparable markets with their best-price implied probability, closest to arb first."""
    now = now or datetime.now(timezone.utc)
    views = [MarketView(c, implied_sum([p.odds for p in c]))
             for c in _candidates(quotes, now, max_age, exclude_started)]
    return sorted(views, key=lambda v: v.implied)


def analyze_markets(quotes, total_stake=100.0, min_roi_pct=0.0, max_age=timedelta(minutes=5), now=None, exclude_started=True):
    """Compute both views and results from a single candidate enumeration."""
    now = now or datetime.now(timezone.utc)
    candidates = _candidates(quotes, now, max_age, exclude_started)
    views = [MarketView(c, implied_sum([p.odds for p in c])) for c in candidates]
    arbs = [a for c in candidates if (a := _build(c, total_stake)) and a.roi_pct >= min_roi_pct]
    return sorted(views, key=lambda v:v.implied), sorted(arbs, key=lambda a:a.roi_pct, reverse=True)
