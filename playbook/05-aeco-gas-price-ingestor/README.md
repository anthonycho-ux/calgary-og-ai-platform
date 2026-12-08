# Module 05 — Gas Alberta AECO Price Ingester

Accumulates Alberta natural gas prices from Gas Alberta's public chart JSON
into `data/gas-alberta-public/processed/`:

| Output | Contents |
|---|---|
| `aecco_spot_daily.json` | AB-NIT daily spot index (AECO-equivalent), C$/GJ — merged, deduped by date |
| `aecco_futures_curve.json` | AECO-C forward curve, C$/GJ, ~4 years of delivery months |

## Why this exists

`simulate_operator_pnl` takes `outage_day_k` (default $260k/day) as an
asserted constant. Real gas prices let the platform derive outage economics
from a sourced deck instead of a number nobody can trace. The futures curve
matters most for turnaround planning: a May-2028 turnaround should be priced
on forward gas, not spot.

## Run

```bash
python3 playbook/05-aeco-gas-price-ingestor/aeco_ingestor.py
```

Idempotent — re-running merges by date; fresh values overwrite stale ones.

## Scheduling (daily accumulation is mandatory)

The source endpoints expose only a **rolling ~2-month window**. Days not yet
captured are permanently lost when the window slides. A systemd user timer
runs this daily:

```bash
systemctl --user list-timers calgary-aeco-ingest.timer
journalctl --user -u calgary-aeco-ingest.service -n 20
```

## Source & honesty notes

- Endpoint: `https://www.gasalberta.com/actions/charts/default?id=aeco_ng_current|aeco_ng_prior|aeco_c_futures` — keyless JSON, no auth.
- **License gray area:** Gas Alberta republishes ICE NGX AB-NIT index values with no explicit open licence. Factual price points carry low copyright risk; this is disclosed, not hidden.
- Column order verified live (2026-12-08): spot rows are `[day, monthly_index, daily_index]` — the daily index is the *third* element and is `null` until published.
- Futures delivery labels ("Mon-YY") are stored verbatim; labels like "Feb-30" are not real calendar months and are never coerced to dates.
- Deep history backfill uses the Alberta.ca natural-gas reference price (monthly, 1994→, OGLA licence) — a *different basis* (field price vs hub index); keep the two series separate, never blend.

## Tests

```bash
python3 -m unittest tests.test_aeco_ingestor -v
```

Fixture-only, no network.
