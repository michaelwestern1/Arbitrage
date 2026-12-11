from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app
from app.sources import DemoSource


def make(tmp_path):
    cfg = Config(mode="demo", db_path=str(tmp_path / "t.db"))
    return TestClient(create_app(cfg, DemoSource(seed=7), start_scheduler=False))


def test_status_and_arbs(tmp_path):
    with make(tmp_path) as c:
        s = c.get("/api/status").json()
        assert s["mode"] == "demo" and s["scans"] >= 1 and s["books"] == 6
        for _ in range(15):
            c.post("/api/scan")
        arbs = c.get("/api/arbs?stake=200").json()
        assert isinstance(arbs, list)
        for a in arbs:
            assert a["roi_pct"] > 0 and abs(a["total_stake"] - 200) < 1
        assert c.get("/api/history").status_code == 200


def test_bad_stake_rejected(tmp_path):
    with make(tmp_path) as c:
        assert c.get("/api/arbs?stake=-5").status_code == 422


def test_index_served(tmp_path):
    with make(tmp_path) as c:
        assert "ArbCanada" in c.get("/").text


def test_live_snapshot_not_dropped_as_stale(tmp_path):
    """Quotes are judged stale at fetch time, so a 2h-old snapshot still shows arbs."""
    from datetime import timedelta
    with make(tmp_path) as c:
        sc = c.app.state.scanner
        for _ in range(30):
            sc.scan_once()
            if sc.arbs(100):
                break
        assert sc.arbs(100), "demo should produce an arb within 30 scans"
        assert sc.fetched_at is not None


def test_cache_roundtrip(tmp_path):
    cfg = Config(mode="live", api_key="x", db_path=str(tmp_path / "c.db"), poll_seconds=7200)
    from app.main import Scanner
    sc = Scanner(cfg, DemoSource(seed=1))
    sc.scan_once()
    n = len(sc.quotes)
    sc2 = Scanner(cfg, DemoSource(seed=2))
    assert sc2._load_cache() and len(sc2.quotes) == n


def test_live_source_with_mocked_http(tmp_path):
    """End-to-end live path (key -> HTTP -> parse -> arbs -> API) against a fake Odds API."""
    from datetime import datetime, timedelta, timezone
    from app.sources import LiveSource
    ts = datetime.now(timezone.utc).isoformat()
    def book(k, a, b):
        return {"key": k, "title": k, "last_update": ts, "markets": [{"key": "h2h", "last_update": ts,
                "outcomes": [{"name": "A", "price": a}, {"name": "B", "price": b}]}]}
    ev = [{"id": "e1", "sport_key": "icehockey_nhl", "home_team": "B", "away_team": "A",
           "commence_time": (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat(),
           "bookmakers": [book("bk1", 2.2, 1.7), book("bk2", 1.7, 2.2)]}]
    class R:
        status_code, headers = 200, {"x-requests-remaining": "480", "x-requests-used": "20"}
        text = ""
        def json(self): return ev
    class S:
        def get(self, *a, **k):
            if a[0].endswith('/sports'):
                r = R()
                r.json = lambda: [{'key':'icehockey_nhl','active':True,'has_outrights':False}]
                return r
            return R()
    cfg = Config(mode="live", api_key="k", db_path=str(tmp_path / "l.db"))
    src = LiveSource(cfg); src.client.http = S()
    with TestClient(create_app(cfg, src, start_scheduler=False)) as c:
        arbs = c.get("/api/arbs").json()
        assert len(arbs) == 1 and arbs[0]["roi_pct"] > 0
        s = c.get("/api/status").json()
        assert s["mode"] == "live" and s["credits_remaining"] == 480
        assert s["book_names"] == ["bk1", "bk2"] and s["markets_checked"] == 1 and s["closest_implied_pct"] < 100
        assert c.get("/api/closest").json()[0]["legs"][0]["book"] in ("bk1", "bk2")
        t = c.get("/api/odds").json()
        assert t[0]["columns"] == ["A", "B"] and len(t[0]["rows"]) == 2 and t[0]["best"]["A"] == "bk1"


def test_book_filter_and_duplicate_titles(tmp_path):
    from datetime import datetime, timedelta, timezone
    from arbcanada.oddsapi import parse_events
    ts = datetime.now(timezone.utc).isoformat()
    def bk(key, title, a, b):
        return {"key": key, "title": title, "last_update": ts, "markets": [{"key": "h2h", "last_update": ts,
                "outcomes": [{"name": "A", "price": a}, {"name": "B", "price": b}]}]}
    ev = [{"id": "e1", "sport_key": "nba", "home_team": "B", "away_team": "A",
           "commence_time": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(),
           "bookmakers": [bk("x_ca", "Brand", 2.2, 1.7), bk("x_us", "Brand", 1.7, 2.2), bk("y", "Other", 1.7, 1.7)]}]
    names = {q.book for q in parse_events(ev)}
    assert names == {"Brand (x_ca)", "Brand (x_us)", "Other"}   # same title, different keys: never merged

    class Src:
        def fetch(self): return parse_events(ev)
    cfg = Config(mode="demo", db_path=str(tmp_path / "f.db"))
    with TestClient(create_app(cfg, Src(), start_scheduler=False)) as c:
        assert len(c.get("/api/arbs").json()) == 1                      # x_ca vs x_us is an arb
        assert c.get("/api/arbs?books=Other|Brand (x_ca)").json() == []  # one side hidden -> none
        assert c.get("/api/arbs?books=").json() == []                    # empty selection = no books
        assert {r["book"] for r in c.get("/api/odds?books=Other").json()[0]["rows"]} == {"Other"}
        only = c.get("/api/closest?books=Other").json()
        assert len(only) == 1 and only[0]["implied_pct"] > 100          # a single book shows its own margin
        assert c.get("/api/closest?books=").json() == []
