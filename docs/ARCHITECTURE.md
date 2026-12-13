# Architecture

## Component boundaries

```mermaid
flowchart TD
    UI[Dashboard: React 19 / Vite + JavaScript controller] --> API[FastAPI routes]
    API --> SRC[Provider adapters / coverage]
    SRC --> EXT[Third-party data APIs]
    SRC --> SNAP[Published snapshots]
    SNAP --> DISK[Atomic JSON snapshot cache]
    SNAP --> VALID[Normalize and validate fixtures, markets and timestamps]
    REF[Independent league references] --> VALID
    VALID --> COMP[Conditional comparison engine]
    COMP --> CACHE[Bounded time-sensitive calculation cache]
    CACHE --> API
    API --> DB[SQLite history]
    DEMO[Standalone synthetic HTML demo] -. separate; no API access .-> LOCAL[Browser-only React dashboard and fixture validation model]
```

The diagram is a conceptual data-flow view. Not every route writes history or passes through every cache. Provider data is not guaranteed to be regionally compatible.

| Module | Responsibility |
| --- | --- |
| `static/index.html` | Legacy scan orchestration, filters, dialogs, diagnostics and calculator |
| `static/opportunities.js` | Compiled React 19 components: results, sportsbook and league/market filters |
| `frontend/` | React 19 source, Vite build and Tailwind CSS utility integration |
| `app/main.py` | API routes, scanner lifecycle, authentication and asset delivery |
| `app/sources.py`, `app/coverage.py`, `app/propline.py`, `app/oddslink_audit.py` | Primary and supplemental provider integration, snapshots and audit metadata |
| `app/combined.py`, `arbcanada/engine.py` | Canonical matching and conditional mathematical comparison logic |
| `app/fixture_reference.py`, `app/league_reference.py` | Independent reference matching and schedule validation |
| `app/cache_io.py`, `app/calculation_cache.py`, `app/store.py` | Atomic snapshot persistence, bounded derived-result cache and SQLite history |
| `portfolio/demo.template.html` | Standalone React demo source, sample fixture validation, filters and calculator |
| `scripts/build_portfolio_demo.py`, `static/demo.html` | Offline build and single-file distributable; no provider calls |

## Decisions and trade-offs

- **Source separation:** retain explicit provider and regional labels rather than silently treating every source as Ontario data.
- **Conservative matching:** unknown leagues, ambiguous matches, incompatible lines and unsupported outcomes are excluded. This prioritizes data integrity over recall.
- **Cache boundaries:** cached calculations must expire at time-sensitive boundaries. Snapshot row lists are replaced, not mutated, allowing safe serialization reuse. Atomic replacement avoids partially written JSON.
- **Cost visibility:** scans are explicit and subject to provider budgets. Stored snapshots are used for diagnostics and filtering without additional odds requests.
- **Incremental frontend:** React results and filter components avoid rewriting working scan logic. This creates a mixed runtime and is not equivalent to a full SPA.
- **Portfolio isolation:** the static demo models validation and sample market comparisons using fictional records, with a reactive American-odds calculator using the live calculator’s rounding and allocation functions, and simulated scan progress. It does not call or expose the live service. The single-file build embeds the existing MIT-licensed React runtime and uses a restrictive content security policy; no external resources are needed.

## Frontend status (V73)

The deployed frontend uses React 19 components built with Vite, with Tailwind CSS utilities and existing CSS. FastAPI serves the compiled assets. The HTML/JavaScript controller still owns scan orchestration, state, some views and the calculator; this is an incremental migration, not a full React SPA. See [modern frontend notes](MODERN-FRONTEND.md) for build instructions.

The separate public demo embeds the older MIT-licensed React runtime for a reproducible offline single-file build. It mirrors the compact dashboard visually, with simulated snapshots, opportunity and low-margin samples, all odds and validation records. It does not run the production API or use live provider assets.
