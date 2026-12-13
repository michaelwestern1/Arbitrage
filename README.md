# ArbCanada

**Full-stack sports data analytics platform for Canadian markets.**

[**Try the interactive demo →**](https://michaelwestern1.github.io/Arbitrage/)

React 19 · Vite · Tailwind CSS · Python · FastAPI · SQLite · GitHub Actions · Render

![ArbCanada dashboard with fictional data](docs/demo-preview.png)

## What I built

- Integrated **4 REST APIs** into a unified dashboard with 27 research-enabled sportsbook identities in its catalogue.
- Built a cross-provider event matching and validation pipeline that processed **34,240 comparable price records** in one observed scan.
- Reduced median cache serialization time by **85.7%** in a 60,000-record offline benchmark.
- Built responsive React components, interactive filters and calculators, and an automated regression suite with **803 passing tests** in V73 local testing and successful GitHub Actions checks.

**How it works:** API adapters → normalize and validate → cache → FastAPI → React dashboard.

[Architecture](docs/ARCHITECTURE.md) · [Benchmarks](docs/BENCHMARKS.md) · [Local setup](docs/CONFIGURATION.md)

*The public demo uses fictional data, runs entirely in the browser and needs no API keys. The live application is deployed separately on Render. Provider coverage varies; comparisons are conditional.*
