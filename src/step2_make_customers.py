"""Step 2 - Build a SYNTHETIC customer master and screening log, with planted test cases.

Everything here is fake. The point is to have a population where we KNOW the right answer,
so the screening control can be measured (recall, alert volume) and tested (exceptions).

Planted cases (answer key -> data/labels/):
  true matches      customers who ARE an SDN party: exact, spelling/transliteration variants,
                    Chinese romanization variants, alias used at onboarding, entities
  near misses       same name as an SDN individual, but different DOB and nationality
  completeness      defects in the screening log (unscreened, stale list, screened after
                    account opening, orphan log rows, renamed but not rescreened)
  KYC               overdue reviews, PEPs without EDD, missing beneficial-ownership
                    certifications, expiring W-8 forms
"""
import random
from datetime import date, timedelta

import numpy as np
import pandas as pd
from faker import Faker
from unidecode import unidecode

from common import AS_OF, LABELS, SYN, normalize_name

SEED = 7
N_CUSTOMERS = 10_000
rng = random.Random(SEED)
np.random.seed(SEED)
AS_OF_D = date.fromisoformat(AS_OF)

FAKERS = {loc: Faker(loc) for loc in ["en_US", "es_MX", "zh_CN", "ru_RU"]}
for i, f in enumerate(FAKERS.values()):
    f.seed_instance(SEED + i)

ARABIC_GIVEN = ["Mohammed", "Ahmed", "Ali", "Omar", "Youssef", "Hassan", "Hussein", "Khalid", "Ibrahim",
                "Mustafa", "Abdullah", "Abdul Rahman", "Tariq", "Fatima", "Aisha", "Mariam", "Layla", "Nour"]
ARABIC_FAMILY = ["Al Hashemi", "Haddad", "Khoury", "Saleh", "Mansour", "Al Masri", "Nasser", "Aziz",
                 "Hamdan", "Rahman", "Karim", "Al Amin", "Darwish", "Qasim", "Salem", "Yousef"]
ORIGINS = [  # (share of individuals, faker locale or 'arabic', nationality choices)
    (0.70, "en_US", ["United States"]),
    (0.10, "es_MX", ["Mexico", "United States"]),
    (0.08, "zh_CN", ["China", "United States", "Taiwan"]),
    (0.05, "ru_RU", ["Russia", "United States", "Ukraine"]),
    (0.07, "arabic", ["Egypt", "Jordan", "Lebanon", "United Arab Emirates", "Saudi Arabia", "United States"]),
]

# --- name variant generators (how a real customer record drifts from the list spelling) -----------
TRANSLIT = {
    "MUHAMMAD": ["MOHAMMED", "MOHAMMAD", "MOHAMED", "MUHAMMED"], "MOHAMMED": ["MUHAMMAD", "MOHAMAD"],
    "MOHAMMAD": ["MUHAMMAD", "MOHAMMED"], "AHMAD": ["AHMED"], "AHMED": ["AHMAD"],
    "YUSUF": ["YOUSEF", "YOUSSEF"], "YOUSEF": ["YUSUF"], "HUSSEIN": ["HUSSAIN", "HOSSEIN"],
    "HUSAYN": ["HUSSEIN"], "HASAN": ["HASSAN"], "HASSAN": ["HASAN"], "ABDUL": ["ABD AL", "ABDEL"],
    "ABD": ["ABDUL"], "OMAR": ["UMAR"], "UMAR": ["OMAR"], "QASIM": ["KASSEM", "QASEM"],
    "SERGEY": ["SERGEI"], "SERGEI": ["SERGEY"], "ALEKSANDR": ["ALEXANDER"], "YURIY": ["YURI"],
    "DMITRIY": ["DMITRY"], "ANDREY": ["ANDREI"], "MIKHAIL": ["MICHAEL"],
}
# Pinyin -> Wade-Giles / Cantonese / common Western spellings of Chinese surnames.
CN_SURNAME = {"ZHANG": "CHANG", "XU": "HSU", "ZHOU": "CHOU", "LI": "LEE", "WANG": "WONG",
              "CHEN": "CHAN", "HUANG": "WONG", "ZHAO": "CHAO", "WU": "NG", "LIU": "LAU",
              "YANG": "YEUNG", "ZHENG": "CHENG", "XIE": "HSIEH", "QIU": "CHIU", "JIANG": "CHIANG"}


