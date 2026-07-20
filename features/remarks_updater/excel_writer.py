"""
Writes the resolved master sheets out to a multi-tab .xlsx: same tabs as
the master sheet, each with a new "Remarks" column plus a blank, unnamed
column right after it carrying a 7-option dropdown. Rows flagged as
conflicts (same meter number found in more than one remarks file) get a
bright red fill so they're easy to spot and check by hand.
"""

from __future__ import annotations

import io

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

DROPDOWN_OPTIONS = [
    "Wrong Number",
    "No Response",
    "Waiting For Location",
    "Old Meter",
    "Completed",
    "Tomorrow's Plan",
    "Others",
]

CONFLICT_FILL = PatternFill(start_color="FF0000", end_color="FF0000", fill_type="solid")
CONFLICT_FONT = Font(color="FFFFFF", bold=True)
HEADER_FONT = Font(bold=True)

# Excel worksheet title limits: 31 chars max, and can't contain []*?/\\:
_INVALID_CHARS = set('[]*?/\\:')


def _safe_sheet_title(name: str, used_titles: set[str]) -> str:
    cleaned = "".join(c for c in name if c not in _INVALID_CHARS).strip()
    cleaned = cleaned[:31] or "Untitled"

    title = cleaned
    suffix = 2
    while title in used_titles:
        suffix_str = f" ({suffix})"
        title = cleaned[: 31 - len(suffix_str)] + suffix_str
        suffix += 1

    used_titles.add(title)
    return title


def build_workbook(sheets: dict[str, tuple[pd.DataFrame, list[bool]]]) -> io.BytesIO:
    buffer = io.BytesIO()
    used_titles: set[str] = set()

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet_name, (df, conflict_flags) in sheets.items():
            sheet_title = _safe_sheet_title(sheet_name, used_titles)
            df.to_excel(writer, sheet_name=sheet_title, index=False)
            worksheet = writer.sheets[sheet_title]

            n_cols = df.shape[1]
            n_rows = df.shape[0]

            # Header formatting.
            for cell in worksheet[1]:
                cell.font = HEADER_FONT
            worksheet.freeze_panes = "A2"

            # The blank "unnamed" column right after Remarks (last df column).
            # Explicitly write blank cells (header + each row) so Excel
            # treats this as a real column - width and borders apply
            # correctly, rather than it being an empty range no cell
            # ever touches.
            dropdown_col_idx = n_cols + 1
            dropdown_col_letter = get_column_letter(dropdown_col_idx)
            for row_num in range(1, n_rows + 2):
                worksheet.cell(row=row_num, column=dropdown_col_idx, value="")

            dv = DataValidation(
                type="list",
                formula1='"' + ",".join(DROPDOWN_OPTIONS) + '"',
                allow_blank=True,
                showDropDown=False,  # False = show the dropdown arrow (openpyxl quirk)
            )
            worksheet.add_data_validation(dv)
            last_row = max(n_rows + 1, 2)
            dv.add(f"{dropdown_col_letter}2:{dropdown_col_letter}{last_row}")

            # Bright red fill across the whole row for conflicts.
            for i, is_conflict in enumerate(conflict_flags):
                if not is_conflict:
                    continue
                row_num = i + 2
                for col_idx in range(1, dropdown_col_idx + 1):
                    cell = worksheet.cell(row=row_num, column=col_idx)
                    cell.fill = CONFLICT_FILL
                    cell.font = CONFLICT_FONT

            # Light auto-width so columns aren't squished on open.
            for col_cells in worksheet.iter_cols(min_col=1, max_col=n_cols):
                length = max((len(str(c.value)) for c in col_cells if c.value), default=10)
                worksheet.column_dimensions[col_cells[0].column_letter].width = min(length + 2, 40)
            worksheet.column_dimensions[dropdown_col_letter].width = 22

    buffer.seek(0)
    return buffer