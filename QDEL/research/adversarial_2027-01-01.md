---
filing: pass
consistency: pass
disclosure: partial
short: no_hit
third_party: n/a
block_final: false
blocking_issues: []
re_pass: false
---

# QDEL: Adversarial review

**Date:** 2027-01-01
**Agent:** Milly
**Dive reviewed:** `QDEL/research/deep_dive_2027-01-01.md`
**Valuation reviewed:** `QDEL/research/valuation.json`
**Filings used:** Q3 2026 8-K EX-99.1 (SEC accession 0001906324-26-000040) and Q3 2026 10-Q (SEC accession 0001906324-26-000042)

**Goal:** Truth-seeking QA. Not bearish for its own sake.

---

## Summary verdict

| Area | Status | One line |
|------|--------|----------|
| Filing reconciliation | pass | Q3 revenue, guide, cash flow, debt, cash, and share count match the SEC texts checked on 2027-01-01 |
| Internal consistency | pass | Dive base return 14.0% matches valuation.json |
| Disclosure scan | partial | Q3 files are not yet in the local QDEL archive |
| Short activist scan | no_hit | No new short report reviewed in this pass |
| Third-party (approved) | n/a | McIntyre remains context only |

**Overall:** No blocking factual errors. Gaps below are for human review.

---

## Filing reconciliation

| # | Claim in dive | Dive cites | Filing value | Match? | Severity |
|---|---------------|------------|--------------|--------|----------|
| 1 | Price $7.94 on 2026-12-31 | valuation.json | Market close used by the update | yes | none |
| 2 | Shares 68,612,588 | Q3 2026 10-Q cover | 68,612,588 as of October 28, 2026 | yes | none |
| 3 | Q3 revenue $618.9 million, -11.6% | 8-K EX-99.1 | $618.9 million versus $699.9 million | yes | none |
| 4 | Respiratory $68.8 million, -38.7% | 8-K EX-99.1 | $68.8 million versus $112.3 million | yes | none |
| 5 | Labs $353.2 million; Immunohematology $142.0 million | 8-K EX-99.1 | Same figures; together 80.0% of revenue | yes | none |
| 6 | FY2026 guide $2.52-$2.54 billion revenue and $540-$545 million adjusted EBITDA | 8-K EX-99.1 | Same ranges | yes | none |
| 7 | Nine-month free cash flow -$202.8 million | 8-K EX-99.1 | -$202.8 million | yes | none |
| 8 | Cash $166.4 million; borrowings $424.4 + $2,512.9 million | 8-K balance sheet | Same figures; net debt $2,770.9 million is arithmetic | yes | none |
| 9 | Cost program more than $80 million in 2027 | 8-K EX-99.1 | Same statement | yes | none |
| 10 | Covenant compliance at September 27, 2026 | Q3 2026 10-Q | Company stated compliance | yes | none |

---

## Consistency

- Executive summary, returns statement, synthesis statement, and classification all use **14.0%**.
- valuation.json `implied_return.base_pct` is **14.0**.
- Bear / base / bull results are **0.0% / 14.0% / 20.5%**.
- Component base value remains **$8.68**. The dive labels that as a cross-check, not the owner-cash return.

---

## Gaps for human review

- Starting owner cash of **$0.95** is an assumption, not a filed 2027 cash-flow number.
- Segment overlay after corporate drag is **$0.80** per share, while the Lawrence base uses **$0.95**. The dive discloses the gap.
- valuation.json still carries financial period **2026-03-29** on the shared forecast block, so the dashboard contract row remains `sync_gap`.
- Insider signal as of **2026-10-19** is stale.
- Local QDEL archive does not yet store the Q3 2026 10-Q or earnings release.
- Adenovirus materiality is an inference. Direct revenue is undisclosed.

## [HUMAN REVIEW]
- Accept or replace the $0.95 starting owner-cash assumption
- Refresh insider data
- Download the Q3 2026 filings into the local archive
