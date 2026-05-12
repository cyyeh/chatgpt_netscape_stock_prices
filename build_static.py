#!/usr/bin/env python3
"""
build_static.py

Builds the static site for GitHub Pages deployment.
Downloads the CSV, renders the HTML, and assembles everything into ./dist/.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from main import (
    CSV_FILE,
    HTML_FILE,
    META_FILE,
    download_rows_once_at_startup,
    render_html,
)

DIST = Path(__file__).resolve().parent / "dist"


def build() -> None:
    rows, meta = download_rows_once_at_startup()
    page = render_html(rows, meta)
    HTML_FILE.write_text(page, encoding="utf-8")
    meta["rendered_html"] = str(HTML_FILE)
    meta["csv_file"] = str(CSV_FILE)
    META_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    shutil.copy(HTML_FILE, DIST / "index.html")
    shutil.copy(HTML_FILE, DIST / HTML_FILE.name)
    shutil.copy(CSV_FILE, DIST / CSV_FILE.name)
    shutil.copy(META_FILE, DIST / META_FILE.name)
    print(f"Built site at {DIST}")


if __name__ == "__main__":
    build()
