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
| `playbook/` | **Active (Modules 01–06 Built)** | AI-first Calgary O&G SCM & OT-IT Bridge modules: [01 Petrinex Ground-Truth Ingestor](playbook/01-aer-public-ingestor/), [02 Logistics & Metallurgy Constraints](playbook/02-logistics-metallurgy-constraints/), [03 AI Spend Analysis & Calibrated UNSPSC](playbook/03-ai-spend-analysis-taxonomy/) (with `LocalSemanticNGramScorer` + `Stage2FeedbackLedger`), [04 Unified AI-First MCP Gateway](playbook/04-ai-first-mcp-gateway/), [05 Gas Alberta AECO Price Ingestor](playbook/05-aeco-gas-price-ingestor/) (daily systemd timer; rolling ~2-month source window — accumulation mandatory), and [06 Alberta Problem Radar](playbook/06-alberta-problem-radar/) (`opportunity-mining` B2B 4-Truths + CAD/yr scorer). |
| `episodes/` | **Active (Ep 01 Ready)** | *Ghost in the Shell: Innocence* visual storytelling outputs: [Week 1 LinkedIn Flagship](episodes/week-01-linkedin.md) and [10-Slide Carousel PDF](episodes/ep01-linkedin-carousel/ep01-carousel.pdf). |

## Open-Source Core vs. Commercial Chokepoint

This repository separates verifiable public infrastructure from private enterprise integration:

| Layer | License / Access | Included Scope |
| :--- | :--- | :--- |
| **Open-Source Core** | **MIT** (Public Repo) | Public-data ingestors (`aer.ca`, `petrinex.ca`, `open.alberta.ca`), 3-layer deterministic verifiers (syntax, semantic, external grounding), Purdue Level 3.5 optical-diode specs, and synthetic Stage-2 Maker-Checker MCP demos. |
| **Commercial Chokepoint** | **Private / Commercial** | Production SAP PM, Maximo MAS, and OSIsoft PI connectors, client-specific Management of Change (MOC) routing, and forward-deployed implementation. |

## Quickstart

Verify the 6-layer persona quality gate, all 9 Hermes skill files, and all four output format compilers:

```bash
python3 persona/persona_loader.py --verify
```

Compile a specific seed into a target prompt payload:

```bash
python3 persona/persona_loader.py \
  --seed persona/examples/ep01-calgary-seed.yaml \
  --format linkedin_flagship \
  --json
```

Run the test suite:

```bash
python3 -m unittest discover -s tests -v
```
