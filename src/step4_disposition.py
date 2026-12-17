"""Step 4 - Disposition the alerts (Level 1 rules -> Level 2 review -> QA peer review).

Level 1 (rule-based first review, using secondary identifiers the name score ignores)
  FP-DOB        list has a DOB and none is within 1 year of the customer's DOB
  FP-COUNTRY    list has no DOB, list countries known, customer nationality not among them,
                and the name is not a near-exact match (score < 97)
  ESC-POTENTIAL-MATCH     DOB (or, for entities, country) agrees -> Level 2
  ESC-INSUFFICIENT-INFO   nothing to clear it with -> Level 2
  Design rule: Level 1 may only CLEAR on a hard conflict. Anything uncertain escalates.

Level 2 (senior analyst) decisions are SIMULATED from the answer key, so this project can
measure the rules, not pretend to replace a human reviewer.

Workflow fields (dates, analysts, rationale, QA evidence) are also simulated for the
fourth quarter of 2026, with a few planted lapses, so step 6 has something to test.
"""
import random
from datetime import date, timedelta

import numpy as np
import pandas as pd

from common import AS_OF, LABELS, OUT

rng = random.Random(11)
Q4_START = date(2026, 10, 1)
AS_OF_D = date.fromisoformat(AS_OF)
SLA_BUSINESS_DAYS = 2


def years(s):
    return [int(y) for y in str(s).split("|") if y.strip().isdigit()]


def countries(*vals):
    out = set()
    for v in vals:
        out |= {x.strip() for x in str(v).split("|") if x.strip() and x != "nan"}
    return out


def level1(a):
    list_years = years(a["dob_years"])
    list_ctry = countries(a["list_nationality"], a["address_countries"])
    nat = a["nationality"] if isinstance(a["nationality"], str) else ""
    if a["customer_type"] == "individual" and list_years and isinstance(a["dob"], str) and a["dob"]:
        cy = int(a["dob"][:4])
        if all(abs(cy - y) > 1 for y in list_years):
            return ("FP-DOB", f"Customer DOB {a['dob']} vs list DOB {a['dob_years'].replace('|', '/')}: "
                              f"no year within +/-1. Cleared as false positive.")
        return ("ESC-POTENTIAL-MATCH", f"Name score {a['score']} and DOB year agrees with list "
                                       f"({a['dob_years'].replace('|', '/')}). Escalated to Level 2.")
    if list_ctry and nat and nat not in list_ctry and a["score"] < 97:
        return ("FP-COUNTRY", f"No DOB on list; customer nationality {nat} not in list countries "
                              f"({', '.join(sorted(list_ctry))}). Cleared as false positive.")
    if list_ctry and nat in list_ctry:
        return ("ESC-POTENTIAL-MATCH", f"Name score {a['score']}; country {nat} agrees with list. Escalated.")
    return ("ESC-INSUFFICIENT-INFO", "List entry has no DOB/country to compare. Escalated to Level 2.")


def add_bdays(d, n):
    return np.busday_offset(np.datetime64(d), n, roll="forward").astype(object)


def main():
    al = pd.read_csv(OUT / "alerts.csv", dtype={"ent_num": str, "dob_years": str})
    truth = pd.read_csv(LABELS / "planted_matches.csv", dtype=str)
    truth = truth[truth["is_true_match"] == "True"]
    true_pairs = set(zip(truth["customer_id"], truth["sdn_ent_num"]))
    al["is_true_match"] = [(c, e) in true_pairs for c, e in zip(al["customer_id"], al["ent_num"])]

    l1 = al.apply(level1, axis=1, result_type="expand")
    al["l1_reason_code"], al["l1_rationale"] = l1[0], l1[1]
    al["l1_decision"] = np.where(al["l1_reason_code"].str.startswith("FP"), "Cleared", "Escalated")
    al["l2_required"] = al["l1_decision"].eq("Escalated")
    al["l2_decision"] = np.where(~al["l2_required"], "",
                                 np.where(al["is_true_match"], "TM-CONFIRMED", "FP-L2-REVIEWED"))
    al["final_status"] = np.where(al["l2_decision"].eq("TM-CONFIRMED"), "True match - block & report",
                                  "False positive - closed")

    # ---- simulated workflow for Q4 2026 (for control testing in step 6) ----
    n = len(al)
    created = [Q4_START + timedelta(days=rng.randrange((AS_OF_D - Q4_START).days - 5)) for _ in range(n)]
    created = [add_bdays(d, 0) for d in created]
    l1_days = [rng.choice([0, 0, 1, 1, 1, 2]) for _ in range(n)]
    late = set(rng.sample(range(n), int(0.04 * n)))                 # planted SLA breaches
    no_rationale = set(rng.sample(range(n), int(0.02 * n)))         # planted documentation gaps
    for i in late:
        l1_days[i] = rng.choice([3, 4, 6])
    al["created_date"] = [d.isoformat() for d in created]
    al["l1_analyst"] = [f"L1-{rng.randint(1, 8):02d}" for _ in range(n)]
    al["l1_completed_date"] = [add_bdays(d, k).isoformat() for d, k in zip(created, l1_days)]
    al.loc[list(no_rationale), "l1_rationale"] = ""
    al["l2_reviewer"] = np.where(al["l2_required"], [f"L2-{rng.randint(1, 3):02d}" for _ in range(n)], "")
    al["l2_completed_date"] = [add_bdays(date.fromisoformat(c), rng.randint(1, 3)).isoformat() if r else ""
                               for c, r in zip(al["l1_completed_date"], al["l2_required"])]

    # QA peer review: 10% of Level-1 clearances re-reviewed by a second analyst
    cleared = al.index[al["l1_decision"] == "Cleared"].tolist()
    qa_idx = rng.sample(cleared, max(1, round(0.10 * len(cleared))))
    al["qa_sampled"] = al.index.isin(qa_idx)
    al["qa_reviewer"] = np.where(al["qa_sampled"], "QA-01", "")
    al["qa_result"] = ""
    for i in qa_idx:
        issues = []
        if al.at[i, "is_true_match"]:
            issues.append("true match cleared at L1")
        if not al.at[i, "l1_rationale"]:
            issues.append("rationale missing")
        al.at[i, "qa_result"] = "; ".join(issues) if issues else "Agree"

    al.to_csv(OUT / "dispositions.csv", index=False)

    # ---- metrics ----
    tm = al[al["is_true_match"]]
    qa = al[al["qa_sampled"]]
    m = {
        "alerts": n,
        "cleared_at_L1": int((al["l1_decision"] == "Cleared").sum()),
        "cleared_at_L1_pct": round((al["l1_decision"] == "Cleared").mean(), 3),
        "  by FP-DOB": int((al["l1_reason_code"] == "FP-DOB").sum()),
        "  by FP-COUNTRY": int((al["l1_reason_code"] == "FP-COUNTRY").sum()),
        "escalated_to_L2": int(al["l2_required"].sum()),
        "true_match_alerts": len(tm),
        "true_matches_wrongly_cleared_at_L1": int((tm["l1_decision"] == "Cleared").sum()),
        "true_matches_confirmed_at_L2": int((tm["l2_decision"] == "TM-CONFIRMED").sum()),
        "qa_sample_size": len(qa),
        "qa_exceptions": int((qa["qa_result"] != "Agree").sum()),
    }
    pd.Series(m).to_csv(OUT / "disposition_summary.csv", header=["value"])
    print(pd.Series(m).to_string())
    print(al.groupby(["l1_reason_code", "is_true_match"]).size().to_string())


if __name__ == "__main__":
    main()
