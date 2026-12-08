"""Gas Alberta public JSON ingestor for AECO-equivalent natural gas prices.

Accumulates the AB-NIT daily spot index (AECO-equivalent, C$/GJ) and the
forward futures curve into ``data/gas-alberta-public/processed/``.

Source: https://www.gasalberta.com/actions/charts/default?id=<chart>

Honesty notes (read before trusting this data):
- Gas Alberta republishes ICE NGX index values via public JSON with NO
  explicit open licence. Factual price points carry low copyright risk, but
  this is a documented gray area — see module README.
- ``aeco_ng_current`` / ``aeco_ng_prior`` return a ROLLING ~2-month window
  keyed by day-of-month only; the year-month is derived from the fetch date.
  Daily history must be accumulated by running this ingestor regularly —
  days not yet captured are lost when the window slides.
- ``aeco_c_futures`` delivery labels ("Mon-YY") are stored verbatim; some
  labels (e.g. "Feb-30") are not real calendar months and are NOT converted
  to dates. Consumers must match on the raw label or month number + yy.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "gas-alberta-public" / "processed"
SPOT_DAILY_PATH = DEFAULT_OUT_DIR / "aecco_spot_daily.json"
FUTURES_PATH = DEFAULT_OUT_DIR / "aecco_futures_curve.json"

CHART_ENDPOINT = "https://www.gasalberta.com/actions/charts/default"
SOURCE_NOTE = (
    "Gas Alberta public chart JSON (gasalberta.com/actions/charts/default); "
    "republishes ICE NGX AB-NIT index values; no explicit open licence — "
    "factual price points, low copyright risk, documented gray area."
)
MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


class AecoIngestError(RuntimeError):
    """Raised when the Gas Alberta public endpoint fails or returns malformed data."""


def fetch_chart(chart_id: str, timeout: int = 30) -> list[list[Any]]:
    """GET one Gas Alberta chart endpoint and return its ``data`` array."""
    url = f"{CHART_ENDPOINT}?id={chart_id}"
    req = urllib.request.Request(url, headers={"User-Agent": "calgary-og-ai-platform/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - network/JSON errors all fatal here
        raise AecoIngestError(f"Failed to fetch {url}: {exc}") from exc
    data = payload.get("data")
    if not isinstance(data, list) or not data:
        raise AecoIngestError(f"Malformed Gas Alberta response for {chart_id}: {payload!r:.200}")
    return data


def _prev_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def parse_spot_rows(
    chart_rows: list[list[Any]],
    year: int,
    month: int,
    endpoint_id: str,
    fetched_at: str,
) -> list[dict[str, Any]]:
    """Convert ``[day, monthly_index, daily_index]`` rows into dated records.

    Rows with a null daily index are skipped (not yet published). Monthly
    index is carried on each record for convenience.
    """
    records: list[dict[str, Any]] = []
    for row in chart_rows:
        if not isinstance(row, list) or len(row) < 3:
            raise AecoIngestError(f"Malformed spot row for {endpoint_id}: {row!r}")
        day, monthly_index, daily_index = row[0], row[1], row[2]
        if daily_index is None:
            continue
        try:
            day_i = int(day)
            daily_f = float(daily_index)
            monthly_f = float(monthly_index) if monthly_index is not None else None
        except (TypeError, ValueError) as exc:
            raise AecoIngestError(f"Non-numeric spot row for {endpoint_id}: {row!r}") from exc
        try:
            obs_date = date(year, month, day_i)
        except ValueError as exc:
            raise AecoIngestError(f"Impossible calendar day for {endpoint_id}: {row!r}") from exc
        records.append(
            {
                "date": obs_date.isoformat(),
                "daily_index_cad_gj": daily_f,
                "monthly_index_cad_gj": monthly_f,
                "endpoint": endpoint_id,
                "fetched_at": fetched_at,
            }
        )
    return records


def parse_futures_rows(chart_rows: list[list[Any]], fetched_at: str) -> list[dict[str, Any]]:
    """Convert ``["Mon-YY", current, year_ago, month_ago]`` rows into curve records.

    Delivery labels are kept verbatim — labels like "Feb-30" are not real
    calendar months and must not be coerced into dates.
    """
    curve: list[dict[str, Any]] = []
    for row in chart_rows:
        if not isinstance(row, list) or len(row) < 2 or not isinstance(row[0], str):
            raise AecoIngestError(f"Malformed futures row: {row!r}")
        label = row[0].strip()
        parts = label.split("-")
        if len(parts) != 2 or parts[0] not in MONTHS:
            raise AecoIngestError(f"Unparseable futures delivery label: {label!r}")
        try:
            yy = int(parts[1])
        except ValueError as exc:
            raise AecoIngestError(f"Unparseable futures label year: {label!r}") from exc
        record: dict[str, Any] = {
            "delivery_label": label,
            "delivery_month_num": MONTHS[parts[0]],
            "delivery_yy": yy,
            "fetched_at": fetched_at,
        }
        for key, idx in (("price_cad_gj", 1), ("price_year_ago_cad_gj", 2), ("price_month_ago_cad_gj", 3)):
            if idx < len(row) and row[idx] is not None:
                try:
                    record[key] = float(row[idx])
                except (TypeError, ValueError) as exc:
                    raise AecoIngestError(f"Non-numeric futures price in {label!r}: {row!r}") from exc
        curve.append(record)
    return curve


def merge_spot_records(
    existing: list[dict[str, Any]], new_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge spot observations keyed by date; fresh fetches overwrite stale rows."""
    by_date = {r["date"]: r for r in existing if isinstance(r, dict) and r.get("date")}
    for rec in new_records:
        by_date[rec["date"]] = rec
    return [by_date[k] for k in sorted(by_date)]


