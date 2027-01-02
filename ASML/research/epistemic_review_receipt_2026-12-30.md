# ASML epistemic review receipt — 2026-12-30

**Work ID:** `ae5d5ae4cb7428a561f19560`  
**Task:** `review_forecast` for `operating_business_and_net_assets`  
**Draft:** `ASML/research/falsifier_drafts/290e1242482eb2878775b1a4.json`  
**Evidence hash:** `38326a3c96e99b9e26102484f1ba84cd94b9e1e0873086a5028363ee5d94c0e2`  
**Input SHA (gate packet):** `f8de33b6c78819a291cbdd8054e6f6461ca4ffb7`  
**Author registration:** `epistemic_input_sha` `9f588ee5843f73ba63e067d360d875063c7d6bc4` (frozen; not adapted in this review)

## Epistemic loop status

**COLLECTING** — global calibration **insufficient_outcomes** with `calibration_release_hash: null` (fewer than 20 same-route scored outcomes). Diagnostic outcomes do not change stance, valuation, or sizing.

## Calibration receipt

| Field | Value |
|-------|-------|
| calibration_release_hash | null |
| route | quality_reinvestment |
| method | owner_earnings_reinvestment_dcf |
| named_challenge | null |
| calibration_response | not_applicable |

## Review challenges

| Challenge | Result | Notes |
|-----------|--------|-------|
| Reviewer differs from author | passed | Author `marvin-cloud-agent` / `epistemic_author_forecast:290e1242482eb2878775b1a4` (2026-12-18); reviewer `cursor-cloud-agent` (independent run, 2026-12-30) |
| Materiality | passed | Low / base **$382.06 / $644.26** per share; spec total equity impact **41%** if fired; component overlap `entire_security` |
| Period semantics | passed_with_note | FY2026 annual duration via `fact_ledger` on 20-F/20-F/A; metric id retains TTM registry name (`normalized_owner_earnings_ttm_m_v2`) |
| Look-ahead | passed | Information cutoff 2026-12-18; FY2026 20-F not filed; `resolve_spec` returns `period_end_mismatch` forward; expected filing ~2027-02-28 |
| Source replay | passed | FY2025 replay **13,024.816 USD millions** independently reproduced via `resolve_spec` / `fact_ledger` (matches threshold and low-case proof trace) |
| Prior rejection remediation | passed | Replaces `sec_companyfacts_ttm` plan rejected 2026-09-07 (`2750cd7278`); negative control still returns `ttm_period_inputs_missing` for ASML |
| Probability | passed_with_note | **22%** fire probability for FY2026 below FY2025 anchor; plausible given semiconductor cycle but not re-derived here |
| Component fingerprint | passed | Draft fingerprint `4080c692…` matches work item; low-case `owner_earnings` node **13,024.81611167** USD millions in `valuation_contract.json` |
| Gate packet | passed | Admitted `primary_evidence_hash` `ae4dd8aa…`; workspace `DOWNLOAD_MANIFEST.json` on disk has a different sha256 than admitted artifact (download index only; resolution uses fact ledger) |

## Disposition

**Approved** — spec `asml-opbiz-oe-2026fy-v5` (v3, revision 52). Fires if FY2026 normalized owner earnings resolve **below 13,024.8 USD millions** (`comparator: lt`, threshold equals FY2025 low-case anchor). Scheduled promoter may append after review gate; agents do not edit `falsifier_specs.json` in place.

## Facts

- FY2025 normalized owner earnings: **$13,024.8M** (operating cash flow minus capital expenditures, EUR converted at 2025-12-31) — `ASML/research/valuation_fact_ledger.json`; `ASML/investor-documents/sec-edgar/20-F_20260225_rpt20251231_acc0001628280_26_011378.htm`
- Low-case proof owner earnings: **13,024.81611167** USD millions — `ASML/research/valuation_contract.json` traces.low `owner_earnings`
- Independent `resolve_spec('ASML', spec, 2026-12-30)` FY2025: **13,024.816**; FY2026 forward: **blocker `period_end_mismatch`**

## Inferences

- Firing would mean FY2026 distributable owner cash fell below the low-case DCF starting anchor, compressing the quality-reinvestment bridge toward **$382** per share versus **$644** base.
- Threshold is flat YoY (not a growth hurdle); any FY2026 decline versus FY2025 normalized owner earnings triggers the typed leg.

## Routed memory verification

- Observation **77414d5a** ($13.0B FY2025 normalized owner earnings): **confirmed** against fact ledger and FY2025 20-F; context only, not promoted

## [HUMAN REVIEW]

- Stance and sizing remain in `human_decision.json` only
- Scheduled promoter appends approved draft to `falsifier_specs.json`