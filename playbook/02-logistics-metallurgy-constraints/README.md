# Module 02 — Alberta Logistics & Heavy Metallurgy Constraint Engine

## Public-Data vs. Heuristic Boundary

This module overlays Alberta spring road-ban calendar windows and long-lead heavy metallurgy fabrication bounds onto **verified public Petrinex Alberta facility records** from Module 01.

| Signal / Layer | Source & Grounding | Provenance Tag |
| :--- | :--- | :--- |
| **Facility ID, subtype, operator, township, operational status, max approved sulphur inlet rate** | Verified public Petrinex `Facility Infrastructure-AB.CSV` (via Module 01 `PetrinexFacilityIngestor` + `ThreeLayerVerifier`) | Public ground truth |
| **Spring road-ban calendar windows (`HEURISTIC_SEASONAL_WINDOWS`)** | Deterministic township-band seasonal calendar proxy (`South Twp 1-35`: Feb 25–Apr 30; `Central Twp 36-70`: Mar 10–May 20; `North Twp 71-126`: Apr 1–Jun 5; 75% axle-weight cap assumption) | `"road_ban_source": "heuristic_seasonal_proxy"` |
| **Heavy metallurgy fabrication & Charpy reset bounds (`METALLURGY_PROFILES`)** | Engineering lead-time bounds (60–72w compression trains, 50–75w sour-service Inconel vessels, 39–60w severe-service valves + Charpy melt-reset buffers) | Domain engineering heuristic |

### Why Road Bans Use `heuristic_seasonal_proxy` (No Live Frost-Probe Telemetry)

- **`open.alberta.ca` format constraint:** Provincial road-ban publications on Open Alberta (*Road ban list* and *Commercial vehicle weight & dimension specification: historical seasonal weight changes*) are published as **PDF documents**, not machine-readable bulk CSV or XLSX datasets.
- **No live 25 cm frost-probe feed:** Operational frost-probe station readings (~70 provincial stations) and real-time highway ban postings are served through operational systems (e.g., 511 Alberta / Roadata) rather than an open bulk CSV/XLSX feed.
- **Explicit epistemic boundary:** `HeuristicSeasonalWindow` and `HEURISTIC_SEASONAL_WINDOWS` model historical regional spring breakup calendar risk without claiming to read live 25 cm frost-probe telemetry. Every facility record and the aggregate JSON report are explicitly tagged with `"road_ban_source": "heuristic_seasonal_proxy"`.

## Running the Engine & Tests

```bash
python3 playbook/02-logistics-metallurgy-constraints/constraints_engine.py \
  --input data/aer-public/raw/ab_facility_infrastructure.zip \
  --target-turnaround 2027-05-15 \
  --output data/aer-public/processed/ab_logistics_metallurgy_risk.json

python3 -m unittest discover -s tests -v
```
