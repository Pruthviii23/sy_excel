"""
Core logic for Feature 2: Remarks Updater.

Two inputs:
  - master sheet: the multi-tab workbook produced by Feature 1 (one tab per
    sub division). Every row has a Meter No.
  - remarks sheets: one or more messy, possibly multi-tab workbooks. Each
    sheet that's usable has a Meter No column, a column literally titled
    "Remarks", and a column immediately to its right (unnamed, or with
    some other header like a date) holding an updated remark.

For every master row, we look up its Meter No among all the remarks
entries collected, resolve the final remark text, and decide whether the
row should be dropped (updated remark says "completed").
"""

from __future__ import annotations

import re

import pandas as pd

METER_NO_NORMALIZED = {"meterno", "meternumber", "meterid"}
REMARKS_NORMALIZED = "remarks"


class RemarksError(Exception):
    """Raised for problems that stop processing entirely (e.g. master
    sheet has no usable Meter No column at all)."""


def _normalize(value) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _strip_pandas_dedup_suffix(value) -> str:
    """pandas auto-renames a second column literally titled 'Remarks' to
    'Remarks.1' (and a third to 'Remarks.2', etc) to keep column labels
    unique. Strip that suffix before checking what a header 'really' is,
    or a sheet with two Remarks/date-column pairs would only ever match
    the first one."""
    return re.sub(r"\.\d+$", "", str(value).strip())


def _find_meter_column(columns: list[str]) -> str | None:
    for col in columns:
        if _normalize(col) in METER_NO_NORMALIZED:
            return col
    return None


def _clean_cell(value) -> str:
    if pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def _clean_meter_no(value) -> str:
    """Same as _clean_cell, plus strips a trailing '.0' that shows up when
    Excel stored the meter number as a real number instead of text (e.g.
    20312162.0 instead of 20312162) - a very common source of otherwise
    identical meter numbers silently failing to match."""
    text = _clean_cell(value)
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    return text


def _locate_remarks_columns(columns: list[str]) -> tuple[list[int], int | None, int | None]:
    """Finds every column literally named 'Remarks' (there can be more
    than one in a running log with a Remarks/date pair per check-in).
    Uses the right-most pair, on the assumption it's the most recent.
    Returns (all_remarks_indices, chosen_remarks_idx, chosen_updated_idx)."""
    remarks_indices = [
        i for i, c in enumerate(columns)
        if _normalize(_strip_pandas_dedup_suffix(c)) == REMARKS_NORMALIZED
    ]
    if not remarks_indices:
        return [], None, None

    remarks_idx = remarks_indices[-1]
    updated_idx = remarks_idx + 1 if remarks_idx + 1 < len(columns) else None
    return remarks_indices, remarks_idx, updated_idx


def load_master(file_path: str) -> dict[str, tuple[pd.DataFrame, str]]:
    """Reads every tab of the master workbook.
    Returns {sheet_name: (dataframe, meter_no_column_name)}."""
    sheets: dict[str, tuple[pd.DataFrame, str]] = {}

    with pd.ExcelFile(file_path) as workbook:
        for sheet_name in workbook.sheet_names:
            df = workbook.parse(sheet_name, dtype=str)
            df.columns = [str(c).strip() for c in df.columns]

            meter_col = _find_meter_column(df.columns)
            if meter_col is None:
                raise RemarksError(
                    f"Master sheet tab '{sheet_name}' has no Meter No column. "
                    "Is this really the file from the Sub-Division Splitter?"
                )
            sheets[sheet_name] = (df, meter_col)

    return sheets


def _parse_sheet_columns(workbook: pd.ExcelFile, sheet_name: str, header_row: int):
    """Parses one sheet with the given header row index and returns
    (dataframe, columns, meter_col, remarks_indices, remarks_idx, updated_idx)."""
    df = workbook.parse(sheet_name, dtype=str, header=header_row)
    columns = [str(c).strip() for c in df.columns]
    df.columns = columns

    meter_col = _find_meter_column(columns)
    remarks_indices, remarks_idx, updated_idx = _locate_remarks_columns(columns)

    return df, columns, meter_col, remarks_indices, remarks_idx, updated_idx


