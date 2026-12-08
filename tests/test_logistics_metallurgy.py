"""Unit tests for the Week 2 Alberta Seasonal Weight Regime & Metallurgy Constraint Engine."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODULE_02_DIR = PROJECT_ROOT / "playbook" / "02-logistics-metallurgy-constraints"
if str(MODULE_02_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_02_DIR))

from constraints_engine import (  # noqa: E402
    AlbertaLogisticsMetallurgyEngine,
    HeuristicSeasonalWindow,
)


class TestAlbertaLogisticsMetallurgyEngine(unittest.TestCase):
    """Verify seasonal-weight regimes, sour-service metallurgy lead buffers, and live Petrinex overlay."""

    def setUp(self) -> None:
        self.engine = AlbertaLogisticsMetallurgyEngine()
        self.live_zip = (
            PROJECT_ROOT / "data" / "aer-public" / "raw" / "ab_facility_infrastructure.zip"
        )

    def test_central_sour_plant_triggers_road_ban_and_pre_thaw_staging(self) -> None:
        """A Central Alberta sour plant targeting May 15 hits spring road bans and shifts ship-by to March."""
        row = {
            "FacilityID": "ABGP0099999",
            "FacilityName": "CENTRAL SOUR PLANT",
            "FacilitySubType": "404",
            "OperatorName": "TEST OPERATOR",
            "FacilityLocation": "01-01-055-12W5",
            "FacilityTownship": "55",
            "MaxApprovedSulphurInletRate": "12.5",
        }
        result = self.engine.evaluate_facility(row, date(2027, 5, 15))
        self.assertTrue(result["sour_service"])
        self.assertTrue(result["road_ban_collision"])
        self.assertEqual(result["thaw_region"], "Central (Twp 36-70)")
        self.assertEqual(
            result["road_ban_source"], "alberta_transportation_seasonal_weights_validated"
        )
        self.assertEqual(result["heavy_haul_regime"], "restricted")
        self.assertEqual(result["effective_heavy_haul_ship_by"], "2027-03-12")
        self.assertEqual(result["governing_component"], "Heavy-Wall Inconel Pressure Vessel")

    def test_winter_turnaround_avoids_road_ban_collision(self) -> None:
        """A January turnaround avoids spring thaw road bans completely."""
        row = {
            "FacilityID": "ABCS0088888",
            "FacilityName": "NORTHERN COMPRESSOR",
            "FacilitySubType": "601",
            "OperatorName": "TEST OPERATOR",
            "FacilityLocation": "04-12-088-08W6",
            "FacilityTownship": "88",
            "MaxApprovedSulphurInletRate": "",
        }
        result = self.engine.evaluate_facility(row, date(2027, 1, 20))
        self.assertFalse(result["sour_service"])
        self.assertFalse(result["road_ban_collision"])
        self.assertEqual(result["thaw_region"], "North (Twp 71-126)")
        self.assertEqual(
            result["road_ban_source"], "alberta_transportation_seasonal_weights_validated"
        )
        self.assertEqual(result["heavy_haul_regime"], "unrestricted")
        self.assertEqual(result["effective_heavy_haul_ship_by"], "2027-01-06")

    def test_live_petrinex_archive_overlay_counts(self) -> None:
        """Live overlay across 2,855 active Alberta assets computes regional & sour collision counts."""
        report = self.engine.analyze_archive(self.live_zip, date(2027, 5, 15))
        self.assertEqual(report["active_wedge_evaluated"], 2855)
        self.assertEqual(
            report["road_ban_source"], "alberta_transportation_seasonal_weights_validated"
        )
        self.assertGreater(report["total_road_ban_collisions"], 1500)
        self.assertGreater(report["sour_service_facilities"], 100)
        self.assertGreater(len(report["high_risk_sour_collision_samples"]), 0)
        for sample in report["high_risk_sour_collision_samples"]:
            self.assertEqual(
                sample["road_ban_source"],
                "alberta_transportation_seasonal_weights_validated",
            )
        for window in report["heuristic_seasonal_windows"]:
            self.assertNotIn("frost_probe_trigger_cm", window)

    def test_november_turnaround_collides_with_seasonal_weight_regime(self) -> None:
        """A November turnaround faces the same restricted seasonal-weight regime as May.

        Regression test for the validated model: winter weights only resume ~Dec 1,
        so a Nov 15 turnaround (delivery target Nov 1, Central band) must collide and
        stage ship-by 7 days before the fall boundary (2026-11-24).
        """
        row = {
            "FacilityID": "ABGP0077777",
            "FacilityName": "CENTRAL NOV COMPRESSOR",
            "FacilitySubType": "601",
            "OperatorName": "TEST OPERATOR",
            "FacilityLocation": "02-09-050-04W5",
            "FacilityTownship": "50",
            "MaxApprovedSulphurInletRate": "",
        }
        result = self.engine.evaluate_facility(row, date(2026, 11, 15))
        self.assertTrue(result["road_ban_collision"])
        self.assertEqual(result["heavy_haul_regime"], "restricted")
        self.assertEqual(
            result["road_ban_source"], "alberta_transportation_seasonal_weights_validated"
        )
        self.assertEqual(result["effective_heavy_haul_ship_by"], "2026-11-24")

    def test_missing_validated_json_falls_back_to_heuristic_windows(self) -> None:
        """Absent seasonal-weight JSON degrades to heuristic proxy with old source tag."""
        engine = AlbertaLogisticsMetallurgyEngine(
            seasonal_weights_path=Path("/nonexistent/roadban_seasonal_weights_validated.json")
        )
        self.assertEqual(engine.road_ban_source, "heuristic_seasonal_proxy")
        self.assertIsNone(engine._regimes)
        row = {
            "FacilityID": "ABGP0066666",
            "FacilityName": "CENTRAL NOV COMPRESSOR",
            "FacilitySubType": "601",
            "OperatorName": "TEST OPERATOR",
            "FacilityLocation": "02-09-050-04W5",
            "FacilityTownship": "50",
            "MaxApprovedSulphurInletRate": "",
        }
        # Under the old heuristic proxy a November turnaround scored clean — the known model error.
        result = engine.evaluate_facility(row, date(2026, 11, 15))
        self.assertFalse(result["road_ban_collision"])
        self.assertEqual(result["road_ban_source"], "heuristic_seasonal_proxy")
        self.assertEqual(result["effective_heavy_haul_ship_by"], "2026-11-01")

    def test_no_frost_probe_pretense_and_heuristic_window_naming(self) -> None:
        """Engine uses HeuristicSeasonalWindow / HEURISTIC_SEASONAL_WINDOWS with no frost-probe telemetry claim."""
        self.assertFalse(hasattr(self.engine, "THAW_WINDOWS"))
        self.assertTrue(hasattr(self.engine, "HEURISTIC_SEASONAL_WINDOWS"))
        self.assertEqual(len(self.engine.HEURISTIC_SEASONAL_WINDOWS), 3)
        for window in self.engine.HEURISTIC_SEASONAL_WINDOWS:
            self.assertIsInstance(window, HeuristicSeasonalWindow)
            self.assertFalse(hasattr(window, "frost_probe_trigger_cm"))


if __name__ == "__main__":
    unittest.main()
