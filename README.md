# Calgary Oil & Gas AI Platform

Open-source architecture, public-data-anchored supply chain playbooks, and a multi-format storytelling engine bridging **San Francisco frontier AI** with **Calgary & Houston physical energy infrastructure**.

- **Project Charter & Distribution Strategy:** [CHARTER.md](CHARTER.md)
- **Default Problem-Solving Method:** First Principles (`first-principles`)
- **Persona Standard:** Passes the **6-Layer Hermes Persona Quality Gate** (`persona/authority-persona.md`)
- **Loaded Hermes Skill Stack:** 9 verified skills registered in `persona/hermes-skill-stack.yaml` from `/home/acho/.agents/skills-sov-hermes/`

## Four-Pillar Architecture

| Directory | Status | Purpose |
| :--- | :--- | :--- |
| `persona/` | **Active (Built)** | 6-Layer Expert Authority Persona ("The Calgary Convergence Architect"), First-Principles system prompt, Hermes 9-skill manifest (`hermes-skill-stack.yaml`), Myung 10% Seed YAML schema, and OOP validator/compiler (`persona_loader.py`). |
| `data/aer-public/` | *Planned* | Live ingestors for public Alberta ground truth: `aer.ca` ST102 (Subtype 601 compressors & Subtypes 401–406 gas plants), ST37, ST60/ST60B, `Pipelines_SHP.zip`, Compliance Dashboard, `petrinex.ca` volumetrics, and `open.alberta.ca` spring road-ban lists. |
| `playbook/` | **Active (Modules 01–05 Built)** | AI-first Calgary O&G SCM & OT-IT Bridge modules: [01 Petrinex Ground-Truth Ingestor](playbook/01-aer-public-ingestor/), [02 Logistics & Metallurgy Constraints](playbook/02-logistics-metallurgy-constraints/), [03 AI Spend Analysis & Calibrated UNSPSC](playbook/03-ai-spend-analysis-taxonomy/) (with `LocalSemanticNGramScorer` + `Stage2FeedbackLedger`), [04 Unified AI-First MCP Gateway](playbook/04-ai-first-mcp-gateway/), and [05 Gas Alberta AECO Price Ingestor](playbook/05-aeco-gas-price-ingestor/) (daily systemd timer; rolling ~2-month source window — accumulation mandatory). |
| `episodes/` | *Planned* | *Macross Plus* / *Ghost in the Shell: Innocence* visual storytelling pipeline outputs (LinkedIn flagships, narrated explainers, X threads, GitHub companion briefs). |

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
