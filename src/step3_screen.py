"""Step 3 - Screen active customers against the SDN list and pick the alert threshold.

Matching
  1. normalize   (common.normalize_name): accents, punctuation, honorifics, legal suffixes
  2. canonicalize known spelling families so variants compare equal:
       Arabic/Persian/Russian transliterations  MOHAMMED/MUHAMMAD/MOHAMAD -> MUHAMMAD
       Chinese surname romanizations            CHANG -> ZHANG, HSU -> XU, WONG -> WANG ...
       split pinyin given names                 "HONG YI WANG" also tried as "HONGYI WANG"
  3. candidate generation: rapidfuzz cdist on token-sorted strings (blocked by party type:
     individuals vs individual list entries, entities vs entity entries)
  4. name score = max(token-sort ratio, Jaro-Winkler on sorted tokens, 0.95 x token-set ratio)

Threshold
  Sweep 75-100 and measure, for each threshold, alert volume and recall on the planted true
  matches. Recall must be 100% (a missed SDN is a regulatory failure, a false alert is only
  analyst time), so the rule is: the HIGHEST threshold that still catches every planted
  match, minus a 2-point safety margin because the planted set is small.
  The same sweep is run WITHOUT step 2 to show what transliteration handling buys.
"""
import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process
from rapidfuzz.distance import JaroWinkler

from common import LABELS, OUT, SYN, normalize_name

VARIANT_FAMILIES = [
    ["MUHAMMAD", "MOHAMMED", "MOHAMMAD", "MOHAMED", "MUHAMMED", "MOHAMAD", "MOHAMMAD", "MOHD"],
    ["AHMAD", "AHMED"], ["YUSUF", "YOUSEF", "YOUSSEF", "YOUSIF", "YUSEF"],
    ["HUSSEIN", "HUSSAIN", "HOSSEIN", "HUSAYN", "HUSEIN", "HOUSEIN"], ["HASAN", "HASSAN"],
    ["ABDUL", "ABDEL", "ABDOL"], ["OMAR", "UMAR"], ["QASIM", "KASSEM", "QASEM", "KASIM"],
    ["SERGEY", "SERGEI"], ["ALEKSANDR", "ALEXANDER", "ALEKSANDER"], ["YURIY", "YURI", "YURY"],
    ["DMITRIY", "DMITRY", "DMITRI"], ["ANDREY", "ANDREI"], ["MIKHAIL", "MICHAEL"],
    ["ZHANG", "CHANG", "CHEUNG"], ["XU", "HSU", "HUI"], ["ZHOU", "CHOU", "CHOW"], ["LI", "LEE"],
    ["WANG", "WONG"], ["CHEN", "CHAN"], ["ZHAO", "CHAO", "CHIU"], ["WU", "NG"], ["LIU", "LAU"],
    ["YANG", "YEUNG"], ["ZHENG", "CHENG"], ["XIE", "HSIEH"], ["JIANG", "CHIANG"],
]
CANON = {v: fam[0] for fam in VARIANT_FAMILIES for v in fam}


def canon(name):
    return " ".join(CANON.get(t, t) for t in name.split())


def sort_tokens(name):
    return " ".join(sorted(name.split()))


def merged_forms(name):
    """'HONG YI WANG' -> ['HONGYI WANG'] (join two short adjacent tokens, as in split pinyin)."""
    toks = name.split()
    return [" ".join(toks[:i] + [toks[i] + toks[i + 1]] + toks[i + 2:])
            for i in range(len(toks) - 1) if len(toks[i]) <= 4 and len(toks[i + 1]) <= 4]


def name_score(a, b):
    sa, sb = sort_tokens(a), sort_tokens(b)
    s = max(fuzz.ratio(sa, sb), 100 * JaroWinkler.normalized_similarity(sa, sb))
    if min(len(a.split()), len(b.split())) >= 2:
        s = max(s, 0.95 * fuzz.token_set_ratio(a, b))
    return round(s, 1)


