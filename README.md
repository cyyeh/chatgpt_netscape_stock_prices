# Nasdaq: Netscape vs ChatGPT

A side-by-side chart comparing the Nasdaq Composite's performance after Netscape's release (1994-12-19) versus after ChatGPT's release (2022-11-30). The build downloads and validates the FRED CSV, then publishes it beside the page so the browser can load it from the same origin.

## Live site

Deployed to GitHub Pages on each push to `main` and refreshed on weekdays by GitHub Actions.

To enable Pages on your fork:

1. Push the repo to GitHub.
2. Go to **Settings → Pages**, set **Source** to **GitHub Actions**.
3. The `.github/workflows/pages.yml` workflow will build and publish on the next push, on `workflow_dispatch`, and at 23:30 UTC each weekday.

GitHub automatically disables scheduled workflows in public repositories after 60 days with no repository activity. If that happens, re-enable the workflow from the Actions tab or trigger `workflow_dispatch`; use an external scheduler if unattended refreshes must continue through long inactive periods.

## Local development

Requires Python 3.10+ and `curl`.

```bash
python3 main.py
```

Open <http://127.0.0.1:8000/>. The server downloads and validates the FRED CSV once at startup, then exposes it as `/nasdaqcom.csv`. The browser loads that same-origin file, computes both series, and renders the SVG chart client-side.

## Static build

To regenerate the static site under `./dist/` (what GitHub Pages serves):

```bash
python3 build_static.py
```

Outputs `dist/index.html`, `dist/app.js`, and `dist/nasdaqcom.csv`.

## How it works

1. The build downloads FRED `NASDAQCOM` with retry and validates its header, unique trading-date count, required history, and freshness.
2. GitHub Pages publishes the CSV beside the page as `nasdaqcom.csv`.
3. The browser fetches that same-origin file, avoiding FRED's missing CORS header and unreliable public CORS proxies.
4. JavaScript parses the CSV, builds two normalized percent-change series (Netscape 1994-12-19 → 2000-03-10, ChatGPT 2022-11-30 → today), and renders the inline SVG chart.

## Why bundle the CSV?

FRED does not send `Access-Control-Allow-Origin`, so browsers cannot fetch its CSV directly from GitHub Pages. Public CORS proxies are also rate-limited and can fail independently. Fetching during the GitHub Actions build and publishing the validated CSV on the site's own origin removes both runtime dependencies. If FRED is temporarily unavailable, the build fails and the previously deployed Pages artifact remains live.

## Tests

Run the JavaScript data pipeline tests and Python build/server tests:

```bash
node test_app.js
python3 -m unittest -v test_build_static.py test_main.py
```

The tests cover FRED/Stooq parsing, series construction, SVG rendering, same-origin source selection, build-time CSV validation, artifact generation, and local CSV serving.

## Data sources

- [FRED NASDAQCOM](https://fred.stlouisfed.org/series/NASDAQCOM), downloaded during the build and served from the site's own origin

## Files

| Path | Purpose |
| --- | --- |
| `main.py` | Local server: downloads the CSV once and serves the page, `/app.js`, and `/nasdaqcom.csv` on `:8000` |
| `nasdaq_data.py` | Server-side FRED downloader and CSV validator |
| `static/app.js` | Browser code: same-origin fetch + parse + series + SVG render |
| `test_app.js` | Node smoke test for `static/app.js` |
| `test_build_static.py` | Build/download regression tests |
| `test_main.py` | Local same-origin CSV route regression test |
| `build_static.py` | Static site builder — writes the page, JS, and CSV to `dist/` |
| `.github/workflows/pages.yml` | Build + Pages deploy |
| `.gitignore` | Excludes generated `*.html`, `*.json`, `*.csv` and `dist/` |
