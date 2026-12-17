"""Step 8 - Charts and the one-page control testing memo, built from the outputs of steps 3-7."""
import ast

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from common import AS_OF, MEMO, OUT, SYN

BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False})


def style(ax):
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_threshold(sw, chosen):
    base = sw[sw["matching"].str.startswith("baseline")]
    best = sw[sw["matching"].str.startswith("with")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, col, title in [(axes[0], "alerts", "Alerts generated"), (axes[1], "recall", "Recall on planted true matches")]:
        style(ax)
        for d, color, name in [(best, BLUE, "With transliteration handling"), (base, ORANGE, "Baseline")]:
            ax.plot(d["threshold"], d[col], color=color, linewidth=2)
            if col == "recall":   # label at the right end, where the lines are far apart
                ax.annotate(name, (d["threshold"].iloc[-1], d[col].iloc[-1]), xytext=(4, 0),
                            textcoords="offset points", color=INK, fontsize=9, va="center")
            else:                 # label at the left end, where they are far apart
                below = name == "Baseline"
                ax.annotate(name, (d["threshold"].iloc[0], d[col].iloc[0]), xytext=(8, -6 if below else 2),
                            textcoords="offset points", color=INK, fontsize=9, va="top" if below else "bottom")
        ax.axvline(chosen, color=INK2, linestyle="--", linewidth=1)
        ax.set_title(title, loc="left", color=INK, fontsize=11)
        ax.set_xlabel("Match threshold")
        ax.set_xticks(range(75, 101, 5))
        ax.set_xlim(75, 108 if col == "recall" else 100.5)
    axes[0].yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    axes[0].text(chosen - 0.5, axes[0].get_ylim()[1] * 0.92, f"chosen {chosen}", ha="right", color=INK2, fontsize=9)
    axes[1].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    fig.suptitle("Raising the threshold cuts alerts, until it starts missing real matches", x=0.01, ha="left",
                 color=INK, fontsize=12, fontweight="bold")
    fig.text(0.01, 0.005, "Synthetic customer data; 85 planted true matches.", color=INK2, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(OUT / "chart_threshold_tradeoff.png", dpi=160)
    plt.close(fig)


def chart_outcomes(d):
    cats = [("Cleared at L1: DOB conflict", (d["l1_reason_code"] == "FP-DOB").sum()),
            ("Cleared at L1: country conflict", (d["l1_reason_code"] == "FP-COUNTRY").sum()),
            ("Escalated, cleared at L2", (d["l2_decision"] == "FP-L2-REVIEWED").sum()),
            ("Escalated, confirmed true match", (d["l2_decision"] == "TM-CONFIRMED").sum())]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    labels, vals = zip(*cats)
    y = range(len(cats))[::-1]
    ax.barh(list(y), vals, color=BLUE, height=0.6)
    ax.set_yticks(list(y), labels)
    for yi, v in zip(y, vals):
        ax.text(v + max(vals) * 0.01, yi, f"{v:,}", va="center", color=INK, fontsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title(f"Where {len(d):,} alerts ended up", loc="left", color=INK, fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "chart_alert_outcomes.png", dpi=160)
    plt.close(fig)


def chart_kyc(tr):
    order = ["Overdue", "Due 0-30d", "Due 31-60d", "Due 61-90d"]
    v = tr["review_bucket"].value_counts().reindex(order).fillna(0)
    fig, ax = plt.subplots(figsize=(7, 3.2))
    style(ax)
    ax.bar(order, v.values, color=BLUE, width=0.6)
    for i, x in enumerate(v.values):
        ax.text(i, x + v.max() * 0.02, f"{int(x):,}", ha="center", color=INK, fontsize=9)
    ax.set_title("KYC periodic reviews: overdue and coming due", loc="left", color=INK, fontsize=12, fontweight="bold")
    ax.set_ylabel("Customers")
    fig.tight_layout()
    fig.savefig(OUT / "chart_kyc_review_aging.png", dpi=160)
    plt.close(fig)


def main():
    sw = pd.read_csv(OUT / "threshold_sweep.csv")
    ss = pd.read_csv(OUT / "screening_summary.csv", index_col=0)["value"]
    ds = pd.read_csv(OUT / "disposition_summary.csv", index_col=0)["value"]
    d = pd.read_csv(OUT / "dispositions.csv")
    comp = pd.read_csv(OUT / "completeness_summary.csv")
    tod = pd.read_csv(OUT / "tod.csv")
    toe = pd.read_csv(OUT / "toe_summary.csv", index_col=0)["value"].to_dict()
    for k in ("population", "late_L1", "missing_rationale", "exceptions", "sample_size"):
        toe[k] = int(toe[k])
    kyc = pd.read_csv(OUT / "kyc_summary.csv")
    tr = pd.read_csv(OUT / "kyc_tracker.csv")
    wlv = pd.read_csv(SYN / "watchlist.csv", usecols=["list_version"])["list_version"].iloc[0]
    chosen = int(ss["chosen_threshold"])

    chart_threshold(sw, chosen)
    chart_outcomes(d)
    chart_kyc(tr)

    late_by = ast.literal_eval(toe["late_by_analyst"])
    comp_rows = "\n".join(f"| {r.check} | {r.severity} | {r.exceptions} |" for r in comp.itertuples())
    tod_rows = "\n".join(f"| {r.design_element} | {r.result} |" for r in tod.itertuples())
    kyc_rows = "\n".join(f"| {r.issue} | {r.found} |" for r in kyc.itertuples())
    pct = lambda x: f"{float(x):.1%}"

    memo = f"""# Control Testing Memo - SANC-01 OFAC Name Screening

**Period tested:** 1 Oct - {AS_OF} &nbsp;|&nbsp; **List version:** OFAC SDN {wlv} &nbsp;|&nbsp; **Data:** synthetic (portfolio exercise)

**Control:** Active customers are screened daily against the OFAC SDN list (primary names and aliases).
Level 1 dispositions alerts within 2 business days and may clear only on a hard DOB or country conflict;
all other alerts go to Level 2 within 3 business days; confirmed matches are blocked and reported.
10% of Level 1 clearances are QA-reviewed.

## Overall conclusion
**{toe['conclusion'].split(' - ')[0]}.** The control is designed to address sanctions-screening risk, with one
scoping gap (ownership / 50% rule). Screening caught all {int(ss['planted_true_matches'])} planted true matches and Level 1
cleared none of them. The 25-item sample was clean, but full-population analytics found
{toe['late_L1']} late Level 1 dispositions ({pct(toe['late_L1_pct'])}) and {toe['missing_rationale']} without a documented
rationale ({pct(toe['missing_rationale_pct'])}).

## 1. Screening effectiveness
- {int(ss['active_customers']):,} active customers screened; {int(ss['alerts']):,} alerts on {int(ss['customers_alerted']):,} customers at threshold **{chosen}**.
- Threshold rule: highest threshold with 100% recall on planted matches ({int(ss['threshold_max_full_recall'])}) minus a 2-point margin.
- Without transliteration handling, recall at the same threshold is {pct(ss['baseline_recall_at_chosen'])}
  ({int(ss['baseline_true_matches_missed_at_chosen'])} true matches missed) and never exceeds {pct(ss['baseline_best_recall_any_threshold'])} at any threshold.
- Level 1 rules cleared {int(ds['cleared_at_L1']):,} alerts ({pct(ds['cleared_at_L1_pct'])}); {int(ds['escalated_to_L2'])} escalated;
  true matches wrongly cleared: **{int(ds['true_matches_wrongly_cleared_at_L1'])}**.

## 2. Test of design
| Design element | Result |
|---|---|
{tod_rows}

## 3. Test of operating effectiveness
- Stratified sample: 20 Level 1 clearances + 5 escalations; attributes: timeliness, rationale, re-performed decision,
  Level 2 evidence, block & report for true matches.
- Sample exceptions: **{toe['exceptions']}**.
- Population analytics (all {toe['population']:,} alerts): late Level 1 {toe['late_L1']}, missing rationale {toe['missing_rationale']}.
  Late items are spread across analysts ({', '.join(f'{k}: {v}' for k, v in sorted(late_by.items()))}), which points to a
  capacity or queue-management cause rather than one individual.

## 4. Completeness reconciliation (customer master vs screening log)
| Check | Severity | Exceptions |
|---|---|---|
{comp_rows}

## 5. KYC periodic review
| Issue | Customers |
|---|---|
{kyc_rows}

Note: W-8 forms signed in 2023 all expire on 31 Dec 2026, so tax-form expiries cluster at year-end.

## Issue raised
| | |
|---|---|
| **Condition** | {toe['late_L1']} of {toe['population']:,} Q4 alerts ({pct(toe['late_L1_pct'])}) were dispositioned after the 2-business-day SLA; {toe['missing_rationale']} closures have no rationale. |
| **Criteria** | SANC-01 procedure: Level 1 disposition within 2 business days, rationale required for every closure. |
| **Cause** | Late items spread across all analysts: likely queue volume, not individual performance. Rationale field appears not to be mandatory (to confirm with the process owner). |
| **Effect** | Delayed review of a potential sanctions match; undocumented closures cannot be evidenced to examiners. |
| **Recommendation** | Daily SLA aging report to the team lead; make rationale a required field; QA sample to also test timeliness. |

## Limitations
Synthetic customers and simulated workflow data; Level 2 decisions simulated from the answer key; no ownership
(50% rule) or transaction / payment screening; threshold tuned on the same planted set it is measured on.
"""
    (MEMO / "control_testing_memo.md").write_text(memo, encoding="utf-8")
    print("wrote charts and docs/control_testing_memo.md")


if __name__ == "__main__":
    main()