def screen(cust, wl, use_canon, cutoff=72):
    """Return every (customer, list name) pair scoring >= cutoff."""
    out = []
    for ptype in ["individual", "entity"]:
        c = cust[cust["customer_type"] == ptype]
        w = wl[wl["entity_type"] == ptype].reset_index(drop=True)
        w_names = w["name_norm"].map(canon) if use_canon else w["name_norm"]
        w_sorted = w_names.map(sort_tokens).tolist()
        reps = []  # (row index in c, representation)
        for i, n in enumerate(c["name_norm"]):
            n = canon(n) if use_canon else n
            reps.append((i, n))
            if use_canon:
                reps += [(i, m) for m in merged_forms(n)]
        for start in range(0, len(reps), 400):
            chunk = reps[start:start + 400]
            m = process.cdist([sort_tokens(r) for _, r in chunk], w_sorted, scorer=fuzz.ratio,
                              score_cutoff=cutoff, workers=-1, dtype=np.uint8)
            for k, wi in zip(*np.nonzero(m)):
                ci, rep = chunk[k]
                out.append((c.index[ci], int(w.at[wi, "wl_id"]), name_score(rep, w_names.iat[wi])))
            # token-set pass for dropped/extra name parts (only names with >= 2 tokens)
            m2 = process.cdist([r for _, r in chunk], w_names.tolist(), scorer=fuzz.token_set_ratio,
                               score_cutoff=int(cutoff / 0.95) + 1, workers=-1, dtype=np.uint8)
            for k, wi in zip(*np.nonzero(m2)):
                ci, rep = chunk[k]
                out.append((c.index[ci], int(w.at[wi, "wl_id"]), name_score(rep, w_names.iat[wi])))
    hits = pd.DataFrame(out, columns=["cust_idx", "wl_id", "score"])
    hits = hits.sort_values("score", ascending=False).drop_duplicates(["cust_idx", "wl_id"])
    hits = hits.merge(wl[["wl_id", "ent_num"]], on="wl_id")
    # one alert per customer x SDN party: keep the best-scoring list name
    return hits.sort_values("score", ascending=False).drop_duplicates(["cust_idx", "ent_num"])


def sweep(hits, cust, truth, label):
    pairs = hits.assign(customer_id=cust.loc[hits["cust_idx"], "customer_id"].values)
    key = set(zip(truth["customer_id"], truth["sdn_ent_num"].astype(str)))
    rows = []
    for t in range(75, 101):
        a = pairs[pairs["score"] >= t]
        caught = sum((c, e) in set(zip(a["customer_id"], a["ent_num"])) for c, e in key)
        rows.append(dict(matching=label, threshold=t, alerts=len(a),
                         customers_alerted=a["customer_id"].nunique(),
                         true_matches_caught=caught, recall=caught / len(key)))
    return pd.DataFrame(rows)


def main():
    wl = pd.read_csv(SYN / "watchlist.csv", dtype=str).fillna("")
    wl["wl_id"] = wl["wl_id"].astype(int)
    cust = pd.read_csv(SYN / "customers.csv", dtype=str).fillna("")
    cust = cust[cust["status"] == "active"].reset_index(drop=True)
    cust["name_norm"] = [normalize_name(n, t == "entity") for n, t in zip(cust["full_name"], cust["customer_type"])]
    truth = pd.read_csv(LABELS / "planted_matches.csv", dtype=str)
    truth = truth[truth["is_true_match"] == "True"]

    hits_raw = screen(cust, wl, use_canon=False)
    hits = screen(cust, wl, use_canon=True)
    sw = pd.concat([sweep(hits_raw, cust, truth, "baseline (no transliteration handling)"),
                    sweep(hits, cust, truth, "with transliteration handling")])
    sw.to_csv(OUT / "threshold_sweep.csv", index=False)

    def pick(label):
        s = sw[(sw["matching"] == label) & (sw["recall"] == 1.0)]
        return int(s["threshold"].max()) if len(s) else None

    t_base = pick("baseline (no transliteration handling)")
    t_best = pick("with transliteration handling")
    chosen = t_best - 2
    at = lambda label, t: sw[(sw["matching"] == label) & (sw["threshold"] == t)].iloc[0]
    b, c_ = at("baseline (no transliteration handling)", chosen), at("with transliteration handling", chosen)

    alerts = hits[hits["score"] >= chosen].copy()
    alerts = alerts.join(cust[["customer_id", "customer_type", "full_name", "dob", "nationality",
                               "residence_country", "account_open_date"]], on="cust_idx")
    alerts = alerts.merge(wl[["wl_id", "name", "name_type", "program", "dob_years", "nationality",
                              "address_countries"]].rename(columns={"name": "list_name", "nationality": "list_nationality"}),
                          on="wl_id")
    alerts = alerts.sort_values(["score", "customer_id"], ascending=[False, True]).reset_index(drop=True)
    alerts.insert(0, "alert_id", [f"A{10001 + i}" for i in range(len(alerts))])
    alerts.drop(columns=["cust_idx"]).to_csv(OUT / "alerts.csv", index=False)

    summary = dict(active_customers=len(cust), planted_true_matches=len(truth),
                   threshold_max_full_recall_baseline=t_base, threshold_max_full_recall=t_best,
                   chosen_threshold=chosen, alerts=int(c_["alerts"]), customers_alerted=int(c_["customers_alerted"]),
                   baseline_recall_at_chosen=round(float(b["recall"]), 3),
                   baseline_true_matches_missed_at_chosen=int(len(truth) - b["true_matches_caught"]),
                   baseline_best_recall_any_threshold=round(float(sw.loc[sw["matching"].str.startswith("baseline"), "recall"].max()), 3))
    pd.Series(summary).to_csv(OUT / "screening_summary.csv", header=["value"])
    print(pd.Series(summary).to_string())


if __name__ == "__main__":
    main()
