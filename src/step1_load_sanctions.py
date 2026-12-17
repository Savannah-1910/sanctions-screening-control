"""Step 1 - Load the OFAC SDN list (primary names + aliases) into one clean watchlist table.

Raw files (no header row, "-0-" = null):
  sdn.csv  ent_num, name, type, program, title, call_sign, vess_type, tonnage, grt, vess_flag, vess_owner, remarks
  alt.csv  ent_num, alt_num, alt_type (aka/fka/nka), alt_name, alt_remarks
  add.csv  ent_num, add_num, address, city_state_zip, country, add_remarks

Output: data/synthetic/watchlist.csv - one row per screenable name, with the identifiers a
reviewer uses to clear or confirm a hit (DOB years, nationality, address countries).
"""
import re

import pandas as pd

from common import RAW, SYN, normalize_name

SDN_COLS = ["ent_num", "name", "sdn_type", "program", "title", "call_sign", "vess_type",
            "tonnage", "grt", "vess_flag", "vess_owner", "remarks"]
ALT_COLS = ["ent_num", "alt_num", "alt_type", "alt_name", "alt_remarks"]
ADD_COLS = ["ent_num", "add_num", "address", "city_state_zip", "country", "add_remarks"]


def read_ofac(path, cols):
    text = path.read_text(encoding="latin-1").replace("\x1a", "")  # file ends with a Ctrl-Z byte
    from io import StringIO
    df = pd.read_csv(StringIO(text), header=None, names=cols, dtype=str, skipinitialspace=True)
    df = df.apply(lambda c: c.str.strip())
    return df.replace("-0-", pd.NA)


def dob_years(remarks):
    """All birth years mentioned: 'DOB 10 Dec 1948', 'DOB 1955 to 1957', 'alt. DOB circa 1960'."""
    if not isinstance(remarks, str):
        return ""
    years = set()
    for chunk in re.findall(r"DOB ([^;]+)", remarks):
        found = [int(y) for y in re.findall(r"\b(19\d\d|20[0-2]\d)\b", chunk)]
        if len(found) == 2 and " to " in chunk:          # a range -> every year in it
            years.update(range(found[0], found[1] + 1))
        else:
            years.update(found)
    return "|".join(str(y) for y in sorted(years))


def nationalities(remarks):
    if not isinstance(remarks, str):
        return ""
    found = re.findall(r"(?:nationality|citizen) ([A-Z][A-Za-z ,.'-]+?)(?:;|\.$|$)", remarks)
    return "|".join(sorted({f.strip() for f in found}))


def main():
    sdn = read_ofac(RAW / "sdn.csv", SDN_COLS)
    alt = read_ofac(RAW / "alt.csv", ALT_COLS)
    add = read_ofac(RAW / "add.csv", ADD_COLS)

    # Vessels and aircraft are screened against payment messages, not a customer file.
    sdn = sdn[sdn["sdn_type"].isna() | (sdn["sdn_type"] == "individual")].copy()
    sdn["entity_type"] = sdn["sdn_type"].fillna("entity")
    sdn["dob_years"] = sdn["remarks"].map(dob_years)
    sdn["nationality"] = sdn["remarks"].map(nationalities)

    countries = (add.dropna(subset=["country"]).groupby("ent_num")["country"]
                 .agg(lambda s: "|".join(sorted(set(s)))).rename("address_countries"))
    sdn = sdn.merge(countries, on="ent_num", how="left")

    base = sdn[["ent_num", "entity_type", "program", "dob_years", "nationality", "address_countries"]]
    primary = sdn[["ent_num", "name"]].assign(name_type="primary")
    aliases = (alt.rename(columns={"alt_name": "name", "alt_type": "name_type"})
               [["ent_num", "name", "name_type"]].dropna(subset=["name"]))
    aliases = aliases[aliases["ent_num"].isin(sdn["ent_num"])]

    wl = pd.concat([primary, aliases]).merge(base, on="ent_num")
    wl["name_norm"] = [normalize_name(n, t == "entity") for n, t in zip(wl["name"], wl["entity_type"])]
    wl = wl[wl["name_norm"].str.len() > 2].drop_duplicates(["ent_num", "name_norm"])
    wl.insert(0, "wl_id", range(1, len(wl) + 1))

    list_version = (RAW / "download_date.txt").read_text().strip()
    wl["list_version"] = list_version
    wl.to_csv(SYN / "watchlist.csv", index=False)

    print(f"OFAC list version {list_version}: {sdn['ent_num'].nunique():,} SDN parties "
          f"({(sdn['entity_type']=='individual').sum():,} individuals) -> {len(wl):,} screenable names "
          f"({(wl['name_type']!='primary').sum():,} aliases)")
    print(f"  with DOB: {(sdn['dob_years']!='').mean():.0%} of individuals' records | "
          f"with nationality: {(sdn['nationality']!='').mean():.0%}")


if __name__ == "__main__":
    main()
