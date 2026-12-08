"""Unit tests for Module 04 Unified AI-First SCM MCP Gateway."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODULE_04_DIR = PROJECT_ROOT / "playbook" / "04-ai-first-mcp-gateway"
if str(MODULE_04_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_04_DIR))

from gateway import PlaybookMCPGateway  # noqa: E402


class TestPlaybookMCPGateway(unittest.TestCase):
    """Verify MCP JSON-RPC dispatch and chained tool calls across Modules 01-04."""

    def test_jsonrpc_initialize_and_tools_list(self) -> None:
        """Gateway responds cleanly to MCP initialize and tools/list."""
        with tempfile.TemporaryDirectory() as tmp:
            gw = PlaybookMCPGateway(ledger_path=Path(tmp) / "ledger.json")
            init_resp = gw.handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            self.assertEqual(init_resp["result"]["serverInfo"]["name"], "calgary-og-scm-gateway")

            list_resp = gw.handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            tool_names = {t["name"] for t in list_resp["result"]["tools"]}
            self.assertEqual(
                tool_names,
                {
                    "lookup_alberta_facility",
                    "evaluate_turnaround_risk",
                    "classify_and_route_spend",
                    "record_stage2_approval",
                    "simulate_operator_pnl",
                },
            )

    def test_jsonrpc_tools_call_chains_modules_and_feedback_loop(self) -> None:
        """Gateway chains Petrinex lookup, turnaround risk, Stage-2 approval, and spend routing."""
        with tempfile.TemporaryDirectory() as tmp:
            gw = PlaybookMCPGateway(ledger_path=Path(tmp) / "ledger.json")

            fac_resp = gw.handle_jsonrpc_request(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "lookup_alberta_facility",
                        "arguments": {"operator_query": "CANADIAN NATURAL"},
                    },
                }
            )
            fac_data = json.loads(fac_resp["result"]["content"][0]["text"])
            self.assertEqual(fac_data["active_compressor_stations_601"], 2409)
            self.assertEqual(len(fac_data["matching_operators"]), 1)

            risk_data = gw.call_tool(
                "evaluate_turnaround_risk",
                {
                    "facility_id": "ABGP0010402",
                    "subtype": "404",
                    "township": 55,
                    "target_turnaround": "2027-05-15",
                },
            )
            self.assertTrue(risk_data["road_ban_collision"])
            self.assertTrue(risk_data["sour_service"])

            gw.call_tool(
                "record_stage2_approval",
                {
                    "raw_vendor": "Prairie Valve Calgary Ltd.",
                    "canonical_vendor": "Prairie Valve",
                    "description": "Custom choke trim assembly",
                    "approved_unspsc": "40141600",
                    "approver": "A. Cho",
                },
            )
            spend_data = gw.call_tool(
                "classify_and_route_spend",
                {
                    "transactions": [
                        {
                            "tx_id": "GW-1",
                            "facility_id": "ABGP0010402",
                            "raw_vendor": "Prairie Valve Calgary Ltd.",
                            "description": "Custom choke trim assembly",
                            "quantity": 1,
                            "unit_price": 2000.0,
                            "on_msa": True,
                        }
                    ]
                },
            )
            line = spend_data["classified_lines"][0]
            self.assertEqual(line["canonical_vendor"], "Prairie Valve")
            self.assertEqual(line["predicted_unspsc"], "40141600")
            self.assertEqual(line["routing_decision"], "AUTO_CLASSIFY")
            self.assertEqual(line["scorer_backend"], "stage2_feedback_ledger")

            pnl = gw.call_tool(
                "simulate_operator_pnl",
                {"operator_query": "CANADIAN NATURAL", "annual_spend_m": 320.0, "impl_cost_k": 1200.0},
            )
            self.assertEqual(pnl["operator_baid"], "0HE9")
            self.assertEqual(pnl["active_wedge_total"], 547)
            self.assertEqual(pnl["open_source_license_fee_cad"], 0.0)
            self.assertGreater(pnl["net_year1_ebitda_cad"], 15_000_000.0)


if __name__ == "__main__":
    unittest.main()
