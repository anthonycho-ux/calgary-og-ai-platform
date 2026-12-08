"""Public Alberta Facility Infrastructure ingestor with 3-layer deterministic verification."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any


class IngestVerificationError(ValueError):
    """Raised when public Alberta facility data fails deterministic 3-layer verification."""


@dataclass(frozen=True)
class PrivateAdapterBoundary:
    """Documents a private-only operational interface never sourced from public regulators."""

    name: str
    domain: str
    public_availability: str
    adapter_contract: str


@dataclass(frozen=True)
class VerificationLayerResult:
    """Outcome for one layer of the Feynman x Willison x Taleb verification pipeline."""

    layer: int
    name: str
    passed: bool
    severity: str
    details: dict[str, Any]


class PetrinexZipCsvReader:
    """Reads CSV payloads from Petrinex ZIP archives (including nested ZIPs)."""

    def load_csv_from_zip(self, archive_path: Path) -> tuple[str, list[str], list[dict[str, str]]]:
        """Read CSV header and rows from a Petrinex ZIP (supports nested ZIP archives)."""
        if not archive_path.is_file():
            raise IngestVerificationError(f"Input archive not found: {archive_path}")
        if not zipfile.is_zipfile(archive_path):
            raise IngestVerificationError(f"Input is not a valid ZIP archive: {archive_path}")

        csv_name, csv_bytes = self._extract_csv_bytes(archive_path)
        text = self._decode_csv_bytes(csv_bytes)
        reader = csv.DictReader(io.StringIO(text))
        rows = [dict(row) for row in reader]
        return csv_name, list(reader.fieldnames or []), rows

    def _extract_csv_bytes(self, archive_path: Path) -> tuple[str, bytes]:
        """Locate the CSV member inside an outer ZIP or one nested inner ZIP."""
        with zipfile.ZipFile(archive_path) as outer:
            members = outer.namelist()
            csv_members = [m for m in members if m.lower().endswith(".csv")]
            if csv_members:
                name = csv_members[0]
                return name, outer.read(name)

            nested_zips = [m for m in members if m.lower().endswith(".zip")]
            if nested_zips:
                nested_bytes = outer.read(nested_zips[0])
                with zipfile.ZipFile(io.BytesIO(nested_bytes)) as inner:
                    inner_csvs = [m for m in inner.namelist() if m.lower().endswith(".csv")]
                    if inner_csvs:
                        name = inner_csvs[0]
                        return name, inner.read(name)

        raise IngestVerificationError(f"No CSV file found inside ZIP archive: {archive_path}")

    @staticmethod
    def _decode_csv_bytes(raw: bytes) -> str:
        """Decode CSV bytes deterministically using UTF-8 with latin-1 fallback."""
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("latin-1")


class ThreeLayerVerifier:
    """Deterministic 3-layer data quality verifier for Petrinex AB Facility Infrastructure."""

    REQUIRED_COLUMNS: tuple[str, ...] = (
        "FacilityID",
        "FacilityProvinceState",
        "FacilityType",
        "FacilityName",
        "FacilitySubType",
        "FacilitySubTypeDesc",
        "FacilityLocation",
        "FacilityOperationalStatus",
        "OperatorBAID",
        "OperatorName",
    )
    CRITICAL_ID_COLUMNS: tuple[str, ...] = (
        "FacilityID",
        "FacilitySubType",
        "FacilityOperationalStatus",
        "OperatorBAID",
    )
    DATE_COLUMNS: tuple[str, ...] = (
        "FacilityStartDate",
        "FacilityOperationalStatusDate",
        "LicenceIssueDate",
        "OperatorStartDate",
    )
    COMPRESSOR_SUBTYPES: frozenset[str] = frozenset({"601"})
    GAS_PLANT_SUBTYPES: frozenset[str] = frozenset({"401", "402", "403", "404", "405", "406"})

    def verify(self, fieldnames: list[str] | None, rows: list[dict[str, str]]) -> list[VerificationLayerResult]:
        """Execute Layer 1, Layer 2, and Layer 3 deterministic checks."""
        layer1 = self._verify_syntax_and_structure(fieldnames, rows)
        layer2 = self._verify_semantic_and_logic(rows)
        layer3 = self._verify_external_grounding(rows)
        return [layer1, layer2, layer3]

    def _verify_syntax_and_structure(
        self, fieldnames: list[str] | None, rows: list[dict[str, str]]
    ) -> VerificationLayerResult:
        """Layer 1: Verify expected CSV header columns and non-empty row payload."""
        if not fieldnames:
            raise IngestVerificationError("Layer 1 failed: CSV has no header columns.")
        missing = [col for col in self.REQUIRED_COLUMNS if col not in fieldnames]
        if missing:
            raise IngestVerificationError(
                f"Layer 1 failed: missing required columns: {', '.join(missing)}"
            )
        if not rows:
            raise IngestVerificationError("Layer 1 failed: CSV contains 0 data rows.")
        return VerificationLayerResult(
            layer=1,
            name="Syntax & Structure",
            passed=True,
            severity="OK",
            details={"column_count": len(fieldnames), "row_count": len(rows)},
        )

    def _verify_semantic_and_logic(self, rows: list[dict[str, str]]) -> VerificationLayerResult:
        """Layer 2: Check null-void rates on critical columns and temporal sanity on dates."""
        total = len(rows)
        null_rates: dict[str, float] = {}
        warnings: list[str] = []

        for col in self.CRITICAL_ID_COLUMNS:
            nulls = sum(1 for r in rows if not str(r.get(col, "")).strip())
            rate = round(nulls / total, 6)
            null_rates[col] = rate
            if rate > 0.20:
                raise IngestVerificationError(
                    f"Layer 2 failed: critical null-void rate {rate:.2%} (>20%) in '{col}'."
                )
            if rate > 0.05:
                warnings.append(f"'{col}' null rate {rate:.2%} exceeds 5% warning threshold")

        max_year = date.today().year + 1
        date_anomalies: list[str] = []
        dates_checked = 0
        for row_idx, row in enumerate(rows):
            for col in self.DATE_COLUMNS:
                raw_val = str(row.get(col, "")).strip()
                if not raw_val:
                    continue
                dates_checked += 1
                try:
                    parsed = datetime.strptime(raw_val, "%Y-%m-%d").date()
                except ValueError as exc:
                    raise IngestVerificationError(
                        f"Layer 2 failed: invalid date '{raw_val}' in '{col}' at row {row_idx}."
                    ) from exc
                if parsed.year < 1900 or parsed.year > max_year:
                    date_anomalies.append(f"row={row_idx} {col}={raw_val}")

        if date_anomalies:
            raise IngestVerificationError(
                f"Layer 2 failed: out-of-range dates detected: {', '.join(date_anomalies[:5])}"
            )

        severity = "WARNING" if warnings else "OK"
        return VerificationLayerResult(
            layer=2,
            name="Semantic & Logic",
            passed=True,
            severity=severity,
            details={
                "null_rates": null_rates,
                "dates_checked": dates_checked,
                "warnings": warnings,
            },
        )

    def _verify_external_grounding(self, rows: list[dict[str, str]]) -> VerificationLayerResult:
        """Layer 3: Verify Alberta rotating-asset subtypes (601 and 401-406) exist and are active."""
        active_compressors = 0
        active_gas_plants = 0
        for row in rows:
            status = str(row.get("FacilityOperationalStatus", "")).strip().upper()
            subtype = str(row.get("FacilitySubType", "")).strip()
            if status != "ACTIVE":
                continue
            if subtype in self.COMPRESSOR_SUBTYPES:
                active_compressors += 1
            elif subtype in self.GAS_PLANT_SUBTYPES:
                active_gas_plants += 1

        if active_compressors == 0:
            raise IngestVerificationError(
                "Layer 3 failed: zero ACTIVE compressor stations (Subtype 601) found."
            )
        if active_gas_plants == 0:
            raise IngestVerificationError(
                "Layer 3 failed: zero ACTIVE gas plants (Subtypes 401-406) found."
            )
        return VerificationLayerResult(
            layer=3,
            name="External Grounding",
            passed=True,
            severity="OK",
            details={
                "active_compressor_stations_601": active_compressors,
                "active_gas_plants_401_406": active_gas_plants,
            },
        )


class PetrinexFacilityIngestor:
    """Ingests Petrinex Alberta Facility Infrastructure archives into verified asset profiles."""

    SOURCE_URL = "https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/Infra/Facility%20Infrastructure/CSV"

    def __init__(
        self,
        verifier: ThreeLayerVerifier | None = None,
        zip_reader: PetrinexZipCsvReader | None = None,
    ) -> None:
        """Initialize the ingestor with a 3-layer deterministic verifier."""
        self.verifier = verifier or ThreeLayerVerifier()
        self.zip_reader = zip_reader or PetrinexZipCsvReader()

    @staticmethod
    def private_boundaries() -> list[PrivateAdapterBoundary]:
        """Return explicit swappable boundaries for non-public OT/ERP data."""
        return [
            PrivateAdapterBoundary(
                name="LiveOTTelemetryAdapter",
                domain="Purdue Levels 0-3 (PLC / OPC-UA / OSIsoft PI vibration, thermal, oil tags)",
                public_availability="Never public by safety/security law; crosses optical diode into DMZ.",
                adapter_contract="Maps private tag IDs 1:1 onto Petrinex FacilityID.",
            ),
            PrivateAdapterBoundary(
                name="PrivateERPPOAdapter",
                domain="Purdue Level 4 (SAP PM / IBM Maximo spare-part material masters & PO tables)",
                public_availability="Confidential corporate ERP records; zero public exposure.",
                adapter_contract="Exposes audited Stage-2 read/draft packages behind maker-checker gate.",
            ),
            PrivateAdapterBoundary(
                name="PrivateMSARateCardAdapter",
                domain="Purdue Level 5 (Vendor Master Service Agreements & field-ticket standby rates)",
                public_availability="Confidential commercial contracts; isolated behind synthetic stubs.",
                adapter_contract="Provides deterministic 3-way match validation against field tickets.",
            ),
        ]

    def load_csv_from_zip(self, archive_path: Path) -> tuple[str, list[str], list[dict[str, str]]]:
        """Read CSV header and rows from a Petrinex ZIP (supports nested ZIP archives)."""
        return self.zip_reader.load_csv_from_zip(archive_path)

    def ingest(
        self,
        input_path: Path,
        output_path: Path | None = None,
        volumetric_path: Path | None = None,
    ) -> dict[str, Any]:
        """Load, verify, profile Alberta rotating assets, optionally join volumetrics, and write JSON."""
        csv_name, fieldnames, rows = self.load_csv_from_zip(input_path)
        layer_results = self.verifier.verify(fieldnames, rows)

        profile = self._build_profile(csv_name, rows, layer_results)
        if volumetric_path is not None:
            vol_ingestor = PetrinexVolumetricIngestor(zip_reader=self.zip_reader)
            vol_summary, top_50 = vol_ingestor.ingest_and_join(volumetric_path, rows)
            profile["volumetric_throughput"] = vol_summary
            profile["top_50_by_throughput"] = top_50
        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return profile

    def _build_profile(
        self,
        csv_name: str,
        rows: list[dict[str, str]],
        layer_results: list[VerificationLayerResult],
    ) -> dict[str, Any]:
        """Compute deterministic facility status, subtype, location, and operator counts."""
        status_counts: Counter[str] = Counter()
        subtype_totals: Counter[str] = Counter()
        subtype_active: Counter[str] = Counter()
        subtype_desc: dict[str, str] = {}
        operator_stats: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "operator_baid": "",
                "operator_name": "",
                "active_compressors_601": 0,
                "active_gas_plants_401_406": 0,
                "active_wedge_total": 0,
            }
        )

        wedge_subtypes = self.verifier.COMPRESSOR_SUBTYPES | self.verifier.GAS_PLANT_SUBTYPES
        active_wedge_total = 0
        active_wedge_with_location = 0

        for row in rows:
            status = str(row.get("FacilityOperationalStatus", "")).strip().upper() or "UNKNOWN"
            subtype = str(row.get("FacilitySubType", "")).strip()
            desc = str(row.get("FacilitySubTypeDesc", "")).strip()
            status_counts[status] += 1

            if subtype not in wedge_subtypes:
                continue

            subtype_totals[subtype] += 1
            if desc and subtype not in subtype_desc:
                subtype_desc[subtype] = desc

            if status != "ACTIVE":
                continue

            active_wedge_total += 1
            subtype_active[subtype] += 1
            if str(row.get("FacilityLocation", "")).strip():
                active_wedge_with_location += 1

            baid = str(row.get("OperatorBAID", "")).strip() or "UNKNOWN"
            op_name = str(row.get("OperatorName", "")).strip() or "UNKNOWN"
            entry = operator_stats[baid]
            entry["operator_baid"] = baid
            entry["operator_name"] = op_name
            if subtype in self.verifier.COMPRESSOR_SUBTYPES:
                entry["active_compressors_601"] += 1
            else:
                entry["active_gas_plants_401_406"] += 1
            entry["active_wedge_total"] += 1

        active_by_subtype = {
            code: {
                "description": subtype_desc.get(code, ""),
                "active_count": subtype_active[code],
                "total_count": subtype_totals[code],
            }
            for code in sorted(wedge_subtypes)
        }
        top_10_operators = sorted(
            operator_stats.values(),
            key=lambda item: (-item["active_wedge_total"], item["operator_name"]),
        )[:10]
        location_pct = (
            round((active_wedge_with_location / active_wedge_total) * 100.0, 2)
            if active_wedge_total
            else 0.0
        )

        return {
            "source_url": self.SOURCE_URL,
            "csv_member": csv_name,
            "total_facilities": len(rows),
            "status_breakdown": dict(status_counts.most_common()),
            "day1_rotating_wedge": {
                "active_compressor_stations_601": subtype_active["601"],
                "total_compressor_stations_601": subtype_totals["601"],
                "active_gas_plants_401_406": sum(
                    subtype_active[c] for c in self.verifier.GAS_PLANT_SUBTYPES
                ),
                "total_gas_plants_401_406": sum(
                    subtype_totals[c] for c in self.verifier.GAS_PLANT_SUBTYPES
                ),
                "active_rotating_wedge_total": active_wedge_total,
                "active_wedge_location_completeness_pct": location_pct,
                "active_by_subtype": active_by_subtype,
                "top_10_operators": top_10_operators,
            },
            "verification_layers": [asdict(r) for r in layer_results],
            "private_adapter_boundaries": [asdict(b) for b in self.private_boundaries()],
        }


class VolumetricThreeLayerVerifier:
    """Deterministic 3-layer data quality verifier for Petrinex AB Conventional Volumetrics."""

    REQUIRED_COLUMNS: tuple[str, ...] = (
        "ProductionMonth",
        "OperatorBAID",
        "OperatorName",
        "ReportingFacilityID",
        "ReportingFacilitySubType",
        "ReportingFacilitySubTypeDesc",
        "ReportingFacilityLocation",
        "ActivityID",
        "ProductID",
        "Volume",
    )
    CRITICAL_ID_COLUMNS: tuple[str, ...] = (
        "ProductionMonth",
        "ReportingFacilityID",
        "ReportingFacilitySubType",
        "OperatorBAID",
    )
    GAS_PLANT_SUBTYPES: frozenset[str] = ThreeLayerVerifier.GAS_PLANT_SUBTYPES
    REDACTED_VOLUME_TOKENS: frozenset[str] = frozenset({"***"})

    @classmethod
    def parse_volume(cls, vol_raw: str, row_idx: int) -> float | None:
        """Parse a Petrinex Volume string, returning None for empty or '***' redacted cells."""
        cleaned = str(vol_raw).strip()
        if not cleaned or cleaned in cls.REDACTED_VOLUME_TOKENS:
            return None
        try:
            vol_val = float(cleaned)
        except ValueError as exc:
            raise IngestVerificationError(
                f"Volumetric Layer 2 failed: non-numeric Volume '{cleaned}' at row {row_idx}."
            ) from exc
        if not math.isfinite(vol_val):
            raise IngestVerificationError(
                f"Volumetric Layer 2 failed: non-finite Volume '{cleaned}' at row {row_idx}."
            )
        return vol_val

    def verify(
        self, fieldnames: list[str] | None, rows: list[dict[str, str]]
    ) -> list[VerificationLayerResult]:
        """Execute Layer 1, Layer 2, and Layer 3 deterministic checks on volumetric rows."""
        layer1 = self._verify_syntax_and_structure(fieldnames, rows)
        layer2 = self._verify_semantic_and_logic(rows)
        layer3 = self._verify_external_grounding(rows)
        return [layer1, layer2, layer3]

    def _verify_syntax_and_structure(
        self, fieldnames: list[str] | None, rows: list[dict[str, str]]
    ) -> VerificationLayerResult:
        """Layer 1: Verify expected volumetric CSV header columns and non-empty row payload."""
        if not fieldnames:
            raise IngestVerificationError("Volumetric Layer 1 failed: CSV has no header columns.")
        missing = [col for col in self.REQUIRED_COLUMNS if col not in fieldnames]
        if missing:
            raise IngestVerificationError(
                f"Volumetric Layer 1 failed: missing required columns: {', '.join(missing)}"
            )
        if not rows:
            raise IngestVerificationError("Volumetric Layer 1 failed: CSV contains 0 data rows.")
        return VerificationLayerResult(
            layer=1,
            name="Volumetric Syntax & Structure",
            passed=True,
            severity="OK",
            details={"column_count": len(fieldnames), "row_count": len(rows)},
        )

    def _verify_semantic_and_logic(self, rows: list[dict[str, str]]) -> VerificationLayerResult:
        """Layer 2: Check null-void rates, ProductionMonth format, and numeric Volume sanity."""
        total = len(rows)
        null_rates: dict[str, float] = {}
        warnings: list[str] = []

        for col in self.CRITICAL_ID_COLUMNS:
            nulls = sum(1 for r in rows if not str(r.get(col, "")).strip())
            rate = round(nulls / total, 6)
            null_rates[col] = rate
            if rate > 0.20:
                raise IngestVerificationError(
                    f"Volumetric Layer 2 failed: critical null-void rate {rate:.2%} (>20%) in '{col}'."
                )
            if rate > 0.05:
                warnings.append(f"'{col}' null rate {rate:.2%} exceeds 5% warning threshold")

        max_year = date.today().year + 1
        months_seen: set[str] = set()
        numeric_volumes = 0
        redacted_volumes = 0
        for row_idx, row in enumerate(rows):
            month_raw = str(row.get("ProductionMonth", "")).strip()
            if month_raw:
                try:
                    parsed_month = datetime.strptime(month_raw, "%Y-%m").date()
                except ValueError as exc:
                    raise IngestVerificationError(
                        f"Volumetric Layer 2 failed: invalid ProductionMonth '{month_raw}' at row {row_idx}."
                    ) from exc
                if parsed_month.year < 1900 or parsed_month.year > max_year:
                    raise IngestVerificationError(
                        f"Volumetric Layer 2 failed: out-of-range ProductionMonth '{month_raw}' at row {row_idx}."
                    )
                months_seen.add(month_raw)

            vol_raw = str(row.get("Volume", "")).strip()
            if vol_raw in self.REDACTED_VOLUME_TOKENS:
                redacted_volumes += 1
            elif self.parse_volume(vol_raw, row_idx) is not None:
                numeric_volumes += 1

        severity = "WARNING" if warnings else "OK"
        return VerificationLayerResult(
            layer=2,
            name="Volumetric Semantic & Logic",
            passed=True,
            severity=severity,
            details={
                "null_rates": null_rates,
                "production_months": sorted(months_seen),
                "numeric_volumes_checked": numeric_volumes,
                "redacted_volumes_masked": redacted_volumes,
                "warnings": warnings,
            },
        )

    def _verify_external_grounding(self, rows: list[dict[str, str]]) -> VerificationLayerResult:
        """Layer 3: Verify gas plants (401-406) report positive gas/liquids throughput."""
        reporting_plants: set[str] = set()
        gas_receipt_e3m3 = 0.0
        liquids_disp_m3 = 0.0
        for row_idx, row in enumerate(rows):
            subtype = str(row.get("ReportingFacilitySubType", "")).strip()
            if subtype not in self.GAS_PLANT_SUBTYPES:
                continue
            fid = str(row.get("ReportingFacilityID", "")).strip()
            if fid:
                reporting_plants.add(fid)
            vol = self.parse_volume(row.get("Volume", ""), row_idx)
            if vol is None:
                continue
            prod = str(row.get("ProductID", "")).strip()
            act = str(row.get("ActivityID", "")).strip()
            if prod == "GAS" and act == "REC":
                gas_receipt_e3m3 += vol
            elif prod in PetrinexVolumetricIngestor.LIQUID_PRODUCTS and act == "DISP":
                liquids_disp_m3 += vol

        if not reporting_plants:
            raise IngestVerificationError(
                "Volumetric Layer 3 failed: zero gas plant (401-406) volumetric records found."
            )
        if gas_receipt_e3m3 <= 0.0 and liquids_disp_m3 <= 0.0:
            raise IngestVerificationError(
                "Volumetric Layer 3 failed: zero positive gas receipt or liquids disposition throughput."
            )
        return VerificationLayerResult(
            layer=3,
            name="Volumetric External Grounding",
            passed=True,
            severity="OK",
            details={
                "reporting_gas_plants_401_406": len(reporting_plants),
                "total_gas_receipt_e3m3": round(gas_receipt_e3m3, 2),
                "total_liquids_disposition_m3": round(liquids_disp_m3, 2),
            },
        )


class PetrinexVolumetricIngestor:
    """Ingests Petrinex AB conventional volumetric CSVs and joins throughput onto FacilityID."""

    SOURCE_URL_TEMPLATE = "https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/Vol/{month}/CSV"
    LIQUID_PRODUCTS: frozenset[str] = frozenset(
        {
            "OIL",
            "COND",
            "C5-SP",
            "C5-MX",
            "C4-MX",
            "C4-SP",
            "C3-MX",
            "C3-SP",
            "C2-MX",
            "C2-SP",
            "LITEMX",
            "NC4-MX",
            "IC4-MX",
            "NC5-MX",
            "IC5-MX",
            "C6-MX",
            "SYNCRD",
        }
    )
    SOUR_SUBTYPES: frozenset[str] = frozenset({"402", "403", "404", "405"})
    SOUR_PRODUCTS: frozenset[str] = frozenset({"ACGAS", "SUL", "SBASE", "SBLOC", "SPRILL"})

    def __init__(
        self,
        verifier: VolumetricThreeLayerVerifier | None = None,
        zip_reader: PetrinexZipCsvReader | None = None,
    ) -> None:
        """Initialize the volumetric ingestor with a 3-layer verifier and ZIP/CSV reader."""
        self.verifier = verifier or VolumetricThreeLayerVerifier()
        self.zip_reader = zip_reader or PetrinexZipCsvReader()

    def ingest_and_join(
        self,
        volumetric_zip: Path,
        facility_rows: list[dict[str, str]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Verify volumetric data, aggregate per-facility throughput, and join on FacilityID."""
        csv_name, fieldnames, rows = self.zip_reader.load_csv_from_zip(volumetric_zip)
        layer_results = self.verifier.verify(fieldnames, rows)

        infra_by_id = {
            str(r.get("FacilityID", "")).strip(): r
            for r in facility_rows
            if str(r.get("FacilityID", "")).strip()
        }

        wedge_subtypes = ThreeLayerVerifier.COMPRESSOR_SUBTYPES | ThreeLayerVerifier.GAS_PLANT_SUBTYPES
        per_facility: dict[str, dict[str, Any]] = {}
        production_months: set[str] = set()

        for row in rows:
            month = str(row.get("ProductionMonth", "")).strip()
            if month:
                production_months.add(month)

            subtype = str(row.get("ReportingFacilitySubType", "")).strip()
            if subtype not in wedge_subtypes:
                continue

            fid = str(row.get("ReportingFacilityID", "")).strip()
            if not fid:
                continue

            entry = per_facility.get(fid)
            if entry is None:
                infra = infra_by_id.get(fid, {})
                entry = {
                    "facility_id": fid,
                    "facility_name": (
                        str(infra.get("FacilityName", "")).strip()
                        or str(row.get("ReportingFacilityName", "")).strip()
                    ),
                    "facility_subtype": str(infra.get("FacilitySubType", "")).strip() or subtype,
                    "facility_subtype_desc": (
                        str(infra.get("FacilitySubTypeDesc", "")).strip()
                        or str(row.get("ReportingFacilitySubTypeDesc", "")).strip()
                    ),
                    "facility_location": (
                        str(infra.get("FacilityLocation", "")).strip()
                        or str(row.get("ReportingFacilityLocation", "")).strip()
                    ),
                    "facility_operational_status": (
                        str(infra.get("FacilityOperationalStatus", "")).strip().upper() or "UNKNOWN"
                    ),
                    "operator_baid": (
                        str(infra.get("OperatorBAID", "")).strip()
                        or str(row.get("OperatorBAID", "")).strip()
                    ),
                    "operator_name": (
                        str(infra.get("OperatorName", "")).strip()
                        or str(row.get("OperatorName", "")).strip()
                    ),
                    "matched_in_infrastructure": fid in infra_by_id,
                    "gas_receipt_e3m3": 0.0,
                    "gas_disposition_e3m3": 0.0,
                    "liquids_disposition_m3": 0.0,
                    "liquids_processed_m3": 0.0,
                    "_sour_subtype": (
                        (str(infra.get("FacilitySubType", "")).strip() or subtype)
                        in self.SOUR_SUBTYPES
                    ),
                    "_sour_product": False,
                }
                per_facility[fid] = entry

            prod = str(row.get("ProductID", "")).strip()
            act = str(row.get("ActivityID", "")).strip()
            if prod in self.SOUR_PRODUCTS:
                entry["_sour_product"] = True

            vol = self.verifier.parse_volume(row.get("Volume", ""), 0)
            if vol is None:
                continue
            if prod == "GAS":
                if act == "REC":
                    entry["gas_receipt_e3m3"] += vol
                elif act == "DISP":
                    entry["gas_disposition_e3m3"] += vol
            elif prod in self.LIQUID_PRODUCTS:
                if act == "DISP":
                    entry["liquids_disposition_m3"] += vol
                elif act == "PROC":
                    entry["liquids_processed_m3"] += vol

        finalized: list[dict[str, Any]] = []
        total_gas_rec = 0.0
        total_gas_disp = 0.0
        total_liq_disp = 0.0
        total_liq_proc = 0.0
        matched_count = 0
        sour_count = 0

        for entry in per_facility.values():
            sour_sub = entry.pop("_sour_subtype")
            sour_prod = entry.pop("_sour_product")
            sour_service = sour_sub or sour_prod
            if sour_sub and sour_prod:
                sour_reason = "subtype_402_405_and_sour_product"
            elif sour_sub:
                sour_reason = "subtype_402_405"
            elif sour_prod:
                sour_reason = "sour_product_acgas_sul"
            else:
                sour_reason = "sweet"

            gas_rec = round(entry["gas_receipt_e3m3"], 2)
            gas_disp = round(entry["gas_disposition_e3m3"], 2)
            liq_disp = round(entry["liquids_disposition_m3"], 2)
            liq_proc = round(entry["liquids_processed_m3"], 2)
            total_oe = round(gas_rec + liq_disp, 2)

            entry["gas_receipt_e3m3"] = gas_rec
            entry["gas_disposition_e3m3"] = gas_disp
            entry["liquids_disposition_m3"] = liq_disp
            entry["liquids_processed_m3"] = liq_proc
            entry["total_throughput_m3_oe"] = total_oe
            entry["sour_service"] = sour_service
            entry["sour_reason"] = sour_reason

            total_gas_rec += gas_rec
            total_gas_disp += gas_disp
            total_liq_disp += liq_disp
            total_liq_proc += liq_proc
            if entry["matched_in_infrastructure"]:
                matched_count += 1
            if sour_service:
                sour_count += 1
            finalized.append(entry)

        ranked = sorted(
            finalized,
            key=lambda item: (
                -item["total_throughput_m3_oe"],
                -item["gas_receipt_e3m3"],
                item["facility_id"],
            ),
        )
        top_50: list[dict[str, Any]] = []
        for idx, item in enumerate(ranked[:50], start=1):
            ranked_item = {"rank": idx, **item}
            top_50.append(ranked_item)

        month_label = sorted(production_months)[-1] if production_months else "unknown"
        summary = {
            "production_month": month_label,
            "source_url": self.SOURCE_URL_TEMPLATE.format(month=month_label),
            "csv_member": csv_name,
            "total_volumetric_rows": len(rows),
            "reporting_gas_plants_401_406": len(finalized),
            "matched_facility_ids_in_infrastructure": matched_count,
            "sour_service_facility_count": sour_count,
            "compressor_601_reporting_note": (
                "Petrinex AB conventional volumetrics are reported at gas plants (401-406) "
                "and batteries; standalone compressor stations (601) do not report monthly "
                "facility volumes."
            ),
            "total_gas_receipt_e3m3": round(total_gas_rec, 2),
            "total_gas_disposition_e3m3": round(total_gas_disp, 2),
            "total_liquids_disposition_m3": round(total_liq_disp, 2),
            "total_liquids_processed_m3": round(total_liq_proc, 2),
            "top_50_sour_service_count": sum(1 for item in top_50 if item["sour_service"]),
            "verification_layers": [asdict(r) for r in layer_results],
        }
        return summary, top_50


