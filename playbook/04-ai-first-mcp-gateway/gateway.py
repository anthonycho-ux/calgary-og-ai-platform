"""Module 04: Unified AI-First SCM MCP Gateway & Tool Orchestrator.

Exposes Modules 01, 02, and 03 as a single agent-callable tool plane over JSON-RPC 2.0
(MCP stdio transport) or Python/CLI invocation:
- lookup_alberta_facility
- evaluate_turnaround_risk
- classify_and_route_spend
- record_stage2_approval
- simulate_operator_pnl
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
MODULE_02_DIR = PROJECT_ROOT / "playbook" / "02-logistics-metallurgy-constraints"
MODULE_03_DIR = PROJECT_ROOT / "playbook" / "03-ai-spend-analysis-taxonomy"
for _dir in (MODULE_02_DIR, MODULE_03_DIR):
    if str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))

from constraints_engine import AlbertaLogisticsMetallurgyEngine  # noqa: E402
from spend_engine import (  # noqa: E402
    OGSpenAnalysisEngine,
    SpendTransaction,
    Stage2FeedbackLedger,
)


class PlaybookMCPGateway:
    """Unified agent-callable gateway chaining Alberta ground truth, risk, and spend."""

    TOOL_DEFINITIONS: tuple[dict[str, Any], ...] = (
        {
            "name": "lookup_alberta_facility",
            "description": "Look up verified Alberta rotating-equipment ground truth from Petrinex profile.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "operator_query": {"type": "string"},
                    "limit": {"type": "integer", "default": 5},
                },
            },
        },
        {
            "name": "evaluate_turnaround_risk",
            "description": "Evaluate seasonal logistics collision and heavy-metallurgy PO lead deadlines for an Alberta facility.",
            "inputSchema": {
                "type": "object",
                "required": ["facility_id", "subtype", "township", "target_turnaround"],
                "properties": {
                    "facility_id": {"type": "string"},
                    "facility_name": {"type": "string"},
                    "subtype": {"type": "string"},
                    "operator_name": {"type": "string"},
                    "location": {"type": "string"},
                    "township": {"type": "integer"},
                    "target_turnaround": {"type": "string"},
                    "max_sulphur_rate": {"type": "string"},
                },
            },
        },
        {
            "name": "classify_and_route_spend",
            "description": "Classify PO/ticket lines into calibrated UNSPSC categories with Stage-2 human routing.",
            "inputSchema": {
                "type": "object",
                "required": ["transactions"],
                "properties": {
                    "transactions": {"type": "array"},
                },
            },
        },
        {
            "name": "record_stage2_approval",
            "description": "Persist a human Stage-2 approval into the closed-loop feedback ledger.",
            "inputSchema": {
                "type": "object",
                "required": [
                    "raw_vendor",
                    "canonical_vendor",
                    "description",
                    "approved_unspsc",
                    "approver",
                ],
                "properties": {
                    "raw_vendor": {"type": "string"},
                    "canonical_vendor": {"type": "string"},
                    "description": {"type": "string"},
                    "approved_unspsc": {"type": "string"},
                    "approver": {"type": "string"},
                },
            },
        },
        {
            "name": "simulate_operator_pnl",
            "description": "Simulate Status Quo vs. AI-First Stage-2 Operational P&L (CAD EBITDA delta & payback) for an Alberta operator.",
            "inputSchema": {
                "type": "object",
                "required": ["operator_query", "annual_spend_m"],
                "properties": {
                    "operator_query": {"type": "string"},
                    "annual_spend_m": {"type": "number"},
                    "outage_day_k": {"type": "number", "default": 260.0},
                    "outage_rate_per_100": {"type": "number", "default": 4.5},
                    "maverick_pct": {"type": "number", "default": 8.5},
                    "capture_pct": {"type": "number", "default": 60.0},
                    "impl_cost_k": {"type": "number", "default": 950.0},
                },
            },
        },
    )

    def __init__(
        self,
        profile_path: Path | None = None,
        ledger_path: Path | None = None,
    ) -> None:
        """Bind gateway to processed Petrinex profile and persistent Stage-2 feedback ledger."""
        self.profile_path = (
            profile_path
            or PROJECT_ROOT
            / "data"
            / "aer-public"
            / "processed"
            / "ab_rotating_assets_profile.json"
        )
        self.ledger_path = (
            ledger_path
            or PROJECT_ROOT
            / "data"
            / "aer-public"
            / "processed"
            / "stage2_feedback_ledger.json"
        )
        self.logistics_engine = AlbertaLogisticsMetallurgyEngine()
        self.feedback_ledger = Stage2FeedbackLedger(self.ledger_path)
        self.spend_engine = OGSpenAnalysisEngine(feedback_ledger=self.feedback_ledger)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Dispatch a tool call deterministically and return structured JSON output."""
        if name == "lookup_alberta_facility":
            return self._lookup_alberta_facility(
                operator_query=str(arguments.get("operator_query", "")),
                limit=int(arguments.get("limit", 5)),
            )
        if name == "evaluate_turnaround_risk":
            return self._evaluate_turnaround_risk(arguments)
        if name == "classify_and_route_spend":
            return self._classify_and_route_spend(arguments.get("transactions", []))
        if name == "record_stage2_approval":
            return self._record_stage2_approval(arguments)
        if name == "simulate_operator_pnl":
            return self._simulate_operator_pnl(arguments)
        raise ValueError(f"Unknown MCP tool: {name}")

    def _lookup_alberta_facility(self, operator_query: str, limit: int) -> dict[str, Any]:
        """Return summary and matching operators from verified Petrinex profile."""
        if not self.profile_path.is_file():
            raise FileNotFoundError(f"Processed Petrinex profile not found: {self.profile_path}")
        profile = json.loads(self.profile_path.read_text(encoding="utf-8"))
        wedge = profile["day1_rotating_wedge"]
        query_lower = operator_query.strip().lower()
        operators = wedge.get("top_10_operators", [])
        if query_lower:
            operators = [
                op for op in operators if query_lower in op["operator_name"].lower()
            ]
        return {
            "total_alberta_facilities": profile["total_facilities"],
            "active_compressor_stations_601": wedge["active_compressor_stations_601"],
            "active_gas_plants_401_406": wedge["active_gas_plants_401_406"],
            "matching_operators": operators[: max(1, limit)],
        }

    def _evaluate_turnaround_risk(self, args: dict[str, Any]) -> dict[str, Any]:
        """Evaluate Module 02 turnaround road-ban and metallurgy deadlines."""
        row = {
            "FacilityID": str(args["facility_id"]),
            "FacilityName": str(args.get("facility_name", "UNKNOWN FACILITY")),
            "FacilitySubType": str(args["subtype"]),
            "OperatorName": str(args.get("operator_name", "UNKNOWN OPERATOR")),
            "FacilityLocation": str(args.get("location", "01-01-050-05W5")),
            "FacilityTownship": str(args["township"]),
            "MaxApprovedSulphurInletRate": str(args.get("max_sulphur_rate", "")),
        }
        target = datetime.strptime(str(args["target_turnaround"]), "%Y-%m-%d").date()
        return self.logistics_engine.evaluate_facility(row, target)

    def _classify_and_route_spend(self, raw_transactions: list[dict[str, Any]]) -> dict[str, Any]:
        """Run Module 03 calibrated spend classification + Stage-2 gate."""
        txs = [
            SpendTransaction(
                tx_id=str(item["tx_id"]),
                facility_id=str(item["facility_id"]),
                raw_vendor=str(item["raw_vendor"]),
                description=str(item["description"]),
                quantity=float(item["quantity"]),
                unit_price=float(item["unit_price"]),
                on_msa=bool(item["on_msa"]),
                explicit_unspsc=str(item.get("explicit_unspsc", "")),
            )
            for item in raw_transactions
        ]
        return self.spend_engine.analyze_transactions(txs)

    def _record_stage2_approval(self, args: dict[str, Any]) -> dict[str, Any]:
        """Persist human Stage-2 approval and update live classifier memory."""
        entry = self.feedback_ledger.record_approval(
            raw_vendor=str(args["raw_vendor"]),
            canonical_vendor=str(args["canonical_vendor"]),
            description=str(args["description"]),
            approved_unspsc=str(args["approved_unspsc"]),
            approver=str(args["approver"]),
        )
        return {"status": "RECORDED", "ledger_path": str(self.ledger_path), "entry": entry}

    def _simulate_operator_pnl(self, args: dict[str, Any]) -> dict[str, Any]:
        """Compute deterministic Operational P&L from Petrinex asset counts and ERP parameters."""
        query = str(args.get("operator_query", "")).strip()
        fac = self._lookup_alberta_facility(operator_query=query, limit=1)
        if not fac["matching_operators"]:
            raise ValueError(f"No Petrinex operator matched query: '{query}'")
        op = fac["matching_operators"][0]
        total_assets = int(op["active_wedge_total"])

        spend_m = float(args["annual_spend_m"])
        outage_day_k = float(args.get("outage_day_k", 260.0))
        outage_rate = float(args.get("outage_rate_per_100", 4.5))
        maverick_pct = float(args.get("maverick_pct", 8.5))
        capture = float(args.get("capture_pct", 60.0)) / 100.0
        impl_cost = float(args.get("impl_cost_k", 950.0)) * 1000.0

        baseline_outages = (total_assets / 100.0) * outage_rate
        prevented_outages = baseline_outages * capture
        base_prod_loss = baseline_outages * 3.0 * (outage_day_k * 1000.0)
        rev_delta = base_prod_loss * capture

        planned_repair = 30_000.0
        base_repair = baseline_outages * (planned_repair * 3.2)
        ai_repair = (baseline_outages - prevented_outages) * (planned_repair * 3.2) + (prevented_outages * planned_repair)
        repair_delta = base_repair - ai_repair

        spend_dollars = spend_m * 1_000_000.0
        maverick_delta = spend_dollars * (maverick_pct / 100.0) * (capture * 0.75)
        logistics_delta = spend_dollars * 0.018 * (capture * 0.65)

        gross_benefit = rev_delta + repair_delta + maverick_delta + logistics_delta
        net_yr1_ebitda = gross_benefit - impl_cost
        payback_months = round((impl_cost / gross_benefit) * 12.0, 2) if gross_benefit > 0 else 99.0

        return {
            "operator_baid": op["operator_baid"],
            "operator_name": op["operator_name"],
            "active_compressors_601": op["active_compressors_601"],
            "active_gas_plants_401_406": op["active_gas_plants_401_406"],
            "active_wedge_total": total_assets,
            "prevented_outages_per_yr": round(prevented_outages, 2),
            "avoided_production_loss_cad": round(rev_delta, 2),
            "maintenance_repair_delta_cad": round(repair_delta, 2),
            "maverick_ofs_recovery_cad": round(maverick_delta, 2),
            "road_ban_clerical_delta_cad": round(logistics_delta, 2),
            "open_source_license_fee_cad": 0.0,
            "implementation_cost_cad": round(impl_cost, 2),
            "net_year1_ebitda_cad": round(net_yr1_ebitda, 2),
            "payback_months": payback_months,
        }

    def handle_jsonrpc_request(self, request: dict[str, Any]) -> dict[str, Any]:
        """Handle a single MCP JSON-RPC 2.0 request."""
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "calgary-og-scm-gateway", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": list(self.TOOL_DEFINITIONS)},
            }
        if method == "tools/call":
            tool_name = str(params.get("name", ""))
            args = dict(params.get("arguments") or {})
            result = self.call_tool(tool_name, args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(result)}]},
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


