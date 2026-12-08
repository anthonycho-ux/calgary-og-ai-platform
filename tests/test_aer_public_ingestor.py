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
    PetrinexVolumetricIngestor,
    ThreeLayerVerifier,
    VolumetricThreeLayerVerifier,
)


def _write_csv_zip(
    zip_path: Path,
    fieldnames: list[str],
    rows: list[dict[str, str]],
    member_name: str = "Facility Infrastructure-AB.CSV",
) -> None:
    """Create a minimal synthetic Petrinex-style ZIP archive for deterministic testing."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(member_name, buf.getvalue())


class TestPetrinexFacilityIngestor(unittest.TestCase):
    """Tests covering live public Alberta ZIP ingestion and 3-layer deterministic gates."""

    def setUp(self) -> None:
        self.ingestor = PetrinexFacilityIngestor()
        self.live_zip = (
            PROJECT_ROOT / "data" / "aer-public" / "raw" / "ab_facility_infrastructure.zip"
        )
        self.live_vol_zip = (
            PROJECT_ROOT / "data" / "aer-public" / "raw" / "ab_vol_2026-10.zip"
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


class TestPetrinexVolumetricIngestor(unittest.TestCase):
    """Tests covering Petrinex AB conventional volumetric verification and FacilityID join."""

    def setUp(self) -> None:
        self.facility_ingestor = PetrinexFacilityIngestor()
        self.vol_ingestor = PetrinexVolumetricIngestor()
        self.live_infra_zip = (
            PROJECT_ROOT / "data" / "aer-public" / "raw" / "ab_facility_infrastructure.zip"
        )
        self.live_vol_zip = (
            PROJECT_ROOT / "data" / "aer-public" / "raw" / "ab_vol_2026-10.zip"
        )
        self.vol_columns = list(VolumetricThreeLayerVerifier.REQUIRED_COLUMNS)

    def test_live_alberta_volumetric_join_passes_three_layers(self) -> None:
        """Real public Petrinex 2026-10 volumetric ZIP passes 3 layers and joins FacilityID."""
        self.assertTrue(
            self.live_vol_zip.is_file(),
            f"Missing live Petrinex volumetric archive at {self.live_vol_zip}",
        )
        profile = self.facility_ingestor.ingest(
            self.live_infra_zip, volumetric_path=self.live_vol_zip
        )
        vol = profile["volumetric_throughput"]
        self.assertEqual(vol["production_month"], "2026-10")
        self.assertGreater(vol["total_volumetric_rows"], 500_000)
        self.assertGreater(vol["reporting_gas_plants_401_406"], 400)
        self.assertEqual(
            vol["matched_facility_ids_in_infrastructure"],
            vol["reporting_gas_plants_401_406"],
        )
        self.assertGreater(vol["total_gas_receipt_e3m3"], 0.0)
        self.assertGreater(vol["total_liquids_disposition_m3"], 0.0)
        layers = vol["verification_layers"]
        self.assertEqual([layer["layer"] for layer in layers], [1, 2, 3])
        self.assertTrue(all(layer["passed"] for layer in layers))

        top_50 = profile["top_50_by_throughput"]
        self.assertEqual(len(top_50), 50)
        self.assertEqual([item["rank"] for item in top_50], list(range(1, 51)))
        throughputs = [item["total_throughput_m3_oe"] for item in top_50]
        self.assertEqual(throughputs, sorted(throughputs, reverse=True))
        self.assertGreater(vol["top_50_sour_service_count"], 0)
        self.assertTrue(all(isinstance(item["sour_service"], bool) for item in top_50))

    def test_volumetric_layer1_rejects_missing_column(self) -> None:
        """Volumetric Layer 1 raises IngestVerificationError when a required column is missing."""
        bad_cols = [c for c in self.vol_columns if c != "Volume"]
        row = {col: "X" for col in bad_cols}
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "missing_vol_col.zip"
            _write_csv_zip(zip_path, bad_cols, [row], member_name="Vol_2026-10-AB.CSV")
            with self.assertRaises(IngestVerificationError) as ctx:
                self.vol_ingestor.ingest_and_join(zip_path, [])
            self.assertIn("Volumetric Layer 1 failed", str(ctx.exception))

    def test_volumetric_layer2_rejects_non_numeric_volume(self) -> None:
        """Volumetric Layer 2 rejects non-numeric Volume while allowing '***' redacted cells."""
        rows = [
            {
                "ProductionMonth": "2026-10",
                "OperatorBAID": "BA01",
                "OperatorName": "ALPHA ENERGY",
                "ReportingFacilityID": "ABGP0001",
                "ReportingFacilitySubType": "401",
                "ReportingFacilitySubTypeDesc": "GAS PLANT SWEET",
                "ReportingFacilityLocation": "01-02-003-04W5",
                "ActivityID": "REC",
                "ProductID": "GAS",
                "Volume": "NOT_A_NUMBER",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "bad_vol_num.zip"
            _write_csv_zip(zip_path, self.vol_columns, rows, member_name="Vol_2026-10-AB.CSV")
            with self.assertRaises(IngestVerificationError) as ctx:
                self.vol_ingestor.ingest_and_join(zip_path, [])
            self.assertIn("Volumetric Layer 2 failed", str(ctx.exception))

    def test_synthetic_volumetric_join_ranks_and_flags_sour_service(self) -> None:
        """Volumetric ingestor joins on FacilityID, ranks by throughput, and flags sour service."""
        infra_cols = list(ThreeLayerVerifier.REQUIRED_COLUMNS) + ["FacilityStartDate"]
        infra_rows = [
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
                "FacilityID": "ABGP0005",
                "FacilityProvinceState": "AB",
                "FacilityType": "GP",
                "FacilityName": "GAMMA SWEET-WITH-ACGAS PLANT",
                "FacilitySubType": "401",
                "FacilitySubTypeDesc": "GAS PLANT SWEET",
                "FacilityLocation": "05-02-003-04W5",
                "FacilityOperationalStatus": "ACTIVE",
                "OperatorBAID": "BA03",
                "OperatorName": "GAMMA GAS",
                "FacilityStartDate": "2022-09-10",
            },
        ]
        vol_rows = [
            {
                "ProductionMonth": "2026-10",
                "OperatorBAID": "BA01",
                "OperatorName": "ALPHA ENERGY",
                "ReportingFacilityID": "ABGP0002",
                "ReportingFacilitySubType": "404",
                "ReportingFacilitySubTypeDesc": "GAS PLANT ACID GAS INJECTION",
                "ReportingFacilityLocation": "02-02-003-04W5",
                "ActivityID": "REC",
                "ProductID": "GAS",
                "Volume": "500.0",
            },
            {
                "ProductionMonth": "2026-10",
                "OperatorBAID": "BA01",
                "OperatorName": "ALPHA ENERGY",
                "ReportingFacilityID": "ABGP0002",
                "ReportingFacilitySubType": "404",
                "ReportingFacilitySubTypeDesc": "GAS PLANT ACID GAS INJECTION",
                "ReportingFacilityLocation": "02-02-003-04W5",
                "ActivityID": "DISP",
                "ProductID": "COND",
                "Volume": "100.0",
            },
            {
                "ProductionMonth": "2026-10",
                "OperatorBAID": "BA03",
                "OperatorName": "GAMMA GAS",
                "ReportingFacilityID": "ABGP0005",
                "ReportingFacilitySubType": "401",
                "ReportingFacilitySubTypeDesc": "GAS PLANT SWEET",
                "ReportingFacilityLocation": "05-02-003-04W5",
                "ActivityID": "REC",
                "ProductID": "GAS",
                "Volume": "900.0",
            },
            {
                "ProductionMonth": "2026-10",
                "OperatorBAID": "BA03",
                "OperatorName": "GAMMA GAS",
                "ReportingFacilityID": "ABGP0005",
                "ReportingFacilitySubType": "401",
                "ReportingFacilitySubTypeDesc": "GAS PLANT SWEET",
                "ReportingFacilityLocation": "05-02-003-04W5",
                "ActivityID": "FLARE",
                "ProductID": "ACGAS",
                "Volume": "***",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            infra_zip = Path(tmp) / "infra.zip"
            vol_zip = Path(tmp) / "vol.zip"
            _write_csv_zip(infra_zip, infra_cols, infra_rows)
            _write_csv_zip(vol_zip, self.vol_columns, vol_rows, member_name="Vol_2026-10-AB.CSV")
            profile = self.facility_ingestor.ingest(infra_zip, volumetric_path=vol_zip)

        top_50 = profile["top_50_by_throughput"]
        self.assertEqual(len(top_50), 2)
        self.assertEqual(top_50[0]["facility_id"], "ABGP0005")
        self.assertEqual(top_50[0]["total_throughput_m3_oe"], 900.0)
        self.assertTrue(top_50[0]["sour_service"])
        self.assertEqual(top_50[0]["sour_reason"], "sour_product_acgas_sul")
        self.assertEqual(top_50[1]["facility_id"], "ABGP0002")
        self.assertEqual(top_50[1]["total_throughput_m3_oe"], 600.0)
        self.assertTrue(top_50[1]["sour_service"])
        self.assertEqual(top_50[1]["sour_reason"], "subtype_402_405")


if __name__ == "__main__":
    unittest.main()
