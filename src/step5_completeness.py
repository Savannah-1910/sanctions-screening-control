"""Step 5 - Screening completeness reconciliation: customer master vs screening log.

A screening engine that works perfectly is still a failed control if some customers never
reach it. Five checks, written in SQL (DuckDB) the way they would run against two tables:

  C1  active customer missing from today's rescreen run            High
  C2  today's run used a list version other than the latest         High
  C3  onboarding screen dated after the account was opened         Medium
  C4  log record with no matching customer (orphan)                 Low
  C5  current name differs from the name that was last screened     High
"""
import duckdb
import pandas as pd

from common import AS_OF, LABELS, OUT, SYN

CHECKS = {
    "C1 not screened in latest run": ("High", f"""
        SELECT c.customer_id, c.full_name AS detail
        FROM customers c
        LEFT JOIN log l ON l.customer_id = c.customer_id
             AND l.screen_type = 'daily rescreen' AND l.screen_date = '{AS_OF}'
        WHERE c.status = 'active' AND l.customer_id IS NULL"""),
    "C2 stale list version": ("High", """
        SELECT l.customer_id, 'used ' || l.list_version || ', latest ' || v.latest AS detail
        FROM log l, (SELECT max(list_version) AS latest FROM watchlist) v
        WHERE l.screen_type = 'daily rescreen' AND l.list_version <> v.latest"""),
    "C3 screened after account opening": ("Medium", """
        SELECT c.customer_id,
               'opened ' || c.account_open_date || ', first screened ' || l.screen_date AS detail
        FROM customers c JOIN log l ON l.customer_id = c.customer_id AND l.screen_type = 'onboarding'
        WHERE l.screen_date > c.account_open_date"""),
    "C4 orphan log record": ("Low", """
        SELECT l.customer_id, l.screened_name AS detail
        FROM log l LEFT JOIN customers c ON c.customer_id = l.customer_id
        WHERE c.customer_id IS NULL"""),
    "C5 renamed, not rescreened": ("High", f"""
        SELECT c.customer_id, 'screened as ' || l.screened_name || ', now ' || c.full_name AS detail
        FROM customers c JOIN log l ON l.customer_id = c.customer_id
             AND l.screen_type = 'daily rescreen' AND l.screen_date = '{AS_OF}'
        WHERE c.status = 'active' AND l.screened_name <> c.full_name"""),
}
PLANTED_NAME = {"C1": "not_screened_in_latest_run", "C2": "stale_list_version",
                "C3": "screened_after_account_opening", "C4": "orphan_log_record",
                "C5": "renamed_not_rescreened"}


def main():
    con = duckdb.connect()
    con.register("customers", pd.read_csv(SYN / "customers.csv", dtype=str).fillna(""))
    con.register("log", pd.read_csv(SYN / "screening_log.csv", dtype=str).fillna(""))
    con.register("watchlist", pd.read_csv(SYN / "watchlist.csv", dtype=str, usecols=["list_version"]))
    planted = pd.read_csv(LABELS / "planted_completeness_defects.csv", dtype=str)

    found, summary = [], []
    for check, (sev, sql) in CHECKS.items():
        r = con.execute(sql).df().assign(check=check, severity=sev)
        found.append(r)
        p = set(planted.loc[planted["defect"] == PLANTED_NAME[check[:2]], "customer_id"])
        summary.append(dict(check=check, severity=sev, exceptions=len(r), planted=len(p),
                            planted_found=len(p & set(r["customer_id"]))))
    ex = pd.concat(found)[["check", "severity", "customer_id", "detail"]]
    ex.to_csv(OUT / "completeness_exceptions.csv", index=False)
    s = pd.DataFrame(summary)
    s.to_csv(OUT / "completeness_summary.csv", index=False)
    print(s.to_string(index=False))


if __name__ == "__main__":
    main()
