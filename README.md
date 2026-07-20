# Sheet Tools (internal)

Upload an Excel workbook, get back an organized Excel file. No login/auth
— this is meant to run on an internal machine/server for your team only.

Each "use case" is a separate page/tool, kept in its own folder under
`features/` so new tools don't touch existing ones.

## Tool 01: Sub-Division Sheet Splitter

- Reads the `communicating` and `non communicating` sheets out of the
  uploaded workbook (other sheets are ignored).
- You pick a store (Chandapura, HSR Layout, Kanakapura, Magadi, Ramanagara).
- The app filters both sheets down to that store's rows, groups them by
  **Sub Division**, and hands you back a single `.xlsx` file — named after
  the store — with one worksheet per sub division, downloaded straight to
  your browser.

If you want it as a Google Sheet afterwards: drag the downloaded file into
Google Drive, right-click it, and choose **Open with -> Google Sheets**
(or use File -> Import in an existing Sheet). No API, no credentials.

## Project layout

```
app.py                       # Flask app, registers each tool's blueprint
features/
  store_filter/               # Tool 01 - everything for this use case lives here
    routes.py                 # Flask route (upload + file download)
    excel_processor.py        # pandas logic: read, filter, group
    excel_writer.py           # builds the multi-sheet .xlsx in memory
templates/                    # HTML (Jinja)
static/css, static/js         # styling + upload UI behavior
```

Adding a new tool later = a new folder under `features/`, a new template,
and one new line in `app.py` (`app.register_blueprint(...)`) plus an entry
in the `TOOLS` list — existing tools are untouched.

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000 — that's it, no credentials or config files
needed.

## Expected input format

The workbook should have (at least) sheets named `communicating` and
`non communicating` (case/spacing don't matter), each with these columns:

```
ID, Sub Division, Store name, Account ID, Meter No, Invoice Date,
Consumer Name, Address, Mobile No, Installation status
```

## Notes / things you may want to tweak later

- Uploaded files are deleted right after processing (see `finally` block
  in `routes.py`) — nothing is kept on disk.
- Store names and matching logic live in `features/store_filter/excel_processor.py`
  (`STORES` list) if you need to add/rename stores.
- Excel worksheet titles are capped at 31 characters (an Excel limit) and
  auto-disambiguated if two sub divisions would collapse to the same name
  after cleanup — see `_safe_sheet_title` in `excel_writer.py`.