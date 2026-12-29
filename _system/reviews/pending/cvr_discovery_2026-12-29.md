# CVR discovery — 2026-12-29

**UTC:** 2026-12-29T01:41:55Z  
**SEC ok:** True  
**SEC added:** 14  
**CSV/inbox / free-news added:** 14  
**Stubs created:** 14  
**Unhealthy streak:** False  

Context-tier candidates / stubs stay off the **CVRs** filter until `cvr_terms.json` has `stub=false` and `terms_complete=true` with max payout or milestones.

Free auto feeds: SEC EFTS, Google News RSS, SEC Atom (no API keys).

## Stub folders created

- `EWAV/` (+ skeleton terms / evidence / manifest)
- `SPEG/` (+ skeleton terms / evidence / manifest)
- `TWLV/` (+ skeleton terms / evidence / manifest)
- `AIR/` (+ skeleton terms / evidence / manifest)
- `INFQ/` (+ skeleton terms / evidence / manifest)
- `CABR/` (+ skeleton terms / evidence / manifest)
- `CNDT/` (+ skeleton terms / evidence / manifest)
- `NMAD/` (+ skeleton terms / evidence / manifest)
- `BLCO/` (+ skeleton terms / evidence / manifest)
- `CTRVP/` (+ skeleton terms / evidence / manifest)
- `OPHC/` (+ skeleton terms / evidence / manifest)
- `PAYX/` (+ skeleton terms / evidence / manifest)
- `RNGR/` (+ skeleton terms / evidence / manifest)
- `APCX/` (+ skeleton terms / evidence / manifest)

## New candidates

| Ticker | Source | Form | CIK | Hint |
|--------|--------|------|-----|------|
| `EWAV` | sec_full_text | 8-K | 0002100704 | https://www.sec.gov/Archives/edgar/data/2100704/000149315226057792/ |
| `SPEG` | sec_full_text | 8-K | 0002028735 | https://www.sec.gov/Archives/edgar/data/2028735/000121390026132810/ |
| `TWLV` | sec_full_text | 8-K | 0002052243 | https://www.sec.gov/Archives/edgar/data/2052243/000121390026132150/ |
| `AIR` | sec_full_text | 8-K | 0000001750 | https://www.sec.gov/Archives/edgar/data/1750/000110465926139912/ |
| `INFQ` | sec_full_text | 8-K | 0002007825 | https://www.sec.gov/Archives/edgar/data/2007825/000162828026081325/ |
| `CABR` | sec_full_text | 8-K | 0002020737 | https://www.sec.gov/Archives/edgar/data/2020737/000149315226057889/ |
| `CNDT` | sec_full_text | 8-K | 0001677703 | https://www.sec.gov/Archives/edgar/data/1677703/000167770326000166/ |
| `NMAD` | sec_full_text | 8-K | 0001335105 | https://www.sec.gov/Archives/edgar/data/1335105/000149315226057876/ |
| `BLCO` | sec_full_text | 8-K | 0001860742 | https://www.sec.gov/Archives/edgar/data/1860742/000119312526500303/ |
| `CTRVP` | sec_full_text | 8-K/A | 0001583771 | https://www.sec.gov/Archives/edgar/data/1583771/000149315226057914/ |
| `OPHC` | sec_full_text | 8-K | 0001288855 | https://www.sec.gov/Archives/edgar/data/1288855/000149315226057241/ |
| `PAYX` | sec_full_text | 8-K | 0000723531 | https://www.sec.gov/Archives/edgar/data/723531/000072353126000011/ |
| `RNGR` | sec_full_text | 8-K/A | 0001699039 | https://www.sec.gov/Archives/edgar/data/1699039/000162828026080857/ |
| `APCX` | sec_full_text | 8-K | 0001070050 | https://www.sec.gov/Archives/edgar/data/1070050/000168316826009673/ |

## Next actions

1. Confirm target vs acquirer (CIK resolve already preferred target).
2. Pull merger exhibit / CVR agreement into ticker `investor-documents/sec/`.
3. Complete `cvr_terms.json` (`stub=false`, `terms_complete=true`).
4. Nightly sync will sleeve + surface on dashboard.

