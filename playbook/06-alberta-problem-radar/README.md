# Module 06: Alberta O&G High-Value Problem Radar

Deterministic **B2B Opportunity-Mining Engine** built on the `opportunity-mining` skill's **4 Truths of Demand** (`painful_frequent`, `already_hacking`, `will_pay`, `reachable`), annual CAD pain conversion, adverse-selection checks, and strict source-URL verification (`no-fabricated-sources`).

## Verification & Run Command

```bash
python3 /home/acho/Projects/calgary-og-ai-platform/playbook/06-alberta-problem-radar/radar.py \
  --output-json /home/acho/Projects/calgary-og-ai-platform/data/aer-public/processed/alberta_problem_radar.json \
  --output-md "/home/acho/Documents/Obsidian Vault/Research/OG-High-Value-Problem-Radar.md"

python3 -m unittest discover -s /home/acho/Projects/calgary-og-ai-platform/tests -v
```
