# ArbCanada

**Canadian sports data analytics platform**

React · JavaScript · Python · FastAPI · SQLite

ArbCanada is a full-stack application that combines sports odds snapshots from multiple REST APIs, matches events across providers, and displays conditional mathematical comparisons in an interactive dashboard. It was built to explore data integration, reliability, caching and API resource management.

![ArbCanada browser-only portfolio demo using fictional data](docs/demo-preview.png)

*Actual browser screenshot of the standalone React demo. All teams, providers and odds are fictional.*

## Project highlights

| Metric | Result |
| --- | --- |
| Core data providers | 4 REST API integrations |
| Sportsbook catalogue | 27 research-enabled identities |
| Data processing | 34,240 comparable price records in one observed scan |
| Cache serialization | 85.7% lower median latency in an offline benchmark |

The catalogue count is configured coverage, not guaranteed live availability. The benchmark used 60,000 synthetic records over seven iterations (65.48 ms vs. 9.36 ms); it measures a local cache component, not total scan speed. [Benchmark methodology and results](docs/BENCHMARKS.md).

## Features

- Responsive dashboard with React results components, filters and an editable calculator.
- Multi-provider data ingestion, event matching and normalized market records.
- Timestamp validation, source attribution, deduplication and expiration safeguards.
- Atomic snapshot caching, SQLite history and API budget controls.
- Automated backend and browser tests with a GitHub Actions CI workflow.

## Try the demo — no API keys required

**[Download the standalone demo HTML](static/demo.html)** and open it in a modern browser, or visit the GitHub Pages site listed in this repository’s **Settings → Pages** after publishing. No installation or API keys required.

The portfolio dashboard mirrors the live interface’s layout with three fictional leagues, provider filters, sample market comparisons, editable decimal odds, simulated scan progress and collapsed validation diagnostics. It runs locally using bundled React and JavaScript; it makes no provider or backend requests. Sample comparisons are illustrative, not live opportunities.

To run the Python application locally (macOS/Linux), open a terminal in the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ARB_MODE=demo ARB_AUTO_SCAN=0 ARB_REQUIRE_AUTH=0 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000/demo](http://127.0.0.1:8000/demo). The standalone demo illustrates the data pipeline and is separate from the live Python engine.

## Architecture and tech stack

| Layer | Technology |
| --- | --- |
| Frontend | React 16 results components and standalone demo, JavaScript controller, responsive CSS |
| Backend | Python, FastAPI, REST API adapters |
| Storage | SQLite, atomic JSON snapshot cache |
| Testing | Pytest, Playwright |
| Deployment | Render; optional GitHub Pages for the isolated demo |
| CI | GitHub Actions |

[Architecture diagram and design decisions](docs/ARCHITECTURE.md) · [Changelog](docs/CHANGELOG.md)

The frontend uses an incremental React migration; a complete modern React/Vite rewrite is not yet implemented.

## Live mode (optional)

Live mode requires your own provider accounts and API keys. It is not needed to review the project. See the [private configuration guide](docs/CONFIGURATION.md) for environment variable names, local setup and Render deployment. No personal keys are included in this repository. Never commit a populated `.env` file or share live credentials with reviewers.

## Testing and benchmarking

```bash
python -m pip install -r requirements-ci.txt
python -m playwright install chromium
python scripts/build_portfolio_demo.py --check
python -m pytest -q -ra
python scripts/benchmark_cache.py --records 60000 --rounds 7
```

Run tests in a clean checkout with no live credentials or `.env`. Browser tests require `chromium` or `google-chrome` on PATH; otherwise they skip. See the [configuration guide](docs/CONFIGURATION.md#browser-tests) for browser setup. The CI workflow installs Chromium and runs the offline regression suite and benchmark on pushes and pull requests.

## Publish a hosted demo

1. Before publishing, check tracked files and Git history for secrets, private snapshots, databases and account information. Review provider terms and data licensing.
2. In GitHub, select **Settings → Pages → Build and deployment → Source → GitHub Actions**.
3. Under **Actions**, choose **Publish synthetic portfolio demo → Run workflow**.
4. Open the resulting Pages URL, verify the demo, and add that URL to the top of this README and your portfolio. If Pages is already enabled, simply rerun the workflow after pushing this update.

The workflow publishes only the standalone fictional-data HTML file, not the live API or private data. Pages availability depends on repository visibility and account plan. The exact hosted URL is repository-specific; copy it from the successful deployment rather than guessing it.

To edit the standalone demo, modify `portfolio/demo.template.html`, run `python scripts/build_portfolio_demo.py`, and commit both the template and generated HTML. The build uses the existing vendored React runtime without npm or CDN access.

## Limitations

Personal engineering prototype, not an audited financial system. Conditional comparisons are not confirmed Ontario offers or realized profits. Regional provenance, settlement and availability are not independently established for all sources. STX and Betinia Denmark remain audit-only. The application does not place bets or guarantee returns. API limits and data licensing apply.
