# Module 02 — Alberta Logistics & Heavy Metallurgy Constraint Engine

## Public-Data vs. Heuristic Boundary

This module overlays the **validated Alberta Transportation seasonal-weight regime** and long-lead heavy metallurgy fabrication bounds onto **verified public Petrinex Alberta facility records** from Module 01.

| Signal / Layer | Source & Grounding | Provenance Tag |
| :--- | :--- | :--- |
| **Facility ID, subtype, operator, township, operational status, max approved sulphur inlet rate** | Verified public Petrinex `Facility Infrastructure-AB.CSV` (via Module 01 `PetrinexFacilityIngestor` + `ThreeLayerVerifier`) | Public ground truth |
| **Seasonal-weight regimes (`SEASONAL_WEIGHT_REGIMES` via `SeasonalWeightRegime`)** | Validated against Alberta Transportation *Historical Seasonal Weight Changes* (1989–2026) + 2026 frost/thaw contour (`data/aer-public/processed/roadban_seasonal_weights_validated.json`). Unrestricted heavy haul ~Dec 1 → each band's median spring first-hit DOY (South 64, Central 78, North 83); permit-required reduced weights otherwise. | `"road_ban_source": "alberta_transportation_seasonal_weights_validated"` |
| **Heuristic township windows (`HEURISTIC_SEASONAL_WINDOWS`)** | Deterministic fallback only, used when the validated JSON is missing/malformed (`South Twp 1-35`: Feb 25–Apr 30; `Central Twp 36-70`: Mar 10–May 20; `North Twp 71-126`: Apr 1–Jun 5; 75% axle-weight cap assumption) | `"road_ban_source": "heuristic_seasonal_proxy"` |
| **Heavy metallurgy fabrication & Charpy reset bounds (`METALLURGY_PROFILES`)** | Engineering lead-time bounds (60–72w compression trains, 50–75w sour-service Inconel vessels, 39–60w severe-service valves + Charpy melt-reset buffers) | Domain engineering heuristic |

### Seasonal-Weight Regime Model (Validated 2026-12-08)

- **Unrestricted heavy haul** runs from the fall boundary (~Dec 1 — conservative pick inside the observed Nov 21–Jan 21 winter-weights resume range) to each township band's **median spring first-hit day-of-year** (South ~Mar 5, Central ~Mar 19, North ~Mar 24).
- **Permit-required reduced weights** apply the rest of the year. Post-thaw (Jun 16) does *not* restore unrestricted heavy haul — summer/fall seasonal weights continue until winter weights resume.
- **Ship-by logic:** deliveries in the restricted regime stage 7 days before the regime boundary — spring onset for Mar–Oct deliveries (lands in the prior Dec–Feb unrestricted window), fall boundary (~Dec 1) for Nov–Dec deliveries. A November turnaround therefore collides exactly like a May turnaround.
- **Instrument disclosure:** these are *seasonal weight schedules* (weight reductions + permit regime), **not** the separate hard Road Ban List for specific roads during peak thaw, which open.alberta.ca publishes only as PDFs. No live 25 cm frost-probe telemetry is claimed; GeoMet degree-day forecasting is the documented upgrade path.

## Running the Engine & Tests

```bash
python3 playbook/02-logistics-metallurgy-constraints/constraints_engine.py \
  --input data/aer-public/raw/ab_facility_infrastructure.zip \
  --target-turnaround 2027-05-15 \
  --output data/aer-public/processed/ab_logistics_metallurgy_risk.json

python3 -m unittest discover -s tests -v
```
