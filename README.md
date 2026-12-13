# ArbCanada

**Full-stack Canadian sports data analytics platform**

React · JavaScript · Python · FastAPI · SQLite

[**Try the interactive demo →**](https://michaelwestern1.github.io/Arbitrage/) · [Architecture](docs/ARCHITECTURE.md) · [Benchmarks](docs/BENCHMARKS.md)

ArbCanada combines sports odds from multiple APIs into one dashboard, with cross-provider event matching, market comparison and data validation.

![ArbCanada interactive portfolio dashboard](docs/demo-preview.png)

*The public demo uses fictional data and runs entirely in the browser. No API keys required.*

## Highlights

- **4** core REST API integrations and **27** configured research-enabled sportsbook identities.
- **34,240** comparable price records processed in one observed scan.
- **85.7%** reduction in median cache serialization time in a 60,000-record offline benchmark.
- Responsive React components, filtering, editable odds calculator and automated regression tests.

## How it works

API adapters → normalize events and markets → validate and cache records → FastAPI → React dashboard.

The backend uses Python and SQLite; the frontend combines React 16 components with JavaScript. The live service runs on Render. The standalone demo is hosted on GitHub Pages and does not access the live service.

## Getting started

Open the [online demo](https://michaelwestern1.github.io/Arbitrage/) or download `static/demo.html` and open it in a browser.

For local backend setup, API keys, deployment and testing, see the [configuration guide](docs/CONFIGURATION.md). Live mode requires your own provider credentials. Never commit API keys.

[Architecture](docs/ARCHITECTURE.md) · [Benchmark methodology](docs/BENCHMARKS.md) · [Changelog](docs/CHANGELOG.md)

*Personal engineering project. Coverage varies by provider; live results are conditional mathematical comparisons, not confirmed offers or guaranteed returns. The cache benchmark measures a local component, not total scan time.*