def run_ingest(out_dir: Path = DEFAULT_OUT_DIR, today: date | None = None) -> dict[str, Any]:
    """Fetch all three charts, merge into processed JSON, and return a summary."""
    today = today or date.today()
    fetched_at = datetime.now().astimezone().isoformat(timespec="seconds")
    out_dir.mkdir(parents=True, exist_ok=True)

    prior_year, prior_month = _prev_month(today.year, today.month)
    new_records: list[dict[str, Any]] = []
    for endpoint_id, (year, month) in (
        ("aeco_ng_current", (today.year, today.month)),
        ("aeco_ng_prior", (prior_year, prior_month)),
    ):
        rows = fetch_chart(endpoint_id)
        new_records.extend(parse_spot_rows(rows, year, month, endpoint_id, fetched_at))

    spot_path = out_dir / SPOT_DAILY_PATH.name
    existing: list[dict[str, Any]] = []
    if spot_path.is_file():
        try:
            existing = json.loads(spot_path.read_text(encoding="utf-8")).get("observations", [])
        except (json.JSONDecodeError, OSError):
            existing = []
    merged = merge_spot_records(existing, new_records)

    spot_doc = {
        "series": "AB-NIT daily spot index (AECO-equivalent), C$/GJ",
        "source": SOURCE_NOTE,
        "endpoint_base": CHART_ENDPOINT,
        "last_fetched_at": fetched_at,
        "observation_count": len(merged),
        "earliest_date": merged[0]["date"] if merged else None,
        "latest_date": merged[-1]["date"] if merged else None,
        "observations": merged,
    }
    spot_path.write_text(json.dumps(spot_doc, indent=2) + "\n", encoding="utf-8")

    futures_rows = fetch_chart("aeco_c_futures")
    futures_doc = {
        "series": "AECO-C natural gas futures curve, C$/GJ",
        "source": SOURCE_NOTE,
        "endpoint": f"{CHART_ENDPOINT}?id=aeco_c_futures",
        "fetched_at": fetched_at,
        "delivery_label_note": (
            "Labels kept verbatim; 'Feb-30'-style labels are not real calendar "
            "months and are not converted to dates."
        ),
        "curve": parse_futures_rows(futures_rows, fetched_at),
    }
    (out_dir / FUTURES_PATH.name).write_text(
        json.dumps(futures_doc, indent=2) + "\n", encoding="utf-8"
    )

    return {
        "spot_observations_total": len(merged),
        "spot_new_this_run": len(new_records),
        "spot_date_range": [spot_doc["earliest_date"], spot_doc["latest_date"]],
        "futures_points": len(futures_doc["curve"]),
        "futures_front_label": futures_doc["curve"][0]["delivery_label"] if futures_doc["curve"] else None,
        "out_dir": str(out_dir),
    }


class AecoCLI:
    """CLI for the Gas Alberta AECO price ingestor."""

    def build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            description="Accumulate Gas Alberta AB-NIT spot + AECO-C futures into local JSON."
        )
        parser.add_argument(
            "--out-dir",
            type=Path,
            default=DEFAULT_OUT_DIR,
            help="Output directory for processed JSON (default: data/gas-alberta-public/processed).",
        )
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        args = self.build_parser().parse_args(argv)
        summary = run_ingest(args.out_dir)
        print(
            f"Spot series: {summary['spot_observations_total']} observations "
            f"({summary['spot_new_this_run']} fetched this run) "
            f"{summary['spot_date_range'][0]} → {summary['spot_date_range'][1]}"
        )
        print(
            f"Futures curve: {summary['futures_points']} delivery points, "
            f"front {summary['futures_front_label']}"
        )
        print(f"Written to: {summary['out_dir']}")
        return 0


def main() -> int:
    return AecoCLI().run()


if __name__ == "__main__":
    sys.exit(main())
