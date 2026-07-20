"""
Turns the {sub_division: DataFrame} groups from excel_processor.py into a
single Google Sheets file, one worksheet per sub division.

Auth: a Google Cloud service account (see /credentials/README.md for setup).
Sharing: since this is an internal tool with no login system, the created
sheet is shared however SHARE_MODE says (see .env.example) so someone can
actually open it.
"""

from __future__ import annotations

import os

import gspread
import pandas as pd
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SERVICE_ACCOUNT_FILE = os.environ.get(
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "credentials", "service_account.json"),
)

# "anyone" -> anyone with the link can edit (simplest for an internal tool).
# "email"  -> shared only with SHARE_WITH_EMAIL below.
SHARE_MODE = os.environ.get("SHARE_MODE", "anyone")
SHARE_WITH_EMAIL = os.environ.get("SHARE_WITH_EMAIL", "")

# Service accounts have 0 GB of their own Drive storage, so creating a
# spreadsheet with no folder_id fails with a 403 "storage quota exceeded"
# the moment it tries to save. Creating it inside a folder that a real
# Google account owns (and has shared with the service account as Editor)
# makes the file count against *that person's* quota instead.
DRIVE_FOLDER_ID = os.environ.get("DRIVE_FOLDER_ID", "")

# Google Sheets grid limits per worksheet.
MAX_ROWS = 5000
MAX_COLS = 26


class SheetsWriterError(Exception):
    pass


def _get_client() -> gspread.Client:
    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        raise SheetsWriterError(
            "Google service account credentials not found at "
            f"{SERVICE_ACCOUNT_FILE}. See credentials/README.md for setup."
        )
    creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    return gspread.authorize(creds)


def _safe_sheet_title(name: str) -> str:
    """Google Sheets worksheet titles can't contain []*?/\\: and are capped
    at 100 chars."""
    cleaned = "".join(c for c in name if c not in "[]*?/\\:")
    return cleaned.strip()[:100] or "Untitled"


def create_store_workbook(store_label: str, groups: dict[str, pd.DataFrame]) -> str:
    """Creates one spreadsheet titled after the store, with one worksheet
    per sub division. Returns the spreadsheet URL."""
    if not DRIVE_FOLDER_ID:
        raise SheetsWriterError(
            "DRIVE_FOLDER_ID is not set in .env. Create a folder in your "
            "own Google Drive, share it with the service account's email "
            "(from service_account.json) as Editor, and put the folder's "
            "ID (from its URL) into .env as DRIVE_FOLDER_ID. See README.md."
        )

    client = _get_client()

    spreadsheet = client.create(store_label, folder_id=DRIVE_FOLDER_ID)
    placeholder = spreadsheet.sheet1  # default "Sheet1", deleted at the end

    for sub_division, df in groups.items():
        rows = max(len(df) + 1, 2)
        cols = max(len(df.columns), 2)
        worksheet = spreadsheet.add_worksheet(
            title=_safe_sheet_title(sub_division),
            rows=min(rows, MAX_ROWS),
            cols=min(cols, MAX_COLS),
        )
        values = [df.columns.tolist()] + df.fillna("").astype(str).values.tolist()
        worksheet.update(values, value_input_option="RAW")
        worksheet.freeze(rows=1)
        worksheet.format("A1:Z1", {"textFormat": {"bold": True}})

    spreadsheet.del_worksheet(placeholder)

    if SHARE_MODE == "email" and SHARE_WITH_EMAIL:
        spreadsheet.share(SHARE_WITH_EMAIL, perm_type="user", role="writer")
    else:
        spreadsheet.share(None, perm_type="anyone", role="writer")

    return spreadsheet.url