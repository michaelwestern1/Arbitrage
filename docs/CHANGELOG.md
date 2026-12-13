# V68 — Simplified dashboard

OddsLink is a persistent scan-provider selection (from V67). Settings and technical metadata are grouped in the collapsed diagnostics panel. Local text-based sportsbook identifiers require no external logos. The Low hold tab is a descriptive view of already returned fresh comparisons with nonnegative combined implied margins; it uses the same stored comparison endpoints and does not fetch odds. It is limited to the existing returned sample and does not measure bookmaker-specific hold. Existing provider requests, data eligibility and calculations are unchanged. React is still the bundled runtime; npm registry access was unavailable, so a Vite migration is not included. Promo-specific calculations are not implemented.

# V67 — Unified scan-provider selection

- OddsLink is now a persistent option in the Scan providers picker, enabled by default when upgrading from the old one-shot checkbox. It can be disabled there; subsequent scans preserve that setting. PingOdds is shown when configured.
- Selection alone does not fetch odds. Manual scans retain the confirmation and cost estimate, including up to three allowance-counted OddsLink requests for its fixed NHL/NBA/NFL snapshot of all five books. The existing account-usage check is separate.
- No changes to provider ingestion, research calculations, eligibility, calculator, or standalone portfolio demo. Nine focused offline regression tests passed; the entire suite and live deployment were not retested.

# V62 — React results UI and streamlined dashboard

V62 is a presentation-layer update based on V61 (which retained V60 live scan behavior and added optional OddsRelay pause and a portfolio demo). Existing Python/FastAPI APIs, provider requests, normalization, comparison algorithms, eligibility rules, API budgets and editable calculator are unchanged.

- `static/opportunities.js`: real React components (`OpportunityTable`, `OpportunityRow`, `PriceSide`, `BookLabel`) render the main results list, with React-owned row expiration and unmounting. The existing controller in `static/index.html` continues to handle scan/filter state, API requests, and dialogs; the app is **not** a full React rewrite.
- `static/vendor/`: local React 16.0.0 and ReactDOM 16.0.1 distributions with license notices. These are older locally available runtimes; npm registry access was unavailable in the development environment. Plan a modern React toolchain upgrade for long-term maintenance. No CDN or Node build step is required by this package.
- Advanced tools and diagnostics are collapsed by default below results, including provider status, timing, coverage, quota controls and report actions. The OddsLink checkbox and scan controls remain accessible. Source/region/settlement warnings remain visible.
- `app/main.py`: allowlisted same-origin frontend asset routes use existing authentication middleware.
- Local demo: `/demo` (subject to existing server authentication). All synthetic demo records are separate from live data.

Deploy using the existing Python Render build and start commands. No new environment variables. Verify on deployment by opening the dashboard and Advanced tools; inspect existing stored results if available. The offline regression suite can be run with `python -m pytest -q` (browser tests require Playwright and Chromium). No provider credits are needed for these tests. Live deployment and provider response availability remain unverified.

# ArbCanada V42

Canada-first sports odds research dashboard with separate Ontario-labelled and conditional Canadian results. No bets are placed. Live data is supplied by third-party APIs; the results are conditional mathematical comparisons, not guaranteed profits or a guarantee of eligibility.

## What's changed

- One Ontario-first dashboard with searchable sportsbook, sports and market filter dialogs. Book filters read the existing snapshot without spending quota. Sport and market selection applies to the next manual scan.
- The Odds API active non-futures sports catalogue is loaded when the sport picker opens (catalogue call is free). Select individual leagues or all active supported leagues. The optional “next 8 games” choice is a limited cross-sport snapshot, not all games. Featured markets: full-game moneyline, spreads and totals, where supplied by the API. Props, quarters, futures, live betting and alternate lines are not supported in this release.
- Estimated scan cost is shown before each request. A scan costs up to sports × markets credits for the Canadian region. A full catalogue scan can use much of the free quota; reserve checks reject requests that cannot fit. The current snapshot is replaced after a successful scan, not accumulated indefinitely. Only explicitly Ontario-labelled feeds appear in the main dashboard. Other Canadian feeds are retrieved but excluded by the display filter.
- Separate Reference prices tab: US The Odds API prices and global OddsPapi prices, with manual decimal price comparison against independently observed Ontario prices. A single matching observation does not verify feed provenance. US results never enter the Ontario snapshot or history. OddsPapi is still limited to NHL full-game moneylines, two fixtures by default; its global feeds remain unverified for Ontario. Reference prices are held in browser memory. Each explicit reference fetch uses its own provider's quota. No automated verification of Ontario prices or cross-provider calculations.
- Native HTML/CSS/JS interface, no external frontend CDN. Old history API and SQLite storage remain, but history is not exposed as a separate page in the simplified dashboard.
- Whole-number and quarter-line spreads/totals are excluded from positive arbitrage results because push and partial-settlement rules can differ. Stale, started, incomplete and mismatched markets are excluded by existing safeguards. Settlement rules remain unverified.

Official API documentation: https://the-odds-api.com/liveapi/guides/v4/ and https://the-odds-api.com/sports-odds-data/betting-markets.html. Not all market types or leagues have Ontario coverage.

## Upgrade an existing V9 GitHub / Render deployment

The ZIP contains the same `arbcanada/` project root. Extract it over the existing local V9 project, keeping its `.git` and private `.env` (neither is supplied in this ZIP). In the local repository, run `git status`, check that credentials and local files are excluded, then commit and push. Render auto-deploys if enabled. No new service or environment variables are necessary. Keep `ARB_AUTO_SCAN=0` in Render. Never share API keys or passwords; rotate previously exposed credentials. The free service may lose caches/history when it restarts.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Privately edit `.env`: set `ODDS_API_KEY` and optionally `ODDSPAPI_API_KEY`. The main Ontario interface requires The Odds API. Set `ARB_MODE=demo` for simulated data. Do not overwrite an existing `.env`. Then:

```sh
python -m pytest -q
python -m uvicorn app.main:app --reload
```

Visit http://127.0.0.1:8000. The included Mac launcher is also available after configuration. Manual scanning is the recommended default; if enabled, scheduled scans use the server's configured sports and markets rather than browser selection.

## Hosting configuration

Render free Web Service: Python; build `pip install -r requirements.txt`; start `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`; health check `/healthz`. The included `render.yaml` is optional. Set environment variables through the host, never GitHub: `ARB_MODE=live`, `ARB_REQUIRE_AUTH=1`, `ARB_AUTH_USER=admin` (or another username), `ARB_AUTH_PASSWORD` (unique at least 16 characters), `ARB_AUTO_SCAN=0`, `ODDS_API_KEY`, and optionally `ODDSPAPI_API_KEY`. Basic authentication is required on hosted services; use HTTPS and a single worker. All app routes are protected except `/healthz` which returns `ok`. This is a personal prototype, not an audited multi-user service. Free host storage is ephemeral and service sleeps during inactivity. Do not distribute live data without checking your provider terms.

## Validation

Run `python -m pytest -q`. Tests use mocked providers and check the engine, API parsing, regional labels, separate providers and caches, authorization, stale prices, sport selection, quota protection, reference isolation and push lines. JavaScript syntax checked with Node. Real provider keys and the hosted deployment were not used in development. Local Chromium navigation was blocked by the test environment, so complete browser interaction testing remains to be done.

## V11: optional Canadian feed evaluation

