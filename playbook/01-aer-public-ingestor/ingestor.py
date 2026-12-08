"""Public Alberta Facility Infrastructure ingestor with 3-layer deterministic verification."""

from __future__ import annotations

import argparse
import csv
import io
import json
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

    def __init__(self, verifier: ThreeLayerVerifier | None = None) -> None:
        """Initialize the ingestor with a 3-layer deterministic verifier."""
        self.verifier = verifier or ThreeLayerVerifier()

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

    def ingest(self, input_path: Path, output_path: Path | None = None) -> dict[str, Any]:
        """Load, verify, profile Alberta rotating assets, and optionally write JSON output."""
        csv_name, fieldnames, rows = self.load_csv_from_zip(input_path)
        layer_results = self.verifier.verify(fieldnames, rows)

        profile = self._build_profile(csv_name, rows, layer_results)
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
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        """Execute ingestion and emit a concise verification summary."""
        args = self.build_parser().parse_args(argv)
        profile = PetrinexFacilityIngestor().ingest(args.input, args.output)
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
        if args.output is not None:
            print(f"Profile written: {args.output}")
        return 0


def main() -> int:
    """CLI entrypoint."""
    return IngestorCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
