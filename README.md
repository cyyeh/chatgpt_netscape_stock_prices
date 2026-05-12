# Nasdaq: Netscape vs ChatGPT

A side-by-side chart comparing the Nasdaq Composite's performance after Netscape's release (1994-12-19) versus after ChatGPT's release (2022-11-30). The page is fully server-rendered — the browser never fetches FRED, Stooq, Yahoo, or any external API.

## Live site

Deployed to GitHub Pages and rebuilt daily by GitHub Actions.

To enable Pages on your fork:

1. Push the repo to GitHub.
2. Go to **Settings → Pages**, set **Source** to **GitHub Actions**.
3. The `.github/workflows/pages.yml` workflow will build and publish on the next push, on `workflow_dispatch`, and once per day.

## Local development

Requires Python 3.10+ and `curl`.

```bash
python3 main.py
```

Open <http://127.0.0.1:8000/>. The script downloads the Nasdaq Composite daily close CSV at startup, computes both series, renders an inline SVG chart, and serves the page.

To refresh: stop with `Ctrl+C` and run the command again.

## Static build

To regenerate the static site under `./dist/` (what GitHub Pages serves):

```bash
python3 build_static.py
```

Outputs `dist/index.html` plus the CSV and metadata JSON.

## How it works

1. Download the Nasdaq Composite daily close CSV via `curl -4 -L --http1.1` (with a `urllib` fallback).
2. Build two normalized percent-change series: Netscape (1994-12-19 → 2000-03-10) and ChatGPT (2022-11-30 → today).
3. Render an inline SVG chart and a small dashboard into a single HTML file.
4. Serve locally, or copy to `dist/` for GitHub Pages.

## Data sources

- Primary: [FRED NASDAQCOM](https://fred.stlouisfed.org/series/NASDAQCOM)
- Fallback: Stooq Nasdaq Composite CSV (`^NDQ`, `^IXIC`)

## Files

| Path | Purpose |
| --- | --- |
| `main.py` | Local server: downloads CSV, renders HTML, serves it on `:8000` |
| `build_static.py` | Static site builder for GitHub Pages — writes to `./dist/` |
| `.github/workflows/pages.yml` | Daily build + Pages deploy |
| `.gitignore` | Excludes generated `*.html`, `*.json`, `*.csv` and `dist/` |
