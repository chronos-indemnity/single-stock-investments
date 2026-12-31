# AI — Evidence reconciliation

**Date:** 2026-12-31  
**Ticker:** AI  
**Contract status:** evidence_blocked  
**Authorized evidence:** `AI/research/research_agent_manifest.json`

## Status

Evidence-gap refresh. The admitted packet lists `DOWNLOAD_MANIFEST.json` and `authorized_evidence.json`. Calculation proofs on the four additive components remain attached. This pass re-read the FY2026 10-K and corrected three filing mappings that prior extracts mishandled:

1. Total revenue is **$250.268 million**, not subscription-only **$227.090 million**.
2. Cash from operations is a **use of $190.228 million**. The iXBRL sign is negative. Prior text that cited "OCF .2M" was wrong.
3. Net financial claims must include marketable securities of **$509.252 million**, which the 10-K says are available for current operations. Cash alone is **$66.197 million**. Combined liquid assets are **$575.4 million**.

**Decision grade** remains blocked:

> `prospective_falsifier_gate`: `cycle_reserve`, `net_financial_claims`, and `reinvestment_runway` lack eligible v3 forecasts or typed untestable dispositions.

`epistemic_work_item` is null. Forecast authoring was not authorized in this packet. No falsifier history was edited.

## Component reconciliation

| Component | Method | Proof | Filing anchor | Falsifier gate |
|-----------|--------|-------|---------------|----------------|
| `core_engine` | `owner_cash_or_dividend_discount@1.0` | valid | FY2026 10-K; owner cash **$0.80/share** remains **[Assumption]** because trailing cash flow is negative | open |
| `reinvestment_runway` | `owner_earnings_reinvestment_dcf@1.0` | valid | Remaining performance obligations **$203.1 million** | open |
| `net_financial_claims` | `net_asset_value@1.0` | valid after securities add | Liquid assets **$575.449 million** / cover shares **155.449 million** = **$3.7018/share** | open |
| `cycle_reserve` | `midcycle_capacity_value@1.0` | valid | Stock-based compensation **$263.715 million**; cover shares **155.449 million** vs period-end **148.008 million** | open |

**Share-count dates:** Balance-sheet facts are April 30, 2026. Cover shares are June 10, 2026. The Subsequent Events note records Siebel's return as CEO on May 8, 2026 and does not give a share-issuance bridge. Cover shares are used as the current claim denominator **[HUMAN REVIEW]**.

**Remaining uncertainty:** Normalized owner cash **$0.80/share** is **[Assumption]**. Interest income of **$28.447 million** should stay with the securities pile so operating owner cash does not double-count the same assets.

**Valuation consequence:** Net claims rise from **$0.48** to **$3.70** per share. The universal contract stays **evidence_blocked**. Committee and capital action stay disabled.

## Acceptance test (contract backfill)

| Field | Result |
|-------|--------|
| Additive components identified | pass (4/4) |
| Overlap keys non-overlapping | pass |
| Calculation proofs attached | pass |
| Owner-cash vs GAAP | Trailing cash flow negative; **$0.80/share** remains **[Assumption]** |
| NAV vs filings | Liquid assets **$575.4 million** now in net claims |
| Prospective falsifier coverage | **open** |

## Epistemic loop (read-only)

**Health:** `COLLECTING` (`_system/research/epistemic_loop_status.json`, as_of 2026-12-30). **Calibration:** `global_status` insufficient_outcomes; **release_hash** null. Calibration cannot change weights, stance, or sizing this run.

**Analysis receipt:** calibration_release_hash null · route quality_reinvestment · named_challenge null · calibration_response not_applicable.
