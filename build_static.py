#!/usr/bin/env python3
"""
build_static.py

Emits ./dist/ for GitHub Pages: an HTML shell that fetches the Nasdaq
Composite CSV in the browser at runtime, plus the JS bundle it loads.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from main import APP_JS, render_html

DIST = Path(__file__).resolve().parent / "dist"


def build() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    (DIST / "index.html").write_text(render_html(), encoding="utf-8")
    shutil.copy(APP_JS, DIST / "app.js")
    print(f"Built site at {DIST}")


if __name__ == "__main__":
    build()
