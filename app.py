"""
Entry point for the Excel -> Excel in-house tool.

This app is intentionally auth-free (internal use only). Each "use case"
lives in its own folder under features/, registered here as a Flask
Blueprint, so new pages can be added without touching existing ones.
"""

import os
from flask import Flask, render_template

from features.store_filter.routes import store_filter_bp
from features.remarks_updater.routes import remarks_updater_bp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_DIR"] = UPLOAD_DIR
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB upload cap

# Register feature blueprints. Add new tools here as they're built.
app.register_blueprint(store_filter_bp, url_prefix="/store-filter")
app.register_blueprint(remarks_updater_bp, url_prefix="/remarks-updater")

TOOLS = [
    {
        "name": "Sub-Division Sheet Splitter",
        "description": "Upload the meter status workbook, pick a store, "
        "get back an Excel file split into a tab per sub-division.",
        "url": "/store-filter",
        "available": True,
    },
    {
        "name": "Remarks Updater",
        "description": "Upload a master sheet plus one or more remarks "
        "sheets, get back the master sheet with remarks matched in by "
        "meter number.",
        "url": "/remarks-updater",
        "available": True,
    },
    # Future tools get appended here as their own dict.
]


@app.route("/")
def home():
    return render_template("index.html", tools=TOOLS)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)