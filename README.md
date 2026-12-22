# Calgary Oil & Gas AI Platform

Open-source architecture, public-data-anchored supply chain playbooks, and a multi-format storytelling engine bridging **San Francisco frontier AI** with **Calgary & Houston physical energy infrastructure**.

- **Project Charter & Distribution Strategy:** [CHARTER.md](CHARTER.md)
- **Default Problem-Solving Method:** First Principles (`first-principles`)
- **Persona Standard:** Passes the **6-Layer Hermes Persona Quality Gate** (`persona/authority-persona.md`)
- **Loaded Hermes Skill Stack:** 9 verified skills registered in `persona/hermes-skill-stack.yaml` from `/home/acho/.agents/skills-sov-hermes/`

## Four-Pillar Architecture

| Directory | Status | Purpose |
| :--- | :--- | :--- |
| `persona/` | **Active (Built)** | 6-Layer Expert Authority Persona ("The Calgary Convergence Architect"), First-Principles system prompt, Hermes 9-skill manifest (`hermes-skill-stack.yaml`), 10% Human Seed YAML schema, and OOP validator/compiler (`persona_loader.py`). |
| `data/aer-public/` | **Active (Live Data)** | Verified Alberta ground truth in `processed/`: Petrinex Facility Infrastructure (`125,365` rows), Petrinex `2026-10` volumetrics, validated seasonal road-ban weights (`roadban_seasonal_weights_validated.json`), and Gas Alberta AECO spot/futures (`aecco_spot_daily.json`, `aecco_futures_curve.json`). |
| `playbook/` | **01–06 Built; 07–10 Gated** | **Built Foundation (01–06):** [01 Petrinex Ground-Truth Ingestor](playbook/01-aer-public-ingestor/), [02 Logistics & Metallurgy Constraints](playbook/02-logistics-metallurgy-constraints/), [03 AI Spend Analysis & Calibrated UNSPSC](playbook/03-ai-spend-analysis-taxonomy/), [04 Unified AI-First MCP Gateway](playbook/04-ai-first-mcp-gateway/), [05 Gas Alberta AECO Price Ingestor](playbook/05-aeco-gas-price-ingestor/), and [06 Alberta Problem Radar](playbook/06-alberta-problem-radar/). **Gated Operator Modules (07–10):** see [ROADMAP.md](playbook/ROADMAP.md) (paused pending External Operator Validation Gate). |
| `episodes/` | **Active (Ep 01 Ready)** | *Ghost in the Shell: Innocence* visual storytelling outputs: [Week 1 LinkedIn Flagship](episodes/week-01-linkedin.md) and [10-Slide Carousel PDF](episodes/ep01-linkedin-carousel/ep01-carousel.pdf). |

## Open-Source Core vs. Commercial Chokepoint

This repository separates verifiable public infrastructure from private enterprise integration:

| Layer | License / Access | Included Scope |
| :--- | :--- | :--- |
| **Open-Source Core** | **MIT** (Public Repo) | Public-data ingestors (`aer.ca`, `petrinex.ca`, `open.alberta.ca`), 3-layer deterministic verifiers (syntax, semantic, external grounding), Purdue Level 3.5 optical-diode specs, and synthetic Stage-2 Maker-Checker MCP demos. |
| **Commercial Chokepoint** | **Private / Commercial** | Production SAP PM, Maximo MAS, and OSIsoft PI connectors, client-specific Management of Change (MOC) routing, and forward-deployed implementation. |

## Quickstart (Industrial Playbook & Falsifiers)

1. **Ingest & deterministically verify Petrinex Alberta facilities** (`125,365` facilities, `2,409` active `601` compressors, `446` active `401–406` gas plants):

```bash
python3 playbook/01-aer-public-ingestor/ingestor.py \
  --input data/aer-public/raw/ab_facility_infrastructure.zip \
  --volumetric data/aer-public/raw/ab_vol_2026-10.zip
```

2. **Run the turnaround road-ban & metallurgy constraint engine** (overlays `open.alberta.ca` seasonal-weight regimes and 50–75 week metallurgy queues for a target turnaround date):

```bash
python3 playbook/02-logistics-metallurgy-constraints/constraints_engine.py \
  --input data/aer-public/raw/ab_facility_infrastructure.zip \
  --target-turnaround 2028-05-15
```

3. **Run the end-to-end MCP Gateway & `simulate_operator_pnl` smoke test** (chains facility lookup, turnaround risk, Stage-2 maker-checker approval, and P&L simulation):

```bash
python3 playbook/04-ai-first-mcp-gateway/gateway.py --smoke-test
```

4. **Run the full deterministic test suite & falsifiers** (40 tests covering 3-layer ingest validation, heuristic vs. live road-ban boundaries, Stage-2 gates, and radar source checks):

```bash
python3 -m unittest discover -s tests -v
```

> **Note:** Content-pipeline persona tooling (`persona/persona_loader.py --verify`) is covered inside the test suite (`tests/test_persona_loader.py`).
