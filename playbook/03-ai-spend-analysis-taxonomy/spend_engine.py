"""Module 03: AI-First O&G Spend Analysis & Calibrated UNSPSC Taxonomy Engine.

Synthesizes:
- arXiv:2503.04728 (LLM/semantic UNSPSC item categorization)
- DmitryMatv/classifast (exact-code fast-path + candidate retrieval + reranking)
- Sivakumarraj/calibrated-spend-classification (temperature scaling + Stage-2 operating gate)
- Pandit & Marmanis (supplier normalization, maverick spend, and price variance)
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class UNSPSCCategory:
    """Represents one 4-level UNSPSC taxonomy node for O&G supply chain spend."""

    code: str
    segment: str
    family: str
    title: str
    keywords: tuple[str, ...]
    sour_critical: bool = False


@dataclass(frozen=True)
class SpendTransaction:
    """Normalized representation of an ERP PO, invoice, or field-ticket line item."""

    tx_id: str
    facility_id: str
    raw_vendor: str
    description: str
    quantity: float
    unit_price: float
    on_msa: bool
    explicit_unspsc: str = ""

    @property
    def total_spend(self) -> float:
        """Compute total line spend in CAD/USD."""
        return round(self.quantity * self.unit_price, 2)


@dataclass(frozen=True)
class ClassifiedSpendLine:
    """Output record with calibrated confidence, Stage-2 routing, and variance flags."""

    tx_id: str
    facility_id: str
    canonical_vendor: str
    description: str
    token_count: int
    total_spend: float
    predicted_unspsc: str
    predicted_title: str
    raw_confidence: float
    calibrated_confidence: float
    routing_decision: str  # AUTO_CLASSIFY | STAGE_2_HUMAN_REVIEW
    routing_reason: str
    top_candidates: list[dict[str, Any]]
    maverick_spend: bool
    price_variance_pct: float


class SupplierNormalizer:
    """Normalizes fragmented vendor strings into canonical parent suppliers."""

    _SUFFIXES: tuple[str, ...] = (
        "incorporated",
        "inc",
        "limited",
        "ltd",
        "corp",
        "corporation",
        "llc",
        "ulc",
        "lp",
        "partnership",
        "calgary",
        "houston",
        "edmonton",
        "canada",
        "services",
        "service",
    )

    def __init__(self, alias_map: dict[str, str] | None = None) -> None:
        """Initialize with optional explicit parent-company alias overrides."""
        self.alias_map = {k.lower().strip(): v for k, v in (alias_map or {}).items()}

    def normalize(self, raw_vendor: str) -> str:
        """Collapse legal suffixes and regional branch noise to a canonical vendor name."""
        cleaned = re.sub(r"[^a-z0-9\s]", " ", raw_vendor.lower())
        tokens = [t for t in cleaned.split() if t and t not in self._SUFFIXES]
        key = " ".join(tokens).strip() or raw_vendor.strip().lower()
        if key in self.alias_map:
            return self.alias_map[key]
        return " ".join(w.capitalize() for w in key.split())


class TemperatureCalibratedClassifier:
    """Calibrated UNSPSC classifier combining exact-match fast path and temperature scaling."""

    DEFAULT_TAXONOMY: tuple[UNSPSCCategory, ...] = (
        UNSPSCCategory(
            code="40151500",
            segment="40000000",
            family="40150000",
            title="Industrial Gas Compressors & Rotating Parts",
            keywords=(
                "compressor",
                "reciprocating",
                "impeller",
                "rotor",
                "bearing",
                "crankshaft",
                "piston",
                "packing",
                "skid",
                "seal",
            ),
            sour_critical=True,
        ),
        UNSPSCCategory(
            code="40141600",
            segment="40000000",
            family="40140000",
            title="Severe-Service & Cryogenic Industrial Valves",
            keywords=(
                "valve",
                "cryogenic",
                "fire-safe",
                "actuator",
                "ball",
                "choke",
                "relief",
                "psv",
                "flange",
                "trunnion",
            ),
            sour_critical=True,
        ),
        UNSPSCCategory(
            code="24111800",
            segment="24000000",
            family="24110000",
            title="Heavy-Wall Pressure Vessels & Metallurgy",
            keywords=(
                "vessel",
                "inconel",
                "separator",
                "scrubber",
                "forging",
                "heat",
                "treatment",
                "charpy",
                "weld",
                "overlay",
            ),
            sour_critical=True,
        ),
        UNSPSCCategory(
            code="71121600",
            segment="71000000",
            family="71120000",
            title="Oilfield Compression Maintenance & Field Crew Services",
            keywords=(
                "millwright",
                "technician",
                "overhaul",
                "turnaround",
                "standby",
                "crew",
                "field",
                "ticket",
                "inspection",
                "alignment",
            ),
            sour_critical=False,
        ),
        UNSPSCCategory(
            code="78101800",
            segment="78000000",
            family="78100000",
            title="Heavy Haul Freight & Seasonal Road-Ban Logistics",
            keywords=(
                "haul",
                "trucking",
                "lowboy",
                "crane",
                "rigging",
                "freight",
                "permit",
                "axle",
                "transport",
                "mobilization",
            ),
            sour_critical=False,
        ),
        UNSPSCCategory(
            code="41111900",
            segment="41000000",
            family="41110000",
            title="Process Telemetry, Vibration & Edge Sensors",
            keywords=(
                "sensor",
                "vibration",
                "thermocouple",
                "transmitter",
                "pressure",
                "modbus",
                "opc",
                "edge",
                "analyzer",
                "probe",
            ),
            sour_critical=False,
        ),
        UNSPSCCategory(
            code="12161500",
            segment="12000000",
            family="12160000",
            title="Sour-Gas Treating & Corrosion Inhibitor Chemicals",
            keywords=(
                "amine",
                "glycol",
                "inhibitor",
                "scavenger",
                "h2s",
                "chemical",
                "biocide",
                "solvent",
                "methanol",
                "triazine",
            ),
            sour_critical=True,
        ),
    )

    def __init__(
        self,
        taxonomy: tuple[UNSPSCCategory, ...] | None = None,
        temperature: float = 1.65,
        confidence_threshold: float = 0.72,
        max_auto_tokens: int = 16,
        max_auto_spend: float = 25_000.0,
    ) -> None:
        """Configure taxonomy, temperature-scaling scalar T, and Stage-2 gate thresholds."""
        if temperature <= 0:
            raise ValueError("Temperature T must be positive.")
        self.taxonomy = taxonomy or self.DEFAULT_TAXONOMY
        self.by_code = {cat.code: cat for cat in self.taxonomy}
        self.temperature = temperature
        self.confidence_threshold = confidence_threshold
        self.max_auto_tokens = max_auto_tokens
        self.max_auto_spend = max_auto_spend

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """Tokenize item description into lowercase alphanumeric terms."""
        return re.findall(r"[a-z0-9]+", text.lower())

    @staticmethod
    def _softmax(logits: list[float], temp: float) -> list[float]:
        """Compute temperature-scaled softmax probabilities."""
        scaled = [x / temp for x in logits]
        max_val = max(scaled)
        exps = [math.exp(x - max_val) for x in scaled]
        denom = sum(exps)
        return [e / denom for e in exps]

    def classify(self, tx: SpendTransaction) -> dict[str, Any]:
        """Classify a spend line via exact-code fast path or temperature-scaled scoring."""
        # Classifast fast-path: exact UNSPSC code skips model inference
        code_clean = tx.explicit_unspsc.strip()
        if code_clean and code_clean in self.by_code:
            cat = self.by_code[code_clean]
            tokens = self._tokenize(tx.description)
            return {
                "predicted_unspsc": cat.code,
                "predicted_title": cat.title,
                "raw_confidence": 1.0,
                "calibrated_confidence": 1.0,
                "token_count": len(tokens),
                "top_candidates": [
                    {"code": cat.code, "title": cat.title, "probability": 1.0}
                ],
                "fast_path_exact_match": True,
                "sour_critical": cat.sour_critical,
            }

        tokens = self._tokenize(tx.description)
        token_set = set(tokens)
        # Longer multi-clause descriptions carry higher disambiguation uncertainty
        length_penalty = max(0.0, (len(tokens) - 8) * 0.08)

        logits: list[float] = []
        for cat in self.taxonomy:
            overlap = sum(1 for kw in cat.keywords if kw in token_set)
            # Small base prior + scaled keyword evidence minus ambiguity penalty
            logit = 0.25 + (overlap * 2.15) - length_penalty
            logits.append(logit)

        raw_probs = self._softmax(logits, temp=1.0)
        cal_probs = self._softmax(logits, temp=self.temperature)

        ranked_indices = sorted(
            range(len(self.taxonomy)),
            key=lambda idx: cal_probs[idx],
            reverse=True,
        )
        best_idx = ranked_indices[0]
        best_cat = self.taxonomy[best_idx]
        top_3 = [
            {
                "code": self.taxonomy[idx].code,
                "title": self.taxonomy[idx].title,
                "probability": round(cal_probs[idx], 4),
            }
            for idx in ranked_indices[:3]
        ]

        return {
            "predicted_unspsc": best_cat.code,
            "predicted_title": best_cat.title,
            "raw_confidence": round(raw_probs[best_idx], 4),
            "calibrated_confidence": round(cal_probs[best_idx], 4),
            "token_count": len(tokens),
            "top_candidates": top_3,
            "fast_path_exact_match": False,
            "sour_critical": best_cat.sour_critical,
        }


class OGSpenAnalysisEngine:
    """End-to-end AI-first spend analysis engine enforcing Stage-2 human commit gates."""

    def __init__(
        self,
        normalizer: SupplierNormalizer | None = None,
        classifier: TemperatureCalibratedClassifier | None = None,
    ) -> None:
        """Compose supplier normalizer and temperature-calibrated UNSPSC classifier."""
        self.normalizer = normalizer or SupplierNormalizer()
        self.classifier = classifier or TemperatureCalibratedClassifier()

    def analyze_transactions(
        self,
        transactions: list[SpendTransaction],
        output_path: Path | None = None,
    ) -> dict[str, Any]:
        """Normalize vendors, classify spend, detect maverick/price variance, and route Stage 2."""
        if not transactions:
            raise ValueError("Cannot run spend analysis on an empty transaction list.")

        prelim: list[tuple[SpendTransaction, str, dict[str, Any]]] = []
        category_prices: dict[str, list[float]] = defaultdict(list)

        for tx in transactions:
            vendor = self.normalizer.normalize(tx.raw_vendor)
            cls_res = self.classifier.classify(tx)
            prelim.append((tx, vendor, cls_res))
            category_prices[cls_res["predicted_unspsc"]].append(tx.unit_price)

        median_unit_price: dict[str, float] = {}
        for code, prices in category_prices.items():
            ordered = sorted(prices)
            median_unit_price[code] = ordered[len(ordered) // 2]

        classified_lines: list[ClassifiedSpendLine] = []
        spend_by_unspsc: dict[str, float] = defaultdict(float)
        spend_by_vendor: dict[str, float] = defaultdict(float)
        auto_lines = 0
        auto_spend = 0.0
        maverick_spend = 0.0
        total_spend = 0.0

        for tx, vendor, cls_res in prelim:
            code = cls_res["predicted_unspsc"]
            med_price = median_unit_price[code]
            variance_pct = (
                round(((tx.unit_price - med_price) / med_price) * 100.0, 2)
                if med_price > 0
                else 0.0
            )
            routing, reason = self._route_stage_2(tx, cls_res, variance_pct)

            line_spend = tx.total_spend
            total_spend += line_spend
            spend_by_unspsc[code] += line_spend
            spend_by_vendor[vendor] += line_spend
            if not tx.on_msa:
                maverick_spend += line_spend
            if routing == "AUTO_CLASSIFY":
                auto_lines += 1
                auto_spend += line_spend

            classified_lines.append(
                ClassifiedSpendLine(
                    tx_id=tx.tx_id,
                    facility_id=tx.facility_id,
                    canonical_vendor=vendor,
                    description=tx.description,
                    token_count=cls_res["token_count"],
                    total_spend=line_spend,
                    predicted_unspsc=code,
                    predicted_title=cls_res["predicted_title"],
                    raw_confidence=cls_res["raw_confidence"],
                    calibrated_confidence=cls_res["calibrated_confidence"],
                    routing_decision=routing,
                    routing_reason=reason,
                    top_candidates=cls_res["top_candidates"],
                    maverick_spend=not tx.on_msa,
                    price_variance_pct=variance_pct,
                )
            )

        total_lines = len(classified_lines)
        report = {
            "summary": {
                "total_lines": total_lines,
                "total_spend": round(total_spend, 2),
                "auto_classified_lines": auto_lines,
                "stage_2_human_review_lines": total_lines - auto_lines,
                "row_coverage_pct": round((auto_lines / total_lines) * 100.0, 2),
                "spend_coverage_pct": round((auto_spend / total_spend) * 100.0, 2)
                if total_spend
                else 0.0,
                "maverick_spend_total": round(maverick_spend, 2),
                "maverick_spend_pct": round((maverick_spend / total_spend) * 100.0, 2)
                if total_spend
                else 0.0,
                "calibration_temperature": self.classifier.temperature,
                "confidence_threshold": self.classifier.confidence_threshold,
            },
            "spend_by_unspsc": dict(
                sorted(
                    ((k, round(v, 2)) for k, v in spend_by_unspsc.items()),
                    key=lambda item: -item[1],
                )
            ),
            "spend_by_canonical_vendor": dict(
                sorted(
                    ((k, round(v, 2)) for k, v in spend_by_vendor.items()),
                    key=lambda item: -item[1],
                )
            ),
            "classified_lines": [asdict(line) for line in classified_lines],
        }
        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    def _route_stage_2(
        self, tx: SpendTransaction, cls_res: dict[str, Any], variance_pct: float
    ) -> tuple[str, str]:
        """Enforce Stage-2 Maker-Checker gate on uncertain, high-value, or outlier spend."""
        if cls_res["fast_path_exact_match"] and tx.on_msa and tx.total_spend <= self.classifier.max_auto_spend:
            return "AUTO_CLASSIFY", "Exact UNSPSC match inside Stage-3 catalog cap"
        if cls_res["calibrated_confidence"] < self.classifier.confidence_threshold:
            return (
                "STAGE_2_HUMAN_REVIEW",
                f"Calibrated confidence {cls_res['calibrated_confidence']:.2f} < {self.classifier.confidence_threshold:.2f}",
            )
        if cls_res["token_count"] > self.classifier.max_auto_tokens:
            return (
                "STAGE_2_HUMAN_REVIEW",
                f"Long multi-clause description ({cls_res['token_count']} tokens) requires engineering check",
            )
        if tx.total_spend > self.classifier.max_auto_spend:
            return (
                "STAGE_2_HUMAN_REVIEW",
                f"Spend {tx.total_spend:.2f} exceeds Stage-3 catalog cap ({self.classifier.max_auto_spend:.2f})",
            )
        if abs(variance_pct) >= 25.0:
            return (
                "STAGE_2_HUMAN_REVIEW",
                f"Unit-price variance {variance_pct:+.1f}% vs category median",
            )
        if not tx.on_msa:
            return "STAGE_2_HUMAN_REVIEW", "Off-MSA maverick purchase requires commercial sign-off"
        return "AUTO_CLASSIFY", "Calibrated confidence & policy checks passed"


class SpendAnalysisCLI:
    """CLI entrypoint running a synthetic O&G spend demo anchored to real Petrinex FacilityIDs."""

    @staticmethod
    def sample_transactions() -> list[SpendTransaction]:
        """Return synthetic O&G PO lines anchored to real Alberta Petrinex FacilityIDs."""
        return [
            SpendTransaction(
                tx_id="PO-1001",
                facility_id="ABCS0030001",
                raw_vendor="Ariel Compression Calgary Inc.",
                description="Reciprocating compressor piston packing seal kit",
                quantity=4,
                unit_price=1850.0,
                on_msa=True,
            ),
            SpendTransaction(
                tx_id="PO-1002",
                facility_id="ABCS0030001",
                raw_vendor="ARIEL COMPRESSION LTD.",
                description="Compressor crankshaft bearing overhaul kit",
                quantity=2,
                unit_price=3200.0,
                on_msa=True,
            ),
            SpendTransaction(
                tx_id="PO-1003",
                facility_id="ABGP0010402",
                raw_vendor="Northern Valve & Forge Corp.",
                description="Cryogenic fire-safe trunnion ball valve for sour inlet",
                quantity=2,
                unit_price=18500.0,
                on_msa=True,
            ),
            SpendTransaction(
                tx_id="PO-1004",
                facility_id="ABGP0010402",
                raw_vendor="Prairie Field Services ULC",
                description=(
                    "Emergency weekend turnaround millwright crew standby alignment and "
                    "compressor valve inspection plus temporary crane rigging mobilization"
                ),
                quantity=1,
                unit_price=14200.0,
                on_msa=False,
            ),
            SpendTransaction(
                tx_id="PO-1005",
                facility_id="ABCS0030402",
                raw_vendor="Chinook Instrumentation Inc.",
                description="Modbus vibration transmitter sensor",
                quantity=6,
                unit_price=950.0,
                on_msa=True,
                explicit_unspsc="41111900",
            ),
            SpendTransaction(
                tx_id="PO-1006",
                facility_id="ABGP0010404",
                raw_vendor="Foothills Treating Chemicals LP",
                description="H2S scavenger triazine corrosion inhibitor",
                quantity=10,
                unit_price=1450.0,
                on_msa=True,
            ),
        ]

    def build_parser(self) -> argparse.ArgumentParser:
        """Build CLI argument parser."""
        parser = argparse.ArgumentParser(
            description="Run AI-first O&G Spend Analysis & Calibrated UNSPSC Taxonomy Engine."
        )
        parser.add_argument(
            "--output",
            type=Path,
            required=False,
            help="Optional JSON report path.",
        )
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        """Execute sample spend analysis and print summary metrics."""
        args = self.build_parser().parse_args(argv)
        report = OGSpenAnalysisEngine().analyze_transactions(
            self.sample_transactions(), args.output
        )
        summary = report["summary"]
        print(
            f"Lines={summary['total_lines']} | TotalSpend=${summary['total_spend']:,.2f} | "
            f"AutoClassified={summary['auto_classified_lines']} ({summary['row_coverage_pct']}% rows, "
            f"{summary['spend_coverage_pct']}% spend) | "
            f"Stage2Review={summary['stage_2_human_review_lines']} | "
            f"MaverickSpend=${summary['maverick_spend_total']:,.2f} ({summary['maverick_spend_pct']}%)"
        )
        if args.output is not None:
            print(f"Report written: {args.output}")
        return 0


def main() -> int:
    """Entrypoint."""
    return SpendAnalysisCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
