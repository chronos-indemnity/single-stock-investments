# CRH epistemic review receipt — 2026-12-30

**Work ID:** `96f5a6ea6532b49da21ce9fd`  
**Task:** `review_forecast` for `operating_business_and_net_assets`  
**Draft:** `CRH/research/falsifier_drafts/0c6457af11f4a63293a9b6da.json`  
**Evidence hash (admitted gate):** `c3dae0870ecd7d60fc81df604e91206de1a761812e1c681fe045f95ef1bd1317`  
**Work item input SHA:** `1d895e7f2e705a3bb1b658e434c6b87ba62198da`  
**Frozen draft registration:** `6eab903cf27db4ebb57254042462a044f60463e8` (v43 spec; not re-authored to newer queue SHA)

## Epistemic loop status

**COLLECTING** — calibration **insufficient_outcomes**, `release_hash: null` (`_system/research/epistemic_loop_status.json`). Diagnostic cohorts do not change valuation, stance, or sizing.

## Calibration receipt

| Field | Value |
|-------|-------|
| calibration_release_hash | null |
| route | quality_reinvestment |
| named_challenge | null |
| calibration_response | not_applicable |

## Review disposition

**Approved (re-affirmed)** — Independent review completed 2026-12-29 (`CRH/research/epistemic_review_receipt_2026-12-29.md`). This run re-challenged materiality, period semantics, look-ahead, and source replay under the new admitted evidence packet (DOWNLOAD_MANIFEST only). No economic term on draft `crh-operating-owner-earnings-2026q3-v43` was changed.

## Re-challenge summary (2026-12-30)

| Challenge | Result |
|-----------|--------|
| Reviewer independent of author | passed — author run `epistemic_author_forecast:0c6457af…`; reviewer run `epistemic_review_forecast:96f5a6ea…` |
| Input SHA vs draft | noted — queue SHA `1d895e7f…` differs from draft `6eab903c…`; forecast frozen per anti-adaptation rule |
| Threshold materiality | passed — low-case proof **$2,912M** owner earnings; component range **$26.05 / $59.87 / $128.63** per share; **56.5%** equity impact if fired |
| Period semantics | passed — Q3 FY2026 TTM, measurement end 2026-09-30, `normalized_owner_earnings_ttm_m_v2` |
| Look-ahead | passed — Q3 FY2026 TTM still `ttm_period_inputs_missing` at author cutoff; no post-cutoff resolution in spec |
| Source replay | passed — Q3 FY2025 TTM **$2,605M**; low trace **$2,912M** unchanged in `valuation_contract.json` |
| Component fingerprint | passed — `bec50643c728d39be77d8deeccb51f780006382bbed0c4787ea24ef3ad3e4353` |

## Epistemic work receipt

- **work_id:** `96f5a6ea6532b49da21ce9fd`
- **task_type:** `review_forecast`
- **disposition:** `success`
- **published_input_sha:** `1d895e7f2e705a3bb1b658e434c6b87ba62198da`
- **spec_id:** `crh-operating-owner-earnings-2026q3-v43`
- **review_decision:** `approved`

Promotion to `falsifier_specs.json` remains scheduler-owned; agents do not edit authoritative falsifier history in place.