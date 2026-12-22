# Weekly Calgary O&G AI Playbook Drop — Delivery Roadmap

Each Monday at **9:00 AM (`America/Edmonton`)**, the automation picks the first unchecked slice below, builds an object-oriented Python module anchored in **verifiable public Alberta data first** (`aer.ca`, `petrinex.ca`, `open.alberta.ca`), passes `unittest` + live CLI verification, and drafts the companion LinkedIn flagship post + *Ghost in the Shell: Innocence* visual brief in `episodes/` for human review.

## Built Foundation (Modules 01–06)

- [x] **Module 01 — AER ST102 & Petrinex Public Data Ingestor** (`playbook/01-aer-public-ingestor/`)
  - **Verified Output:** Ingested `125,365` real Alberta facilities from `www.petrinex.gov.ab.ca` (`26,887` `ACTIVE`, `2,409` active `601` compressors, `446` active `401–406` gas plants, `100.0%` location completeness; all 3 verification layers `OK`).
- [ ] **Module 02 — Alberta Spring Thaw Road-Ban & Forging Lead-Time Constraint Engine** (`playbook/02-logistics-metallurgy-constraints/`)
  - **Status:** Built (`438af62`), hardening public-data vs. heuristic boundary (`road_ban_source: "open_alberta_live"` where machine-readable records exist vs. `HeuristicSeasonalWindow` / `"heuristic_seasonal_proxy"` fallback).
- [x] **Module 03 — AI Spend Analysis & Calibrated UNSPSC Taxonomy** (`playbook/03-ai-spend-analysis-taxonomy/`)
- [x] **Module 04 — Unified AI-First MCP Gateway & `simulate_operator_pnl`** (`playbook/04-ai-first-mcp-gateway/`)
- [x] **Module 05 — Gas Alberta AECO Spot & Futures Price Ingestor** (`playbook/05-aeco-gas-price-ingestor/`)
- [x] **Module 06 — Alberta O&G High-Value Problem Radar** (`playbook/06-alberta-problem-radar/`)

## External Operator Validation Gate (Required Before Modules 07–10)

> **Hard Gate:** Pause Monday code-generation automation and do **not** advance to **Modules 07–10** until **at least 1 real Calgary or Houston reliability, turnaround, or supply chain / controller lead** reviews **Modules 01–06** against a **real anonymized export** (`SAP PM`, `Maximo MAS`, or AFE/AP ledger) and confirms schema alignment, asset criticality mapping, and constraint accuracy.

## Gated Operator-Integration Backlog (Modules 07–10, Prioritized by Lowest OT Friction)

- [ ] **Module 07 — Field-Ticket 3-Way Match & AFE Overrun Sentinel (`AB-RADAR-02`)** (`playbook/07-field-ticket-afe-3way-match/`, `episodes/week-02-linkedin.md`)
  - **Why first after gate:** Zero OT air-gap blocker (pure Level 4/5 IT ledger behind Stage-2 maker-checker). Reconciles MSA rate card vs. field ticket vs. goods receipt to catch AFE lag and OFS standby-time disputes.
- [ ] **Module 08 — Alberta Suspended-Facility (ARO) Township Clustering Planner (`AB-RADAR-03`)** (`playbook/08-alberta-aro-campaign-planner/`)
  - **Scope:** Group Petrinex's `89,208` `SUSPENDED` facilities by township and road-ban window for bundled decommissioning campaigns (public-data-first, zero SCADA dependency).
- [ ] **Module 09 — Directive 060 Methane Work Orders & Purdue Level 3.5 Optical Diode DMZ (`AB-RADAR-01`)** (`playbook/09-directive60-methane-workorders/`)
  - **Scope:** Hardware-enforced unidirectional telemetry (zero PLC return path) plus `<10%` false-positive gate across a 60–120 day degradation horizon.
- [ ] **Module 10 — 1:1 Asset-to-ERP Material Master Bridge & Corporate Function Clones** (`playbook/10-compressor-erp-mcp-bridge/`)
  - **Scope:** Reconcile real AER Facility IDs (`ST102`) 1:1 with swappable private ERP spare-part material masters, Finance/Legal Stage-2 clones, and client MOC routing.
