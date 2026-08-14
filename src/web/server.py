"""
DocShield Web Application & Asynchronous Job Server.

Authored by Rohit.

Provides an asynchronous polling REST API and UI dashboard for document sanitization.
Pre-warms the neural and rule-based pipeline in memory upon startup to ensure low-latency requests.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from ..engine import SanitizationEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("docshield.web")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", BASE_DIR / "uploads"))
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", BASE_DIR / "outputs"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_FILE_EXTENSIONS = {".docx"}
MAX_TRACKED_JOBS = 50

_jobs_store: "OrderedDict[str, dict]" = OrderedDict()
_jobs_lock = threading.Lock()

# Expose global aliases for test suites
_jobs = _jobs_store
MAX_JOBS = MAX_TRACKED_JOBS

_global_engine: Optional[SanitizationEngine] = None


def get_sanitization_engine() -> SanitizationEngine:
    global _global_engine
    if _global_engine is None:
        logger.info("Initializing DocShield engine backend...")
        _global_engine = SanitizationEngine()
        logger.info("DocShield engine ready.")
    return _global_engine


def update_job_status(job_id: str, **fields) -> None:
    with _jobs_lock:
        _jobs_store.setdefault(job_id, {}).update(fields)


def _execute_async_sanitization(
    job_id: str,
    source_file: Path,
    target_file: Path,
    original_filename: str,
    output_filename: str,
) -> None:
    """Worker thread routine executing sanitization without blocking HTTP transport."""
    try:
        engine = get_sanitization_engine()
        outcome = engine.process(source_file, target_file)
    except Exception as exc:
        logger.exception("Sanitization failed for job %s", job_id)
        update_job_status(job_id, state="error", error=str(exc))
    else:
        update_job_status(
            job_id,
            state="done",
            original_filename=original_filename,
            output_filename=output_filename,
            download_url=f"/download/{output_filename}",
            summary={
                "entities_redacted": len(outcome.detections),
                "suppressed_by_policy": len(outcome.suppressed),
                "distinct_entities": len(outcome.mapping),
                "replacements": outcome.total_replacements,
                "images_redacted": len(outcome.image_findings),
                "defined_terms_learned": outcome.defined_terms_learned,
                "seconds": round(outcome.seconds, 1),
                "entity_counts": outcome.entity_counts,
            },
        )
    finally:
        source_file.unlink(missing_ok=True)


def create_app() -> Flask:
    template_dir = Path(__file__).resolve().parent / "templates"
    flask_app = Flask(__name__, template_folder=str(template_dir))
    flask_app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024

    @flask_app.route("/")
    def index():
        return render_template("index.html")

    @flask_app.route("/health")
    def health():
        return jsonify({
            "status": "healthy",
            "service": "docshield",
            "author": "Rohit",
            "version": "3.2.0",
        })

    @flask_app.route("/redact", methods=["POST"])
    def redact():
        uploaded_file = request.files.get("file")
        if uploaded_file is None or not uploaded_file.filename:
            return jsonify({"error": "No file payload received in request."}), 400

        sanitized_name = secure_filename(uploaded_file.filename)
        if Path(sanitized_name).suffix.lower() not in ALLOWED_FILE_EXTENSIONS:
            return jsonify({"error": "Unsupported file format. Only Microsoft Word (.docx) is supported."}), 400

        job_id = uuid.uuid4().hex[:8]
        temp_source_path = UPLOAD_DIR / f"{job_id}_{sanitized_name}"
        dest_filename = f"{Path(sanitized_name).stem}-sanitized-{job_id}.docx"
        dest_path = OUTPUT_DIR / dest_filename
        uploaded_file.save(temp_source_path)

        with _jobs_lock:
            while len(_jobs_store) >= MAX_TRACKED_JOBS:
                _jobs_store.popitem(last=False)
            _jobs_store[job_id] = {"state": "running", "started": time.time()}

        worker = threading.Thread(
            target=_execute_async_sanitization,
            args=(job_id, temp_source_path, dest_path, sanitized_name, dest_filename),
            daemon=True,
        )
        worker.start()

        return jsonify({
            "status": "accepted",
            "job_id": job_id,
            "status_url": f"/status/{job_id}",
        }), 202

    @flask_app.route("/status/<job_id>")
    def status(job_id: str):
        with _jobs_lock:
            job_record = _jobs_store.get(job_id)
            data = dict(job_record) if job_record else None

        if data is None:
            return jsonify({"state": "unknown"}), 404

        if data.get("state") == "running":
            data["elapsed"] = round(time.time() - data["started"], 1)

        data.pop("started", None)
        return jsonify(data)

    @flask_app.route("/download/<path:filename>")
    def download(filename: str):
        return send_from_directory(
            OUTPUT_DIR, secure_filename(filename), as_attachment=True
        )

    return flask_app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    app.run(host="0.0.0.0", port=port, debug=False)
