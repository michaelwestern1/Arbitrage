# Private configuration

## Credentials and modes

The standalone `static/demo.html` requires no keys or backend. It includes the React dashboard, fictional fixtures, sample calculator and simulated scan progress. To update an existing Pages deployment, push the changes and rerun the Publish synthetic portfolio demo workflow. The calculator uses American odds and hypothetical CAD amounts, with the live calculator’s rounding and allocation logic. For local server demo mode, follow the instructions below.

Live credentials must come from your own authorized provider accounts. Configuration is read from the process environment or a local `.env` file; process environment values take precedence. Keep secrets on the server, never in JavaScript or public repositories.

| Environment variable | Purpose |
| --- | --- |
| `ODDS_API_KEY` | The Odds API |
| `ODDSRELAY_KEY` | OddsRelay |
| `PROPLINE_API_KEY` | PropLine |
| `ODDSLINK_API_KEY` | OddsLink |
| `PINGODDS_API_KEY` | Optional coverage integration |
| `ODDSPAPI_AUDIT_API_KEY` | Optional Danish Betinia audit |
| `ODDSPAPI_API_KEY` | Optional global research provider; separate from the Danish audit |
| `ARB_AUTH_USER` | Live server authentication username |
| `ARB_AUTH_PASSWORD` | Private authentication password; at least 16 characters for hosted mode |

Leave unused keys blank. Provider access, quotas and market coverage depend on the account. The template is not a set of working credentials.

## Local development (macOS/Linux)

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ARB_MODE=demo ARB_AUTO_SCAN=0 ARB_REQUIRE_AUTH=0 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000/demo](http://127.0.0.1:8000/demo). No API keys are needed. The standalone demo is separate from the live Python engine.

## Local live configuration

From the project root, after installing the dependencies above:

```bash
cp -n .env.example .env
```

Open `.env` in a text editor. Set `ARB_MODE=live` and fill only the keys for your own accounts. Keep `ARB_AUTO_SCAN=0` to avoid startup odds scans. Use loopback-only binding for a local instance; enable authentication with a strong password before exposing any live service. Start the existing application with:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

No additional providers or changes to scan behavior are required by this documentation update. Independent reference data may refresh in live mode. Live odds requests consume provider allowance; refer to the existing application budget controls and provider terms.

## Render

For an existing deployment, keep the current environment variables, Python build command and start command. Set secrets in Render's environment settings, not in source control. Hosted mode requires authentication (`ARB_REQUIRE_AUTH=1`, `ARB_AUTH_USER` and a strong `ARB_AUTH_PASSWORD` of at least 16 characters). Keep automatic odds scans disabled (`ARB_AUTO_SCAN=0`). Free Render storage can be ephemeral. See the [original upgrade instructions](CHANGELOG.md#upgrade-an-existing-v9-github--render-deployment) for historical setup context.

## Before making a repository public

- Do not commit `.env`, API keys, passwords, private snapshots, databases or diagnostics containing account data.
- `.gitignore` protects untracked files only, not previously committed files. Review tracked files and commit history, including old versions and screenshots.
- If a credential has ever been committed, revoke or rotate it and remove it from repository history before publication.
- Keep the live service private. The GitHub Pages workflow publishes only the separate synthetic demo.

Useful local checks (review the output privately):

```bash
git status --short
git check-ignore .env arbcanada.db arbcanada.db.league.cache.nhl.json
git ls-files -- .env '.env.*' '*.db' '*.db-*' '*.cache.json'
```

`.env.example` is intentionally tracked; it must contain only placeholders. These checks are not a complete secret or Git-history audit.

## Browser tests

Install Playwright Chromium, then ensure `chromium` or `google-chrome` is discoverable on PATH. The installed browser executable can be located with:

```bash
python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()'
```

Link that executable into a directory on PATH as `chromium` if needed. The GitHub Actions workflow handles this on Linux. Run tests in a clean environment without credentials. Some tests enable startup scanning against mocked sources; do not globally override `ARB_AUTO_SCAN=0` in the test environment.

## Test and rebuild the demo

```bash
python -m pip install -r requirements-ci.txt
python -m playwright install chromium
python scripts/build_portfolio_demo.py --check
python -m pytest -q -ra
python scripts/benchmark_cache.py --records 60000 --rounds 7
```

Edit `portfolio/demo.template.html`, run `python scripts/build_portfolio_demo.py`, and commit the generated `static/demo.html` alongside the template. GitHub Pages publishes only that standalone file. After pushing, run **Actions → Publish synthetic portfolio demo → Run workflow**. Use a private window if your browser shows a cached version.
