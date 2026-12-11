# ArbCanada V9

Local, analysis-only odds dashboard. No bets are placed. The Odds API and OddsPapi are independent data sources; the combined view shows separate panels and never mixes their events or odds. Ontario-labelled feeds are not a guarantee of eligibility, settlement compatibility or current prices. OddsPapi's global brand feeds are not verified Ontario feeds.

## Run locally (macOS)

From this project's directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
nano .env
```

Fill in `ODDS_API_KEY` (The Odds API) and `ODDSPAPI_API_KEY` (OddsPapi). Use a newly rotated key if it was shared. Leave an unused key blank. Never share or commit `.env`. Save nano with Ctrl+O, Enter, Ctrl+X. Then:

```sh
python -m pytest -q
python -m uvicorn app.main:app --reload
```

Visit http://127.0.0.1:8000. Keep the terminal open. To stop, Ctrl+C. To run offline with simulated data, set `ARB_MODE=demo` in `.env`.

## Provider views

- Ontario / The Odds API: Ontario-labelled feeds selected on first use. Other regions are selectable, but not necessarily available to Ontario residents.
- Global / OddsPapi: separate research panel. NHL full-game moneyline only, at most two upcoming fixtures by default. Brand research and Canadian labels do not establish provincial provenance.
- Both: two independent panels, with independent scans, region/book preferences, history, cache, and quota status. No cross-provider matching.

With both keys configured, each provider fetches independently on startup (unless a recent matching cache exists) and on its own schedule. The default intervals are 2 hours for The Odds API and 12 hours for OddsPapi. Changing provider, filters or tabs does not initiate a provider request. The scan button targets the selected panel only, and consumes quota. The browser refreshes cached local status every five seconds. Quota status is last observed, not a live account balance. Free plan limits can change; do not assume estimated monthly consumption is guaranteed to fit your plan. The Odds API estimate depends on number of sports, markets and regions; OddsPapi estimate conservatively counts one fixture-list request plus the configured maximum number of odds requests. Reserve checks apply separately. A key check can be performed with `python check_live.py --oddsapi` or `python check_live.py --oddspapi`.

## Configuration and limitations

The V8 template provides independent `ARB_ODDSAPI_POLL_SECONDS` and `ARB_ODDSPAPI_POLL_SECONDS`. An old `ARB_POLL_SECONDS` setting no longer sets both live schedules. `ARB_PROVIDER` from older versions is not needed for the dashboard. With both keys, The Odds API is the initial view unless the browser has a saved preference. Missing keys disable their corresponding panel. The Odds API uses `ARB_SPORTS`, `ARB_MARKETS`, `ARB_REGIONS` and optional `ARB_BOOKMAKERS`; OddsPapi is restricted to NHL moneylines.

V8 uses separate SQLite databases and caches (suffixes `.oddsapi.db` and `.oddspapi.db`); older mixed history is not imported. The app distinguishes provider-labelled Ontario feeds from global feeds based on available metadata, not a licensing check. Quotes may be stale, market definitions or settlement rules may differ, and valid mathematical combinations are not guaranteed profits. No automatic wagering. The app uses a browser CDN for React/Tailwind/Babel, so an internet connection is required for the UI assets. V9 adds optional personal password protection and a deployment configuration; durable cloud storage and full production security are not implemented.

Tests cover the engine, region labels, mocked OddsPapi adapter, local API endpoints, provider separation and quota/cache restoration. Actual API keys and real provider coverage are not tested in the development environment. Browser rendering should be verified locally.

## V9 — dashboard and deployment

The Overview, Market comparison, Odds, Sportsbooks, History and Settings tabs now have separate views. Preferences are saved locally in your browser. Settings exposes the active scan intervals, freshness limit, quota reserve and authentication status without disclosing keys. Change server configuration in `.env` or the host's environment settings and restart. The Odds view marks expired quotes and in-play prices as excluded; it retains the fetched values for research. Provider snapshots and calculations remain separate.

For local password protection, set `ARB_AUTH_USER=admin` and `ARB_AUTH_PASSWORD` to a unique long password in `.env`. If `ARB_REQUIRE_AUTH=1`, the app refuses to start without a password of at least 16 characters. The browser prompts for HTTP Basic credentials. Use only on localhost or HTTPS. All application and API routes require authentication when enabled; `/healthz` exposes only `ok`. Use one server worker, not multiple replicas, to avoid duplicate scans. This is a small personal tool, not a production multi-user authentication system.

### Local one-click launcher (Mac)

After copying your existing V8 `.env` into V9, double-click `Start ArbCanada.command` in Finder. It creates the virtual environment if needed, installs dependencies and opens the browser. If macOS blocks it, open Terminal in the project and run `chmod +x 'Start ArbCanada.command'`, then run it or right-click and Open. It still runs a local server in a Terminal window; closing that window stops it.

### Free online hosting with Render

1. Create a **private** GitHub repository and upload the contents of the `arbcanada` folder (not the enclosing ZIP). Include `render.yaml`, `.gitignore`, source code and `requirements.txt`. Never upload `.env`, local databases, caches or virtual environments. Rotate any previously shared API key. Verify the repository files before connecting a host.
2. In Render, create a new Web Service and connect the private repository. Choose Python and the **Free** instance type. Build command: `pip install -r requirements.txt`. Start command: `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Health check path: `/healthz`. Alternatively, the included `render.yaml` is a Blueprint configuration for the same service.
3. Set these environment variables in Render's dashboard (not GitHub):

   | Variable | Value |
   |---|---|
   | ARB_MODE | live |
   | ARB_REQUIRE_AUTH | 1 |
   | ARB_AUTH_USER | admin (or your own username) |
   | ARB_AUTH_PASSWORD | your unique, random password, at least 16 characters |
   | ARB_AUTO_SCAN | 0 |
   | ODDS_API_KEY | your private key |
   | ODDSPAPI_API_KEY | your private key |

   One key may be omitted if you do not want that provider. Do not share keys or the password. The hosted app will also require authentication if the `RENDER` environment variable is present.
4. Deploy. Open the HTTPS URL provided by Render, enter your username and password in the browser prompt, and check the Settings page. Cloud mode deliberately starts without fetching fresh odds; use the authenticated dashboard to request a snapshot if needed. A cold start may initially have no cached data or quota status. Neither visiting the dashboard nor changing pages triggers provider requests in manual mode.

**Free hosting limitations:** Render free services spin down after 15 minutes without inbound traffic. Local SQLite and cache files are ephemeral, so history and cached snapshots can disappear on restarts/redeploys. Automatic background work is not reliable during sleep. See https://render.com/docs/free. Do not expose the app without HTTPS/authentication, use a unique password, and do not distribute odds publicly without checking your data-provider agreements. The UI still uses pinned browser CDN versions of React, Tailwind and Babel; this is not a fully audited production deployment. The provided configuration has not been deployed against a real Render account.
