# ArbCanada

**Canadian sports data analytics · React / JavaScript · Python / FastAPI · SQLite**

A personal full-stack engineering project that ingests heterogeneous sports odds snapshots, normalizes event identities and market data, validates freshness, and presents conditional mathematical comparisons. The project does not place bets or guarantee returns. Regional provenance, market settlement and actual availability are not independently established for all sources.

![Actual browser screenshot of the standalone synthetic portfolio demo](docs/demo-preview.png)

*The screenshot is from the working browser-only demo, not a design mockup. All its records are fictional.*

## Explore the project

- [Architecture and engineering decisions](docs/ARCHITECTURE.md)
- [Performance benchmark results and methodology](docs/BENCHMARKS.md)
- [Synthetic portfolio demo](static/demo.html) — open the file in a browser, or use the optional GitHub Pages workflow described below.
- [Historical changelog](docs/CHANGELOG.md) — prior versions and original deployment instructions; older statements are historical, not current guarantees.

## Engineering highlights

| Area | Implementation |
| --- | --- |
| Frontend | React results components, existing JavaScript controller, responsive CSS, editable calculator |
| APIs | FastAPI service and source adapters for The Odds API, OddsRelay, PropLine and OddsLink |
| Data processing | Conservative fixture matching, source attribution, timestamp validation, canonical sportsbook identities and complete-market checks |
| Persistence | SQLite history and atomic JSON snapshot writes with bounded serialization reuse |
| Reliability | Explicit API budgets, on-demand provider requests, time-sensitive calculation cache, exception diagnostics |
| Testing | Pytest unit and integration tests; Playwright browser regression tests |
| Deployment | Existing Python service on Render; isolated static portfolio demo can be published with GitHub Pages |

The configured catalogue contains 27 research-enabled sportsbook identities plus STX audit coverage, not a promise of simultaneous live data. Betinia Denmark has a separate audit path. The current UI uses locally bundled React 16 for the results view; the rest of the dashboard is vanilla JavaScript. A full modern React migration is a planned refactor, not a completed feature.

## Run locally without credentials

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ARB_MODE=demo ARB_AUTO_SCAN=0 ARB_REQUIRE_AUTH=0 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/demo` for the synthetic portfolio demonstration. The standalone `static/demo.html` also works directly from disk, without Python or network access. It illustrates the pipeline with fictional fixtures; it is not the live Python engine or a demonstration of profits.

## Testing and benchmarking

```bash
python -m pip install -r requirements-ci.txt
python -m playwright install chromium
python -m pytest -q -ra
python scripts/benchmark_cache.py --records 60000 --rounds 7
```

Browser tests discover Chromium through `chromium` or `google-chrome` on PATH. Install one or link the executable printed by `python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()'` into a directory on PATH. Otherwise browser tests skip. Run tests with no live provider credentials; some integration tests deliberately enable startup scanning against mocked sources, so do not override `ARB_AUTO_SCAN=0` in the test environment. The CI workflow installs a browser and runs the suite plus the benchmark on pushes and pull requests.

## Publish a recruiter-safe demo

1. Push the project to GitHub after verifying `.env`, API keys, private snapshots, account data and databases are absent from tracked files and commit history. Review the code and provider terms before making any repository public.
2. In the repository, open **Settings → Pages → Build and deployment → Source → GitHub Actions**.
3. In **Actions**, choose **Publish synthetic portfolio demo → Run workflow**. The manual workflow publishes only the standalone fictional-data HTML page, not the backend, environment, caches or live results.
4. Copy the resulting Pages URL into your portfolio/README after checking it. GitHub Pages availability depends on repository visibility and account plan.

No public deployment or GitHub workflow execution is claimed by this package; those occur after you push and enable Pages. Keep the live Render service protected by authentication and continue using manual scans. Do not give recruiters live credentials.

## Existing live deployment

The V63 portfolio package preserves V62 application logic, assets and Render configuration. The interface continues to identify itself as V62 because the live application is unchanged. No new provider keys, dependencies or scan changes are required for Render. The additional `requirements-ci.txt` is used only for development/testing. Local `.env` and database files are not shipped. Free Render storage can be ephemeral. See the [historical deployment notes](docs/CHANGELOG.md#upgrade-an-existing-v9-github--render-deployment) for existing configuration; never commit secrets.

## Scope and limitations

- Conditional results are not confirmed Ontario offers or profits; sample matches do not establish jurisdiction or settlement compatibility.
- STX and the Danish Betinia feed remain audit-only.
- The project is a personal prototype, not an audited multi-user financial system. Data licensing and API limits apply.
- The synthetic benchmark measures a local cache component, not live API latency or end-to-end performance.
- Modern React/Vite migration remains outstanding; see the architecture notes for the proposed sequence.
