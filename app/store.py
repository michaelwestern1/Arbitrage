"""SQLite history of arbitrage opportunities (stdlib only)."""
import json
import sqlite3
from contextlib import closing

SCHEMA = """CREATE TABLE IF NOT EXISTS arb_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, seen_at TEXT, sport TEXT, event TEXT,
  market TEXT, roi_pct REAL, profit REAL, legs TEXT)"""


class Store:
    def __init__(self, path: str):
        self.path = path
        with closing(sqlite3.connect(path)) as c:
            c.execute(SCHEMA)
            c.commit()

    def add(self, seen_at: str, arb: dict):
        with closing(sqlite3.connect(self.path)) as c:
            c.execute("INSERT INTO arb_history (seen_at,sport,event,market,roi_pct,profit,legs) VALUES (?,?,?,?,?,?,?)",
                      (seen_at, arb["sport"], arb["event_name"], arb["market"], arb["roi_pct"],
                       arb["profit"], json.dumps(arb["legs"])))
            c.commit()

    def recent(self, limit: int = 50) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as c:
            c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM arb_history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "legs": json.loads(r["legs"])} for r in rows]
