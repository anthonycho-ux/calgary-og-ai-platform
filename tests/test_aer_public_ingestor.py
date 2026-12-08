"""Unit tests for the Week 1 Petrinex / AER public facility infrastructure ingestor."""

from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INGESTOR_DIR = PROJECT_ROOT / "playbook" / "01-aer-public-ingestor"
if str(INGESTOR_DIR) not in sys.path:
    sys.path.insert(0, str(INGESTOR_DIR))

from ingestor import (  # noqa: E402
    IngestVerificationError,
    PetrinexFacilityIngestor,
    ThreeLayerVerifier,
)


def _write_csv_zip(zip_path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    """Create a minimal synthetic Petrinex-style ZIP archive for deterministic testing."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Facility Infrastructure-AB.CSV", buf.getvalue())


class TestPetrinexFacilityIngestor(unittest.TestCase):
    """Tests covering live public Alberta ZIP ingestion and 3-layer deterministic gates."""

    def setUp(self) -> None:
        self.ingestor = PetrinexFacilityIngestor()
        self.live_zip = (
            PROJECT_ROOT / "data" / "aer-public" / "raw" / "ab_facility_infrastructure.zip"
        )
        self.base_columns = list(ThreeLayerVerifier.REQUIRED_COLUMNS) + ["FacilityStartDate"]

    def test_live_alberta_facility_zip_passes_three_layers(self) -> None:
        """Real public Petrinex Alberta facility archive passes all 3 verification layers."""
        self.assertTrue(
            self.live_zip.is_file(),
            f"Missing live Petrinex archive at {self.live_zip}",
        )
        profile = self.ingestor.ingest(self.live_zip)
        self.assertGreater(profile["total_facilities"], 100_000)
        layers = profile["verification_layers"]
        self.assertEqual([layer["layer"] for layer in layers], [1, 2, 3])
        self.assertTrue(all(layer["passed"] for layer in layers))

        wedge = profile["day1_rotating_wedge"]
        self.assertGreater(wedge["active_compressor_stations_601"], 0)
        self.assertGreater(wedge["active_gas_plants_401_406"], 0)
        self.assertEqual(len(wedge["top_10_operators"]), 10)
        self.assertEqual(len(profile["private_adapter_boundaries"]), 3)

    def test_layer1_rejects_missing_required_column(self) -> None:
        """Layer 1 raises IngestVerificationError when a required column is missing."""
        bad_cols = [c for c in self.base_columns if c != "OperatorBAID"]
        row = {col: "X" for col in bad_cols}
        row["FacilityStartDate"] = "2020-01-01"
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "missing_col.zip"
            _write_csv_zip(zip_path, bad_cols, [row])
            with self.assertRaises(IngestVerificationError) as ctx:
                self.ingestor.ingest(zip_path)
            self.assertIn("Layer 1 failed", str(ctx.exception))

    def test_layer2_rejects_critical_null_void_rate(self) -> None:
        """Layer 2 raises IngestVerificationError when >20% of FacilityID values are empty."""
        rows = []
        for idx in range(5):
            rows.append(
                {
                    "FacilityID": "" if idx < 2 else f"ABCS000{idx}",
                    "FacilityProvinceState": "AB",
                    "FacilityType": "CS" if idx == 0 else "GP",
                    "FacilityName": f"TEST FAC {idx}",
                    "FacilitySubType": "601" if idx < 3 else "401",
                    "FacilitySubTypeDesc": "COMPRESSOR STATION" if idx < 3 else "GAS PLANT SWEET",
                    "FacilityLocation": "01-01-001-01W4",
                    "FacilityOperationalStatus": "ACTIVE",
                    "OperatorBAID": "OP01",
                    "OperatorName": "TEST OPERATOR",
                    "FacilityStartDate": "2020-01-01",
                }
            )
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "null_void.zip"
            _write_csv_zip(zip_path, self.base_columns, rows)
            with self.assertRaises(IngestVerificationError) as ctx:
                self.ingestor.ingest(zip_path)
            self.assertIn("Layer 2 failed", str(ctx.exception))

    def test_synthetic_fixture_filters_wedge_and_ranks_operators(self) -> None:
        """Ingestor accurately filters ACTIVE 601/401-406 subtypes and ranks operators."""
        rows = [
            {
                "FacilityID": "ABCS0001",
                "FacilityProvinceState": "AB",
                "FacilityType": "CS",
                "FacilityName": "ALPHA COMP 1",
                "FacilitySubType": "601",
                "FacilitySubTypeDesc": "COMPRESSOR STATION",
                "FacilityLocation": "01-02-003-04W5",
                "FacilityOperationalStatus": "ACTIVE",
                "OperatorBAID": "BA01",
                "OperatorName": "ALPHA ENERGY",
                "FacilityStartDate": "2019-05-01",
            },
            {
                "FacilityID": "ABGP0002",
                "FacilityProvinceState": "AB",
                "FacilityType": "GP",
                "FacilityName": "ALPHA SOUR PLANT",
                "FacilitySubType": "404",
                "FacilitySubTypeDesc": "GAS PLANT ACID GAS INJECTION",
                "FacilityLocation": "02-02-003-04W5",
                "FacilityOperationalStatus": "ACTIVE",
                "OperatorBAID": "BA01",
                "OperatorName": "ALPHA ENERGY",
                "FacilityStartDate": "2018-03-15",
            },
            {
                "FacilityID": "ABCS0003",
                "FacilityProvinceState": "AB",
                "FacilityType": "CS",
                "FacilityName": "ALPHA SUSPENDED COMP",
                "FacilitySubType": "601",
                "FacilitySubTypeDesc": "COMPRESSOR STATION",
                "FacilityLocation": "03-02-003-04W5",
                "FacilityOperationalStatus": "SUSPENDED",
                "OperatorBAID": "BA01",
                "OperatorName": "ALPHA ENERGY",
                "FacilityStartDate": "2015-01-01",
            },
            {
                "FacilityID": "ABBT0004",
                "FacilityProvinceState": "AB",
                "FacilityType": "BT",
                "FacilityName": "BETA OIL BATTERY",
                "FacilitySubType": "311",
                "FacilitySubTypeDesc": "CRUDE OIL SINGLE-WELL BATTERY",
                "FacilityLocation": "04-02-003-04W5",
                "FacilityOperationalStatus": "ACTIVE",
                "OperatorBAID": "BA02",
                "OperatorName": "BETA OIL",
                "FacilityStartDate": "2021-07-01",
            },
            {
                "FacilityID": "ABGP0005",
                "FacilityProvinceState": "AB",
                "FacilityType": "GP",
                "FacilityName": "GAMMA SWEET PLANT",
                "FacilitySubType": "401",
                "FacilitySubTypeDesc": "GAS PLANT SWEET",
                "FacilityLocation": "",
                "FacilityOperationalStatus": "ACTIVE",
                "OperatorBAID": "BA03",
                "OperatorName": "GAMMA GAS",
                "FacilityStartDate": "2022-09-10",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "valid_wedge.zip"
            _write_csv_zip(zip_path, self.base_columns, rows)
            profile = self.ingestor.ingest(zip_path)

        wedge = profile["day1_rotating_wedge"]
        self.assertEqual(wedge["active_compressor_stations_601"], 1)
        self.assertEqual(wedge["total_compressor_stations_601"], 2)
        self.assertEqual(wedge["active_gas_plants_401_406"], 2)
        self.assertEqual(wedge["active_rotating_wedge_total"], 3)
        self.assertEqual(wedge["active_wedge_location_completeness_pct"], 66.67)
        self.assertEqual(wedge["top_10_operators"][0]["operator_name"], "ALPHA ENERGY")
        self.assertEqual(wedge["top_10_operators"][0]["active_wedge_total"], 2)


if __name__ == "__main__":
    unittest.main()