PINYIN_INITIALS = ["zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q",
                   "x", "r", "z", "c", "s", "y", "w", ""]
PINYIN_FINALS = ["iang", "iong", "uang", "ang", "eng", "ing", "ong", "ian", "iao", "uai", "uan", "ai", "ei",
                 "ao", "ou", "an", "en", "er", "ia", "ie", "in", "iu", "ua", "uo", "ui", "un", "ue", "a",
                 "o", "e", "i", "u"]
PINYIN = {(i + f).upper() for i in PINYIN_INITIALS for f in PINYIN_FINALS}


def split_pinyin(given):
    """'JINGPING' -> 'JING PING' if it splits cleanly into two pinyin syllables, else None."""
    for k in range(len(given) - 1, 0, -1):
        if given[:k] in PINYIN and given[k:] in PINYIN:
            return f"{given[:k]} {given[k:]}"
    return None


def variant_spelling(name, force=None):
    toks = name.split()
    options = []
    swappable = [i for i, t in enumerate(toks) if t in TRANSLIT]
    if swappable:
        options.append("transliteration")
    if len(toks) >= 3:
        options.append("dropped middle name")
    if len(toks) >= 2:
        options.append("name order reversed")
    if max(len(t) for t in toks) > 4:
        options.append("typo")
    kind = force or rng.choice(options)
    if kind == "transliteration":
        i = rng.choice(swappable)
        toks[i] = rng.choice(TRANSLIT[toks[i]])
    elif kind == "dropped middle name":
        del toks[rng.randrange(1, len(toks) - 1)]
    elif kind == "name order reversed":
        toks = [toks[-1]] + toks[:-1]
    else:  # one adjacent-letter swap in the longest token
        j = max(range(len(toks)), key=lambda k: len(toks[k]))
        t = toks[j]
        p = rng.randrange(1, len(t) - 2)
        toks[j] = t[:p] + t[p + 1] + t[p] + t[p + 2:]
    return " ".join(toks), kind


def chinese_variant(name_norm):
    """name_norm is 'GIVEN SURNAME' (flipped from OFAC 'SURNAME, Given')."""
    toks = name_norm.split()
    given, surname = toks[:-1], toks[-1]
    options = ["surname first"]
    if len(given) == 1 and split_pinyin(given[0]):
        options.append("split given name")
    if surname in CN_SURNAME:
        options.append("other romanization")
    kind = rng.choice(options[1:]) if len(options) > 1 and rng.random() < 0.67 else rng.choice(options)
    if kind == "split given name":
        return f"{split_pinyin(given[0])} {surname}", kind
    if kind == "other romanization":
        return " ".join(given + [CN_SURNAME[surname]]), kind
    return " ".join([surname] + given), kind


def rand_date(start, end):
    return start + timedelta(days=rng.randrange((end - start).days + 1))


def first(s):
    return s.split("|")[0] if isinstance(s, str) and s else ""