class IngestorCLI:
    """Command-line interface for running the Alberta public facility ingestor."""

    def build_parser(self) -> argparse.ArgumentParser:
        """Construct the CLI argument parser."""
        parser = argparse.ArgumentParser(
            description="Ingest and deterministically verify Petrinex AB Facility Infrastructure."
        )
        parser.add_argument(
            "--input",
            type=Path,
            required=True,
            help="Path to downloaded Petrinex AB Facility Infrastructure ZIP.",
        )
        parser.add_argument(
            "--output",
            type=Path,
            required=False,
            help="Optional path to write the verified JSON asset profile.",
        )
        parser.add_argument(
            "--volumetric",
            type=Path,
            required=False,
            help="Optional path to Petrinex AB conventional volumetric ZIP to join on FacilityID.",
        )
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        """Execute ingestion and emit a concise verification summary."""
        args = self.build_parser().parse_args(argv)
        profile = PetrinexFacilityIngestor().ingest(
            args.input,
            args.output,
            volumetric_path=args.volumetric,
        )
        wedge = profile["day1_rotating_wedge"]

        print(f"Source CSV: {profile['csv_member']} (rows={profile['total_facilities']})")
        for layer in profile["verification_layers"]:
            print(f"  [PASS] Layer {layer['layer']} ({layer['name']}): {layer['severity']}")
        print(
            "Day-1 Rotating Wedge (ACTIVE): "
            f"Compressors(601)={wedge['active_compressor_stations_601']} / "
            f"{wedge['total_compressor_stations_601']} total | "
            f"GasPlants(401-406)={wedge['active_gas_plants_401_406']} / "
            f"{wedge['total_gas_plants_401_406']} total | "
            f"WedgeTotal={wedge['active_rotating_wedge_total']} | "
            f"LocationCompleteness={wedge['active_wedge_location_completeness_pct']}%"
        )
        if "volumetric_throughput" in profile:
            vol = profile["volumetric_throughput"]
            print(
                f"Volumetric ({vol['production_month']}): "
                f"Plants={vol['reporting_gas_plants_401_406']} "
                f"(matched={vol['matched_facility_ids_in_infrastructure']}, "
                f"sour={vol['sour_service_facility_count']}) | "
                f"GasRec={vol['total_gas_receipt_e3m3']:,.2f} e3m3 | "
                f"LiqDisp={vol['total_liquids_disposition_m3']:,.2f} m3 | "
                f"Top50Sour={vol['top_50_sour_service_count']}/50"
            )
        if args.output is not None:
            print(f"Profile written: {args.output}")
        return 0


def main() -> int:
    """CLI entrypoint."""
    return IngestorCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
