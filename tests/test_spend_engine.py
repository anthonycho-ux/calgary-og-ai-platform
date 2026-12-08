"""Unit tests for Module 03 AI-First O&G Spend Analysis & Calibrated UNSPSC Engine."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODULE_03_DIR = PROJECT_ROOT / "playbook" / "03-ai-spend-analysis-taxonomy"
if str(MODULE_03_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_03_DIR))

from spend_engine import (  # noqa: E402
    OGSpenAnalysisEngine,
    SpendAnalysisCLI,
    SpendTransaction,
    SupplierNormalizer,
    TemperatureCalibratedClassifier,
)


class TestOGSpendAnalysisEngine(unittest.TestCase):
    """Verify supplier normalization, exact-code fast path, calibration, and Stage-2 routing."""

    def setUp(self) -> None:
        self.engine = OGSpenAnalysisEngine()

    def test_supplier_normalizer_merges_legal_and_regional_variants(self) -> None:
        """Duplicate legal/regional suffixes collapse to one canonical vendor."""
        norm = SupplierNormalizer()
        v1 = norm.normalize("Ariel Compression Calgary Inc.")
        v2 = norm.normalize("ARIEL COMPRESSION LTD.")
        self.assertEqual(v1, v2)
        self.assertEqual(v1, "Ariel Compression")

    def test_exact_unspsc_fast_path_auto_classifies_within_cap(self) -> None:
        """Explicit UNSPSC code skips probabilistic uncertainty and auto-classifies."""
        tx = SpendTransaction(
            tx_id="TX-1",
            facility_id="ABCS0030402",
            raw_vendor="Chinook Instrumentation Inc.",
            description="Modbus vibration transmitter sensor",
            quantity=4,
            unit_price=1000.0,
            on_msa=True,
            explicit_unspsc="41111900",
        )
        res = self.engine.classifier.classify(tx)
        self.assertTrue(res["fast_path_exact_match"])
        self.assertEqual(res["calibrated_confidence"], 1.0)
        self.assertEqual(res["predicted_unspsc"], "41111900")

    def test_temperature_scaling_reduces_overconfidence_on_ambiguous_text(self) -> None:
        """Calibrated confidence is strictly <= raw confidence on non-exact text."""
        tx = SpendTransaction(
            tx_id="TX-2",
            facility_id="ABGP0010402",
            raw_vendor="Prairie Field Services ULC",
            description="Compressor valve inspection and crane alignment mobilization",
            quantity=1,
            unit_price=5000.0,
            on_msa=True,
        )
        res = TemperatureCalibratedClassifier(temperature=1.65).classify(tx)
        self.assertFalse(res["fast_path_exact_match"])
        self.assertLessEqual(res["calibrated_confidence"], res["raw_confidence"])

    def test_stage_2_gate_catches_maverick_high_value_and_long_descriptions(self) -> None:
        """Demo suite routes high-value, off-MSA, and long-clause lines to Stage-2 human review."""
        report = self.engine.analyze_transactions(SpendAnalysisCLI.sample_transactions())
        summary = report["summary"]
        self.assertEqual(summary["total_lines"], 6)
        self.assertGreater(summary["stage_2_human_review_lines"], 0)
        self.assertEqual(summary["maverick_spend_total"], 14200.0)

        by_id = {line["tx_id"]: line for line in report["classified_lines"]}
        self.assertEqual(by_id["PO-1003"]["routing_decision"], "STAGE_2_HUMAN_REVIEW")
        self.assertEqual(by_id["PO-1004"]["routing_decision"], "STAGE_2_HUMAN_REVIEW")
        self.assertEqual(by_id["PO-1005"]["routing_decision"], "AUTO_CLASSIFY")


if __name__ == "__main__":
    unittest.main()
