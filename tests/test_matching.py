"""Unit tests for the matching rules, plus checks that the pipeline output agrees with the answer key.

Run after `python run_all.py`:  python -m pytest tests
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common import normalize_name  # noqa: E402
from step3_screen import canon, merged_forms, name_score  # noqa: E402
from step4_disposition import level1  # noqa: E402


# ---------------- normalization ----------------
def test_individual_name_is_flipped_and_cleaned():
    assert normalize_name("AL ZAWAHIRI, Dr. Ayman") == "AYMAN AL ZAWAHIRI"


def test_entity_legal_suffixes_are_dropped():
    assert normalize_name("CECOEX, S.A.", is_entity=True) == "CECOEX"
    assert normalize_name("COMERCIAL DOMELY, S.A. DE C.V", is_entity=True) == "COMERCIAL DOMELY"
    assert normalize_name("LIMITED LIABILITY COMPANY ETM PHOTONICS", is_entity=True) == "ETM PHOTONICS"


def test_accents_are_removed():
    assert normalize_name("PÉREZ, José") == "JOSE PEREZ"


# ---------------- variant handling ----------------
@pytest.mark.parametrize("a,b", [("MOHAMMED ALI", "MUHAMMAD ALI"), ("HOSSEIN KARIMI", "HUSSEIN KARIMI"),
                                 ("WEI CHANG", "WEI ZHANG"), ("SHUCHENG WONG", "SHUCHENG WANG")])
def test_spelling_families_canonicalize_to_the_same_name(a, b):
    assert canon(a) == canon(b)


def test_split_pinyin_given_name_is_rejoined():
    assert "HONGYI WANG" in merged_forms("HONG YI WANG")


def test_name_order_does_not_matter():
    assert name_score("LI XINCHUN", "XINCHUN LI") == 100


def test_unrelated_names_score_low():
    assert name_score("JOHN SMITH", "AYMAN AL ZAWAHIRI") < 60


# ---------------- Level 1 clearance rule ----------------
def alert(**kw):
    base = dict(customer_type="individual", dob="1985-03-01", nationality="United States", score=95.0,
                dob_years="1951", list_nationality="Egypt", address_countries="")
    base.update(kw)
    return base


def test_clear_on_dob_conflict():
    assert level1(alert())[0] == "FP-DOB"


def test_escalate_when_dob_agrees_even_if_country_differs():
    assert level1(alert(dob="1951-06-19"))[0] == "ESC-POTENTIAL-MATCH"


def test_clear_on_country_only_when_list_has_no_dob_and_name_not_near_exact():
    assert level1(alert(dob_years="", score=94.0))[0] == "FP-COUNTRY"
    assert level1(alert(dob_years="", score=99.0))[0] == "ESC-INSUFFICIENT-INFO"


# ---------------- pipeline output vs answer key ----------------
OUT = ROOT / "output"
needs_output = pytest.mark.skipif(not (OUT / "dispositions.csv").exists(), reason="run `python run_all.py` first")


@needs_output
def test_every_planted_true_match_alerts_and_none_is_cleared_at_level1():
    d = pd.read_csv(OUT / "dispositions.csv")
    truth = pd.read_csv(ROOT / "data" / "labels" / "planted_matches.csv")
    assert d["is_true_match"].sum() == truth["is_true_match"].sum()
    assert not ((d["is_true_match"]) & (d["l1_decision"] == "Cleared")).any()


@needs_output
def test_completeness_checks_find_every_planted_defect_and_nothing_else():
    s = pd.read_csv(OUT / "completeness_summary.csv")
    assert (s["planted_found"] == s["planted"]).all()
    assert (s["exceptions"] == s["planted"]).all()
