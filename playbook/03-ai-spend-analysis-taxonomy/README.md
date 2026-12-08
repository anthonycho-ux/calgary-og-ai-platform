# Module 03: AI-First O&G Spend Analysis & Calibrated UNSPSC Taxonomy

Modernizes *Spend Analysis: The Window into Strategic Sourcing* (Pandit & Marmanis, 2008) for an **AI-first, Stage-2 governed supply chain** by synthesizing three open-access technical sources:

1. **`arXiv:2503.04728`** (*Singh & Diao, 2024*): Mapping unstructured item descriptions into the hierarchical **UNSPSC** taxonomy.
2. **`DmitryMatv/classifast`**: Deterministic exact-code fast-path (skipping model calls when an exact UNSPSC code is present) + candidate ranking.
3. **`Sivakumarraj/calibrated-spend-classification`**: **Temperature scaling (`T`)** and operating-policy thresholding so overconfident predictions do not silently pollute category spend—routing low-confidence, long multi-clause descriptions, off-MSA buys, and high-value items to a **Stage-2 human commit gate**.

## Reference Architecture

```text
PO / Invoice / Field Ticket Lines (anchored to Petrinex FacilityID)
   │
   ├──► [SupplierNormalizer]           (collapses regional/legal suffix duplicates)
   ├──► [TemperatureCalibratedClassifier]
   │       ├── Exact UNSPSC Match ──► Fast Path (confidence = 1.0)
   │       └── Free-Text Item     ──► Softmax(logits / T) + length penalty
   └──► [Stage-2 Maker-Checker Gate]
           ├── AUTO_CLASSIFY        (calibrated_conf >= 0.72, on_msa, <= $25k)
           └── STAGE_2_HUMAN_REVIEW (low confidence, >16 tokens, >$25k, off-MSA, >=25% price variance)
```

## Swappable Private Adapters
- `spend_engine.py` uses synthetic PO/ticket fixtures anchored to real Alberta Petrinex `FacilityID`s; private SAP/Maximo PO tables and MSA rate cards remain isolated behind `SpendTransaction`.

## Verification & Run Command

```bash
python3 /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/playbook/03-ai-spend-analysis-taxonomy/spend_engine.py \
  --output /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/data/aer-public/processed/og_spend_analysis_demo.json

python3 -m unittest discover -s /home/acho/.gemini/antigravity/scratch/calgary-og-ai-platform/tests -v
```
