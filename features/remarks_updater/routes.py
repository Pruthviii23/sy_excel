import json
import os
import uuid

from flask import Blueprint, current_app, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from .excel_processor import (
    RemarksError,
    build_updated_master,
    load_master,
    load_remarks_entries,
)
from .excel_writer import build_workbook

remarks_updater_bp = Blueprint(
    "remarks_updater", __name__, template_folder="../../templates"
)

ALLOWED_EXTENSIONS = {".xlsx", ".xls"}


def _ext_ok(filename: str) -> bool:
    return os.path.splitext(filename)[1].lower() in ALLOWED_EXTENSIONS


@remarks_updater_bp.route("/", methods=["GET"])
def page():
    return render_template("remarks_updater.html")


@remarks_updater_bp.route("/process", methods=["POST"])
def process():
    master_file = request.files.get("master_file")
    remarks_files = [f for f in request.files.getlist("remarks_files") if f.filename]

    if not master_file or master_file.filename == "":
        return jsonify({"error": "Please upload the master sheet."}), 400
    if not remarks_files:
        return jsonify({"error": "Please upload at least one remarks sheet."}), 400

    if not _ext_ok(master_file.filename):
        return jsonify({"error": "Master sheet must be a .xlsx or .xls file."}), 400
    for f in remarks_files:
        if not _ext_ok(f.filename):
            return jsonify({"error": f"'{f.filename}' isn't a .xlsx or .xls file."}), 400

    upload_dir = current_app.config["UPLOAD_DIR"]
    saved_paths = []

    master_path = os.path.join(
        upload_dir, f"{uuid.uuid4().hex}_{secure_filename(master_file.filename)}"
    )
    master_file.save(master_path)
    saved_paths.append(master_path)

    remarks_paths = []
    for f in remarks_files:
        path = os.path.join(
            upload_dir, f"{uuid.uuid4().hex}_{secure_filename(f.filename)}"
        )
        f.save(path)
        saved_paths.append(path)
        remarks_paths.append((f.filename, path))

    try:
        master_sheets = load_master(master_path)
        entries_by_meter, warnings = load_remarks_entries(remarks_paths)
        updated_sheets, stats = build_updated_master(master_sheets, entries_by_meter)
        buffer = build_workbook(updated_sheets)

        response = send_file(
            buffer,
            as_attachment=True,
            download_name="Updated_Master_Sheet.xlsx",
            mimetype=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )
        response.headers["X-Stats"] = json.dumps(stats)
        response.headers["X-Warnings"] = json.dumps(warnings)
        response.headers["Access-Control-Expose-Headers"] = "X-Stats, X-Warnings"
        return response

    except RemarksError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:  # noqa: BLE001 - surface unexpected errors to the UI
        return jsonify({"error": f"Something went wrong: {e}"}), 500
    finally:
        for path in saved_paths:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError as e:
                    current_app.logger.warning(f"Could not delete temp file {path}: {e}")