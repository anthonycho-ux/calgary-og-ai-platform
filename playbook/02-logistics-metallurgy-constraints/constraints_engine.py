"""Week 2: Alberta Seasonal Weight Regime & Heavy Metallurgy Constraint Engine.

Heavy-haul collision model: validated Alberta Transportation seasonal-weight
schedules (``data/aer-public/processed/roadban_seasonal_weights_validated.json``
— historical seasonal weight changes 1989-2026 + 2026 frost/thaw contour map).
Unrestricted heavy haul runs from ~Dec 1 to each township band's median spring
first-hit day-of-year; permit-required reduced weights apply the rest of the
year. These are SEASONAL WEIGHT schedules — not the separate hard Road Ban
List published as PDFs on open.alberta.ca, and not live frost-probe telemetry.
Falls back to deterministic township heuristic windows if the JSON is absent.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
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

    def ship_by_for_delivery(self, delivery: date) -> date:
        """Last safe heavy-haul staging date before the ban window containing delivery."""
        return self.pre_thaw_staging_date(delivery.year)


def _date_from_doy(year: int, day_of_year: int) -> date:
    """Convert a 1-based day-of-year to a calendar date (leap-year aware)."""
    return date(year, 1, 1) + timedelta(days=day_of_year - 1)


@dataclass(frozen=True)
class SeasonalWeightRegime:
    """Validated Alberta Transportation seasonal-weight regime for a township band.

    Models the standing seasonal-weight schedule — unrestricted heavy haul from
    the fall boundary (~Dec 1, conservative pick inside the observed Nov 21 –
    Jan 21 winter-weights resume range) through the band's median spring
    first-hit day-of-year; permit-required reduced weights otherwise. Post-thaw
    (Jun 16) does NOT restore unrestricted heavy haul, so the restricted regime
    runs to the fall boundary, not to a spring "ban end".
    """

    region: str
    township_min: int
    township_max: int
    spring_onset_doy_median: int
    unrestricted_resume_month: int = 12
    unrestricted_resume_day: int = 1
    staging_buffer_days: int = 7

    def _spring_onset_date(self, year: int) -> date:
        """Band median first-hit date for spring seasonal weights in ``year``."""
        return _date_from_doy(year, self.spring_onset_doy_median)

    def _resume_date(self, year: int) -> date:
        """Start of the unrestricted heavy-haul regime each year (~Dec 1)."""
        return date(year, self.unrestricted_resume_month, self.unrestricted_resume_day)

    def contains_date(self, target: date) -> bool:
        """Return True if target falls in the permit-required reduced-weight regime."""
        return self._spring_onset_date(target.year) <= target < self._resume_date(target.year)

    def ship_by_for_delivery(self, delivery: date) -> date:
        """Last safe heavy-haul staging date before the restricted stretch containing delivery.

        Spring/summer/fall deliveries (onset -> October) anchor to the spring
        onset: staging buffer days before the band's median first-hit, which
        lands in the prior Dec-Feb unrestricted window. November-December
        deliveries anchor to the fall boundary instead: staging buffer days
        before ~Dec 1, the conservative start of unrestricted winter weights
        (implicitly assuming an early-edge ~Nov 21 resume plus margin).
        """
        if delivery.month >= 11:
            return self._resume_date(delivery.year) - timedelta(days=self.staging_buffer_days)
        return self._spring_onset_date(delivery.year) - timedelta(days=self.staging_buffer_days)


_SEASONAL_WEIGHT_BANDS: tuple[tuple[str, str, int, int], ...] = (
    ("south_t1_35", "South (Twp 1-35)", 1, 35),
    ("central_t36_70", "Central (Twp 36-70)", 36, 70),
    ("north_t71_126", "North (Twp 71-126)", 71, 126),
)


@lru_cache(maxsize=None)
def _load_seasonal_weight_data(path: Path) -> dict[str, Any] | None:
    """Load the validated seasonal-weight JSON once per path; None when absent or malformed."""
    try:
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    bands = data.get("spring_onset_by_township_band")
    if not isinstance(bands, dict):
        return None
    for band_key, _region, _lo, _hi in _SEASONAL_WEIGHT_BANDS:
        entry = bands.get(band_key)
        if not isinstance(entry, dict) or not isinstance(entry.get("median"), int):
            return None
    return data


class AlbertaLogisticsMetallurgyEngine:
    """Overlays Alberta seasonal-weight regimes and metallurgy queues onto real Petrinex facilities."""

    SOUR_PLANT_SUBTYPES: frozenset[str] = frozenset({"402", "403", "404", "405"})

    SEASONAL_WEIGHTS_PATH: Path = (
        PROJECT_ROOT / "data" / "aer-public" / "processed" / "roadban_seasonal_weights_validated.json"
    )

    ROAD_BAN_SOURCE: str = "alberta_transportation_seasonal_weights_validated"
    ROAD_BAN_SOURCE_HEURISTIC: str = "heuristic_seasonal_proxy"

    ROAD_BAN_DATA_NOTE_VALIDATED: str = (
        "Collision model: validated Alberta Transportation seasonal-weight regime "
        "(historical seasonal weight changes 1989-2026 + 2026 frost/thaw contour; "
        "unrestricted heavy haul ~Dec 1 to each band's median spring first-hit DOY, "
        "permit-required reduced weights otherwise). Instrument disclosure: these are "
        "SEASONAL WEIGHT schedules, not the separate hard Road Ban List for specific "
        "roads during peak thaw (published as PDFs on open.alberta.ca); not live "
        "25 cm frost-probe telemetry. Heuristic township windows remain as fallback "
        "when the validated JSON is absent."
    )
    ROAD_BAN_DATA_NOTE_HEURISTIC: str = (
        "open.alberta.ca publishes provincial road ban lists as PDFs rather than "
        "bulk CSV/XLSX datasets; validated seasonal-weight JSON unavailable, so "
        "road-ban windows here are deterministic township seasonal calendar proxies, "
        "not live 25 cm frost-probe telemetry."
    )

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

    def __init__(
        self,
        ingestor: PetrinexFacilityIngestor | None = None,
        seasonal_weights_path: Path | None = None,
    ) -> None:
        """Compose with Module 01 PetrinexFacilityIngestor for verified public ground truth.

        Loads the validated seasonal-weight JSON once (lru_cached per path); when
        absent or malformed the engine degrades to heuristic township windows.
        """
        self.ingestor = ingestor or PetrinexFacilityIngestor()
        weights_path = (
            Path(seasonal_weights_path)
            if seasonal_weights_path is not None
            else self.SEASONAL_WEIGHTS_PATH
        )
        self._seasonal_weight_data = _load_seasonal_weight_data(weights_path)
        self._regimes = (
            self._build_regimes(self._seasonal_weight_data)
            if self._seasonal_weight_data is not None
            else None
        )
        self.road_ban_source = (
            self.ROAD_BAN_SOURCE if self._regimes else self.ROAD_BAN_SOURCE_HEURISTIC
        )

    @staticmethod
    def _build_regimes(data: dict[str, Any]) -> tuple[SeasonalWeightRegime, ...]:
        """Build one SeasonalWeightRegime per township band from validated JSON medians."""
        bands = data["spring_onset_by_township_band"]
        return tuple(
            SeasonalWeightRegime(
                region=region,
                township_min=township_min,
                township_max=township_max,
                spring_onset_doy_median=int(bands[band_key]["median"]),
            )
            for band_key, region, township_min, township_max in _SEASONAL_WEIGHT_BANDS
        )

    def classify_seasonal_window(self, township: int) -> HeuristicSeasonalWindow | SeasonalWeightRegime:
        """Map an Alberta numeric township (1-126) to its active seasonal regime or heuristic window."""
        windows = self._regimes if self._regimes else self.HEURISTIC_SEASONAL_WINDOWS
        for window in windows:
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
        """Compute seasonal-weight collision, last safe ship-by, and metallurgy order deadline."""
        township = int(str(row["FacilityTownship"]).strip())
        window = self.classify_seasonal_window(township)
        sour = self.is_sour_service(row)

        # Heavy-haul equipment must arrive on site 14 days prior to turnaround window
        site_delivery_target = target_turnaround - timedelta(days=14)
        collision = window.contains_date(site_delivery_target)
        effective_ship_by = (
            window.ship_by_for_delivery(site_delivery_target)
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
            "road_ban_source": self.road_ban_source,
            "heavy_haul_regime": "restricted" if collision else "unrestricted",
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
        """Run verified public ingestion and overlay seasonal-weight & metallurgy constraints."""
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
            "road_ban_source": self.road_ban_source,
            "road_ban_data_note": (
                self.ROAD_BAN_DATA_NOTE_VALIDATED
                if self._regimes
                else self.ROAD_BAN_DATA_NOTE_HEURISTIC
            ),
            "seasonal_weight_regimes": (
                [asdict(r) for r in self._regimes] if self._regimes else None
            ),
            "seasonal_weight_validation": (
                {
                    key: self._seasonal_weight_data.get(key)
                    for key in (
                        "source",
                        "source_url",
                        "validation_date",
                        "instrument_note",
                        "post_thaw_date_all_years",
                        "winter_weights_resume_range",
                    )
                }
                if self._seasonal_weight_data is not None
                else None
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
            description=(
                "Overlay Alberta seasonal-weight regimes and heavy-metallurgy queues "
                "onto verified Petrinex assets."
            )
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
