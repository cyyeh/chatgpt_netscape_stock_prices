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

1. The page loads with an empty chart shell and embedded JavaScript.
2. The browser fetches the Nasdaq Composite daily close CSV from FRED, falling back to Stooq if FRED fails.
3. JavaScript parses the CSV, builds two normalized percent-change series (Netscape 1994-12-19 → 2000-03-10, ChatGPT 2022-11-30 → today), and renders the inline SVG chart.

## Data sources

- Primary: [FRED NASDAQCOM](https://fred.stlouisfed.org/series/NASDAQCOM)
- Fallback: Stooq Nasdaq Composite CSV (`^NDQ`, `^IXIC`)

## Files

| Path | Purpose |
| --- | --- |
| `main.py` | Local server: serves the static HTML shell on `:8000` |
| `build_static.py` | Static site builder for GitHub Pages — writes `dist/index.html` |
| `.github/workflows/pages.yml` | Build + Pages deploy |
| `.gitignore` | Excludes generated `*.html`, `*.json`, `*.csv` and `dist/` |
