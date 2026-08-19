import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import build_static
import nasdaq_data


def make_fred_csv(end: date | None = None) -> bytes:
    lines = ["observation_date,NASDAQCOM"]
    current = date(1994, 1, 3)
    end = end or date.today()
    close = 750.0
    while current <= end:
        if current.weekday() < 5:
            lines.append(f"{current.isoformat()},{close:.2f}")
            close += 1.5
        current += timedelta(days=1)
    return ("\n".join(lines) + "\n").encode("utf-8")


class BuildStaticTest(unittest.TestCase):
    def test_build_bundles_csv_for_same_origin_fetch(self) -> None:
        csv_bytes = make_fred_csv()
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "dist"
            completed = SimpleNamespace(returncode=0, stdout=csv_bytes, stderr=b"")

            with patch.object(build_static, "DIST", dist), patch(
                "subprocess.run", return_value=completed
            ) as runner:
                build_static.build()

            self.assertTrue((dist / "nasdaqcom.csv").is_file())
            self.assertEqual((dist / "nasdaqcom.csv").read_bytes(), csv_bytes)
            self.assertTrue((dist / "index.html").is_file())
            self.assertTrue((dist / "app.js").is_file())
            command = runner.call_args.args[0]
            self.assertIn("--retry", command)
            self.assertIn("--connect-timeout", command)
            self.assertIn("--max-time", command)
            self.assertIn(nasdaq_data.FRED_CSV_URL, command)

    def test_download_rejects_non_csv_response(self) -> None:
        completed = SimpleNamespace(
            returncode=0,
            stdout=b"<!doctype html><title>blocked</title>",
            stderr=b"",
        )

        with patch("subprocess.run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "not a FRED CSV"):
                build_static.download_nasdaq_csv()

    def test_download_reports_curl_failure(self) -> None:
        completed = SimpleNamespace(returncode=22, stdout=b"", stderr=b"HTTP 503")

        with patch("subprocess.run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
                build_static.download_nasdaq_csv()

    def test_download_rejects_empty_success_response(self) -> None:
        completed = SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

        with patch("subprocess.run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "empty response"):
                build_static.download_nasdaq_csv()

    def test_download_rejects_incomplete_csv(self) -> None:
        completed = SimpleNamespace(
            returncode=0,
            stdout=(
                b"observation_date,NASDAQCOM\n"
                b"2022-11-30,11468.00\n"
                b"2022-12-01,11482.45\n"
            ),
            stderr=b"",
        )

        with patch("subprocess.run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "incomplete FRED CSV"):
                build_static.download_nasdaq_csv()

    def test_validation_rejects_stale_csv_with_full_history(self) -> None:
        stale_csv = make_fred_csv(end=date(2022, 12, 1))

        with self.assertRaisesRegex(RuntimeError, "stale FRED CSV"):
            nasdaq_data.validate_nasdaq_csv(stale_csv, as_of=date(2026, 8, 20))

    def test_validation_counts_unique_trading_dates(self) -> None:
        lines = ["observation_date,NASDAQCOM"]
        lines.extend(["1994-01-03,750.00"] * 3000)
        lines.extend([f"{date.today().isoformat()},26000.00"] * 3000)
        duplicate_csv = ("\n".join(lines) + "\n").encode("utf-8")

        with self.assertRaisesRegex(RuntimeError, "incomplete FRED CSV"):
            nasdaq_data.validate_nasdaq_csv(duplicate_csv)

    def test_validation_rejects_date_formats_the_browser_cannot_parse(self) -> None:
        lines = ["observation_date,NASDAQCOM"]
        current = date(1990, 1, 1)
        while current <= date.today():
            if current.weekday() < 5:
                lines.append(f"{current.strftime('%G-W%V-%u')},1000.00")
            current += timedelta(days=1)
        unsupported_csv = ("\n".join(lines) + "\n").encode("utf-8")

        with self.assertRaisesRegex(RuntimeError, "incomplete FRED CSV"):
            nasdaq_data.validate_nasdaq_csv(unsupported_csv)

    def test_validation_requires_rows_in_each_chart_range(self) -> None:
        lines = ["observation_date,NASDAQCOM"]
        current = date(1971, 2, 5)
        while current < date(1994, 12, 19):
            if current.weekday() < 5:
                lines.append(f"{current.isoformat()},1000.00")
            current += timedelta(days=1)
        lines.append(f"{date.today().isoformat()},26000.00")
        gapped_csv = ("\n".join(lines) + "\n").encode("utf-8")

        with self.assertRaisesRegex(RuntimeError, "missing chart ranges"):
            nasdaq_data.validate_nasdaq_csv(gapped_csv)


if __name__ == "__main__":
    unittest.main()
