# Epistemic author forecast receipt — DG — 2026-12-30

**Work ID:** `0bc8f23db9b492a9698c1ea3`  
**Task:** `author_forecast`  
**Component:** `operating_business_and_net_assets`  
**Method:** `owner_earnings_reinvestment_dcf` / `quality_reinvestment`

## Provenance

| Field | Value |
|-------|-------|
| Evidence gate hash | `e2474f49281b16937931cef9bc2c7f70fa3b9adb474d71a3f4454367fe8836fc` |
| Work item input digest | `f8de33b6c78819a291cbdd8054e6f6461ca4ffb7` |
| component_fingerprint | `58298d0e14d3c6a66e77884c56daa934c37a77a004d23cee948d87611d9ba243` |
| contract_hash | `ee314fca9e7ec2df9e31f2b84cc63227b01ac9e4da110fab6515b4e65925bba3` |

## Epistemic loop

- **health_state:** COLLECTING (not BOOTSTRAP_BLOCKED, DEGRADED, or HALTED)
- **calibration_status:** insufficient_outcomes (`global_status` in calibration brief; `calibration_release_hash` null)
- **eligible_scored_outcomes:** 6 on `owner_earnings_reinvestment_dcf` with `named_challenge` null; route minimum 20 not met

Diagnostic scored outcomes do not count as learning. Calibration cannot yet change analysis weights, thresholds, or sizing.

## Calibration receipt

| release_hash | route | named_challenge | response |
|---|---|---|---|
| null | quality_reinvestment | null | not_applicable |

## Evidence boundary

Changed artifact: `DG/investor-documents/DOWNLOAD_MANIFEST.json` (admitted sha256 `9be3c4cbccf5cb93519f96238647c7acaebeca3e83519a115ab6f21582678860`).

**Fact:** Primary replay uses `DG/research/evidence/sec_companyfacts.json` already on disk from prior collection; the admitted gate packet did not require re-download.

## Mechanical checks (2026-12-30)

- `source_preflight`: passed (`normalized_owner_earnings_ttm_m_v2`, `sec_companyfacts_ttm`)
- Historical replay Q3 FY2026 (period end 2025-10-31): **2,339.477 USD millions**
- Target Q3 FY2027 TTM (period end 2026-10-31): `ttm_period_inputs_missing` at registration (outcome not adapter-observable in admitted extracts)
- Low-case DCF anchor for owner earnings: **2,393.338 USD millions** (contract proof trace)
- Interim diagnostic: Q2 FY2027 TTM (2026-07-31) computes **2,010.656 USD millions** (not used as resolution; forward window only)
- **calibration_eligible:** false (registration after expected publication; adapter still blocked)

## Draft

- **Path:** `DG/research/falsifier_drafts/0bc8f23db9b492a9698c1ea3.json`
- **Spec ID:** `dg-operating-owner-earnings-2026q3-v2` (revision 2; supersedes legacy `dg-4b3bc3eb0bf6ccce71ee`)
- **Status:** `awaiting_review`
- **Threshold:** normalized owner earnings TTM **below 2,393.338 USD millions** at Q3 FY2027 vs low-case DCF anchor

## Disposition

`success` — draft frozen for independent review; canonical `falsifier_specs.json` not edited.