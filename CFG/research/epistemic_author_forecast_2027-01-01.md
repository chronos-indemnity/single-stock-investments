# CFG — epistemic author forecast receipt (operating business)

**Work id:** `3c1b37e86a147fd95fd65a70`  
**Task:** `author_forecast` · **Component:** `operating_business_and_net_assets`  
**Draft:** `CFG/research/falsifier_drafts/3c1b37e86a147fd95fd65a70.json` · **Status:** `awaiting_review`  
**Provenance:** `CFG/research/research_agent_manifest.json`, `CFG/research/agent_run_state.json`

## What was delivered

Prospective falsifier v3 **`cfg-operating-owner-earnings-2026q3-v1`** (spec revision **1**) types the owner-earnings leg of the valuation-contract prose falsifier: normalized owner earnings at the **2026-09-30** measurement date resolve **below 2,085.0 USD millions** (low-case `owner_earnings` anchor on the `owner_earnings_reinvestment_dcf` proof trace).

## Facts (primary)

- **Low-case anchor 2,085.0M:** Locked on the low trace and `CFG/research/valuation_fact_ledger.json` field `normalized_owner_earnings_m` (FY2025 us-gaap:NetCashProvidedByUsedInOperatingActivities; accession `0000759944-26-000028` per `CFG/investor-documents/DOWNLOAD_MANIFEST.json`).
- **Historical replay FY2025:** Adapter `fact_ledger` resolves **2,085.0 USD millions** at `2025-12-31` (`CFG/research/valuation_fact_ledger.json#normalized_owner_earnings_m`).
- **Adapter negative control:** `sec_companyfacts_ttm` returns `ttm_period_inputs_missing` on admitted `CFG/research/evidence/sec_companyfacts.json` (capex concepts end in 2019).
- **Target Q3 FY2026:** Not locked in the fact ledger at registration; forward `resolve_spec` returns `fiscal_period_mismatch`. Latest admitted interim filing in the manifest is **10-Q** for period **2026-06-30** (filed **2026-08-03**).

## Inference

- A fire would imply distributable owner cash has fallen below the automated low-case bridge (toward **51.37 USD per share** vs **89.62** base). Reinvestment rate and incremental ROIC remain judgment inputs outside this resolvable metric.

## Calibration and epistemic loop (analysis receipt)

| Field | Value |
|-------|--------|
| Epistemic loop | **COLLECTING** (not BOOTSTRAP_BLOCKED, DEGRADED, or HALTED) |
| Calibration | **insufficient_outcomes** — cannot change threshold, probability, or sizing |
| Active route | `quality_reinvestment` |
| `release_hash` | `null` |
| Named challenge | `null` |
| Response | **not_applicable** |

## Role boundaries

Author run only. No outcome scoring, no edits to `falsifier_specs.json`, no `human_decision.json`.