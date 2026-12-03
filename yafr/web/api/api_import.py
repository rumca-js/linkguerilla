"""
RESTful JSON API endpoints for Data Import management.

Provides endpoints to list files inside the configured import directory,
validate candidate import paths, and enqueue JOB_IMPORT_FROM_FILES tasks.
"""

import json
import logging
from flask import Blueprint, jsonify, request

from yafr.db import get_session
from yafr.services.import_service import (
    SUPPORTED_CONFLICT_STRATEGIES,
    SUPPORTED_IMPORT_TARGETS,
    ImportService,
)
from yafr.services.job_service import JOB_IMPORT_FROM_FILES, JobService

logger = logging.getLogger(__name__)

api_import_bp = Blueprint("api_import", __name__, url_prefix="/api/import")


@api_import_bp.route("/files", methods=["GET"])
def list_import_files():
    """
    Lists JSON files and subdirectories available in the configured import directory.
    """
    try:
        root = ImportService.get_import_root(create=True)
        entries = ImportService.list_import_entries(import_root=root)
        return jsonify(
            {
                "ok": True,
                "import_root": str(root),
                "entries": entries,
            }
        ), 200
    except Exception as err:
        logger.error("Failed to list import directory: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500


@api_import_bp.route("/validate-path", methods=["POST"])
def validate_import_path():
    """
    Validates a file or directory path strictly inside the dedicated import directory.
    """
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid JSON request body."}), 400

    raw_path = payload.get("path")
    if raw_path is not None and not isinstance(raw_path, str):
        return jsonify({"ok": False, "error": "'path' must be a string."}), 400

    try:
        result = ImportService.validate_path(raw_path=raw_path)
        return jsonify(result), 200
    except (ValueError, FileNotFoundError, PermissionError) as err:
        return jsonify({"ok": False, "error": str(err)}), 400
    except Exception as err:
        logger.error("Unexpected error validating import path: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500


@api_import_bp.route("/enqueue", methods=["POST"])
def enqueue_import_job():
    """
    Validates target path and options, then enqueues a JOB_IMPORT_FROM_FILES task.
    """
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid JSON request body."}), 400

    raw_path = payload.get("path")
    if raw_path is not None and not isinstance(raw_path, str):
        return jsonify({"ok": False, "error": "'path' must be a string."}), 400

    target = str(payload.get("target") or "auto").strip().lower()
    if target not in SUPPORTED_IMPORT_TARGETS:
        return jsonify(
            {
                "ok": False,
                "error": f"Invalid target '{target}'. Must be one of {SUPPORTED_IMPORT_TARGETS}.",
            }
        ), 400

    conflict_strategy = str(payload.get("conflict_strategy") or "skip").strip().lower()
    if conflict_strategy not in SUPPORTED_CONFLICT_STRATEGIES:
        return jsonify(
            {
                "ok": False,
                "error": f"Invalid conflict_strategy '{conflict_strategy}'. Must be one of {SUPPORTED_CONFLICT_STRATEGIES}.",
            }
        ), 400

    try:
        info = ImportService.validate_path(raw_path=raw_path)
    except (ValueError, FileNotFoundError, PermissionError) as err:
        return jsonify({"ok": False, "error": str(err)}), 400
    except Exception as err:
        logger.error("Unexpected error validating import path: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500

    if info.get("file_count", 0) <= 0:
        return jsonify(
            {
                "ok": False,
                "error": f"No .json files found at '{info.get('path', '.')}'.",
            }
        ), 400

    try:
        args_json = json.dumps(
            {
                "target": target,
                "conflict_strategy": conflict_strategy,
            }
        )
        session = get_session()
        job = JobService.create_job(
            job=JOB_IMPORT_FROM_FILES,
            subject=info["path"],
            args=args_json,
            priority=50,
            session=session,
        )
        return jsonify(
            {
                "ok": True,
                "job_id": job.id,
                "job_type": JOB_IMPORT_FROM_FILES,
                "path": info["path"],
                "message": f"Import job #{job.id} enqueued for '{info['path']}'.",
            }
        ), 200
    except Exception as err:
        logger.error("Failed to enqueue import job: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500
