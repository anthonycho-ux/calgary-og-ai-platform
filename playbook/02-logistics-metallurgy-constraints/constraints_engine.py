"""Week 2: Alberta Spring Thaw Road-Ban & Heavy Metallurgy Constraint Engine."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
MODULE_01_DIR = PROJECT_ROOT / "playbook" / "01-aer-public-ingestor"
if str(MODULE_01_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_01_DIR))

from ingestor import PetrinexFacilityIngestor, ThreeLayerVerifier  # noqa: E402


@dataclass(frozen=True)
class MetallurgyLeadProfile:
    """Heavy metallurgy fabrication and forging queue bounds."""

    component_class: str
    min_weeks: int
    max_weeks: int
    charpy_reset_penalty_weeks: int
    requires_sour_service: bool


@dataclass(frozen=True)
class HeuristicSeasonalWindow:
    """Heuristic Alberta spring road-ban calendar window by township band (not live frost-probe telemetry)."""

    region: str
    township_min: int
    township_max: int
    start_month: int
    start_day: int
    end_month: int
    end_day: int
    axle_weight_cap_pct: int = 75

    def contains_date(self, target: date) -> bool:
        """Return True if target falls inside this region's spring road-ban window."""
        start = date(target.year, self.start_month, self.start_day)
        end = date(target.year, self.end_month, self.end_day)
        return start <= target <= end

    def pre_thaw_staging_date(self, year: int) -> date:
        """Return the last heavy-haul staging date 7 days prior to regional road bans."""
        return date(year, self.start_month, self.start_day) - timedelta(days=7)


class AlbertaLogisticsMetallurgyEngine:
    """Overlays Alberta spring road-ban and metallurgy queues onto real Petrinex facilities."""

    SOUR_PLANT_SUBTYPES: frozenset[str] = frozenset({"402", "403", "404", "405"})

    ROAD_BAN_SOURCE: str = "heuristic_seasonal_proxy"

    HEURISTIC_SEASONAL_WINDOWS: tuple[HeuristicSeasonalWindow, ...] = (
        HeuristicSeasonalWindow("South (Twp 1-35)", 1, 35, 2, 25, 4, 30),
        HeuristicSeasonalWindow("Central (Twp 36-70)", 36, 70, 3, 10, 5, 20),
        HeuristicSeasonalWindow("North (Twp 71-126)", 71, 126, 4, 1, 6, 5),
    )

    METALLURGY_PROFILES: tuple[MetallurgyLeadProfile, ...] = (
        MetallurgyLeadProfile(
            component_class="Packaged Gas Compression Train",
            min_weeks=60,
            max_weeks=72,
            charpy_reset_penalty_weeks=18,
            requires_sour_service=False,
        ),
        MetallurgyLeadProfile(
            component_class="Heavy-Wall Inconel Pressure Vessel",
            min_weeks=50,
            max_weeks=75,
            charpy_reset_penalty_weeks=20,
            requires_sour_service=True,
        ),
        MetallurgyLeadProfile(
            component_class="Severe-Service Cryogenic / Fire-Safe Valve",
            min_weeks=39,
            max_weeks=60,
            charpy_reset_penalty_weeks=12,
            requires_sour_service=True,
        ),
    )

    def __init__(self, ingestor: PetrinexFacilityIngestor | None = None) -> None:
        """Compose with Module 01 PetrinexFacilityIngestor for verified public ground truth."""
        self.ingestor = ingestor or PetrinexFacilityIngestor()

    def classify_seasonal_window(self, township: int) -> HeuristicSeasonalWindow:
        """Map an Alberta numeric township (1-126) to its heuristic spring seasonal window."""
        for window in self.HEURISTIC_SEASONAL_WINDOWS:
            if window.township_min <= township <= window.township_max:
                return window
        raise ValueError(f"Alberta township out of range (1-126): {township}")

    def is_sour_service(self, row: dict[str, str]) -> bool:
        """Determine sour/acid-gas metallurgy requirement from public Petrinex fields."""
        subtype = str(row.get("FacilitySubType", "")).strip()
        if subtype in self.SOUR_PLANT_SUBTYPES:
            return True
        raw_sulphur = str(row.get("MaxApprovedSulphurInletRate", "")).strip()
        if raw_sulphur:
            try:
                return float(raw_sulphur) > 0.0
            except ValueError:
                return False
        return False

    def evaluate_facility(self, row: dict[str, str], target_turnaround: date) -> dict[str, Any]:
        """Compute road-ban collision, pre-thaw staging date, and metallurgy order deadline."""
        township = int(str(row["FacilityTownship"]).strip())
        window = self.classify_seasonal_window(township)
        sour = self.is_sour_service(row)

        # Heavy-haul equipment must arrive on site 14 days prior to turnaround window
        site_delivery_target = target_turnaround - timedelta(days=14)
        collision = window.contains_date(site_delivery_target)
        effective_ship_by = (
            window.pre_thaw_staging_date(site_delivery_target.year)
            if collision
            else site_delivery_target
        )

        # Select governing long-lead metallurgy profile
        governing = (
            self.METALLURGY_PROFILES[1] if sour else self.METALLURGY_PROFILES[0]
        )
        nominal_po_deadline = effective_ship_by - timedelta(weeks=governing.max_weeks)
        charpy_protected_po_deadline = nominal_po_deadline - timedelta(
            weeks=governing.charpy_reset_penalty_weeks
        )

        return {
            "facility_id": str(row["FacilityID"]).strip(),
            "facility_name": str(row["FacilityName"]).strip(),
            "subtype": str(row["FacilitySubType"]).strip(),
            "operator_name": str(row["OperatorName"]).strip(),
            "location": str(row["FacilityLocation"]).strip(),
            "township": township,
            "thaw_region": window.region,
            "road_ban_source": self.ROAD_BAN_SOURCE,
            "sour_service": sour,
            "governing_component": governing.component_class,
            "road_ban_collision": collision,
            "effective_heavy_haul_ship_by": effective_ship_by.isoformat(),
            "nominal_po_deadline": nominal_po_deadline.isoformat(),
            "charpy_protected_po_deadline": charpy_protected_po_deadline.isoformat(),
        }

    def analyze_archive(
        self,
        input_path: Path,
        target_turnaround: date,
        output_path: Path | None = None,
    ) -> dict[str, Any]:
        """Run verified public ingestion and overlay spring road-ban & metallurgy constraints."""
        csv_name, fieldnames, rows = self.ingestor.load_csv_from_zip(input_path)
        self.ingestor.verifier.verify(fieldnames, rows)

        wedge_subtypes = (
            ThreeLayerVerifier.COMPRESSOR_SUBTYPES | ThreeLayerVerifier.GAS_PLANT_SUBTYPES
        )
        region_counts: Counter[str] = Counter()
        collision_counts: Counter[str] = Counter()
        sour_total = 0
        sour_with_collision = 0
        evaluated: list[dict[str, Any]] = []

        for row in rows:
            if str(row.get("FacilityOperationalStatus", "")).strip().upper() != "ACTIVE":
                continue
            if str(row.get("FacilitySubType", "")).strip() not in wedge_subtypes:
                continue
            item = self.evaluate_facility(row, target_turnaround)
            evaluated.append(item)
            region_counts[item["thaw_region"]] += 1
            if item["road_ban_collision"]:
                collision_counts[item["thaw_region"]] += 1
            if item["sour_service"]:
                sour_total += 1
                if item["road_ban_collision"]:
                    sour_with_collision += 1

        high_risk_samples = [
            e for e in evaluated if e["sour_service"] and e["road_ban_collision"]
        ][:15]

        report = {
            "source_csv": csv_name,
            "target_turnaround_date": target_turnaround.isoformat(),
            "road_ban_source": self.ROAD_BAN_SOURCE,
            "road_ban_data_note": (
                "open.alberta.ca publishes provincial road ban lists as PDFs rather than "
                "bulk CSV/XLSX datasets; road-ban windows here are deterministic township "
                "seasonal calendar proxies, not live 25 cm frost-probe telemetry."
            ),
            "active_wedge_evaluated": len(evaluated),
            "regional_breakdown": dict(region_counts),
            "road_ban_collisions_by_region": dict(collision_counts),
            "total_road_ban_collisions": sum(collision_counts.values()),
            "sour_service_facilities": sour_total,
            "sour_service_with_road_ban_collision": sour_with_collision,
            "metallurgy_profiles": [asdict(m) for m in self.METALLURGY_PROFILES],
            "heuristic_seasonal_windows": [asdict(w) for w in self.HEURISTIC_SEASONAL_WINDOWS],
            "high_risk_sour_collision_samples": high_risk_samples,
        }
        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report


