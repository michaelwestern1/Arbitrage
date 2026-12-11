import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv():
    """Read KEY=VALUE lines from .env in the project root (existing env vars win)."""
    f = Path(__file__).resolve().parent.parent / ".env"
    if not f.exists():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _list(name, default=""):
    return [s.strip() for s in os.environ.get(name, default).split(",") if s.strip()]


@dataclass
class Config:
    mode: str = os.environ.get("ARB_MODE", "demo")            # demo | live
    provider: str = os.environ.get("ARB_PROVIDER", "oddsapi")
    papi_key: str = os.environ.get("ODDSPAPI_API_KEY", "")
    papi_books: str = os.environ.get("ODDSPAPI_BOOKMAKERS", "")
    papi_max_fixtures: int = int(os.environ.get("ODDSPAPI_MAX_FIXTURES", "2"))
    api_key: str = os.environ.get("ODDS_API_KEY", "")
    sports: list = None                                        # Odds API sport keys
    regions: str = os.environ.get("ARB_REGIONS", "ca")
    bookmakers: str = os.environ.get("ARB_BOOKMAKERS", "")    # overrides regions if set
    markets: str = os.environ.get("ARB_MARKETS", "h2h")
    poll_seconds: int = int(os.environ.get("ARB_POLL_SECONDS", "5" if os.environ.get("ARB_MODE", "demo") == "demo" else ("43200" if os.environ.get("ARB_PROVIDER") == "oddspapi" else "7200")))
    oddsapi_poll_seconds: int = int(os.environ.get("ARB_ODDSAPI_POLL_SECONDS", "7200"))
    papi_poll_seconds: int = int(os.environ.get("ARB_ODDSPAPI_POLL_SECONDS", "43200"))
    min_roi: float = float(os.environ.get("ARB_MIN_ROI", "0.0"))
    max_age_seconds: int = int(os.environ.get("ARB_MAX_AGE_SECONDS", "600"))
    credit_reserve: int = int(os.environ.get("ARB_CREDIT_RESERVE", "20"))
    db_path: str = os.environ.get("ARB_DB", "arbcanada.db")

    auth_user: str = os.environ.get("ARB_AUTH_USER", "admin")
    auth_password: str = os.environ.get("ARB_AUTH_PASSWORD", "")
    require_auth: bool = os.environ.get("ARB_REQUIRE_AUTH", "0") == "1" or bool(os.environ.get("RENDER"))
    auto_scan: bool = os.environ.get("ARB_AUTO_SCAN", "1") == "1"

    def __post_init__(self):
        if self.require_auth and (len(self.auth_password) < 16 or not self.auth_user):
            raise SystemExit("Hosted mode requires ARB_AUTH_USER and ARB_AUTH_PASSWORD (at least 16 characters)")

        self.sports = _list("ARB_SPORTS", "icehockey_nhl")
        if self.provider not in ("oddsapi", "oddspapi"):
            raise SystemExit("ARB_PROVIDER must be oddsapi or oddspapi")
        if not 1 <= self.papi_max_fixtures <= 10:
            raise SystemExit("ODDSPAPI_MAX_FIXTURES must be 1–10")
        if min(self.poll_seconds, self.oddsapi_poll_seconds, self.papi_poll_seconds) <= 0:
            raise SystemExit("Polling intervals must be positive")
