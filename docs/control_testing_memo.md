# Control Testing Memo - SANC-01 OFAC Name Screening

**Period tested:** 1 Oct - 2026-12-16 &nbsp;|&nbsp; **List version:** OFAC SDN 2026-12-16 &nbsp;|&nbsp; **Data:** synthetic (portfolio exercise)

**Control:** Active customers are screened daily against the OFAC SDN list (primary names and aliases).
Level 1 dispositions alerts within 2 business days and may clear only on a hard DOB or country conflict;
all other alerts go to Level 2 within 3 business days; confirmed matches are blocked and reported.
10% of Level 1 clearances are QA-reviewed.

## Overall conclusion
**Effective with exceptions.** The control is designed to address sanctions-screening risk, with one
scoping gap (ownership / 50% rule). Screening caught all 85 planted true matches and Level 1
cleared none of them. The 25-item sample was clean, but full-population analytics found
59 late Level 1 dispositions (4.0%) and 29 without a documented
rationale (2.0%).

## 1. Screening effectiveness
- 9,418 active customers screened; 1,485 alerts on 589 customers at threshold **93**.
- Threshold rule: highest threshold with 100% recall on planted matches (95) minus a 2-point margin.
- Without transliteration handling, recall at the same threshold is 91.8%
  (7 true matches missed) and never exceeds 94.1% at any threshold.
- Level 1 rules cleared 1,334 alerts (89.8%); 151 escalated;
  true matches wrongly cleared: **0**.

## 2. Test of design
| Design element | Result |
|---|---|
| List coverage | Met |
| List currency | Met |
| Population completeness | Met |
| Threshold | Met |
| Spelling variants | Met |
| Clearance discipline | Met |
| Ownership (50% rule) | Gap - see limitations |

## 3. Test of operating effectiveness
- Stratified sample: 20 Level 1 clearances + 5 escalations; attributes: timeliness, rationale, re-performed decision,
  Level 2 evidence, block & report for true matches.
- Sample exceptions: **0**.
- Population analytics (all 1,485 alerts): late Level 1 59, missing rationale 29.
  Late items are spread across analysts (L1-01: 10, L1-02: 8, L1-03: 9, L1-04: 7, L1-05: 9, L1-06: 3, L1-07: 7, L1-08: 6), which points to a
  capacity or queue-management cause rather than one individual.

## 4. Completeness reconciliation (customer master vs screening log)
| Check | Severity | Exceptions |
|---|---|---|
| C1 not screened in latest run | High | 12 |
| C2 stale list version | High | 6 |
| C3 screened after account opening | Medium | 8 |
| C4 orphan log record | Low | 4 |
| C5 renamed, not rescreened | High | 5 |

## 5. KYC periodic review
| Issue | Customers |
|---|---|
| Periodic review overdue | 25 |
| PEP without EDD | 4 |
| Beneficial ownership cert missing | 8 |
| Tax form expiring | 240 |

Note: W-8 forms signed in 2023 all expire on 31 Dec 2026, so tax-form expiries cluster at year-end.

## Issue raised
| | |
|---|---|
| **Condition** | 59 of 1,485 Q4 alerts (4.0%) were dispositioned after the 2-business-day SLA; 29 closures have no rationale. |
| **Criteria** | SANC-01 procedure: Level 1 disposition within 2 business days, rationale required for every closure. |
| **Cause** | Late items spread across all analysts: likely queue volume, not individual performance. Rationale field appears not to be mandatory (to confirm with the process owner). |
| **Effect** | Delayed review of a potential sanctions match; undocumented closures cannot be evidenced to examiners. |
| **Recommendation** | Daily SLA aging report to the team lead; make rationale a required field; QA sample to also test timeliness. |

## Limitations
Synthetic customers and simulated workflow data; Level 2 decisions simulated from the answer key; no ownership
(50% rule) or transaction / payment screening; threshold tuned on the same planted set it is measured on.
