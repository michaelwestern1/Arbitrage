# V71 frontend candidate

Apply to the working V70 pilot branch. This patch does not replace the Python backend, scan/validation logic, API credentials, stored snapshots, portfolio demo, local icon cache, lockfile, or the already built bundle.

React 19 now owns the searchable sportsbook, league and market filter surface (including counts, bulk selection and the feed-detail disclosure), as well as the existing results components. The existing controller still owns application state, provider settings, API requests, expiry, calculator and other views. This is an incremental migration, not a full React SPA. Vite and Tailwind utility-only compilation are retained. The dashboard has a dedicated scan-settings card, concise sportsbook statuses, compact selection rows and responsive styles. Detailed provider metadata remains available and searchable. No new odds requests.

## Build and activate locally

```sh
python3 scripts/fetch_book_icons.py
(cd frontend && npm run build)
python3 scripts/activate_modern_ui.py
```

The icon script retries missing identities only, with alternate hostname and direct PNG paths. It preserves valid cached icons. Review downloaded artwork and usage rights; none of the missing artwork is guaranteed to be available. Manual licensed PNGs in `frontend/book-icons/<id>.png` take precedence. See SPORTSBOOK-ICONS.md.

The authoring environment cannot resolve npm's registry. Syntax checks and offline browser regressions use the bundled legacy React runtime via an adapter for the new component source; they are not a production React 19 build. Verify the actual bundle locally:

```sh
python3 -m pytest -q tests/test_v71.py tests/test_v70.py tests/test_v68.py tests/test_v62.py
```

Browser tests require Chromium and Playwright; skips are not passes. Open demo mode and verify the picker search, all/none, feed details, market selections, calculator, odds format, Low Hold and promotion worksheet. No live scan is required. Keep the branch separate from main until tests pass. Never commit secrets or local databases. Use a separate demo database from the live cache.
