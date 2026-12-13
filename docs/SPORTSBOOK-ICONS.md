# Website icons for the modern React pilot

Optional V69 pilot patch; no backend or portfolio demo changes. It displays website favicons (not necessarily complete or current wordmark logos) beside actual sportsbook names in the Opportunities table. Fictional Demo Book entries remain neutral. Missing or failed images fall back to text. Website domains are based on the iGaming Ontario sports-betting directory and OLG; they do not establish odds-feed jurisdiction. Icons are acquired through Google's favicon service at local build time, and PNGs are embedded in the compiled script. No runtime third-party image requests or odds requests are added. No external images are bundled in this patch because the build environment has no network access. Review icon identity and usage rights before deploying or sharing; a locally downloaded icon can be stale or generic.

Run from the project root on the existing pilot branch:

```sh
python3 scripts/fetch_book_icons.py
(cd frontend && npm run build)
python3 scripts/activate_modern_ui.py
```

For manually supplied licensed artwork, put a PNG (24–512 px on each side, at most 96 KiB) under `frontend/book-icons/<book-id>.png` and rerun the same steps. For example, `frontend/book-icons/fanduel.png`. Local files take precedence over the favicon service. To remove previously cached images, reset `frontend/src/book-icons.json` to `{}` before fetching or rebuilding. The activation script can now update an already active pilot. The older React 16 baseline and other dashboard tabs are not changed.

## V71 missing-icon retry

The default command retries missing entries only, keeping cached valid PNGs. Use `--refresh-all` to recheck every identity. Alternate hostnames and common PNG icon paths are attempted when the favicon service has no image. These are best-effort website icons, not guaranteed official logos. If a retry still fails, use the fallback badge or provide licensed PNG artwork manually.
