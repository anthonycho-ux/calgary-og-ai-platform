# Weekly Calgary O&G AI Playbook Drop — Delivery Roadmap

Each Monday at **9:00 AM (`America/Edmonton`)**, the automation picks the first unchecked slice below, builds an object-oriented Python module anchored in **verifiable public Alberta data first** (`aer.ca`, `petrinex.ca`, `open.alberta.ca`), passes `unittest` + live CLI verification, and drafts the companion LinkedIn flagship post + *Macross Plus / Ghost in the Shell: Innocence* visual brief in `episodes/` for human review.

## Weekly Backlog

- [x] **Week 1 — AER ST102 & Petrinex Public Data Ingestor (Calgary Compressor & Gas Plant Ground Truth)**
  - **Targets:** `data/aer-public/`, `playbook/01-aer-public-ingestor/`, `episodes/week-01-linkedin.md`
  - **Scope:** Download and parse real public `aer.ca` ST102 (`Subtype 601` compressor stations, `Subtypes 401–406` gas plants) and `petrinex.ca` conventional volumetric schema with deterministic 3-layer verification (syntax, semantic, external grounding).
  - **Verified Output (Test Run):** Ingested `125,365` real Alberta facilities from `www.petrinex.gov.ab.ca` (`26,887` `ACTIVE`, `2,409` active `601` compressors, `446` active `401–406` gas plants, `100.0%` location completeness; all 3 verification layers `OK`; `13/13` `unittest` passing).

- [ ] **Week 2 — Alberta Spring Thaw Road-Ban & Forging Lead-Time Constraint Engine**
  - **Targets:** `playbook/02-logistics-metallurgy-constraints/`, `episodes/week-02-linkedin.md`
  - **Status:** In progress — hardening public-data vs. heuristic boundary (removing any live 25 cm frost-probe telemetry pretense).
  - **Scope:** Overlay `open.alberta.ca` live road-ban data (`road_ban_source: "open_alberta_live"`) where machine-readable records exist, and explicitly tag township seasonal fallback rules as a heuristic proxy (`HeuristicSeasonalWindow`, `road_ban_source: "heuristic_seasonal_proxy"`), paired with 50–75 week metallurgy queues (heavy-wall Inconel vessels, packaged compression trains, Charpy melt resets) onto real `ST102` facility coordinates.

## External Operator Validation Gate (Required Before Weeks 3-6)

> **Hard Gate:** Do not advance to **Weeks 3–6** (optical-diode DMZ, 1:1 ERP Material Master bridge, 3-way field-ticket match, CFO/PE payback simulator) until **at least 1 real Calgary or Houston reliability or supply chain management (SCM) lead** reviews **Modules 01–02** against a **real material-master export** (SAP PM / Maximo MAS) and confirms schema alignment, asset criticality mapping, and constraint accuracy.

- [ ] **Week 3 — Purdue Level 3.5 One-Way Optical Diode Simulator & <10% False-Positive Gate**
  - **Targets:** `playbook/03-one-way-diode-dmz/`, `episodes/week-03-linkedin.md`
  - **Scope:** Model hardware-enforced unidirectional telemetry (zero PLC return path) plus a deterministic false-positive gate across a 60–120 day degradation horizon before alerts can reach ERP workflows.

- [ ] **Week 4 — 1:1 Asset-to-ERP Material Master Schema & Stage-2 MCP Maker-Checker PO Pack**
  - **Targets:** `playbook/04-compressor-erp-mcp-bridge/`, `episodes/week-04-linkedin.md`
  - **Scope:** Reconcile real AER Facility IDs (`ST102`) 1:1 with swappable private ERP spare-part material masters and an audited Stage-2 ("agent prepares, human commits") procurement package.

- [ ] **Week 5 — Field-Ticket 3-Way Match Module (MSA Rate Card vs. Field Ticket vs. Goods Receipt)**
  - **Targets:** `playbook/05-field-ticket-3way-match/`, `episodes/week-05-linkedin.md`
  - **Scope:** Address the 8–12% OFS standby-time dispute bleed using deterministic rate-card variance detection and human maker-checker approval over swappable private ERP/ticket adapters.

- [ ] **Week 6 — Corporate Function Clones & CFO/PE Outage Payback Simulator**
  - **Targets:** `playbook/06-corporate-clones-roi-sim/`, `episodes/week-06-linkedin.md`
  - **Scope:** Clone the Stage-2 maker-checker pattern to Finance variance, Legal MSA obligation checks, and MOC triage, and ship a CLI payback simulator anchored in empirical Petrinex facility throughput.
