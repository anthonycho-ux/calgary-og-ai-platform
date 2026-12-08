# Module 04: Unified AI-First SCM MCP Gateway

Exposes Modules 01–03 as one **agent-callable MCP JSON-RPC 2.0 tool plane** (`calgary-og-scm-gateway`) so frontier agentic harnesses orchestrate facility ground truth, turnaround logistics/metallurgy risk, calibrated spend classification, and closed-loop Stage-2 human approvals in one chained flow.

## Exposed MCP Tools
1. `lookup_alberta_facility` — Queries verified Petrinex rotating-asset counts & top operators.
2. `evaluate_turnaround_risk` — Computes Module 02 seasonal road-ban collision & metallurgy PO deadlines.
3. `classify_and_route_spend` — Runs Module 03 calibrated UNSPSC classification (`LocalSemanticNGramScorer` + `Stage2FeedbackLedger`).
4. `record_stage2_approval` — Persists human Stage-2 sign-offs so future runs auto-resolve approved patterns.

## Verification & Run Command

```bash
python3 /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/playbook/04-ai-first-mcp-gateway/gateway.py --smoke-test
```
