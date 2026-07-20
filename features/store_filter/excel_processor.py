"""
All pandas/openpyxl logic for the "Sub-Division Sheet Splitter" tool.

Responsibilities:
1. Pull the two sheets we care about ('communicating' / 'non communicating')
   out of the uploaded workbook, ignoring the other three.
2. Filter rows down to the store the user picked.
3. Group the filtered rows by sub division, ready to be written out as one
   worksheet per sub division.
"""

from __future__ import annotations

import re

import pandas as pd

REQUIRED_SHEETS = ["communicating", "non communicating"]

EXPECTED_COLUMNS = [
    "ID",
    "Sub Division",
    "Store name",
    "Account ID",
    "Meter No",
    "Invoice Date",
    "Consumer Name",
    "Address",
    "Mobile No",
    "Installation status",
]

# Canonical store list -> (value used in <select>, label shown to the user).
STORES = [
    {"value": "chandapura", "label": "Chandapura"},
    {"value": "hsr layout", "label": "HSR Layout"},
    {"value": "kanakapur", "label": "Kanakapura"},
    {"value": "magadi", "label": "Magadi"},
    {"value": "ramanagara", "label": "Ramanagara"},
]
STORE_VALUES = {s["value"] for s in STORES}


class ProcessingError(Exception):
    """Raised for anything wrong with the uploaded file that the user needs
    to fix (missing sheet, missing column, no matching rows, etc)."""


def _find_sheet_name(actual_sheet_names: list[str], wanted: str) -> str | None:
    """Sheet names in the wild get typed with stray casing/whitespace
    ('Non Communicating ', 'NON-COMMUNICATING'...). Match loosely."""
    wanted_key = wanted.replace(" ", "").replace("-", "").lower()
    for name in actual_sheet_names:
        key = name.replace(" ", "").replace("-", "").lower()
        if key == wanted_key:
            return name
    return None


def load_relevant_sheets(file_path: str) -> pd.DataFrame:
    """Read only the 'communicating' and 'non communicating' sheets and
    stack them into a single DataFrame with a Source Sheet column.

    Uses a `with` block so the file handle is always closed afterwards.
    Without this, pandas/openpyxl keeps the upload open, and on Windows
    that blocks the caller from deleting the temp file right after
    (PermissionError: WinError 32)."""
    frames = []

    with pd.ExcelFile(file_path) as workbook:
        for wanted in REQUIRED_SHEETS:
            actual_name = _find_sheet_name(workbook.sheet_names, wanted)
            if actual_name is None:
                raise ProcessingError(
                    f"Couldn't find a sheet named '{wanted}' in the workbook. "
                    f"Sheets found: {', '.join(workbook.sheet_names)}"
                )
            df = workbook.parse(actual_name, dtype=str)
            df.columns = [str(c).strip() for c in df.columns]

            missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
            if missing:
                raise ProcessingError(
                    f"Sheet '{actual_name}' is missing expected column(s): "
                    f"{', '.join(missing)}"
                )

            df = df[EXPECTED_COLUMNS].copy()
            df["Source Sheet"] = wanted.title()
            frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    combined["Store name"] = combined["Store name"].astype(str).str.strip()
    combined["Sub Division"] = combined["Sub Division"].astype(str).str.strip()
    return combined


def _normalize(value) -> str:
    """Strips everything except letters/digits and lowercases, so spacing,
    punctuation, and stray prefix/suffix characters around the store name
    don't break matching (e.g. 'N. Chandapura', 'Chandapura-S1')."""
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def filter_by_store(df: pd.DataFrame, store_value: str) -> pd.DataFrame:
    """Matches rows whose Store name *contains* the canonical store name,
    after normalizing both sides. This is deliberately loose rather than
    an exact match: real-world sheets have shown up with short prefixes
    or suffixes tacked onto an otherwise-correct store name (branch codes,
    zone letters, etc), and an exact match silently drops all of them."""
    if store_value not in STORE_VALUES:
        raise ProcessingError(f"Unknown store: {store_value}")

    target = _normalize(store_value)
    mask = df["Store name"].apply(lambda name: target in _normalize(name))
    filtered = df[mask].copy()

    if filtered.empty:
        raise ProcessingError(
            f"No rows found for store '{store_value}' in either sheet. "
            "Check the 'Store name' spelling in the workbook."
        )
    return filtered


def group_by_sub_division(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Returns {sub_division_name: dataframe} sorted alphabetically by
    sub division name, each dataframe sorted by ID."""
    groups = {}
    for sub_division, group_df in df.groupby("Sub Division"):
        sorted_df = group_df.sort_values(by="ID", na_position="last")
        groups[sub_division] = sorted_df.reset_index(drop=True)
    return dict(sorted(groups.items(), key=lambda kv: kv[0].lower()))


def process_workbook(file_path: str, store_value: str) -> dict[str, pd.DataFrame]:
    """End-to-end: load -> filter -> group. Single entry point for routes.py."""
    combined = load_relevant_sheets(file_path)
    filtered = filter_by_store(combined, store_value)
    return group_by_sub_division(filtered)