def load_remarks_entries(
    remarks_files: list[tuple[str, str]]
) -> tuple[dict[str, list[dict]], list[str]]:
    """remarks_files: list of (display_name, path_on_disk).

    Returns (entries_by_meter, warnings):
      entries_by_meter: {meter_no: [ {remarks, updated, source_file,
                                       source_sheet}, ... ]}
      warnings: human-readable notes - some are skip notices (sheet had no
                usable columns), others are informational (e.g. "used the
                right-most of several Remarks columns") so you can sanity
                check assumptions the code made.
    """
    entries: dict[str, list[dict]] = {}
    warnings: list[str] = []

    for display_name, path in remarks_files:
        try:
            workbook = pd.ExcelFile(path)
        except Exception as e:  # noqa: BLE001 - surfaced as a warning, not a hard failure
            warnings.append(f"Couldn't open '{display_name}': {e}")
            continue

        with workbook:
            for sheet_name in workbook.sheet_names:
                df, columns, meter_col, remarks_indices, remarks_idx, updated_idx = (
                    _parse_sheet_columns(workbook, sheet_name, header_row=0)
                )

                # Fallback: some sheets have a title/merged row above the
                # real headers. If row 1 didn't give us what we need, try
                # treating row 2 as the header row before giving up on
                # this sheet entirely.
                if meter_col is None or remarks_idx is None:
                    retry = _parse_sheet_columns(workbook, sheet_name, header_row=1)
                    if retry[2] is not None and retry[4] is not None:
                        df, columns, meter_col, remarks_indices, remarks_idx, updated_idx = retry

                if meter_col is None:
                    warnings.append(
                        f"Skipped '{display_name}' → '{sheet_name}' only "
                        "(other sheets in this file are still used): no Meter No column found."
                    )
                    continue
                if remarks_idx is None:
                    warnings.append(
                        f"Skipped '{display_name}' → '{sheet_name}' only "
                        "(other sheets in this file are still used): no Remarks column found."
                    )
                    continue

                if len(remarks_indices) > 1:
                    warnings.append(
                        f"Note: '{display_name}' → '{sheet_name}' has "
                        f"{len(remarks_indices)} columns named 'Remarks' — "
                        "used the right-most one, assuming it's the most recent."
                    )

                for _, row in df.iterrows():
                    meter_no = _clean_meter_no(row[meter_col])
                    if not meter_no:
                        continue

                    remarks_val = _clean_cell(row.iloc[remarks_idx])
                    updated_val = _clean_cell(row.iloc[updated_idx]) if updated_idx is not None else ""

                    entries.setdefault(meter_no, []).append(
                        {
                            "remarks": remarks_val,
                            "updated": updated_val,
                            "source_file": display_name,
                            "source_sheet": sheet_name,
                        }
                    )

    return entries, warnings


def _resolve(entries_for_meter: list[dict]) -> tuple[str, bool, bool]:
    """Returns (resolved_remark, delete_row, is_conflict).

    - No entries -> ("", False, False): row stays, Remarks left blank.
    - One entry -> normal resolution.
    - 2+ entries for the same meter number -> conflict; the last one
      encountered wins for the actual value, but the row gets flagged so
      it can be checked by hand.
    """
    if not entries_for_meter:
        return "", False, False

    conflict = len(entries_for_meter) > 1
    chosen = entries_for_meter[-1]

    remarks_val = chosen["remarks"]
    updated_val = chosen["updated"]

    resolved = updated_val if updated_val else remarks_val
    # Normalized comparison (strips punctuation/spaces too, not just case)
    # so "Completed.", "COMPLETED ", "completed!!" etc. all still count.
    delete = bool(updated_val) and _normalize(updated_val) == "completed"

    return resolved, delete, conflict


def build_updated_master(
    master_sheets: dict[str, tuple[pd.DataFrame, str]],
    entries_by_meter: dict[str, list[dict]],
) -> tuple[dict[str, tuple[pd.DataFrame, list[bool]]], dict[str, int]]:
    """Applies the resolution logic to every row of every master tab.

    Returns:
      updated_sheets: {sheet_name: (new_dataframe, conflict_flags)}
        new_dataframe has all original master columns plus a "Remarks"
        column. conflict_flags is a list of bools, one per output row.
      stats: counts for matched/unmatched/deleted/conflicts across the
        whole master sheet, for the summary shown to the user.
    """
    updated_sheets: dict[str, tuple[pd.DataFrame, list[bool]]] = {}
    stats = {"matched": 0, "unmatched": 0, "deleted": 0, "conflicts": 0}

    for sheet_name, (df, meter_col) in master_sheets.items():
        kept_rows = []
        conflict_flags = []

        for _, row in df.iterrows():
            meter_no = _clean_meter_no(row[meter_col])
            entries_for_meter = entries_by_meter.get(meter_no, [])

            resolved, delete, conflict = _resolve(entries_for_meter)

            if entries_for_meter:
                stats["matched"] += 1
            else:
                stats["unmatched"] += 1
            if conflict:
                stats["conflicts"] += 1

            if delete:
                stats["deleted"] += 1
                continue

            new_row = row.to_dict()
            new_row["Remarks"] = resolved
            kept_rows.append(new_row)
            conflict_flags.append(conflict)

        new_columns = list(df.columns) + ["Remarks"]
        new_df = pd.DataFrame(kept_rows, columns=new_columns)
        updated_sheets[sheet_name] = (new_df, conflict_flags)

    return updated_sheets, stats