def main():
    wl = pd.read_csv(SYN / "watchlist.csv", dtype=str).fillna("")
    list_version = wl["list_version"].iloc[0]

    # ---------------- 1. background population ----------------
    rows = []
    for i in range(N_CUSTOMERS):
        cid = f"C{100000 + i}"
        if rng.random() < 0.15:  # legal entity
            f = FAKERS["en_US"]
            name = f"{f.company()} {rng.choice(['LLC', 'Inc.', 'Holdings LLC', 'Group Inc.', 'Partners LP'])}"
            rows.append(dict(customer_id=cid, customer_type="entity", full_name=name, dob="",
                             nationality=rng.choice(["United States"] * 9 + ["Canada"]),
                             residence_country="United States"))
            continue
        r, acc = rng.random(), 0
        for share, loc, nats in ORIGINS:
            acc += share
            if r <= acc:
                break
        if loc == "arabic":
            name = f"{rng.choice(ARABIC_GIVEN)} {rng.choice(ARABIC_FAMILY)}"
        else:
            raw = FAKERS[loc].name()
            name = unidecode(raw).strip()
        nat = rng.choice(nats)
        rows.append(dict(customer_id=cid, customer_type="individual", full_name=name,
                         dob=rand_date(date(1940, 1, 1), date(2004, 12, 31)).isoformat(),
                         nationality=nat, residence_country="United States"))
    cust = pd.DataFrame(rows)

    # ---------------- 2. plant true matches and near misses ----------------
    ind = wl[(wl["entity_type"] == "individual") & (wl["name_type"] == "primary")]
    ind_good = ind[(ind["dob_years"] != "") & (ind["nationality"] != "")]
    cn = ind_good[ind_good["nationality"].str.contains("China") &
                  ind_good["name_norm"].str.split().str.len().between(2, 3)]
    ent = wl[(wl["entity_type"] == "entity") & (wl["name_type"] == "primary") &
             (wl["address_countries"] != "") & (wl["name_norm"].str.split().str.len() >= 2)]
    aka_ents = set(wl.loc[(wl["name_type"] == "aka") & (wl["entity_type"] == "individual"), "ent_num"])

    used, labels, planted = set(), [], []
    slots = iter(rng.sample(range(N_CUSTOMERS), N_CUSTOMERS))

    def plant(src, case, name, kind, is_true):
        idx = next(slots)
        used.add(src["ent_num"])
        years = [int(y) for y in src["dob_years"].split("|") if y]
        if src["entity_type"] == "individual":
            if is_true:
                dob = rand_date(date(years[0], 1, 1), date(years[0], 12, 28)).isoformat()
                nat = first(src["nationality"]) or first(src["address_countries"])
            else:  # near miss: same name, clearly different person
                base = (max(years) + rng.randint(15, 30)) if years else rng.randint(1975, 2000)
                dob = rand_date(date(min(base, 2004), 1, 1), date(min(base, 2004), 12, 28)).isoformat()
                nat = "United States"
            ctype = "individual"
        else:
            dob, nat, ctype = "", first(src["address_countries"]), "entity"
        cust.loc[idx, ["customer_type", "full_name", "dob", "nationality", "residence_country"]] = \
            [ctype, name.title(), dob, nat, "United States" if not is_true else (nat or "United States")]
        labels.append(dict(customer_id=cust.loc[idx, "customer_id"], case_type=case, variant=kind,
                           is_true_match=is_true, sdn_ent_num=src["ent_num"], sdn_name=src["name"]))

    def take(df, n):
        df = df[~df["ent_num"].isin(used)]
        return df.sample(min(n, len(df)), random_state=rng.randrange(10**6)).to_dict("records")

    for s in take(ind_good, 20):
        plant(s, "true_exact", s["name_norm"], "exact", True)
    has_translit = ind_good["name_norm"].map(lambda n: any(t in TRANSLIT for t in n.split()))
    for s in take(ind_good[has_translit & ~ind_good["ent_num"].isin(aka_ents)], 10):
        nm, kind = variant_spelling(s["name_norm"], force="transliteration")
        plant(s, "true_variant", nm, kind, True)
    for s in take(ind_good[~ind_good["ent_num"].isin(aka_ents)], 20):
        nm, kind = variant_spelling(s["name_norm"])
        plant(s, "true_variant", nm, kind, True)
    for s in take(ind_good[ind_good["ent_num"].isin(aka_ents)], 10):  # onboarded under an alias
        aka = wl[(wl["ent_num"] == s["ent_num"]) & (wl["name_type"] == "aka")]["name_norm"].iloc[0]
        plant(s, "true_variant", aka, "alias used at onboarding", True)
    cn_rich = cn[cn["name_norm"].map(lambda n: n.split()[-1] in CN_SURNAME or
                                     (len(n.split()) == 2 and split_pinyin(n.split()[0]) is not None))]
    for s in take(cn_rich, 15):
        nm, kind = chinese_variant(s["name_norm"])
        plant(s, "true_chinese_variant", nm, kind, True)
    for s in take(ent, 10):
        sfx = rng.choice(["Co., Ltd.", "Limited", "LLC", "Trading Company"])
        plant(s, "true_entity", f"{s['name_norm']} {sfx}", "legal suffix changed", True)
    for s in take(ind_good, 100):
        plant(s, "near_miss", s["name_norm"], "same name, different person", False)

    # ---------------- 3. account / KYC attributes ----------------
    n = len(cust)
    cust["account_open_date"] = [rand_date(date(2014, 1, 1), AS_OF_D - timedelta(days=10)).isoformat() for _ in range(n)]
    cust["status"] = np.where(np.random.rand(n) < 0.06, "closed", "active")
    true_ids = {l["customer_id"] for l in labels if l["is_true_match"]}
    cust.loc[cust["customer_id"].isin(true_ids), "status"] = "active"
    cust["pep_flag"] = np.random.rand(n) < 0.004
    risk = np.random.choice(["Low", "Medium", "High"], n, p=[0.70, 0.24, 0.06])
    cust["risk_rating"] = np.where(cust["pep_flag"], "High", risk)
    cycle = cust["risk_rating"].map({"High": 365, "Medium": 730, "Low": 1095})

    def last_review(open_d, cyc):
        open_d = date.fromisoformat(open_d)
        lr = max(open_d, AS_OF_D - timedelta(days=rng.randrange(0, int(cyc) - 20)))
        return lr.isoformat()
    cust["last_kyc_review_date"] = [last_review(o, c) for o, c in zip(cust["account_open_date"], cycle)]
    cust["edd_completed"] = cust["risk_rating"].eq("High")
    cust["bo_cert_on_file"] = np.where(cust["customer_type"] == "entity", True, pd.NA)
    us = cust["nationality"].eq("United States")
    cust["tax_form"] = np.where(us, "W-9", np.where(cust["customer_type"] == "entity", "W-8BEN-E", "W-8BEN"))
    cust["tax_form_signed_date"] = [rand_date(max(date.fromisoformat(o), date(2023, 6, 1)), AS_OF_D).isoformat()
                                    for o in cust["account_open_date"]]
    cust["name_changed_date"] = ""

    kyc_labels = []
    act = cust.index[cust["status"] == "active"].tolist()
    pick = lambda k, pool=act: rng.sample(pool, k)
    for i in pick(25):  # overdue periodic review
        cyc = {"High": 365, "Medium": 730, "Low": 1095}[cust.at[i, "risk_rating"]]
        cust.at[i, "account_open_date"] = min(cust.at[i, "account_open_date"], "2019-01-01")
        cust.at[i, "last_kyc_review_date"] = (AS_OF_D - timedelta(days=cyc + rng.randint(15, 300))).isoformat()
        kyc_labels.append((cust.at[i, "customer_id"], "overdue_review"))
    peps = cust.index[cust["pep_flag"] & cust["status"].eq("active")].tolist()
    for i in rng.sample(peps, min(4, len(peps))):
        cust.at[i, "edd_completed"] = False
        kyc_labels.append((cust.at[i, "customer_id"], "pep_without_edd"))
    ents = cust.index[(cust["customer_type"] == "entity") & cust["status"].eq("active")].tolist()
    for i in rng.sample(ents, 8):
        cust.at[i, "bo_cert_on_file"] = False
        kyc_labels.append((cust.at[i, "customer_id"], "missing_bo_cert"))
    w8 = cust.index[cust["tax_form"].str.startswith("W-8") & cust["status"].eq("active")].tolist()
    for i in rng.sample(w8, 30):  # signed in 2023 -> expires 31 Dec 2026
        cust.at[i, "tax_form_signed_date"] = rand_date(date(2023, 1, 1), date(2023, 12, 31)).isoformat()
        cust.at[i, "account_open_date"] = min(cust.at[i, "account_open_date"], "2023-01-01")
        kyc_labels.append((cust.at[i, "customer_id"], "w8_expiring"))

    # ---------------- 4. screening log + planted completeness defects ----------------
    log = []
    for _, c in cust.iterrows():
        od = date.fromisoformat(c["account_open_date"])
        log.append(dict(customer_id=c["customer_id"], screened_name=c["full_name"], screen_type="onboarding",
                        screen_date=(od - timedelta(days=rng.randint(0, 3))).isoformat(), list_version="historical"))
        if c["status"] == "active":
            log.append(dict(customer_id=c["customer_id"], screened_name=c["full_name"], screen_type="daily rescreen",
                            screen_date=AS_OF, list_version=list_version))
    log = pd.DataFrame(log)
    comp_labels = []
    clean = [c for c in cust.loc[act, "customer_id"] if c not in true_ids]
    pool = iter(rng.sample(clean, 60))
    for _ in range(12):  # active customer missing from today's run
        cid = next(pool)
        log = log[~((log["customer_id"] == cid) & (log["screen_type"] == "daily rescreen"))]
        comp_labels.append((cid, "not_screened_in_latest_run"))
    for _ in range(6):  # screened against a stale list
        cid = next(pool)
        log.loc[(log["customer_id"] == cid) & (log["screen_type"] == "daily rescreen"), "list_version"] = "2026-12-09"
        comp_labels.append((cid, "stale_list_version"))
    for _ in range(8):  # onboarding screen happened after the account was opened
        cid = next(pool)
        od = date.fromisoformat(cust.loc[cust["customer_id"] == cid, "account_open_date"].iloc[0])
        log.loc[(log["customer_id"] == cid) & (log["screen_type"] == "onboarding"), "screen_date"] = \
            (od + timedelta(days=rng.randint(2, 20))).isoformat()
        comp_labels.append((cid, "screened_after_account_opening"))
    for _ in range(5):  # name changed after the latest screen, record not rescreened under the new name
        cid = next(pool)
        i = cust.index[cust["customer_id"] == cid][0]
        old = cust.at[i, "full_name"]
        new = f"{old.split()[0]} {FAKERS['en_US'].last_name()}"
        cust.at[i, "full_name"] = new
        cust.at[i, "name_changed_date"] = AS_OF
        log.loc[(log["customer_id"] == cid), "screened_name"] = old
        comp_labels.append((cid, "renamed_not_rescreened"))
    orphans = [dict(customer_id=f"C9{rng.randint(10000, 99999)}", screened_name=FAKERS["en_US"].name(),
                    screen_type="daily rescreen", screen_date=AS_OF, list_version=list_version) for _ in range(4)]
    log = pd.concat([log, pd.DataFrame(orphans)], ignore_index=True)
    comp_labels += [(o["customer_id"], "orphan_log_record") for o in orphans]

    # ---------------- save ----------------
    cust.to_csv(SYN / "customers.csv", index=False)
    log.to_csv(SYN / "screening_log.csv", index=False)
    pd.DataFrame(labels).to_csv(LABELS / "planted_matches.csv", index=False)
    pd.DataFrame(comp_labels, columns=["customer_id", "defect"]).to_csv(LABELS / "planted_completeness_defects.csv", index=False)
    pd.DataFrame(kyc_labels, columns=["customer_id", "issue"]).to_csv(LABELS / "planted_kyc_issues.csv", index=False)

    lab = pd.DataFrame(labels)
    print(f"{len(cust):,} synthetic customers ({(cust.customer_type=='entity').sum():,} entities), "
          f"{len(log):,} screening-log rows")
    print("planted:", lab.groupby("case_type").size().to_dict())
    print("variants:", lab[lab.is_true_match].groupby("variant").size().to_dict())
    print("completeness defects:", pd.Series([d for _, d in comp_labels]).value_counts().to_dict())
    print("KYC issues:", pd.Series([d for _, d in kyc_labels]).value_counts().to_dict())


if __name__ == "__main__":
    main()