Set `PINGODDS_API_KEY` and/or `ODDSRELAY_KEY` in your private .env or Render environment. Existing keys remain unchanged. Open **More Canadian books** to view published coverage and manually sample one sport and market. The OddsRelay test quotes tokens first and fetches only the first page (up to 100 events); any additional pages are explicitly omitted. PingOdds uses one request per league test. Trial snapshots are in memory only. New feeds are displayed separately and do not enter V10's Ontario calculation engine. Advertised coverage is not a guarantee of active feeds, Ontario eligibility or market compatibility. Do not publish or commit keys. Live provider contracts and sport slugs still need verification with a real subscription.

## V12: one Canadian dashboard (historical)

- The sportsbook directory is available before a paid scan. Select books, leagues, markets, date range, minimum ROI and odds format via one filter menu; preferences are stored in the browser.
- **Scan selected** automatically uses The Odds API and configured supplemental sources (OddsRelay, PingOdds) represented by selected books. No manual provider switch. Existing keys remain valid. The estimate is confirmed once. OddsRelay calls are pre-quoted and individually capped; the browser tracks the total quoted token budget (default 1,500), not a guaranteed final invoice. Scan errors and partial coverage are reported. A single selected league can map to a broader sport on OddsRelay; its first-page results are not complete league coverage.
- The **All odds** table includes Ontario-labelled and supplemental Canadian prices, with source, region and timestamps. A catalogue entry does not prove the provider returns live prices. Duplicate brand names are consolidated in the picker, not silently merged as identical price feeds.
- **Opportunities** and **Market comparison** continue to use The Odds API's Ontario-labelled feeds only. Supplemental data is not used in arbitrage calculations pending event/outcome/settlement and province validation. Global OddsPapi remains configured server-side but is not in this Canadian dashboard. No additional credentials required for existing providers.
- Supplemental batches are stored in memory and can disappear on restart. Raw data can be stale; only fresh Ontario prices are used in the existing calculation engine. The filters apply to display; a provider may return a wider selection than requested books. The scan is a browser-orchestrated sequence, so keep the page open during a scan.

## V13: combined Canadian research results (current)

The Opportunities view shows Ontario-labelled results separately from **Canadian research**. One scan still fetches the configured Canadian providers. The research engine can compare OddsRelay books within a fixture, or combine them with The Odds API when the exact mapped league, normalized pair of team names and start time (within ten minutes, uniquely matched) agree. PingOdds Ontario-labelled rows can also participate. A duplicate sportsbook brand is represented once per line; the Ontario-labelled source is preferred when present. Each source/book must supply the complete outcome set for the same market and line. Unknown leagues, ambiguous fixtures, stale/missing observation times, started events, unsupported outcomes and push-prone lines are omitted. No US or OddsPapi global quotes are admitted.

Full-game moneyline, explicit team-named spreads and totals are compared when recognized. Home/Away labels without independently identifiable teams are intentionally skipped. The mapping covers common leagues, not the entire sports catalogue. Documented targeted OddsRelay league requests for NHL, NBA, NFL, NCAA basketball/football and EPL replace the overly broad sport requests for those selections; other leagues may still return broader first-page results. See https://oddsrelay.io/docs and https://oddsrelay.io/sports/nhl for provider schema and examples.

Research results are conditional mathematical comparisons, not verified Ontario odds or confirmed matching settlement rules. Each leg shows its source and regional label. No claim of a real or guaranteed profit is made. Results are calculated from stored snapshots, not new requests; scanning costs remain capped and manual. The browser cannot establish actual prices or settlement compatibility. No API key changes are needed. Cross-provider matching is conservative and may miss valid comparisons. No live provider calls were made during testing.

## V14 — read-only comparison diagnostics

The Market comparison tab now has separate Ontario-labelled and conditional Canadian research tables, including non-positive research comparisons, source/region labels and quote timestamps. The diagnostics drawer shows eligible research-pool books, prices by league and market, recorded supplemental-price rejection reasons and other exclusion counts. These counts are stage-specific, not a full reconciliation of all raw feed rows. The displayed research table is capped at 200 entries before browser date filtering. The last Ontario fetch selection is shown separately from the currently selected filters. No additional external odds requests are made by these read-only views. Existing event/market matching rules and provider quota limits are unchanged.

### V15 — advanced market evaluation and calculator

- The main Canadian scan remains unchanged. **Advanced markets** opens an event-level Ontario-labelled data view from The Odds API. Load upcoming events (no credits), discover recently seen market keys (1 credit), then fetch up to 30 selected keys for one event (up to 1 credit per returned key for CA). The server preserves its credit reserve and never automatically fetches advanced odds. Actual coverage varies by event, sport and bookmaker; Ontario props may be sparse. OddsRelay advanced-market ingestion and cross-provider advanced matching are not implemented.
- Supports compatible complementary alternate spreads/totals, quarter/half/period/inning/set markets, team totals, selected two-sided player/batter/pitcher props, and both-teams-to-score. Exact subjects, market keys, lines, and full outcome sets must match within each book. Whole-number/push-capable lines and unsupported market shapes are excluded. All advanced results are conditional; tied period results, voids, player participation and settlement rules can change payouts.
- Each result has a **Calculator** button. Set a hypothetical total or choose any outcome as the anchor amount; optional whole-dollar rounding, lowest payout, conditional profit/loss and ROI. The calculation uses the displayed decimal prices, does not call an external API and never places wagers. No live price guarantees. The calculator remains a snapshot when open.
- API tests use mocked responses; actual Ontario advanced-market availability and browser behavior require live verification. No new environment variables are required.

### V16 — Canadian advanced-market board

Select **Filters → Markets → Advanced markets (Canadian feeds)** to request the broader OddsRelay raw board from the normal Scan selected workflow. Keep the desired standard markets selected for normal cross-provider comparisons. No new key is needed. The existing per-scan OddsRelay token budget applies: the broad request omits the markets filter, quotes the cost before fetching, and fetches only the first page (100 events). A broad snapshot replaces narrow batches for the same provider/league. Selecting more leagues can exceed the budget; the UI reports skipped requests. No paid calls occur automatically in hosted manual mode.

Advanced comparisons appear in Canadian research results, with player names and lines and the existing calculator. They use OddsRelay-only data for recognized exact market keys; standard markets continue to use the existing cross-provider matching. The separate individual-event Ontario advanced feature remains available. This is not full cross-provider advanced-market matching. Region, settlement and provider-specific rules are not independently verified. Some market keys, ambiguous names, whole-number lines, two-way period winners, incomplete groups and unsupported outcome formats are excluded. All configured and selected Canadian directory books can contribute when the provider actually returns a compatible quote, but no guarantee of all books or markets returning data, live opportunity counts, or execution is made. No betting automation.

Tests use mocked data and do not consume credits. Validate actual schema and availability using a recorded response before assuming coverage.

### V17 — OddsRelay billing diagnostics

Use **Check token cost** to request free provider quotes for the selected requests, without fetching odds. The table reports quoted tokens, confirmed balance, budget/balance rejection reasons and actual billed tokens (from X-Tokens-Cost on the data response). Unknown charges are not reported as zero. Existing cap and server-side re-quote checks stay in place. Quoted total is not a guarantee of a future charge.

### V18 — granular Canadian market selection

Filters → Markets loads the free public Canadian OddsRelay raw-market catalogue.
Only keys understood by the existing conservative advanced parser are offered;
regional coverage is not evidence of availability on a particular league/book.
Select individual market keys instead of the broad all-markets request. The
Standard only button resets market selection to the three standard markets.
Selected advanced keys are grouped in requests of at most 20 keys. Check token
cost previews those exact requests for free. Quotes and spending caps remain
unchanged, and a new quote is checked before every data fetch. Narrow results
remain province-unverified research, not confirmed Ontario opportunities. No
automatic scans or purchases are introduced. If discovery fails, previously
saved selections and the existing standard/broad choices remain available.