class GatewayCLI:
    """CLI supporting --smoke-test and --stdio MCP JSON-RPC transport."""

    def build_parser(self) -> argparse.ArgumentParser:
        """Build argument parser."""
        parser = argparse.ArgumentParser(description="AI-First O&G SCM MCP Gateway.")
        parser.add_argument("--stdio", action="store_true", help="Run MCP JSON-RPC over stdin/stdout.")
        parser.add_argument(
            "--smoke-test",
            action="store_true",
            help="Execute end-to-end tool chain smoke test across Modules 01-04.",
        )
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        """Run stdio MCP loop or smoke test."""
        args = self.build_parser().parse_args(argv)
        gateway = PlaybookMCPGateway()

        if args.stdio:
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue
                req = json.loads(line)
                resp = gateway.handle_jsonrpc_request(req)
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
            return 0

        if args.smoke_test:
            fac = gateway.call_tool("lookup_alberta_facility", {"operator_query": "CANADIAN NATURAL"})
            risk = gateway.call_tool(
                "evaluate_turnaround_risk",
                {
                    "facility_id": "ABGP0010402",
                    "subtype": "404",
                    "township": 55,
                    "target_turnaround": "2027-05-15",
                },
            )
            spend = gateway.call_tool(
                "classify_and_route_spend",
                {
                    "transactions": [
                        {
                            "tx_id": "SMK-1",
                            "facility_id": "ABGP0010402",
                            "raw_vendor": "Ariel Compression Calgary Inc.",
                            "description": "Ajax DPC-2802 cylinder liner bearing overhaul",
                            "quantity": 2,
                            "unit_price": 3200.0,
                            "on_msa": True,
                        }
                    ]
                },
            )
            pnl = gateway.call_tool(
                "simulate_operator_pnl",
                {"operator_query": "CANADIAN NATURAL", "annual_spend_m": 320.0, "impl_cost_k": 1200.0},
            )
            print(
                f"Gateway Smoke Test OK | OperatorsMatched={len(fac['matching_operators'])} | "
                f"TurnaroundCollision={risk['road_ban_collision']} ({risk['effective_heavy_haul_ship_by']}) | "
                f"SpendPredicted={spend['classified_lines'][0]['predicted_unspsc']} | "
                f"CNRL_Yr1_EBITDA=${pnl['net_year1_ebitda_cad']:,.2f} (payback={pnl['payback_months']}mo)"
            )
            return 0

        print("Specify --smoke-test or --stdio.")
        return 1


def main() -> int:
    """Entrypoint."""
    return GatewayCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
