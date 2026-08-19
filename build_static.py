#!/usr/bin/env python3
"""
build_static.py

Emits ./dist/ for GitHub Pages: an HTML shell, its JS bundle, and a
same-origin Nasdaq Composite CSV downloaded during the build.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from main import APP_JS, render_html
from nasdaq_data import download_nasdaq_csv

DIST = Path(__file__).resolve().parent / "dist"


def build() -> None:
    csv_bytes = download_nasdaq_csv()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    (DIST / "index.html").write_text(render_html(), encoding="utf-8")
    shutil.copy(APP_JS, DIST / "app.js")
    (DIST / "nasdaqcom.csv").write_bytes(csv_bytes)
    print(f"Built site at {DIST}")


if __name__ == "__main__":
    build()
