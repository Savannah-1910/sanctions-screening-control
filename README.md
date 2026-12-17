# Sanctions Screening Control: Build, Reconcile & Test

An end-to-end OFAC name-screening control on a **synthetic** 10,000-customer bank book: build the screening
engine, disposition the alerts, reconcile screening completeness, then test the control the way an
independent testing / second-line team would. A KYC periodic-review tracker is included.

> All customers, accounts and workflow records are synthetic. The only real data is the public OFAC SDN list.
> True matches were deliberately planted so the control can be measured against a known answer key.

**[Control testing memo](docs/control_testing_memo.md)**: the one-page write-up of results.

![threshold trade-off](output/chart_threshold_tradeoff.png)

## Results (OFAC SDN list of 2026-12-16)

| | |
|---|---|
| Watchlist | 17,711 SDN parties -> 36,368 screenable names (18,661 aliases) |
| Customers screened | 9,418 active (of 10,000 synthetic) |
| Planted true matches | 85: exact, transliteration, dropped / reordered names, typos, aliases, Chinese romanization variants, entities with changed legal suffix |
| Threshold | **93**: highest threshold with 100% recall (95) minus a 2-point safety margin |
| Alerts | 1,485 on 589 customers |
| Without variant handling | recall 91.8% at the same threshold; never above 94.1% at any threshold |
| Level 1 auto-clear | 89.8% of alerts cleared on DOB / country conflicts; **0** true matches wrongly cleared |
| Completeness reconciliation | 35 exceptions across 5 checks; all planted defects found, no false exceptions |
| Control test | 25-item sample clean; population analytics found 59 late dispositions (4.0%) and 29 missing rationales (2.0%) -> *effective with exceptions*, issue raised |
| KYC | 25 overdue reviews, 4 PEPs without EDD, 8 entities missing beneficial-ownership certs, 240 W-8s expiring 31 Dec 2026 |

## Pipeline

| Step | Script | What it does | Output |
|---|---|---|---|
| 1 | `step1_load_sanctions.py` | Parse OFAC `sdn/alt/add.csv` (no header, `-0-` nulls); extract DOB years and nationality from remarks; one row per primary name or alias | `data/synthetic/watchlist.csv` |
| 2 | `step2_make_customers.py` | Synthetic customer master + screening log; plants true matches, near misses, completeness defects and KYC issues, each with an answer key | `data/synthetic/*`, `data/labels/*` |
| 3 | `step3_screen.py` | Normalize -> canonicalize spelling families -> rapidfuzz candidate generation -> name score; threshold sweep with and without variant handling | `output/alerts.csv`, `threshold_sweep.csv` |
| 4 | `step4_disposition.py` | Level 1 rules (clear only on a hard DOB / country conflict), Level 2, 10% QA; simulated Q4 workflow | `output/dispositions.csv` |
| 5 | `step5_completeness.py` | SQL (DuckDB) reconciliation of customer master vs screening log, 5 checks | `output/completeness_exceptions.csv` |
| 6 | `step6_control_test.py` | Test of design; test of operating effectiveness (stratified 25-item sample, 5 attributes) + population analytics | `output/tod.csv`, `toe_workpaper.csv` |
| 7 | `step7_kyc_refresh.py` | Review due dates by risk rating, PEP/EDD, beneficial ownership, W-8 expiry | `output/kyc_tracker.csv`, `kyc_exceptions.csv` |
| 8 | `step8_report.py` | Charts and the testing memo | `output/chart_*.png`, `docs/` |

```bash
pip install -r requirements.txt
python run_all.py          # about 2 minutes; step 3 does the heavy matching
python -m pytest tests     # matching rules + answer-key checks
```

## Design decisions

- **Recall first, then alert volume.** Missing a sanctioned party is a regulatory failure; a false alert costs
  analyst time. So the threshold is the highest one that still catches every planted match, then lowered
  2 points because the planted set is small. This is the opposite trade-off to a credit approval cutoff,
  where both error types have comparable dollar costs.
- **Variant families, not just fuzzy scores.** `MOHAMMED / MUHAMMAD`, `HUSSEIN / HOSSEIN`, `ZHANG / CHANG`,
  `WANG / WONG`, and split pinyin given names (`HONG YI` vs `HONGYI`) are mapped to one canonical form before
  scoring. Fuzzy scoring alone leaves some of these below any workable threshold.
- **Name score alerts; identifiers clear.** The alert decision uses the name only. DOB and nationality are used
  afterwards, at Level 1, and only to *clear* on a hard conflict. Anything uncertain escalates.
- **A perfect engine is still a failed control if customers never reach it.** Hence the separate completeness
  reconciliation (missed customers, stale list, screening after account opening, orphans, renames).
- **Sample, then analytics.** The 25-item sample was clean, but the same attributes run across the whole
  population found a 4% SLA breach rate. The memo concludes on both.

## Limitations

- Synthetic customers; workflow dates, analysts and Level 2 outcomes are simulated.
- The threshold is tuned and evaluated on the same planted set.
- Not covered: OFAC 50% rule (needs ownership data), non-SDN lists, PEP list screening, transaction / payment screening.
- KYC cycles (1 / 2 / 3 years by risk rating) are an illustrative policy, not a regulatory requirement.
