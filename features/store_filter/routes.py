import json
import os
import threading
import time
import uuid

from flask import Blueprint, current_app, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from .excel_processor import STORES, ProcessingError, process_workbook
from .excel_writer import build_workbook

store_filter_bp = Blueprint(
    "store_filter", __name__, template_folder="../../templates"
)

ALLOWED_EXTENSIONS = {".xlsx", ".xls"}

# In-memory cache bridging the two-step flow: /inspect parses the workbook
# once and stashes the grouped data here; /build reads back only the sub
# divisions the user checked, so the upload never needs to be re-sent or
# re-parsed. Fine for an internal single-process tool; entries expire on
# their own so nothing needs manual cleanup.
_CACHE: dict[str, dict] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_TTL_SECONDS = 30 * 60


def _evict_expired_cache_entries() -> None:
    now = time.time()
    with _CACHE_LOCK:
        expired = [k for k, v in _CACHE.items() if now - v["created"] > _CACHE_TTL_SECONDS]
        for k in expired:
            del _CACHE[k]


def _store_label(store_value: str) -> str:
    for store in STORES:
        if store["value"] == store_value:
            return store["label"]
    return store_value.title()


@store_filter_bp.route("/", methods=["GET"])
def page():
    return render_template("store_filter.html", stores=STORES)


@store_filter_bp.route("/inspect", methods=["POST"])
def inspect():
    """Step 1: read the workbook, filter to the chosen store, and return
    the list of sub divisions found so the user can pick which to keep."""
    uploaded_file = request.files.get("excel_file")
    store_value = request.form.get("store_name", "")

    if not uploaded_file or uploaded_file.filename == "":
        return jsonify({"error": "Please choose an Excel file to upload."}), 400

    ext = os.path.splitext(uploaded_file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": "Please upload a .xlsx or .xls file."}), 400

    if not store_value:
        return jsonify({"error": "Please select a store."}), 400

    filename = f"{uuid.uuid4().hex}_{secure_filename(uploaded_file.filename)}"
    save_path = os.path.join(current_app.config["UPLOAD_DIR"], filename)
    uploaded_file.save(save_path)

    try:
        groups = process_workbook(save_path, store_value)
        store_label = _store_label(store_value)

        _evict_expired_cache_entries()
        token = uuid.uuid4().hex
        with _CACHE_LOCK:
            _CACHE[token] = {
                "store_label": store_label,
                "groups": groups,
                "created": time.time(),
            }

        return jsonify(
            {
                "token": token,
                "store": store_label,
                "sub_divisions": [
                    {"name": name, "count": len(df)} for name, df in groups.items()
                ],
            }
        )
    except ProcessingError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:  # noqa: BLE001 - surface unexpected errors to the UI
        return jsonify({"error": f"Something went wrong: {e}"}), 500
    finally:
        if os.path.exists(save_path):
            try:
                os.remove(save_path)
            except OSError as e:
                current_app.logger.warning(f"Could not delete temp file {save_path}: {e}")


@store_filter_bp.route("/build", methods=["POST"])
def build():
    """Step 2: take the token from /inspect plus the sub divisions the
    user checked, and return the Excel file containing only those."""
    data = request.get_json(silent=True) or {}
    token = data.get("token", "")
    selected = data.get("sub_divisions") or []

    with _CACHE_LOCK:
        entry = _CACHE.get(token)

    if not entry:
        return jsonify(
            {"error": "This session has expired. Please upload the workbook again."}
        ), 410

    if not selected:
        return jsonify({"error": "Select at least one sub division."}), 400

    all_groups = entry["groups"]
    groups = {name: df for name, df in all_groups.items() if name in selected}

    if not groups:
        return jsonify({"error": "None of the selected sub divisions were found."}), 400

    store_label = entry["store_label"]
    buffer = build_workbook(groups)

    download_name = f"{store_label.replace(' ', '_')}.xlsx"
    response = send_file(
        buffer,
        as_attachment=True,
        download_name=download_name,
        mimetype=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    response.headers["X-Store"] = store_label
    response.headers["X-Breakdown"] = json.dumps({k: len(v) for k, v in groups.items()})
    response.headers["Access-Control-Expose-Headers"] = "X-Store, X-Breakdown"
    return response