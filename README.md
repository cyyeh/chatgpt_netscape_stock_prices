# Nasdaq: Netscape vs ChatGPT

A side-by-side chart comparing the Nasdaq Composite's performance after Netscape's release (1994-12-19) versus after ChatGPT's release (2022-11-30). The CSV is fetched in the browser at page load — nothing is prebuilt server-side.

## Live site

Deployed to GitHub Pages on each push to `main`.

To enable Pages on your fork:

1. Push the repo to GitHub.
2. Go to **Settings → Pages**, set **Source** to **GitHub Actions**.
3. The `.github/workflows/pages.yml` workflow will build and publish on the next push, and on `workflow_dispatch`.

## Local development

Requires Python 3.10+.

```bash
python3 main.py
```

Open <http://127.0.0.1:8000/>. The server returns a static HTML shell; the browser then fetches the Nasdaq Composite CSV from FRED (with Stooq fallback), parses it, computes both series, and renders the SVG chart client-side.

## Static build

To regenerate the static site under `./dist/` (what GitHub Pages serves):

```bash
python3 build_static.py
```

Outputs `dist/index.html`. No CSV or metadata is written — the page fetches data at runtime.

## How it works

1. The page loads with an empty chart shell. JS lives in `static/app.js` (also inlined into the served HTML, so the page works without a separate request).
2. The browser tries each data source in order until one succeeds: FRED direct, Stooq direct, then FRED/Stooq routed through several CORS proxies (`api.allorigins.win`, `api.codetabs.com`, `corsproxy.io`).
3. JavaScript parses the CSV, builds two normalized percent-change series (Netscape 1994-12-19 → 2000-03-10, ChatGPT 2022-11-30 → today), and renders the inline SVG chart.

## Why the CORS proxies?

FRED and Stooq don't send `Access-Control-Allow-Origin`, so a direct browser fetch from a different origin (e.g. GitHub Pages) gets blocked. The page falls back through public CORS proxies that re-emit the CSV with permissive headers.

For a reliable, self-controlled CORS origin you can deploy the tiny **Cloudflare Worker** under `cf-worker/`. It is an allowlist-only proxy (three fixed upstream URLs, edge-cached for 1 hour). After deploy, set `CF_WORKER_URL` in the environment when rendering / building and the Worker's three routes get pushed to the top of the source list automatically. See `cf-worker/README.md` for deploy steps.

Source order (first success wins):

1. Cloudflare Worker routes (only if `CF_WORKER_URL` is set)
2. Direct FRED / Stooq (in case CORS is ever enabled or the origin is allowed)
3. FRED / Stooq via public proxies: `api.allorigins.win`, `api.codetabs.com`, `corsproxy.io`

## Tests

JS data pipeline (parse, series build, SVG render) has a Node smoke test:

```bash
node test_app.js
```

It feeds synthetic FRED- and Stooq-shaped CSVs into the same functions the browser runs.

## Data sources

- Primary: [FRED NASDAQCOM](https://fred.stlouisfed.org/series/NASDAQCOM)
- Fallback: Stooq Nasdaq Composite CSV (`^NDQ`, `^IXIC`)
- CORS routing: `api.allorigins.win`, `api.codetabs.com`, `corsproxy.io`

## Files

| Path | Purpose |
| --- | --- |
| `main.py` | Local server: serves the static HTML shell + `/app.js` on `:8000` |
| `static/app.js` | Browser code: fetch + parse + series + SVG render |
| `test_app.js` | Node smoke test for `static/app.js` |
| `build_static.py` | Static site builder — writes `dist/index.html` and `dist/app.js` |
| `cf-worker/` | Optional Cloudflare Worker CORS proxy (see its README) |
| `.github/workflows/pages.yml` | Build + Pages deploy (forwards `CF_WORKER_URL`) |
| `.gitignore` | Excludes generated `*.html`, `*.json`, `*.csv` and `dist/` |
