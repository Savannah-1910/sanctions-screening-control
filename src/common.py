"""Shared paths and the name-normalization rules used by every step."""
import re
from pathlib import Path

from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SYN = ROOT / "data" / "synthetic"
LABELS = ROOT / "data" / "labels"
OUT = ROOT / "output"
MEMO = ROOT / "docs"
for p in (SYN, LABELS, OUT, MEMO):
    p.mkdir(parents=True, exist_ok=True)

# "As of" date for the whole exercise: screening run, KYC aging and testing period end.
AS_OF = "2026-12-16"

# Words that carry no identity signal and create false matches if kept.
HONORIFICS = {"MR", "MRS", "MS", "DR", "SHAYKH", "SHEIKH", "HAJI", "HAJJI", "GENERAL", "COLONEL", "PROF"}
ENTITY_SUFFIXES = {
    "LTD", "LIMITED", "LLC", "INC", "CO", "CORP", "CORPORATION", "COMPANY", "SA", "SARL", "GMBH",
    "AG", "BV", "PLC", "LIABILITY", "PARTNERSHIP", "JSC", "OOO", "OAO", "PJSC", "FZE", "FZCO", "LLP", "THE", "CV",
    "OPEN", "CLOSED", "JOINT", "STOCK", "AO", "ZAO", "PAO", "LTDA", "SRL", "SPA", "SDN", "BHD", "PTE",
}


def normalize_name(name: str, is_entity: bool = False) -> str:
    """Uppercase, strip accents and punctuation, drop honorifics / legal suffixes.

    "AL ZAWAHIRI, Dr. Ayman" -> "AYMAN AL ZAWAHIRI" (OFAC lists individuals as LAST, First;
    we flip to First Last so the string reads the way a customer would write it).
    """
    if not isinstance(name, str):
        return ""
    s = unidecode(name).upper().replace(".", "")  # "S.A." -> "SA", "Dr." -> "DR"
    if not is_entity and "," in s:
        last, _, first = s.partition(",")
        s = f"{first} {last}"
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    drop = ENTITY_SUFFIXES if is_entity else HONORIFICS
    tokens = [t for t in s.split() if t not in drop]
    while is_entity and tokens and tokens[-1] in {"DE", "AND", "&"}:  # "S.A. DE C.V." leftovers
        tokens.pop()
    return " ".join(tokens)
