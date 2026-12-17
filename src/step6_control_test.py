"""Step 6 - Test the control the way an independent testing team would.

Control  SANC-01  Daily OFAC SDN name screening of active customers. Alerts are dispositioned
         by Level 1 within 2 business days; anything not clearable on a hard conflict goes to
         Level 2 (within 3 business days); confirmed matches are blocked and reported.
         10% of Level 1 clearances are QA-reviewed.

Test of design (TOD)          does the control, as designed, address the risk?
Test of operating             did it run as designed in Q4 2026? Stratified sample of 25 alerts
effectiveness (TOE)           (20 cleared at L1 + 5 escalated), five attributes per item,
                              then full-population analytics to size any exception found.
"""
import numpy as np
import pandas as pd

from common import OUT, SYN

SEED = 2026
SAMPLE_CLEARED, SAMPLE_ESCALATED = 20, 5


def bdays(a, b):
    return int(np.busday_count(np.datetime64(a), np.datetime64(b)))


def attributes(r):
    """Return attribute -> 'Pass' / 'Fail' / 'N/A' for one sampled alert."""
    res = {}
    res["A L1 within 2 business days"] = "Pass" if bdays(r["created_date"], r["l1_completed_date"]) <= 2 else "Fail"
    res["B rationale documented"] = "Pass" if isinstance(r["l1_rationale"], str) and r["l1_rationale"].strip() else "Fail"
    # C: re-perform the Level 1 decision. A clearance is only correct if the item is not a true match.
    if r["l1_decision"] == "Cleared":
        res["C L1 decision appropriate (re-performed)"] = "Fail" if r["is_true_match"] else "Pass"
    else:
        res["C L1 decision appropriate (re-performed)"] = "Pass"
    if r["l2_required"]:
        ok = isinstance(r["l2_reviewer"], str) and r["l2_reviewer"] and \
             bdays(r["l1_completed_date"], r["l2_completed_date"]) <= 3
        res["D L2 review evidenced on time"] = "Pass" if ok else "Fail"
    else:
        res["D L2 review evidenced on time"] = "N/A"
    if r["is_true_match"]:
        res["E true match blocked & reported"] = "Pass" if r["final_status"].startswith("True match") else "Fail"
    else:
        res["E true match blocked & reported"] = "N/A"
    return pd.Series(res)


def main():
    d = pd.read_csv(OUT / "dispositions.csv")
    d["l2_required"] = d["l2_required"].astype(bool)
    d["is_true_match"] = d["is_true_match"].astype(bool)
    wl = pd.read_csv(SYN / "watchlist.csv", dtype=str)
    sweep = pd.read_csv(OUT / "threshold_sweep.csv")
    comp = pd.read_csv(OUT / "completeness_summary.csv")
    summ = pd.read_csv(OUT / "screening_summary.csv", index_col=0)["value"]

    # ---------------- test of design ----------------
    tod = pd.DataFrame([
        ("List coverage", "Screening includes aliases, not only primary names",
         f"{(wl['name_type'] != 'primary').sum():,} alias names screened", "Met"),
        ("List currency", "Daily run uses the latest list version and this is checked",
         "Completeness check C2 compares each run's list version to the latest", "Met"),
        ("Population completeness", "Every active customer reaches the engine every day",
         "Reconciliation checks C1, C4, C5 run daily against the customer master", "Met"),
        ("Threshold", "Threshold is set on evidence and documented",
         f"Sweep 75-100 on planted matches; {int(summ['chosen_threshold'])} = highest full-recall "
         f"threshold ({int(summ['threshold_max_full_recall'])}) minus 2-pt margin", "Met"),
        ("Spelling variants", "Transliteration / romanization variants are matched",
         f"Without variant handling recall never exceeds {summ['baseline_best_recall_any_threshold']:.0%}", "Met"),
        ("Clearance discipline", "L1 can clear only on a hard DOB or country conflict",
         "Rule design: uncertain items escalate to L2", "Met"),
        ("Ownership (50% rule)", "Entities owned 50%+ by SDNs are identified",
         "Not addressed: no ownership data in scope", "Gap - see limitations"),
    ], columns=["design_element", "expectation", "evidence", "result"])
    tod.to_csv(OUT / "tod.csv", index=False)

    # ---------------- test of operating effectiveness ----------------
    cleared = d[d["l1_decision"] == "Cleared"].sample(SAMPLE_CLEARED, random_state=SEED)
    escal = d[d["l1_decision"] == "Escalated"].sample(SAMPLE_ESCALATED, random_state=SEED)
    sample = pd.concat([cleared, escal])
    attrs = sample.apply(attributes, axis=1)
    wp = pd.concat([sample[["alert_id", "customer_id", "created_date", "l1_analyst", "l1_decision",
                            "l1_reason_code", "l1_completed_date", "l2_reviewer", "l2_completed_date"]], attrs], axis=1)
    wp["exception"] = (attrs == "Fail").any(axis=1)
    wp.to_csv(OUT / "toe_workpaper.csv", index=False)

    n_exc = int(wp["exception"].sum())
    conclusion = ("Effective" if n_exc == 0 else
                  "Effective with exceptions - expand testing / analytics" if n_exc == 1 else
                  "Not effective - deficiency raised")

    # full-population analytics to size what the sample found
    pop = d.copy()
    pop["late"] = [bdays(a, b) > 2 for a, b in zip(pop["created_date"], pop["l1_completed_date"])]
    pop["no_rationale"] = pop["l1_rationale"].isna() | (pop["l1_rationale"].astype(str).str.strip() == "")
    analytics = dict(population=len(pop), late_L1=int(pop["late"].sum()), late_L1_pct=round(pop["late"].mean(), 3),
                     missing_rationale=int(pop["no_rationale"].sum()),
                     missing_rationale_pct=round(pop["no_rationale"].mean(), 3),
                     late_by_analyst=pop[pop["late"]].groupby("l1_analyst").size().to_dict())

    if n_exc == 0 and (analytics["late_L1"] or analytics["missing_rationale"]):
        conclusion = ("Effective with exceptions - sample clean, but population analytics found "
                      f"{analytics['late_L1']} late L1 dispositions and {analytics['missing_rationale']} "
                      "without rationale; issue raised")
    res = dict(sample_size=len(wp), exceptions=n_exc, conclusion=conclusion,
               failed_attributes=(attrs == "Fail").sum()[lambda s: s > 0].to_dict(), **analytics)
    pd.Series(res).to_csv(OUT / "toe_summary.csv", header=["value"])
    print(tod[["design_element", "result"]].to_string(index=False))
    print(pd.Series(res).to_string())


if __name__ == "__main__":
    main()
