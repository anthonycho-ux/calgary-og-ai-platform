# AGENTS.md — 100% AI-Agent Native Entrypoint

Any AI agent (Antigravity, Claude, Codex, Hermes, Devin, or custom operator copilot) cloning this repository should execute in this exact order:

1. **Verify Ground Truth & Persona:**
   ```bash
   python3 persona/persona_loader.py --verify
   python3 -m unittest discover -s tests -v
   ```
2. **Connect to the Unified MCP Gateway (`--stdio` or `--smoke-test`):**
   ```bash
   python3 playbook/04-ai-first-mcp-gateway/gateway.py --smoke-test
   ```
3. **Exposed MCP Tools (`calgary-og-scm-gateway`):**
   - `lookup_alberta_facility` — Query `125,365` verified Petrinex Alberta facilities (`2,409` active `601` compressors, `446` active `401–406` gas plants).
   - `evaluate_turnaround_risk` — Compute seasonal road-ban collision & heavy-metallurgy PO lead deadlines.
   - `classify_and_route_spend` — Run calibrated UNSPSC classification (`LocalSemanticNGramScorer` + `Stage2FeedbackLedger`).
   - `record_stage2_approval` — Persist human Stage-2 sign-offs into closed-loop memory.
   - `simulate_operator_pnl` — Generate a deterministic Status Quo vs. AI-First Stage-2 Operational P&L (EBITDA delta & payback months) from real Petrinex operator counts + private ERP inputs.
4. **Epistemic & OT Safety Law:**
   - Never fabricate sources or bypass `PrivateAdapterBoundary`.
   - Never emit write commands toward Purdue Levels 0–3 PLCs/SCADA.