Provider references: https://oddsrelay.io/docs/guides/coverage-method and
https://oddsrelay.io/docs/guides/filters-and-tokens.

### V19 — spread parser validation and rejection audit

Normalize Unicode minus signs and accept unsigned spread display labels only
when an agreeing structured numeric point is present. Ambiguous unsigned
labels, conflicting points and non-finite values remain rejected. The existing
market, event, freshness, region and complete-outcome safeguards remain in
place. Market comparison → Data quality and coverage now shows standard
outcome rejection counts by provider, market and book, plus up to 50 input
examples from the in-memory snapshot. No extra requests or token charges are
introduced. The actual cause of the missing third-party comparison cannot be
confirmed without the original provider payload and contemporaneous prices.

### V20 — NHL team identity and diagnostic samples

Normalize explicit NHL city, nickname and abbreviation aliases before matching
fixtures and outcomes. The supplied moneyline rejection examples are regression
fixtures. Shared city names, conflicting handicap values, other leagues and
unknown outcome labels are not guessed or fuzzily matched. Diagnostic examples
are capped at 50 per standard market rather than 50 across all markets; this
prevents moneyline errors from hiding handicap examples. No additional provider
requests, changes to token budgets, or regional/settlement verification changes.
The recorded rejection examples did not include handicap payloads; any remaining
spread failures require inspecting those examples before further parser changes.

### V21 — OddsRelay NHL positional handicap inputs

Accept the recorded `Home -1.5 Goals` / `Away +1.5 Goals` format only
for OddsRelay NHL standard handicap records with explicit known event teams
and a matching structured point. Preserve the exact sign, reject orientation
conflicts, and continue requiring complete matching half-point markets. Other
providers, unknown participants, ambiguous lines and conflicting values are
not inferred. The mapping assumes OddsRelay uses the event's explicit home
and away fields; provider settlement semantics and live prices are not
verified by these offline tests. No API calls or spending changes.

### V22 — editable calculator and multi-sport reliability checks

- The hypothetical calculator accepts edits to either individual amount or the total amount directly. Other fields recompute using the existing rounded allocation function. The last edited amount anchors the calculation; whole-dollar rounding and conservative payout summaries remain available. The calculator is a simulation, not a bet-placement tool.
- Explicit league-scoped NBA, NFL and MLB code/name aliases supplement the existing NHL aliases. Synthetic fixtures exercise team identity, points/runs/goals units, conflicting lines, and cross-provider fixture matching. No fuzzy player/team name merging is introduced, and the provider-specific positional NHL parser is not assumed to apply to other sports.
- Standard Canadian research excludes a book's market when the latest timestamp contains conflicting prices for the same outcome. Identical duplicates are deduplicated and newer observations supersede older ones. Reversed home/away fixtures are not joined across providers. Advanced player-name tests check accents, suffixes, conflicting names and separate market keys; boolean lines are rejected.
- Data sources & limits now reports pagination status for each retained supplemental batch. A next cursor or a full 100-event page is flagged, and a missing cursor is reported as such (not as proof of completeness). No automatic page requests or extra API charges have been added.
- This is an offline audit using synthetic non-NHL fixtures, not live verification of other sports, provider settlement, Ontario availability, or full pagination. Existing budget limits and regional separation remain unchanged.
- Run `python -m pytest -q`. The optional calculator browser regression test uses local Chromium and Playwright when installed; it stubs network requests and uses synthetic data.

### V23 — recorded NFL input-format fixes

The V22 diagnostic export exposed `Home/Away ±N Points` in NFL handicap markets, and nickname-only or NY/LA abbreviated NFL moneyline labels. The positional parser now supports the observed NFL format, retains NHL Goals support, and accepts the equivalent NBA Points format in synthetic tests only. It requires known distinct ordered teams, an explicit signed numeric line, the correct sport unit, and a matching structured point. NFL aliases are exact and league-scoped; ambiguous city-only labels remain unrecognized. Whole-number and other push-capable lines are still excluded from conditional research comparisons; stale, incomplete and conflicting prices retain their previous checks. The 93 recorded labels/points are included as offline regression fixtures without prices or credentials. No changes to API requests, budgets, pagination, calculator or Ontario eligibility rules. Live NFL/NBA completeness and settlement equivalence are not established by these tests.

### V24 — NBA league identifier normalization and diagnostics

V23's NBA report excluded 4,299 supplemental prices as unmapped leagues, but did not expose the original identifier values. The provider's published `basketball_nba` sport key and `basketball_usa_nba` competition key were already supported. V24 normalizes case/separators, adds explicit NBA aliases, and uses a shared standard/advanced resolver. When an NBA-specific sport key is paired with a generic or opaque competition identifier, fallback requires a unique independent NBA fixture with matching ordered teams and a start within ten minutes. Conflicting, unknown descriptive, and other-league identifiers are still excluded. Selecting NBA alone is not enough to classify a row. New diagnostics show raw sport and competition keys, decision and counts under Market comparison → Data quality and coverage. No request, quota, freshness, settlement or pagination changes. Offline tests use synthetic variants; the actual live NBA keys remain unknown until diagnostics are collected. No guarantee that every NBA row will be mapped. Touchdown totals remain separate and excluded from standard point totals.

### V25 — observed NBA competition identifier

The V24 live diagnostic report recorded 4,276 prices with sport `basketball_nba` and competition `basketball_usa_nba_competition`. Add that exact competition key to the shared league resolver. The four observed esports sport identifiers paired with `basketball_ebasketball_4x5` (40 prices) remain unmapped. No generic substring matching or new fallback is introduced. Tests use the observed identifiers with synthetic event and outcome payloads, not captured raw provider events. No API requests are made by this change; live event and outcome compatibility still require validation.

### V26 — advanced data-quality and identity diagnostics

The V25 live report contains the two recorded NBA moneyline aliases `Celtics` and `Spurs`, 38 generic advanced rejections, and 40 separate esports exclusions. Add the two observed NBA aliases; do not infer unrelated nicknames or change esports classification. Advanced OddsRelay diagnostics now distinguish missing/conflicting names, invalid lines, unsupported statistic units, inconsistent team totals, and player identity metadata conflicts. Diagnostic samples are capped at 50 per market and 200 overall. Optional provider player ID, player name and player team fields are retained if present. Conflicting IDs/names or contradictory team metadata within a fixture are excluded; missing IDs/team fields are reported, not invented. This is metadata consistency checking, not independent roster verification. Explicit statistic units must match the requested market key, team totals must match the specified team, and NFL touchdown totals are counted separately as unsupported rather than ordinary point totals. No new provider requests, API spending, auto-scans, region eligibility, or calculator changes. The 38 original advanced failures did not include raw examples, so their precise causes remain unverified; inspect the new diagnostics before making further parser changes. Offline tests cover recorded aliases and synthetic advanced fixtures. Settlement compatibility, player participation and Ontario provenance remain unverified.

### V27 — dated independent roster-reference review

