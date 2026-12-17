"""Step 7 - KYC periodic-review tracker.

Rules (illustrative bank policy, not regulation):
  review cycle by risk rating     High 1 year, Medium 2 years, Low 3 years
  PEP                             always High risk and must have EDD completed
  legal entities                  beneficial-ownership certification on file
  W-8BEN / W-8BEN-E               valid until 31 Dec of the third calendar year after signing
                                  (W-9 has no expiry)
Buckets: overdue, due in 0-30 / 31-60 / 61-90 days.
"""
from datetime import date, timedelta

import pandas as pd

from common import AS_OF, LABELS, OUT, SYN

CYCLE_YEARS = {"High": 1, "Medium": 2, "Low": 3}


def add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + n, day=28)


def main():
    as_of = date.fromisoformat(AS_OF)
    c = pd.read_csv(SYN / "customers.csv", dtype=str).fillna("")
    c = c[c["status"] == "active"].copy()
    last = c["last_kyc_review_date"].map(date.fromisoformat)
    c["next_review_due"] = [add_years(d, CYCLE_YEARS[r]) for d, r in zip(last, c["risk_rating"])]
    days = c["next_review_due"].map(lambda d: (d - as_of).days)
    c["review_bucket"] = pd.cut(days, [-10**6, -1, 30, 60, 90, 10**6],
                                labels=["Overdue", "Due 0-30d", "Due 31-60d", "Due 61-90d", "Not due"])
    c["days_overdue"] = (-days).clip(lower=0)

    w8 = c["tax_form"].str.startswith("W-8")
    signed = c["tax_form_signed_date"].map(date.fromisoformat)
    c["tax_form_expiry"] = [date(s.year + 3, 12, 31) if is_w8 else None for s, is_w8 in zip(signed, w8)]

    issues = []
    for _, r in c.iterrows():
        if r["review_bucket"] == "Overdue":
            issues.append((r["customer_id"], "Periodic review overdue", "High" if r["risk_rating"] == "High" else "Medium",
                           f"{r['risk_rating']} risk, due {r['next_review_due']}, {r['days_overdue']} days overdue"))
        if r["pep_flag"] == "True" and r["edd_completed"] != "True":
            issues.append((r["customer_id"], "PEP without EDD", "High", "PEP flagged, no enhanced due diligence on file"))
        if r["customer_type"] == "entity" and r["bo_cert_on_file"] == "False":
            issues.append((r["customer_id"], "Beneficial ownership cert missing", "High", "Legal entity, no BO certification"))
        if r["tax_form_expiry"] is not None and r["tax_form_expiry"] <= as_of + timedelta(days=90):
            state = "expired" if r["tax_form_expiry"] < as_of else "expires"
            issues.append((r["customer_id"], "Tax form expiring", "Medium",
                           f"{r['tax_form']} signed {r['tax_form_signed_date']} {state} {r['tax_form_expiry']}"))
    ex = pd.DataFrame(issues, columns=["customer_id", "issue", "severity", "detail"])
    ex.to_csv(OUT / "kyc_exceptions.csv", index=False)
    c[["customer_id", "customer_type", "risk_rating", "pep_flag", "last_kyc_review_date", "next_review_due",
       "review_bucket", "days_overdue", "tax_form", "tax_form_expiry"]].to_csv(OUT / "kyc_tracker.csv", index=False)

    planted = pd.read_csv(LABELS / "planted_kyc_issues.csv", dtype=str)
    pmap = {"overdue_review": "Periodic review overdue", "pep_without_edd": "PEP without EDD",
            "missing_bo_cert": "Beneficial ownership cert missing", "w8_expiring": "Tax form expiring"}
    rows = []
    for k, v in pmap.items():
        p = set(planted.loc[planted["issue"] == k, "customer_id"])
        f = set(ex.loc[ex["issue"] == v, "customer_id"])
        rows.append(dict(issue=v, found=len(f), planted=len(p), planted_found=len(p & f)))
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "kyc_summary.csv", index=False)
    print(s.to_string(index=False))
    print(c["review_bucket"].value_counts().reindex(["Overdue", "Due 0-30d", "Due 31-60d", "Due 61-90d", "Not due"]).to_string())


if __name__ == "__main__":
    main()
