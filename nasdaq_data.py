from __future__ import annotations

import csv
import io
import math
import re
import subprocess
from datetime import date, timedelta


FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM"
MIN_REQUIRED_ROWS = 6000
REQUIRED_START = "1994-12-19"
REQUIRED_END = "2022-11-30"
NETSCAPE_DISPLAY_END = "2000-03-10"
MAX_DATA_AGE_DAYS = 7


def validate_nasdaq_csv(body: bytes, *, as_of: date | None = None) -> None:
    text = body.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != ["observation_date", "NASDAQCOM"]:
        raise RuntimeError("Could not download FRED CSV: response is not a FRED CSV")

    dates: set[date] = set()
    for row in reader:
        raw_date = (row.get("observation_date") or "").strip()
        raw_close = (row.get("NASDAQCOM") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            continue
        try:
            observation_date = date.fromisoformat(raw_date)
            close = float(raw_close)
        except ValueError:
            continue
        if math.isfinite(close) and close > 0:
            dates.add(observation_date)

    first = min(dates, default=date.max)
    latest = max(dates, default=date.min)
    if (
        len(dates) < MIN_REQUIRED_ROWS
        or first > date.fromisoformat(REQUIRED_START)
        or latest < date.fromisoformat(REQUIRED_END)
    ):
        raise RuntimeError(
            "Could not download FRED CSV: incomplete FRED CSV "
            f"({len(dates)} usable rows)"
        )
    netscape_start = date.fromisoformat(REQUIRED_START)
    netscape_end = date.fromisoformat(NETSCAPE_DISPLAY_END)
    chatgpt_start = date.fromisoformat(REQUIRED_END)
    netscape_rows = sum(netscape_start <= value <= netscape_end for value in dates)
    chatgpt_rows = sum(value >= chatgpt_start for value in dates)
    if netscape_rows < 2 or chatgpt_rows < 2:
        raise RuntimeError(
            "Could not download FRED CSV: missing chart ranges "
            f"(Netscape rows: {netscape_rows}, ChatGPT rows: {chatgpt_rows})"
        )
    freshness_date = as_of or date.today()
    if latest < freshness_date - timedelta(days=MAX_DATA_AGE_DAYS):
        raise RuntimeError(
            "Could not download FRED CSV: stale FRED CSV "
            f"(latest observation {latest.isoformat()})"
        )


def download_nasdaq_csv() -> bytes:
    completed = subprocess.run(
        [
            "curl",
            "--fail",
            "--location",
            "--retry",
            "3",
            "--connect-timeout",
            "10",
            "--max-time",
            "60",
            FRED_CSV_URL,
        ],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Could not download FRED CSV: {detail}")
    if not completed.stdout:
        raise RuntimeError("Could not download FRED CSV: empty response")
    validate_nasdaq_csv(completed.stdout)
    return completed.stdout
