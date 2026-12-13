"""Unit tests for Module 06 Alberta O&G High-Value Problem Radar."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODULE_06_DIR = PROJECT_ROOT / "playbook" / "06-alberta-problem-radar"
if str(MODULE_06_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_06_DIR))

from radar import (  # noqa: E402
    AlbertaProblemRadar,
    B2BOpportunityScorer,
    OpportunityCandidate,
    RadarValidationError,
)


class TestAlbertaProblemRadar(unittest.TestCase):
    """Verify 4-Truths B2B scoring, source-URL enforcement, and live Alberta Radar output."""

    def test_missing_source_urls_raises_validation_error(self) -> None:
        """Candidates without verified source URLs are rejected (no fabricated sources)."""
        bad = OpportunityCandidate(
            problem_id="BAD-1",
            title="Ungrounded Claim",
            alberta_domain="Upstream",
            pain_statement="Some unverified claim",
            current_workaround="Excel",
            adjacent_paid_spend="None",
            annual_pain_cad=250_000.0,
            hours_to_fix_per_yr=100.0,
            budget_cycle_fit="Q1",
            regulatory_gate="None",
            adverse_selection_note="None",
            buyer_persona="VP Ops",
            source_urls=(),
            truth_scores={
                "painful_frequent": 5,
                "already_hacking": 5,
                "will_pay": 5,
                "reachable": 5,
            },
            suggested_module="playbook/99-test/",
        )
        with self.assertRaises(RadarValidationError):
            B2BOpportunityScorer().score(bad)

    def test_passing_three_of_four_truths_is_not_green_build(self) -> None:
        """A candidate scoring 5/5/5/2 fails the minimum-truth gate (not GREEN_BUILD)."""
        cand = OpportunityCandidate(
            problem_id="THREE-OF-FOUR",
            title="Unreachable Buyer Pain",
            alberta_domain="Upstream",
            pain_statement="Real pain but unreachable buyer",
            current_workaround="Spreadsheets",
            adjacent_paid_spend="Consulting",
            annual_pain_cad=500_000.0,
            hours_to_fix_per_yr=100.0,
            budget_cycle_fit="Q1",
            regulatory_gate="None",
            adverse_selection_note="Aligned",
            buyer_persona="VP Ops",
            source_urls=("https://www.aer.ca/",),
            truth_scores={
                "painful_frequent": 5,
                "already_hacking": 5,
                "will_pay": 5,
                "reachable": 2,
            },
            suggested_module="playbook/99-test/",
        )
        scored = B2BOpportunityScorer().score(cand)
        self.assertEqual(scored["min_truth_score"], 2)
        self.assertEqual(scored["verdict"], "RED_KILL")

    def test_live_alberta_radar_runs_and_renders_markdown(self) -> None:
        """Radar loads live Petrinex/AECO baseline, scores all 3 candidates GREEN_BUILD, and writes files."""
        with tempfile.TemporaryDirectory() as tmp:
            json_out = Path(tmp) / "radar.json"
            md_out = Path(tmp) / "radar.md"
            report = AlbertaProblemRadar(PROJECT_ROOT).run_radar(
                output_json=json_out, output_md=md_out
            )
            self.assertEqual(report["total_candidates"], 3)
            self.assertEqual(report["green_build_count"], 3)
            self.assertTrue(json_out.is_file())
            self.assertTrue(md_out.is_file())
            md_text = md_out.read_text(encoding="utf-8")
            self.assertIn("AB-RADAR-01", md_text)
            self.assertIn("GREEN_BUILD", md_text)


if __name__ == "__main__":
    unittest.main()
