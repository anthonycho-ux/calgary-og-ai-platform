"""Tests for the Gas Alberta AECO price ingestor (no network — fixture rows only)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import sys

MODULE_DIR = (
    Path(__file__).resolve().parent.parent
    / "playbook"
    / "05-aeco-gas-price-ingestor"
)
sys.path.insert(0, str(MODULE_DIR))

from aeco_ingestor import (  # noqa: E402
    AecoIngestError,
    merge_spot_records,
    parse_futures_rows,
    parse_spot_rows,
)


class TestParseSpotRows(unittest.TestCase):
    def test_skips_null_daily_index_and_labels_month(self) -> None:
        rows = [
            [1, 1.87, 1.91],
            [2, 1.87, 1.92],
            [3, 1.87, None],
        ]
        records = parse_spot_rows(rows, 2026, 12, "aeco_ng_current", "2026-12-08T00:00:00-07:00")
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["date"], "2026-12-01")
        self.assertEqual(records[0]["daily_index_cad_gj"], 1.91)
        self.assertEqual(records[0]["monthly_index_cad_gj"], 1.87)
        self.assertEqual(records[1]["date"], "2026-12-02")

    def test_rejects_impossible_day(self) -> None:
        with self.assertRaises(AecoIngestError):
            parse_spot_rows([[31, 1.8, 1.9]], 2026, 4, "aeco_ng_current", "t")

    def test_rejects_malformed_row(self) -> None:
        with self.assertRaises(AecoIngestError):
            parse_spot_rows([["x", 1.8]], 2026, 12, "aeco_ng_current", "t")


class TestParseFuturesRows(unittest.TestCase):
    def test_keeps_delivery_label_verbatim(self) -> None:
        rows = [
            ["Jan-27", 3.87, 2.04, 2.09],
            ["Feb-30", 3.63, 2.53, 2.53],  # not a real month — must not crash
        ]
        curve = parse_futures_rows(rows, "2026-12-08T00:00:00-07:00")
        self.assertEqual(len(curve), 2)
        self.assertEqual(curve[0]["delivery_label"], "Jan-27")
        self.assertEqual(curve[0]["delivery_month_num"], 1)
        self.assertEqual(curve[0]["price_cad_gj"], 3.87)
        self.assertEqual(curve[1]["delivery_label"], "Feb-30")
        self.assertEqual(curve[1]["delivery_month_num"], 2)

    def test_rejects_bad_label(self) -> None:
        with self.assertRaises(AecoIngestError):
            parse_futures_rows([["NotAMonth-27", 1.0]], "t")


class TestMergeSpotRecords(unittest.TestCase):
    def test_fresh_fetch_overwrites_same_date(self) -> None:
        existing = [{"date": "2026-12-01", "daily_index_cad_gj": 1.91, "fetched_at": "old"}]
        new = [{"date": "2026-12-01", "daily_index_cad_gj": 1.95, "fetched_at": "new"},
               {"date": "2026-11-30", "daily_index_cad_gj": 2.06, "fetched_at": "new"}]
        merged = merge_spot_records(existing, new)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["date"], "2026-11-30")
        by_date = {r["date"]: r for r in merged}
        self.assertEqual(by_date["2026-12-01"]["daily_index_cad_gj"], 1.95)
        self.assertEqual(by_date["2026-12-01"]["fetched_at"], "new")


class TestRunIngestOffline(unittest.TestCase):
    """End-to-end offline: stub fetch_chart, verify JSON written and merged."""

    def test_writes_both_files(self) -> None:
        import aeco_ingestor

        spot_current = [[1, 1.87, 1.91], [2, 1.87, None]]
        spot_prior = [[30, 1.75, 2.06]]
        futures = [["Jan-27", 3.87, 2.04, 2.09]]
        calls = {"aeco_ng_current": spot_current, "aeco_ng_prior": spot_prior, "aeco_c_futures": futures}

        orig_fetch = aeco_ingestor.fetch_chart
        aeco_ingestor.fetch_chart = lambda cid, timeout=30: calls[cid]
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)
                summary = aeco_ingestor.run_ingest(out_dir=out, today=date(2026, 12, 8))
                self.assertEqual(summary["spot_new_this_run"], 2)
                self.assertEqual(summary["futures_points"], 1)

                spot_doc = json.loads((out / "aecco_spot_daily.json").read_text())
                self.assertEqual(spot_doc["observation_count"], 2)
                self.assertEqual(spot_doc["observations"][0]["date"], "2026-11-30")
                self.assertEqual(spot_doc["observations"][1]["date"], "2026-12-01")
                self.assertIn("no explicit open licence", spot_doc["source"])

                fut_doc = json.loads((out / "aecco_futures_curve.json").read_text())
                self.assertEqual(fut_doc["curve"][0]["delivery_label"], "Jan-27")
        finally:
            aeco_ingestor.fetch_chart = orig_fetch


if __name__ == "__main__":
    unittest.main()
