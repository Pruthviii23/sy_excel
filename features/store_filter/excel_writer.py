"""
Turns the {sub_division: DataFrame} groups from excel_processor.py into a
single Excel workbook in memory, one worksheet per sub division.

No Google API, no credentials, no quota issues. The user downloads this
.xlsx and converts it to Google Sheets themselves (drag into Drive ->
"Open with Google Sheets", or File -> Import in Sheets).
"""

from __future__ import annotations

import io

import pandas as pd
from openpyxl.styles import Font

# Excel worksheet title limits: 31 chars max, and can't contain []*?/\\:
_INVALID_CHARS = set('[]*?/\\:')


def _safe_sheet_title(name: str, used_titles: set[str]) -> str:
    cleaned = "".join(c for c in name if c not in _INVALID_CHARS).strip()
    cleaned = cleaned[:31] or "Untitled"

    # Excel sheet titles must be unique; disambiguate if two sub divisions
    # collapse to the same cleaned name.
    title = cleaned
    suffix = 2
    while title in used_titles:
        suffix_str = f" ({suffix})"
        title = cleaned[: 31 - len(suffix_str)] + suffix_str
        suffix += 1

    used_titles.add(title)
    return title


def build_workbook(groups: dict[str, pd.DataFrame]) -> io.BytesIO:
    """Builds the workbook and returns it as an in-memory buffer, ready to
    be sent as a file download."""
    buffer = io.BytesIO()
    used_titles: set[str] = set()

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sub_division, df in groups.items():
            sheet_title = _safe_sheet_title(sub_division, used_titles)
            df.to_excel(writer, sheet_name=sheet_title, index=False)

            worksheet = writer.sheets[sheet_title]
            worksheet.freeze_panes = "A2"
            for cell in worksheet[1]:
                cell.font = Font(bold=True)

            # Light auto-width so columns aren't squished on open.
            for col_cells in worksheet.columns:
                length = max((len(str(c.value)) for c in col_cells if c.value), default=10)
                worksheet.column_dimensions[col_cells[0].column_letter].width = min(length + 2, 40)

    buffer.seek(0)
    return buffer