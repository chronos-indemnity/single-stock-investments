# CCI — Cross-Check: Third-Party Sources

**Date:** 2026-12-31  
**Agent:** Marvin (cloud refresh)  
**Marvin dive:** `CCI/research/deep_dive_2026-12-31.md`  
**Source inventory:** `CCI/third-party-analyses/source_inventory.md`  
**Framework:** `_system/frameworks/third_party_cross_reference.md`, `external_view_blend.md`

## Executive summary

Indexed third-party material is mostly **activist proxy and solicitation filings** (ValueAct, Elliott) plus historical 13G schedules. None are in `third_party_sources.md` as approved base-IRR inputs. Marvin base case remains **primary filings and SEC companyfacts** only. Activist theses align directionally with governance and capital-allocation pressure but are cited as **[PENDING APPROVAL]** context.

**Synthesis:** Marvin floor only for base IRR; external views inform governance watch items, not blended owner-cash.

## Sources in scope

| Source | Type | Path | Approval |
|--------|------|------|----------|
| ValueAct DEFC14A | activist_long | `third-party-analyses/activist_reports/long/DEFC14A_20240411_acc0001051470_24_000120.htm` | context / pending |
| Elliott DEFA14A | activist_long | `third-party-analyses/activist_reports/long/DEFA14A_20240422_acc0001051470_24_000139.htm` | context / pending |
| Prior cross-check | Marvin | `CCI/research/cross_check_third_party_2026-07-10.md` | superseded |

## Agreements (facts)

| Topic | Marvin (filings) | External | Source |
|-------|------------------|----------|--------|
| Customer concentration | Top three carriers ~75% site rental revenue | Activists emphasize same risk | 424B5 supplement; activist letters |
| Fiber strategic review | Disclosed in 2024 offering risk factors | Activists push simplification | SEC filings |

## Divergences (normalization / stance)

| Topic | Marvin floor | External | Blend logic |
|-------|--------------|----------|-------------|
| Valuation level | Bounded automated DCF below price at base | Activists argue sum-of-the-parts higher on pure towers | Do not blend into base without approved SOTP model |
| Leverage path | Debt facts from 10-K | Activists urge faster paydown | Context for capital allocation only |

## Blended estimate (best judgment)

| Lens | Owner cash / value | Return / horizon | Stance hint |
|------|-------------------|------------------|-------------|
| Marvin floor | 64.50 USD/sh base component | ~minus 3% per year screening | watch |
| External (combined) | Not quantified in approved sources | — | governance catalyst |
| **Blended best estimate** | **Marvin floor** | **unchanged** | **watch** |

**Weights:** 100% primary Marvin floor for base IRR; 0% activist pending narratives.

**Returns statement (blended):** Base return remains the filing-anchored owner-earnings model; pending activist views do not enter base IRR.

## [HUMAN REVIEW]

- [ ] Promote any activist source to `third_party_sources.md` before IRR blend
- [ ] Re-run `scan_third_party_sources.py CCI --with-hk` on next evidence refresh

## [PROPOSED MEMORY]

- None beyond daily log CCI falsifier note.