# Module 01: Alberta Public Facility Ground-Truth Ingestor (`ST102` / Petrinex)

## First-Principles Problem Physics

Most industrial AI pilots fail before writing a single useful purchase order because teams build agent workflows on synthetic "toy asset" schemas rather than the physical inventory regulators already track.

From first principles, a Calgary or Houston operator does not need a generic horizontal copilot to "discover" its plants. In Alberta, every licensed compressor station and gas plant already carries a canonical Petrinex `FacilityID`, an Alberta Legal Subdivision (`FacilityLocation`), an operational status (`ACTIVE`, `SUSPENDED`, `ABANDONED`), and an operator Business Associate ID (`OperatorBAID`). Starting Day One with the active rotating-equipment slice (`Subtype 601` compressor stations and `Subtypes 401–406` gas plants) narrows **125,365** raw provincial facility records down to **2,855** active high-consequence rotating/processing targets with **100.0%** public LSD location completeness.

## Public Data Ground Truth

- **Verified Facility Infrastructure Endpoint:** `https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/Infra/Facility%20Infrastructure/CSV`
  - **Archive Member:** `Facility Infrastructure-AB.CSV` (nested inside `Facility Infrastructure-AB.csv.zip`)
  - **Total Alberta Facilities:** `125,365` (`43` schema columns; `26,887` `ACTIVE`, `89,208` `SUSPENDED`)
  - **ACTIVE Compressor Stations (`601`):** `2,409` active (`6,291` total)
  - **ACTIVE Gas Plants (`401–406`):** `446` active (`1,180` total — including `311` Sweet, `47` Acid Gas Flaring `<1T/D`, `27` Acid Gas Flaring `>1T/D`, `16` Acid Gas Injection, `38` Sulphur Recovery, `7` Mainline Straddle)
  - **Day-1 Rotating Wedge Total:** `2,855` active facilities (`100.0%` with `FacilityLocation`)
- **Verified Conventional Volumetric Endpoint (`2026-10`):** `https://www.petrinex.gov.ab.ca/publicdata/API/Files/AB/Vol/2026-10/CSV`
  - **Archive Member:** `Vol_2026-10-AB.CSV` (nested inside `Vol_2026-10-AB.csv.zip`; `556,441` rows, `30` schema columns)
  - **Gas Plant (`401–406`) Throughput Join:** `426` reporting gas plants (`426/426` matched to `FacilityID` in Facility Infrastructure; standalone `601` compressor stations do not report monthly Petrinex facility volumes)
  - **Measured Monthly Throughput (`2026-10`):** `20,673,099.20 e3m3` gas receipts (`REC`), `19,049,736.00 e3m3` gas dispositions (`DISP`), `4,754,939.20 m3` liquids dispositions (`DISP`), `4,324,376.40 m3` liquids processed (`PROC`)
  - **Sour-Service Coverage:** `130` of `426` reporting gas plants (`402–405` subtypes or `ACGAS`/`SUL` products), including `28` of the `top_50_by_throughput` facilities

## Reference Architecture

```text
Petrinex AB Facility Infrastructure ZIP + Petrinex AB Conventional Volumetric ZIP
   │
   ▼
[ThreeLayerVerifier + VolumetricThreeLayerVerifier] (Deterministic — zero LLM judgment)
   ├── Layer 1: Syntax & Structure   (required columns, non-empty rows)
   ├── Layer 2: Semantic & Logic     (critical ID null rates <=20%, dates & numeric volumes valid, '***' masked)
   └── Layer 3: External Grounding   (active 601/401-406 counts > 0 & positive gas/liquids throughput)
   │
   ▼
[PetrinexVolumetricIngestor] -> Join on FacilityID + rank top_50_by_throughput + flag sour_service
   │
   ▼
data/aer-public/processed/ab_rotating_assets_profile.json
```

## Swappable Private Adapters

Public regulatory datasets deliberately stop at the facility boundary. Private operational systems are isolated behind explicit adapter contracts in `ab_rotating_assets_profile.json`:

1. **`LiveOTTelemetryAdapter`** — Purdue Levels 0–3 PLC / OPC-UA / OSIsoft PI vibration, thermal, and oil tags crossing an optical one-way diode into the Level 3.5 DMZ.
2. **`PrivateERPPOAdapter`** — Purdue Level 4 SAP PM / IBM Maximo spare-part material masters and PO tables behind a Stage-2 maker-checker gate.
3. **`PrivateMSARateCardAdapter`** — Purdue Level 5 Master Service Agreements and field-ticket standby rates for deterministic 3-way matching.

## Verification & Run Command

```bash
python3 /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/playbook/01-aer-public-ingestor/ingestor.py \
  --input /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/data/aer-public/raw/ab_facility_infrastructure.zip \
  --volumetric /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/data/aer-public/raw/ab_vol_2026-10.zip \
  --output /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/data/aer-public/processed/ab_rotating_assets_profile.json

python3 -m unittest discover -s /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/tests -v
```