class ConstraintsCLI:
    """CLI for running the Week 2 Alberta Logistics & Metallurgy Constraint Engine."""

    def build_parser(self) -> argparse.ArgumentParser:
        """Build argument parser."""
        parser = argparse.ArgumentParser(
            description="Overlay Alberta spring road-ban and metallurgy queues onto Petrinex assets."
        )
        parser.add_argument("--input", type=Path, required=True, help="Petrinex AB ZIP archive.")
        parser.add_argument(
            "--target-turnaround",
            type=str,
            default="2027-05-15",
            help="Target turnaround date (YYYY-MM-DD).",
        )
        parser.add_argument("--output", type=Path, required=False, help="Output JSON report path.")
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        """Execute constraint analysis and print summary."""
        args = self.build_parser().parse_args(argv)
        target = datetime.strptime(args.target_turnaround, "%Y-%m-%d").date()
        report = AlbertaLogisticsMetallurgyEngine().analyze_archive(
            args.input, target, args.output
        )
        print(
            f"Evaluated {report['active_wedge_evaluated']} active Alberta rotating assets "
            f"for target turnaround {report['target_turnaround_date']}"
        )
        print(
            f"Road-ban collisions ({report['road_ban_source']}): "
            f"{report['total_road_ban_collisions']} total | "
            f"Sour-service facilities: {report['sour_service_facilities']} "
            f"({report['sour_service_with_road_ban_collision']} with road-ban collision)"
        )
        print(f"Regional breakdown: {report['regional_breakdown']}")
        if args.output is not None:
            print(f"Report written: {args.output}")
        return 0


def main() -> int:
    """Entrypoint."""
    return ConstraintsCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
