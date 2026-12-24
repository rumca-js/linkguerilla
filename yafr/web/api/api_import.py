"""
RESTful JSON API endpoints for Data Import management.

Provides endpoints to list files inside the configured import directory,
validate candidate import paths, and enqueue JOB_IMPORT_DATA tasks.
"""

import json
import logging
from flask import Blueprint, jsonify, request

from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataimport import (
    SUPPORTED_CONFLICT_STRATEGIES,
    SUPPORTED_IMPORT_TARGETS,
    ImportService,
)
from yafr.config import Config
from yafr.db import get_session

JOB_IMPORT_DATA = BackgroundJobService.JOB_IMPORT_DATA

logger = logging.getLogger(__name__)

api_import_bp = Blueprint("api_import", __name__, url_prefix="/api/import")


@api_import_bp.route("/files", methods=["GET"])
def list_import_files():
    """
    Lists JSON files and subdirectories available in the configured import directory.
    """
    try:
        import_service = ImportService(session=get_session())
        root = import_service.get_import_root(
            import_root=Config.get_import_dir(), create=True
        )
        entries = import_service.list_import_entries(import_root=root)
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
        import_service = ImportService(session=get_session())
        result = import_service.validate_path(
            raw_path=raw_path, import_root=Config.get_import_dir()
        )
        return jsonify(result), 200
    except (ValueError, FileNotFoundError, PermissionError) as err:
        return jsonify({"ok": False, "error": str(err)}), 400
    except Exception as err:
        logger.error("Unexpected error validating import path: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500


@api_import_bp.route("/enqueue", methods=["POST"])
def enqueue_import_job():
    """
    Validates target path and options, then enqueues a JOB_IMPORT_DATA task.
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
        import_service = ImportService(session=get_session())
        info = import_service.validate_path(
            raw_path=raw_path, import_root=Config.get_import_dir()
        )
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
        job_svc = BackgroundJobService(session=session)
        job_id = job_svc.create_single_job(
            job_name=JOB_IMPORT_DATA,
            subject=info["path"],
            args=args_json,
            priority=50,
        )
        if job_id is not None:
            session.commit()
        else:
            existing = job_svc.find_job(
                job=JOB_IMPORT_DATA,
                subject=info["path"],
                args=args_json,
            )
            job_id = existing.id if existing else None
        return jsonify(
            {
                "ok": True,
                "job_id": job_id,
                "job_type": JOB_IMPORT_DATA,
                "path": info["path"],
                "message": f"Import job #{job_id} enqueued for '{info['path']}'.",
            }
        ), 200
    except Exception as err:
        logger.error("Failed to enqueue import job: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500


@api_import_bp.route("/delete-file", methods=["POST"])
def delete_import_file():
    """
    Deletes a single file inside the dedicated import directory.
    """
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid JSON request body."}), 400

    raw_path = payload.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return jsonify({"ok": False, "error": "'path' is required."}), 400

    try:
        import_service = ImportService(session=get_session())
        result = import_service.delete_import_file(
            raw_path=raw_path, import_root=Config.get_import_dir()
        )
        return jsonify(result), 200
    except (ValueError, FileNotFoundError, PermissionError) as err:
        return jsonify({"ok": False, "error": str(err)}), 400
    except Exception as err:
        logger.error("Failed to delete import file: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500


@api_import_bp.route("/jobs", methods=["GET"])
def list_import_jobs():
    """
    Lists active/queued and recent historical JOB_IMPORT_DATA jobs.
    """
    try:
        session = get_session()
        job_svc = BackgroundJobService(session=session)
        active = job_svc.list_jobs(job_type=JOB_IMPORT_DATA, limit=50)
        history = job_svc.list_history(job_type=JOB_IMPORT_DATA, limit=20)
        return jsonify(
            {
                "ok": True,
                "active_jobs": [
                    {
                        "id": j.id,
                        "subject": j.subject,
                        "args": j.args,
                        "enabled": bool(j.enabled),
                        "errors": j.errors or 0,
                        "date_created": (
                            j.date_created.isoformat() if j.date_created else None
                        ),
                    }
                    for j in active
                ],
                "history": [
                    {
                        "id": h.id,
                        "subject": h.subject,
                        "status": getattr(h, "status", None),
                        "message": getattr(h, "message", None),
                        "date_created": (
                            h.date_created.isoformat() if h.date_created else None
                        ),
                    }
                    for h in history
                ],
            }
        ), 200
    except Exception as err:
        logger.error("Failed to list import jobs: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500