V26 reported 38 conflicting subject-name rows, all `Jaime Jaquez` versus `Jaime Jaquez Jr.`, and 2,112 parsed player prices lacking both provider player IDs and team fields. V27 ships one dated independent reference, using the official NBA player profile (https://www.nba.com/player/1631170/bio, reviewed 2026-12-11), which identifies Jaime Jaquez Jr. with Milwaukee. The shortened alias is explicit, derived from the observed provider data, and applies only to the dated NBA record. No broad suffix stripping, approximate identity matching, or cross-league equivalence is used.

Both the OddsRelay advanced research engine and The Odds API event-level advanced analyzer now hold player prices out of comparisons if no current local roster reference exists; wrong-team or ambiguous matches are excluded. Non-player standard markets retain their previous behavior. OddsRelay additionally requires explicit league/statistic compatibility for NBA, NFL, NHL and MLB; other unclassified player statistics remain unsupported. The roster diagnostics distinguish held prices from rejected input and roster-supported prices. A roster-reference match is not proof of participation, market settlement, or Ontario availability. Counts reflect review rows, not necessarily complete market sets. The 38 recorded name discrepancies can now be normalized when the dated reference is current; the entire provider dataset was not independently checked.

The included roster file is intentionally incomplete: one player only. It expires automatically after the next UTC calendar day and cannot verify later games. `data/roster_reference.json` (schema 1) is an operator-maintained local reference, not a live roster feed. To use independently sourced, current records, update the JSON with `league`, `id` (stable independent ID), `name`, `team`, `observed_on` (UTC date), `source` (HTTPS provenance URL), and optional explicit `aliases`. An optional `ARB_ROSTER_PATH` can point to a separate file; malformed or missing files fail closed. Review each source and record before use. The program does not fetch or authenticate those URLs automatically. Do not enter made-up names or dates to bypass validation. Synthetic tests explicitly supply synthetic records; no test records are installed in the runtime reference file. No automatic roster refresh, additional odds requests, API credits, subscriptions, or Render changes are introduced. Existing tests that previously assumed unverified player comparisons were eligible have been updated for the stricter policy.

### V28 — independent roster importer and coverage status

Run `python3 -m app.roster_import --league nba` from the project directory with the existing requirements installed. For NHL or NFL use `--league nhl` or `--league nfl`, or `--league all` for all three. This is a standalone, manually initiated reference-data import using ESPN's publicly accessible, unofficial site endpoints; it does not contact any odds provider. No automatic fetching, background tasks or changes to scan budgets. The importer requires a recognized full team catalog, matching team/season metadata, recent source timestamps, nonempty rosters and consistent player identifiers. It validates all requested leagues before atomically replacing only those leagues' records. If the endpoint is unavailable or returns an unexpected format, it stops without replacing the file. Existing data in unselected leagues is retained. Source timestamp dates, not assumed refresh dates, determine freshness. No broad suffix removal is used: the previously documented Jaime Jaquez alias remains the only automatically supplied alternate name. `--output` can select another local reference file. A complete team catalog does not prove all eligible players are included; roster membership does not establish game participation or settlement. ESPN is an independent sports-data source, not an official league certification. Its unofficial API may change or become unavailable. A fresh reference is still only valid through the next UTC day under V27's conservative policy. The UI Market comparison → Data quality and coverage now displays counts of stored/current players, current/expected franchises and last observation date even without an odds snapshot. The read-only `/api/roster/status` endpoint exposes the same counts.

Live NBA and NFL response structures were inspected via web sources; this environment could not directly download the full roster dataset. The NHL response format and full end-to-end downloads remain unverified. The ZIP retains the original one-player reference from V27, not fabricated or synthetic roster records. Run the importer locally, review the generated `data/roster_reference.json`, then deploy it if appropriate for your reference-data use. Keep the short-lived verification rules enabled; no odds scan is needed to check roster import status. Synthetic tests cover flat and grouped payloads, validation, complete catalog checks, failed refresh behavior, and coverage expiration.

### V29 — ambiguous roster reference quarantine

The recorded NBA import returned two different same-season team IDs for one player, including the requested club. During full league imports only, such a player is quarantined if every reference has the expected league/season format and every team ID belongs to the validated catalog. The importer does not infer a current affiliation from reference ordering. That identity and matching names are excluded across the entire import; excluded identities are printed. Unknown teams, malformed references, wrong-only team references, duplicate remaining identities and inadequate post-quarantine franchise coverage still abort publication. This is a conservative partial roster, not a complete verified player list. No odds requests are made. Full live import remains unverified.

### V30 — conflicting single team reference quarantine
A same-season reference to a different known franchise now quarantines the player rather than aborting the league. All occurrences of the quarantined ID are removed. Unknown teams, malformed references, insufficient roster coverage and stale or incomplete responses still fail the import. The importer does not infer transfers. Live source consistency remains unverified.

### V31 — free open NFL roster source (replaces V28–30 live importer)

The prior ESPN importer is retired; historical implementation notes above are not current instructions. V31 uses nflverse's published season-level roster CSV, licensed by its publisher under CC BY 4.0 (see `data/OPEN_ROSTER_ATTRIBUTION.md`). Source-specific rights may still apply. No paid subscription or odds API credits required. From the project directory run `python -m app.roster_import --league nfl`. The CLI rejects NBA/NHL/all requests until an appropriate current roster source is validated. The old parser helpers are retained for offline regression tests only. The importer uses current-season release asset metadata, requires a recent release timestamp and matching SHA-256/size, filters active rows, quarantines ambiguous identities, and requires all 32 franchises with plausible counts. Release upload time is a dataset-level freshness proxy, not proof every individual affiliation is current. No odds calls or auto-refresh. Live download has not been tested in the build environment.

A new `data/open_roster_reference.json` file is saved atomically after successful validation. Existing `data/roster_reference.json` is not read by the V31 runtime, overwritten, merged, or redistributed. The runtime checks approved source metadata even for `ARB_ROSTER_PATH` overrides; do not point it to the legacy file. Both files are gitignored to avoid accidental public redistribution; check staged files because ignore rules do not untrack previously staged/tracked files. To deploy roster data, review the source-specific rights and the generated file, include attribution, and explicitly choose a deployment method; code-only deployment has no roster records. No data snapshot is bundled. Roster references expire as before; missing or expired evidence holds player prices for review. Standard markets remain unchanged. NBA/NHL coverage is zero until a suitable independent source is integrated. The roster reference does not establish game participation or settlement.

### V32 — optional NFL reference refresh

V31's NFL source remains the only approved live roster source. Other candidates have unresolved upstream rights or current-roster completeness; no NBA/NHL roster source is enabled. Set `ARB_ROSTER_AUTO_REFRESH=1` in the live server environment to enable one independent roster worker per application process. Keep a single server worker. It checks on startup and every six hours while the service runs; it skips a download when the local complete current-season snapshot is less than 12 hours old by release timestamp. On a failed refresh it keeps the existing file and retries after an hour. Existing expiration rules continue to hold unverified records out of analysis. No odds-provider requests or scans are initiated by the roster worker. Demo mode and explicitly injected/test sources do not start it. Render free instances may sleep; there is no guarantee of a refresh while asleep. The worker resumes on service startup. The existing build-time NFL import can remain configured; runtime refresh does not require a new paid service. If the build-time download fails, the original dependency-only build command can be restored and the optional runtime worker can try again. Dashboard and `/api/roster/status` show the worker state, last attempt/success (API), and next planned check. A successful refresh means a validated data-file update, not proof of participation or settlement.

### V33 — optional Ontario feed evaluation

The sportsbook picker includes the 34 sites from the dated iGaming Ontario sports-betting directory and OLG PROLINE+; older provider-only entries are labelled separately. STX is directory-only (exchange settlement/fees not implemented). Market comparison → Data quality and coverage lists configured and returned sources for each listed site. Returned means a stored snapshot, not a guarantee of freshness, scope or access. Directory source: https://www.igamingontario.ca/en/player/regulated-igaming-market (Dec 9, 2026).

Optional `PROPLINE_API_KEY` enables an on-demand API adapter for only theScore Bet (`thescorebet`), identified by PropLine's docs as the Ontario board. No other regional brands are assumed to be Ontario. NHL/NBA/NFL/MLB moneyline, spread and game-total requests are supported for evaluation; full-game scope, explicit total scope, current delivery timestamps and American odds are checked. Suspended, withdrawn, started, unrecognized and player/period markets are excluded. The adapter is deliberately excluded from the comparison engine pending live validation; inspect it under All odds. No scraping, browser automation, redirects, account logins, or automatic odds requests. Existing providers and NFL roster refresh remain unchanged.

PropLine docs: https://prop-line.com/docs ; pricing: https://prop-line.com/pricing ; terms: https://prop-line.com/terms . Free tier advertises 1,000 requests/day; certain licensed books are paid-only. Keep the app password-protected, don't publish collected snapshots or expose the API key. Only use within provider terms. No live request was made in development; test the response format and actual availability with your own free key before relying on the feed.

### V34 — read-only PropLine feed validation

Market comparison → Data quality and coverage → PropLine feed validation reports complete two-sided market shapes and unique fixture matches to existing stored Odds API, OddsRelay and PingOdds snapshots. Matching uses explicit league, known ordered teams and starts within ten minutes; ambiguous fixtures, stale/invalid quotes, inconsistent market deliveries, conflicting prices, non-complementary lines and integer lines are not counted as complete pairs. Counts for matched markets refer to exact line shapes, not price comparisons. No additional network requests are made by the review. PropLine stays evaluation-only and is not passed into either opportunity engine. The user's thirteen reported NHL team pairings were tested offline with synthetic data; actual cross-provider event overlap and live spreads/totals remain unverified.

PropLine documents full-game scope by default: https://prop-line.com/docs (Period Markets; outcome delivery/withdrawal notes). theScore Bet Ontario house rules describe overtime and shootout treatment for full-game hockey markets: https://sportsbook.thescore.bet/hc/en-us/articles/13873610640013-theScore-Bet-Betting-Rules (Ice Hockey). These do not establish equivalence of every other feed's settlement rules, postponement policy or actual board. No extra books or direct scraping are enabled in this update; Pinnacle's official API is a possible authorized source, but free Ontario access has not been established: https://www.pinnacle.ca/en/api . Keep all provider terms and credential protections in place.

### V35 — Ontario directory and stored feed freshness

The live selection is limited to the 34 sports-betting sites in the dated Ontario directory plus OLG (35 total). The obsolete Unibet catalogue entry is removed. Demo books remain available as explicit simulated observations. The feed freshness table reports stored row counts, not unique markets or verified opportunities. A fresh row requires an upcoming event and a valid provider timestamp within the configured age window. Unknown, future, started and stale rows are reported separately; the latest update is not proof of availability. PropLine remains evaluation-only because matching market shapes does not prove identical settlement rules. No new data provider or automated odds requests are added.

## V36 — Conditional PropLine NHL comparisons

Supersedes the evaluation-only policy for theScore Bet NHL standard markets. Fresh complete pairs must match an unambiguous, ordered Ontario-labelled Odds API fixture within ten minutes and an identical complete half-point spread/total or moneyline shape. Conflicts, incomplete markets, unknown teams, stale quotes, and unmatched fixtures stay excluded. PropLine is never included in the Ontario-only engine. Other PropLine leagues remain evaluation-only. No settlement equivalence, live availability or profitability is established. No new books or API calls are added.

## V37 — Multi-book PropLine audit and batched standard markets

The manual scan requests one bulk PropLine response per selected supported league, with the selected standard market keys and a fixed allowlist of 13 documented bookmaker keys. Sources: https://prop-line.com/docs and https://prop-line.com/odds-api/book/betway (checked 2026-12-12). The existing theScore Bet NHL conditional eligibility is unchanged. Other boards (Bet99, TonyBet, 888 Sport, Bally Bet, DraftKings, FanDuel, BetMGM, BetRivers, Pinnacle, Hard Rock Bet, BetVictor and Betway) are audit-only, not verified Ontario feeds. Some are explicitly foreign and some documented keys may not currently return a board. Do not use them as Ontario substitutes. Paid Bet365 and Caesars, exchanges and unsupported keys are not requested. All 35 directory entries remain visible. Configuration includes audit connections; it does not imply data was returned or eligible.

The Market comparison page has a **PropLine same-book Ontario price audit** table by book and league. It matches complete standard market pairs against the same brand's Ontario-labelled Odds API snapshot, requiring the same normalized ordered teams, start times within ten minutes, exact market/line and price observations within two minutes. Equality compares decimal prices rounded to two places. Missing same-brand references, mismatched prices, inconsistent pairs, ambiguous matches and time gaps are separately reported. This is a diagnostic, not settlement or region verification; nothing from it changes eligibility. NHL, NBA, NFL and MLB are supported for audits; only theScore Bet NHL standard markets retain conditional research eligibility. No new account or environment variable is required. PropLine requests fetch all allowlisted candidate books, irrespective of the selected book subset; selection filters the displayed audit. The three standard markets can be batched in one request rather than three. Existing Odds API and OddsRelay request budgets remain intact. No direct scraping or automatic betting. Live API responses and regional accuracy have not been verified in this release; the tests use synthetic fixtures.

## V38 — Provider scan controls and missing-board diagnostics

- Filters → Scan providers controls new standard scan requests. Select only PropLine to avoid new Odds API and OddsRelay odds requests. Existing fresh cached prices still enter comparisons; no new requests are triggered by changing filters. Explicit advanced event requests are separate.
- Market comparison → Data quality and coverage → PropLine raw-response diagnostics records raw board appearances and outcome counts versus accepted rows from each latest successful fetch. A zero raw count is not a confirmed outage or proof that the provider has no data in other sports.
- Check PropLine coverage is an explicit manual request per selected supported league, using the documented `/v1/coverage/markets` endpoint (three-day coverage). This is not an odds fetch. No raw payloads are retained by the diagnostic. Provider-reported coverage can include in-play events and data delivered within six hours; it does not verify Ontario availability.
- Same-book audit observations retain up to 10,000 distinct quote-pair fingerprints with aggregate labels in process memory; polling identical inputs does not add another observation. Restarts reset the history; observations are not independent samples and cannot verify regional equivalence. History spans all audited markets, not only current market filters.
- Added offline NBA/NFL/MLB fixture and standard-market shape tests. Only previously live-tested theScore Bet NHL standard markets remain eligible for conditional research; other PropLine boards/leagues stay audit-only. No additional books or live coverage were verified in this release. BetVictor's PropLine feed is described as UK in its documentation.
- All scans remain on demand; existing budget checks and directory remain unchanged. No new keys or Render settings needed. No live API requests made during development.

## V39 — Cross-league coverage and independent NFL fixture QA

The **Check all four PropLine leagues** button requests NHL, NBA, NFL and MLB coverage (up to four requests), without fetching odds or using other providers' credits. Results remain visible across league filter changes. A catalogue absence is specific to that provider, league and coverage window.

**Refresh independent NFL schedule** retrieves the nflverse schedule release, checks the asset metadata, SHA-256, size and age, converts Eastern kickoff times to UTC, and retains only upcoming fixture identities for the next 14 days. The reference is in memory and expires after 24 hours or when the upstream asset is over three days old. This checks theScore Bet's stored NFL fixtures without requiring a new odds reference scan. It does not establish price accuracy, regional equivalence, settlement compatibility or enable new comparison markets. No automatic requests, no new API key. Existing NHL comparison rules are unchanged. NBA/NHL independent schedules remain unavailable pending an appropriate source.

Schedule attribution: nflverse contributors, maintained by Lee Sharpe (https://github.com/nflverse/nfldata), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); https://github.com/nflverse/nflverse-data/releases/tag/schedules. ArbCanada filters and normalizes only fixture metadata.

## V40 — Independently matched NFL research and no-result diagnostics

- TheScore Bet NFL standard moneyline, half-point spread and half-point total shapes may enter **conditional Canadian research** only when a current independent nflverse fixture matches uniquely and the same ordered fixture and complete market shape match an Ontario-labelled Odds API reference. NFL fixture matches are bound to event ID, normalized ordered teams and start time. Existing NHL conditions remain unchanged; all other PropLine books and leagues remain evaluation-only. No feed is promoted to verified Ontario status. A schedule match does not verify prices, settlement or province.
- The toolbar now names the configured scan providers selected for the current sportsbook selection. The Opportunities page explains empty results, missing Ontario snapshots, missing NFL schedule references, and exclusion counts, and lists stored supplemental snapshots separately from eligible comparison prices. No additional provider calls occur when these diagnostics are viewed.
- To test the expanded path, refresh the NFL schedule in Market comparison after a restart, select NHL/NFL and standard markets, and explicitly select the desired configured scan providers. Review the existing cost confirmation and quota before a manual scan. The Odds API reference is required for PropLine research; a PropLine-only scan remains insufficient. Positive results are not guaranteed. All previous region, freshness, market-completeness and budget checks remain in force.
- Offline regression tests cover synthetic positive cases and rejected NFL fixture or market matches. No live provider odds were fetched during V40 development. Independent NHL/NBA schedule sources and extra sportsbook feeds are not included in this version; source licensing, scope and region still require verification.

## V41 — Canada-first conditional research

- The Canadian research endpoint no longer requires a duplicate Ontario-labelled quote for the provider-described Canadian/ON PropLine boards (theScore Bet, TonyBet and Bet99, where returned). US, UK, international and unknown-region PropLine boards remain audit-only. Region descriptions are provider descriptions, not independently verified jurisdictions.
- NHL/NBA full-game two-way moneyline, half-point spread and total research requires recognized teams, consistent fixture identity, fresh complete book-market pairs and compatible lines. NFL retains its independent nflverse fixture match requirement. No independent NHL/NBA schedule is added in this release.
- Uniquely matched supplemental-only fixtures can be compared without an Odds API snapshot. Conflicting or ambiguous cross-provider events are not joined. Ontario-labelled results remain separate. Prior strict-mode function behavior remains available to regression tests; the HTTP research endpoint uses Canada-first mode.
- A theoretical positive result still requires distinct books, matching markets and a positive edge. No odds requests were made during testing. Results are conditional; region, executable price, and settlement equivalence have not been established. No additional provider integrations or manual Ontario confirmation tracking are included.


## V42 — Stability and data-quality audit

- Dashboard polling no longer invalidates a slow in-flight automatic refresh. Loading and partial-response states are explicit; Ontario and Canadian research errors are not presented as zero-result successes. The Opportunities view requests the lighter research response, while Market comparison retains full diagnostics. No comparison-eligibility rules changed.
- The NFL schedule reference is cached atomically on disk and restored after a process restart when still current. A stale or corrupt cache cannot establish eligibility. Live deployments with a configured PropLine key attempt a schedule refresh at startup if needed; this is independent of odds scanning and consumes no odds API credits.
- The optional `ARB_NFL_SCHEDULE_CACHE` sets the cache location; otherwise the path is derived from `ARB_DB_PATH`. Render's free ephemeral filesystem may be cleared during redeployment or service replacement, so startup refresh remains a fallback rather than a guarantee of persistence. `ARB_NFL_SCHEDULE_AUTO_REFRESH=0` disables the startup refresh. Manual refresh remains available.
- The Market comparison diagnostics now include same-book OddsRelay CA/ON versus Ontario-labelled price audits, with complete pairs, exact market lines, fixture and timestamp checks, and equal/different displayed prices. Audit observations are deduplicated and remain in process memory; they reset on restart. Neither equality nor the audit establishes region, settlement equivalence, or availability.
- Tested offline with 734 passing tests, including browser regression coverage for a slow dashboard refresh. No live odds were fetched in development. No new paid provider integrations or required environment variables.

## V43 — snapshot and audit persistence

Live mode saves supplemental provider batches and deduplicated price-audit observations under the `ARB_DB` path prefix. Writes use atomic replacement, and write failures are reported without discarding the in-memory snapshot. Cache restore makes no odds requests. Original quote timestamps remain unchanged; expired or started quotes remain ineligible. Quota headers are not restored as current supplemental balances. No new provider integrations or eligibility changes are included. The audit histories retain at most 10,000 distinct observations each and are not proof of regional or settlement equivalence.

Local process restarts can restore files if the filesystem remains available. Render Free web services have ephemeral storage, including during spin-down and redeploy. For durable retention, optionally attach a persistent disk on a paid service at `/var/data` and set `ARB_DB=/var/data/arbcanada.db` in Render Environment. Keep the single-instance deployment. The default free configuration is unchanged and no paid resources are provisioned automatically. Existing ephemeral data is not migrated by setting this path. Provider licensing must permit retaining snapshots. See https://render.com/docs/disks and https://render.com/docs/free. Historical prices are not current prices. The snapshot cache does not save provider credentials.

## V44 — comparison performance

- Bounded normalization caches reuse repeated team, league, bookmaker and timestamp parsing; fixture-review indexes restrict matching to the same source and signature, and complete shapes are computed once. The research endpoint reuses the eligibility review for diagnostics rather than running it twice.
- A bounded, process-local calculation cache reuses the core results for the same published snapshot objects, selected markets/books/leagues, ROI threshold and independent NFL matches. Cache entries expire within 60 seconds or earlier at any upcoming quote activation, quote expiry or game start. Advanced analysis and detailed price audits still run separately. No new odds requests are made by calculation or cache refresh. Existing Canadian/ON scope, freshness and matching rules are unchanged.
- The dashboard reports total refresh time, research core time and cache hit/miss. Local synthetic benchmark (37,860 input records, 20,460 comparable prices, fixed clock and hash seed): V43 median core calculation 1.584 s; V44 median 0.556 s; cached result lookup/copy 0.00949 s. Core comparison and detailed diagnostic output digests matched across versions for this synthetic workload. This is not a Render latency benchmark or a live feed check.
- Offline regression suite: 742 passed. Existing Render settings and provider credentials are unchanged. No independent NBA/NHL reference sources or new sportsbook feeds are added in this performance release.

## V45 — independent fixture and per-book coverage diagnostics
- Market comparison has manual NBA and NHL schedule refresh controls. They read public league schedule JSON only, not odds. Sources: https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json and https://api-web.nhle.com/v1/schedule/{date}. The endpoint schemas are based on published community documentation; access and current response compatibility have not been verified on Render. Checks retain only normalized upcoming fixture IDs, team names and UTC times in memory. The seven-day view is current for at most 12 hours after retrieval; this is retrieval freshness, not upstream publication freshness. No automatic requests or price eligibility changes. After restart, refresh manually. Unmatched and ambiguous fixtures are diagnostic and do not establish settlement or regional equivalence.
- The eligible price coverage table breaks down the existing standard-market research pool by canonical sportsbook, winning source for each complete book-market group, league and market. It is not raw provider coverage or proof of Ontario availability.
- Standard research market views and mathematical results share a single candidate enumeration instead of doing the same work twice. Existing filters and caches are unchanged. The extra detailed fixture checks are only performed for detail requests. 
- Provider documentation reviewed: https://oddsrelay.io/coverage/canada and https://the-odds-api.com/sports-odds-data/bookmaker-apis.html. Bet365 and Caesars coverage outside Canada does not establish a Canadian feed; neither is newly integrated. Existing Ontario/Canadian labels and audits are unchanged. No new credentials needed. 

## V46 — automatic schedule checks and NBA fallbacks

- In live mode, NBA and NHL schedule workers start independently without blocking dashboard startup. They check for refresh every five minutes, refresh successful snapshots after six hours, and retry failed attempts after 30 minutes. NFL's existing automatic startup check now also checks every 30 minutes while the service runs (its existing 24-hour retrieval and upstream freshness checks remain). Manual buttons are optional. No automatic odds scans are enabled or added. Demo/test modes do not start the new network workers.
- NBA attempts its original public CDN, the alternate `scheduleLeagueV2_1.json` CDN, then dated ESPN NBA scoreboard responses for the seven-day window (https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard). The ESPN interface is undocumented and may change or be unavailable. Only schedule fields are used; no odds metadata is stored or used. Failures retain the prior snapshot, and HTTP/network/schema failure categories, fallback source and cache status are shown. NBA/NHL remain diagnostic only and do not change market eligibility. Current refers to retrieval within 12 hours, not proof of upstream publication freshness.
- NBA and NHL cache files are written atomically beside the configured database path (optional `ARB_LEAGUE_SCHEDULE_CACHE` prefix); invalid files are ignored. `ARB_LEAGUE_SCHEDULE_AUTO_REFRESH=0` disables the new automatic workers. Existing `ARB_NFL_SCHEDULE_AUTO_REFRESH` behavior is retained. Free Render files may disappear on redeploy or restart and workers do not run while the service is asleep; the startup worker restores or fetches as needed when the service wakes.
- The current Render NBA failure's exact cause is unknown. Live endpoint access was unavailable in the build environment; fallback behavior is tested with synthetic responses and must be confirmed on Render. No credentials or additional odds-provider requests are needed for the schedule checks.

### V47 — responsive scans and on-demand diagnostics
- Scan progress appears immediately and counts completed/skipped request groups (including the Ontario group); the elapsed clock updates every second. Ontario and supplemental requests can overlap. Supplemental calls stay sequential to preserve the existing provider lock and token budget.
- Scan fetches use `summary_only=true`, with one authoritative server-side quote per OddsRelay fetch; full snapshots remain on the server. A skipped quote never fetches prices. Missing/uncertain charge receipts stop further OddsRelay requests within that scan. The standalone cost preview is unchanged.
- Billing details collapse after a scan. Market comparison tables display 50 rows per page within the existing result limit. Detailed audits are fetched on opening Data quality and coverage, cached within existing freshness boundaries, and exportable as JSON. While diagnostics are open, automatic dashboard refresh pauses; close them to resume. The report reflects the captured data and is not proof of current odds or settlement equivalence.
- V47 does not change fixture eligibility or add providers. It does not guarantee instant external responses. The uncached comparison engine and excluded NFL records need further investigation. No new environment variables or subscription are required.
- Offline regression suite: 757 tests passed, including mocked browser tests. Live Render timings are not yet measured.

### V48 — scan timing and immediately available diagnostics

- The last-scan timing panel records browser request duration for each submitted operation and, for supplemental successes, server-side quote, network plus JSON decoding, local processing and atomic cache-write durations. Requests that overlap should not be added together to estimate wall time. No extra provider calls are made by timing instrumentation.
- The quick diagnostic report is available on the main dashboard without opening or completing the detailed audit. It records available summary data, directory, coverage, stage timings and last scan timings. A quick report may be partial; the full report remains under Data quality and coverage.
- Supplemental snapshots are still written atomically after every successful fetch. Batch-by-batch JSON encoding reduces serialization overhead; timestamp normalization in the directory is bounded and cached, but freshness classifications are recomputed. The calculation timing now separates fixture checks, cache lookup, computation, cache publication and detailed/roster work.
- Existing regional and market validation, quotas, request sequencing and scan controls are unchanged. No new books or subscriptions were enabled. Coverage gaps are now explicitly listed in the detailed diagnostics. The public OddsRelay Canada catalogue (https://oddsrelay.io/coverage/canada) does not establish Canadian Bet365 or Caesars coverage; PropLine documents additional plan requirements (https://prop-line.com/docs). STX is an exchange, not an ordinary sportsbook; exchange records remain excluded. LeoVegas is listed in the existing optional PingOdds catalogue but is not configured on the reported deployment. A catalogue name alone is not evidence of live or regionally compatible prices.
- Offline synthetic cache-write benchmark (32,000 rows): median 0.324 s old vs 0.064 s new in the build environment. This is not a live Render benchmark, and full scan and uncached comparison latency still require measurement. The full detailed audit can still be slow.

### V49 — OddsLink manual coverage validation

Set `ODDSLINK_API_KEY` in the server environment. Open **Validate OddsLink**, then **Run validation**. A local status request does not contact OddsLink. The manual run checks account allowance and then at most three pre-match fixture calls (NHL/NBA/NFL), spaced at least 1.1 seconds apart; it stops on errors without retrying. It requires at least three confirmed remaining requests. No scheduled requests or changes to existing comparisons. Download the separate validation JSON for review. All five documented books (bet365, caesars, 888sport, pinnacle, hardrock) remain audit-only; ToonieBet is not listed. Timestamp and field presence are diagnostic, not evidence of settlement or regional equivalence. API documentation: https://oddslink.app/docs/ .

### V50 — OddsLink individual-record audit
The existing manual validation also retains up to 30,000 valid outcome records from the same responses (invalid shapes are still counted in coverage). Filter the separate price audit by book, league, market, team/outcome or exact signed line; 50 rows per page. Decimal prices are preserved; American display is rounded. Provider timestamps are retained and age/started status recalculated when rendering the table. The validation JSON includes the captured records and count omitted by the cap. No additional provider requests are made for viewing, filtering or exporting. Records are held in memory for the last validation only; a restart or deployment requires a new manual validation. No OddsLink records enter the Canadian research engine.

### V51 — Optional OddsLink audit workflow and STX coverage inspection

- The unchecked-by-default **Include OddsLink audit in next scan** control adds the existing three-league, five-book audit to a user-confirmed scan. It resets after confirmation, uses the same account allowance check and 60-second cooldown, and does not add OddsLink records to Canadian or Ontario calculations. The scan response is summary-only; individual records remain available from the existing audit dialog. Audit snapshots are in memory, not guaranteed to survive a restart.
- The directory lists OddsLink as audit-only for the five supported books when its key is configured; returned means valid outcomes were observed in the latest audit, not that the region or settlement is verified. Reported manual matches are useful observations, not feed certification.
- **Additional feed coverage** displays STX raw-board counts from normal OddsRelay response pages, including zero counts. The existing parser excludes STX exchange records from the research engine. No extra OddsRelay call is made; the inspection does not establish exchange liquidity, regional provenance, or complete coverage. No new paid plan or credential is required.
- Betinia, ComeOn!, LeoVegas, Monopoly, Swiper, Titan Play and ToonieBet remain without confirmed accessible integrations. No coverage is inferred from common ownership or platform software.

### V52 — Bounded snapshot serialization reuse

Supplemental cache writes now reuse the encoded rows of unchanged published batches (24 MiB maximum retained encoded data). Each changed batch is serialized anew; summary fields are always serialized again. The existing version-1 JSON format, synchronous atomic replacement and write failure behavior are retained. No additional requests, provider concurrency, eligibility or regional classification changes. Free Render storage is still ephemeral across deploys. On an isolated synthetic 60,000-row, 12-batch benchmark (one batch changed per write), median write time was 111.1 ms before and 18.0 ms after; actual Render performance may differ. Research engine and STX exchange validation remain unchanged.

Coverage research (2026-12-12, catalogue claims only): Betstamp advertises a TitanPlay feed (https://www.betstamp.com/odds/TitanPlay); SmartStake advertises Betinia, Swiper and ToonieBet (https://www.smartstake.app/odds-api); Betstamp and PredictionData documentation group those three with other Altenar brands under provider 345 (https://www.betstamp.com/docs/api and https://www.predictiondata.io/docs/api). No permanently free, separate Ontario feeds have been confirmed. OddsPapi's Betinia DK feed is Danish, not Ontario. No new feeds enabled; do not substitute another brand's data.


## V53: Betinia DK sample
Set ODDSPAPI_AUDIT_API_KEY for the separate manual audit. This does not enable the existing global OddsPapi scanner. Sample at most two upcoming NHL moneyline fixtures; never mix with Canadian data. No retries or automatic calls. Remaining quota is conservative. ToonieBet remains unavailable; shared Altenar catalogue identifiers are not distinct brand feeds.

### V54: Independent OddsLink audit review

The existing OddsLink validation dialog now includes a read-only review against cached independent NHL/NBA/NFL schedules. It reports unique fixture matches, ambiguity, out-of-window/missing references, started fixtures and timestamp-valid outcomes on matched fixtures. Checks use only existing snapshots and do not call any provider. The exported report includes the review. Counts do not establish provincial availability, market compatibility or settlement equivalence. Pinnacle and the other OddsLink feeds remain audit-only; STX remains an exchange coverage audit. No keys or subscriptions are added. 

The OddsLink dialog also has an optional manual observation log, limited to 200 entries in local browser storage (with JSON export). No observation grants data-feed eligibility. Browser storage may be cleared or unavailable, and notes are not sent to the server. 

### V55: OddsLink market-shape and timestamp diagnostics

The independent review now includes counts of two-sided market shapes, incomplete lines, duplicate sides and unrecognized outcomes on fresh, independently matched fixtures. Spread lines are grouped by the home-side handicap, totals by exact point, and moneyline sides by normalized team identity. These are structural diagnostics only, not proof of settlement or market compatibility. Timestamp failures are broken down into stale, missing/invalid and future timestamps for all stored outcomes. Review elapsed time is shown; repeated identities and timestamps are memoized within the review, and fixtures are indexed by league/book. Existing manual observation history and export are unchanged. The audit remains read-only and uses no additional provider calls. Existing Canadian calculations and provider scan ordering are unchanged; no STX exchange integration is added. Restarting the service can clear in-memory audit snapshots.

### V56: Actionable OddsLink review exceptions

The local review lists the first 200 exceptions with book, fixture ID, reason, market, line, observed sides or timestamp age as applicable. Full exception counts and the omitted-detail count are included in the export. Group counts and outcome counts are separate units; the same underlying issue can contribute to both. Spread group lines use the home-side handicap. Raw invalid provider outcomes discarded by the ingest parser remain counted in the coverage summary, not in the stored-row review. The eligibility field explicitly reports that jurisdiction and settlement remain unverified. No OddsLink records are promoted. Market timestamps are parsed and formatted once per market rather than once per outcome; the complete scan and research calculation have not been benchmarked in this release. No additional network calls, credentials, or changes to STX are introduced. Existing in-memory audit snapshots can disappear on redeployment; no repeat audit is necessary solely for this release.

### V57: STX metadata diagnostics and cache-boundary optimization

Regular OddsRelay responses now expose metadata-presence counts for STX in Additional feed coverage. No extra calls, no raw exchange values and no change to research eligibility. Candidate field spellings are not a verified provider schema; nested or differently named fields may be missed. Old snapshots show counts only until refreshed. Cache deadline computation deduplicates repeated timestamp pairs and reuses the same deadline for core/detail publication within a request. This preserves timestamp activation and expiration boundaries. Regional and settlement verification remain outstanding for OddsLink; exchange semantics and availability remain unverified for STX.

### V58 — OddsLink conditional inclusion
In live mode all five OddsLink brands are enabled for conditional Canadian research at the operator's request, based on user-reported Ontario sample comparisons. This is not provider-certified jurisdiction or settlement. Set `ODDSLINK_RESEARCH_ENABLED=0` to restore audit-only mode (demo defaults to audit-only). No new calls occur automatically. Use Include OddsLink in next scan or Run validation to refresh the in-memory snapshot. Independent current fixture matching, complete two-sided non-push markets, consistent timestamps, freshness and no explicit conflicting region fields are required. The Ontario-labelled results remain separate. STX and Betinia DK remain audit-only. The preceding version notes describe historical behavior.

### V59 — response/display expiry and dashboard diagnostics
The All upcoming date filter now rejects started or unknown-start events. Comparison and opportunity rows are checked again against quote ages and start times before display, and expired rows are removed locally while a refresh or dialog is open. The calculator closes if its snapshot expires; failed dashboard refreshes clear old results. API comparison and opportunity responses independently recheck freshness and starts at response time, without changing cached calculation metrics or existing feed eligibility. The request timing table opens after a scan and rejection reasons are accessible on the results page. The directory distinguishes configured sources from non-audit sources (catalogue counts, not live coverage) and lists the separate Danish Betinia audit only if its key is configured. Directory timestamp tracking avoids repeatedly parsing the last-known timestamp. No extra odds requests, regional or settlement claims, or provider eligibility changes. The cause of the specific V58 expired display was not reproduced against live data; the safeguards were tested using an offline browser clock. Full end-to-end scan/calculation latency was not benchmarked in V59.

### V60 — editable simulation odds and diagnostic fallback
The existing calculator accepts editable odds in the selected American or decimal format and recalculates its hypothetical values on input. Invalid odds clear the computed result; resetting restores the exact snapshot values (including original decimal precision). Manual values are scoped to the open dialog and never modify a provider snapshot, market eligibility, expiry checks, or results. Quick diagnostics can be viewed/copied as plain JSON without depending on the browser download mechanism; the report version is corrected. Detailed diagnostics have a shorter client timeout and request status indicates whether OddsLink was selected; the optional request remains opt-in. Rejection details are expanded and the results page shows the locally eligible OddsLink count. Directory construction avoids allocating unused nested dictionaries per observed row, and private cache copies are made outside the lookup lock. No new providers or changes to eligibility, quota limits, or settlement assumptions. Live Render timing and the exact cause of the blocked download are not verified by offline tests.

### V61 — Optional budget control and isolated portfolio demo

Live provider selections, request construction, pricing logic, market eligibility, regional/settlement qualifications and expiration rules are unchanged from V60. The existing Scan providers dialog has a convenience toggle to pause or restore OddsRelay for future **standard** scans, without changing any sportsbook, league or market selections. The setting is opt-in and uses the existing persistent provider-selection mechanism. Pausing is not a replacement feed: unique OddsRelay coverage disappears when its snapshots expire. Advanced requests are separate; existing budget limits remain. No new subscriptions or automatic requests are introduced.

Open Portfolio demo (the `/demo` route) for a standalone synthetic data-quality walkthrough. It has no real bookmaker records, API calls, stored credentials, external dependencies or live backend calculations. It is protected by the same authentication as the rest of the live service. To share a public recruiter demonstration without sharing credentials or consuming provider quota, publish **only `static/demo.html`** on a separate static site or open it as a local file. Do not publish the private live service, `.env`, provider snapshots or API keys. The demo is illustrative, not a benchmark or replay of the Python engine. V61 does not add or replace data providers, and live performance/coverage have not been independently reverified.

## V65 — Portfolio dashboard

Replaces the public teaching demo with a self-contained React dashboard, fictional league and provider filters, sample calculator, local scan progress and collapsed diagnostics. Adds a reproducible offline build and browser coverage. The live dashboard, API adapters, comparison engine, budgets and authentication remain unchanged. Re-run the existing GitHub Pages workflow to publish the new demo.
