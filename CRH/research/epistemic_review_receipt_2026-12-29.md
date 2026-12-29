# CRH epistemic review receipt — 2026-12-29

**Work ID:** `96f5a6ea6532b49da21ce9fd`  
**Task:** `review_forecast` for `operating_business_and_net_assets`  
**Draft:** `CRH/research/falsifier_drafts/0c6457af11f4a63293a9b6da.json`  
**Evidence hash (admitted gate):** `d17db07f2ffc298351626dc8de8799cb405ed43f9a1b7ec8da6b5362ce30d35e`  
**Input SHA (work item):** `02c3e838e28a3c35cbee527bb8ce9180e398e50c`  
**Draft registration commit:** `6eab903cf27db4ebb57254042462a044f60463e8` (frozen v43 spec; not adapted to newer queue SHA)

## Epistemic loop status

**COLLECTING** — calibration **insufficient_outcomes** with `release_hash: null` (`_system/research/epistemic_loop_status.json` as of 2026-12-28). Diagnostic outcomes do not change stance, valuation, or sizing.

## Calibration receipt

| Field | Value |
|-------|-------|
| calibration_release_hash | null |
| route | quality_reinvestment |
| named_challenge | null |
| calibration_response | not_applicable |

## Review challenges

| Challenge | Result | Notes |
|-----------|--------|-------|
| Reviewer differs from author | passed | Author `marvin-cloud-agent` / run `epistemic_author_forecast:0c6457af11f4a63293a9b6da`; reviewer `cursor-cloud-agent` (independent run) |
| Materiality | passed | Operating component **$26.05 / $59.87 / $128.63** per share; spec equity impact **56.5%** if fired; threshold is low-case **$2,912M** owner earnings proof node |
| Period semantics | passed | Q3 FY2026 **TTM** via `sec_companyfacts_ttm` and `normalized_owner_earnings_ttm_m_v2`; measurement end 2026-09-30; fiscal Q3 FY2026 |
| Look-ahead | passed | Author cutoff 2026-12-17; Q3 FY2026 TTM not observable (`ttm_period_inputs_missing`); Q1 FY2026 TTM **$2,999M** used only as cutoff-visible trailing context |
| Source replay | passed | Q3 FY2025 TTM **$2,605M** independently verified via `resolve_spec` on `CRH/research/evidence/sec_companyfacts.json` (OCF TTM minus capex TTM) |
| Probability | passed_with_note | **34%** fire probability: Q3 FY2025 TTM was already below the **$2,912M** anchor; Q1 FY2026 TTM cleared it. Seasonality and integration capex make sub-anchor TTM plausible but not certain by Q3 2026 |
| Correlation group | passed | Single primary forecast on `CRH|operating_business_and_net_assets|normalized_owner_earnings_ttm|2026Q3` |
| Component fingerprint | passed | Draft fingerprint **bec50643…** matches `operating_business_and_net_assets` in `valuation_contract.json`; frozen contract hash **bd620a53…** at author time; low-case owner earnings **2,912** still matches current proof trace |

## Disposition

**Approved** — spec `crh-operating-owner-earnings-2026q3-v43` (schema v3, revision 43). Fires if Q3 FY2026 TTM normalized owner earnings resolve below **2,912 USD millions**. Scheduled promoter may append; agents do not edit `falsifier_specs.json` in place.

**Amendment (2026-12-29):** Cleared `supersedes_spec_id` (was `…-v42`, never published to `falsifier_specs.json`) so promotion simulation passes `check_falsifier_history.py`. No economic term changed.

## Facts

- Low-case normalized owner earnings anchor: **$2,912M** — `CRH/research/valuation_contract.json` traces.low `owner_earnings` (FY2025 10-K accession 0001628280-26-009043)
- Q3 FY2025 TTM normalized owner earnings: **$2,605M** — adapter replay at 2025-09-30 (`sec_companyfacts_ttm`, v2 metric)
- Q1 FY2026 TTM normalized owner earnings: **$2,999M** — cutoff-visible via same adapter at 2026-03-31
- Per-share bounded range (operating component): **$26.05 low / $59.87 base / $128.63 high** — contract `range_per_share`
- Admitted evidence boundary this run: `CRH/investor-documents/DOWNLOAD_MANIFEST.json` only (manifest schema 2.0)

## Inferences

- A Q3 FY2026 TTM below **$2,912M** would move bounded equity value toward the low case without automatically changing reinvestment-rate or incremental-ROIC judgment inputs (those legs remain untyped in the contract).
- **34%** probability appropriately spans cyclical dips already seen in trailing quarters and the higher Q1 2026 TTM reading at cutoff.

## Routed memory verification

- Queue notes (2026-10-06, 2026-10-08) that draft `0c6457af…` awaited review: **confirmed**; review completed here. No thesis change from routed text alone.

## [HUMAN REVIEW]

- Stance and sizing remain in `human_decision.json` only
- Scheduled promoter appends approved draft to `falsifier_specs.json`