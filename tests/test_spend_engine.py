"""Unit tests for Module 03 AI-First O&G Spend Analysis, Semantic Scorer & Feedback Ledger."""

from __future__ import annotations

import sys
import tempfile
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
    Stage2FeedbackLedger,
    SupplierNormalizer,
    TemperatureCalibratedClassifier,
)


class TestOGSpendAnalysisEngine(unittest.TestCase):
    """Verify supplier normalization, semantic scorer, calibration, feedback loop, and Stage-2 routing."""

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
        self.assertEqual(res["scorer_backend"], "exact_unspsc_fast_path")

    def test_semantic_ngram_scorer_handles_part_numbers(self) -> None:
        """Local semantic BM25/n-gram scorer classifies compressor part codes cleanly."""
        tx = SpendTransaction(
            tx_id="TX-AJAX",
            facility_id="ABCS0030001",
            raw_vendor="Ariel Compression",
            description="Ajax DPC-2802 cylinder liner bearing overhaul",
            quantity=1,
            unit_price=3200.0,
            on_msa=True,
        )
        res = TemperatureCalibratedClassifier(temperature=1.65).classify(tx)
        self.assertEqual(res["predicted_unspsc"], "40151500")
        self.assertEqual(res["scorer_backend"], "local_bm25_ngram")
        self.assertLessEqual(res["calibrated_confidence"], res["raw_confidence"])

    def test_stage2_feedback_ledger_closes_loop_for_future_runs(self) -> None:
        """Recording a human Stage-2 approval auto-resolves identical descriptions next run."""
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.json"
            ledger = Stage2FeedbackLedger(ledger_path)
            tx = SpendTransaction(
                tx_id="TX-LOOP",
                facility_id="ABGP0010402",
                raw_vendor="Northern Valve & Forge Calgary Ltd.",
                description="Custom sour-gas choke trim assembly A350 LF2",
                quantity=1,
                unit_price=4500.0,
                on_msa=True,
            )
            ledger.record_approval(
                raw_vendor=tx.raw_vendor,
                canonical_vendor="Northern Valve & Forge",
                description=tx.description,
                approved_unspsc="40141600",
                approver="A. Cho",
            )
            reloaded = Stage2FeedbackLedger(ledger_path)
            engine = OGSpenAnalysisEngine(feedback_ledger=reloaded)
            report = engine.analyze_transactions([tx])
            line = report["classified_lines"][0]
            self.assertEqual(line["canonical_vendor"], "Northern Valve & Forge")
            self.assertEqual(line["predicted_unspsc"], "40141600")
            self.assertEqual(line["routing_decision"], "AUTO_CLASSIFY")
            self.assertEqual(line["scorer_backend"], "stage2_feedback_ledger")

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
