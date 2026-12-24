"""
RESTful JSON API endpoints for Data Export management.

Provides endpoints for DataExport profile CRUD, enqueueing JOB_DATA_EXPORT tasks,
listing generated files in Config.get_export_dir(), and safe file downloads.
"""

from datetime import time as dt_time
import logging
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, request, send_file

from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataexport import (
    SUPPORTED_EXPORT_DATA_MODES,
    SUPPORTED_EXPORT_TYPES,
    DataExportService,
)
from yafr.db import DataExportRepository, get_session

JOB_DATA_EXPORT = BackgroundJobService.JOB_DATA_EXPORT

logger = logging.getLogger(__name__)

api_export_bp = Blueprint("api_export", __name__, url_prefix="/api/export")

_BOOL_FIELDS = (
    "enabled",
    "export_entries",
    "export_entries_bookmarks",
    "export_entries_permanents",
    "export_sources",
    "export_keywords",
    "format_json",
    "format_md",
    "format_rss",
    "format_html",
    "format_sources_opml",
    "output_zip",
    "output_sqlite",
)


def _serialize_config(config: Any) -> Dict[str, Any]:
    return {
        "id": config.id,
        "enabled": bool(config.enabled),
        "export_type": config.export_type,
        "export_data": config.export_data,
        "local_path": config.local_path,
        "remote_path": config.remote_path,
        "credentials_id": config.credentials_id,
        "user_id": config.user_id,
        "export_time": (
            config.export_time.strftime("%H:%M:%S")
            if config.export_time is not None
            else None
        ),
        "export_entries": bool(config.export_entries),
        "export_entries_bookmarks": bool(config.export_entries_bookmarks),
        "export_entries_permanents": bool(config.export_entries_permanents),
        "export_sources": bool(config.export_sources),
        "export_keywords": bool(config.export_keywords),
        "format_json": bool(config.format_json),
        "format_md": bool(config.format_md),
        "format_rss": bool(config.format_rss),
        "format_html": bool(config.format_html),
        "format_sources_opml": bool(config.format_sources_opml),
        "output_zip": bool(config.output_zip),
        "output_sqlite": bool(config.output_sqlite),
    }


def _parse_export_time(raw_value: Any) -> Optional[dt_time]:
    if raw_value is None:
        return None
    if not isinstance(raw_value, str):
        raise ValueError("'export_time' must be a string in HH:MM or HH:MM:SS format.")
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    parts = cleaned.split(":")
    if len(parts) not in (2, 3):
        raise ValueError("'export_time' must be in HH:MM or HH:MM:SS format.")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        second = int(parts[2]) if len(parts) == 3 else 0
        return dt_time(hour=hour, minute=minute, second=second)
    except ValueError as err:
        raise ValueError(f"Invalid 'export_time': {err}") from err


def _extract_and_validate_fields(
    payload: Dict[str, Any], partial: bool = False
) -> Dict[str, Any]:
    fields: Dict[str, Any] = {}

    if not partial or "export_type" in payload:
        export_type = str(payload.get("export_type", "local")).strip().lower()
        if export_type not in SUPPORTED_EXPORT_TYPES:
            raise ValueError(
                f"Unsupported export_type '{export_type}'. Supported: {SUPPORTED_EXPORT_TYPES}."
            )
        fields["export_type"] = export_type

    if not partial or "export_data" in payload:
        export_data = str(payload.get("export_data", "notime")).strip().lower()
        if export_data not in SUPPORTED_EXPORT_DATA_MODES:
            raise ValueError(
                f"Unsupported export_data '{export_data}'. Supported: {SUPPORTED_EXPORT_DATA_MODES}."
            )
        fields["export_data"] = export_data

    if not partial or "local_path" in payload:
        raw_local = payload.get("local_path", "")
        if not isinstance(raw_local, str):
            raise ValueError("'local_path' must be a string.")
        cleaned_local = raw_local.strip()
        DataExportService(session=get_session()).resolve_export_path(cleaned_local)
        fields["local_path"] = cleaned_local

    if "remote_path" in payload:
        raw_remote = payload.get("remote_path")
        if raw_remote is None:
            fields["remote_path"] = ""
        elif not isinstance(raw_remote, str):
            raise ValueError("'remote_path' must be a string.")
        else:
            fields["remote_path"] = raw_remote.strip()

    if "export_time" in payload:
        fields["export_time"] = _parse_export_time(payload.get("export_time"))

    for bool_field in _BOOL_FIELDS:
        if bool_field in payload:
            fields[bool_field] = bool(payload[bool_field])

    return fields


@api_export_bp.route("/configs", methods=["GET"])
def list_export_configs():
    """Lists all DataExport configuration profiles."""
    session = get_session()
    configs = DataExportRepository(session).list_all()
    return jsonify({"ok": True, "configs": [_serialize_config(c) for c in configs]}), 200


@api_export_bp.route("/configs", methods=["POST"])
def create_export_config():
    """Creates a new DataExport configuration profile."""
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid JSON request body."}), 400

    try:
        fields = _extract_and_validate_fields(payload, partial=False)
    except ValueError as err:
        return jsonify({"ok": False, "error": str(err)}), 400

    session = get_session()
    repo = DataExportRepository(session)
    config = repo.create(**fields)
    repo.commit()
    return jsonify({"ok": True, "config": _serialize_config(config)}), 201


@api_export_bp.route("/configs/<int:config_id>", methods=["PUT"])
def update_export_config(config_id: int):
    """Updates an existing DataExport configuration profile."""
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid JSON request body."}), 400

    session = get_session()
    repo = DataExportRepository(session)
    config = repo.get_by_id(config_id)
    if config is None:
        return jsonify({"ok": False, "error": f"Config #{config_id} not found."}), 404

    try:
        fields = _extract_and_validate_fields(payload, partial=True)
    except ValueError as err:
        return jsonify({"ok": False, "error": str(err)}), 400

    updated = repo.update(config, **fields)
    repo.commit()
    return jsonify({"ok": True, "config": _serialize_config(updated)}), 200


@api_export_bp.route("/configs/<int:config_id>", methods=["DELETE"])
def delete_export_config(config_id: int):
    """Deletes a DataExport configuration profile."""
    session = get_session()
    repo = DataExportRepository(session)
    deleted = repo.delete(config_id)
    if not deleted:
        return jsonify({"ok": False, "error": f"Config #{config_id} not found."}), 404
    repo.commit()
    return jsonify({"ok": True, "deleted_id": config_id}), 200


@api_export_bp.route("/enqueue", methods=["POST"])
def enqueue_export_jobs():
    """Enqueues JOB_DATA_EXPORT background job(s)."""
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid JSON request body."}), 400

    session = get_session()
    repo = DataExportRepository(session)
    raw_config_id = payload.get("config_id")

    targets = []
    if raw_config_id is not None:
        try:
            config_id = int(raw_config_id)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "'config_id' must be an integer."}), 400

        config = repo.get_by_id(config_id)
        if config is None:
            return jsonify({"ok": False, "error": f"Config #{config_id} not found."}), 404
        if not config.enabled:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": f"Config #{config_id} is disabled and cannot be enqueued.",
                    }
                ),
                400,
            )
        targets = [config]
    else:
        targets = repo.list_enabled()
        if not targets:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": "No enabled DataExport configurations found.",
                    }
                ),
                400,
            )

    created_jobs = []
    job_svc = BackgroundJobService(session=session)
    any_created = False
    for cfg in targets:
        job_id = job_svc.create_single_job(
            job_name=JOB_DATA_EXPORT,
            subject=str(cfg.id),
            priority=50,
        )
        if job_id is not None:
            any_created = True
            job = job_svc.get(job_id)
        else:
            job = job_svc.find_job(
                job=JOB_DATA_EXPORT,
                subject=str(cfg.id),
            )
        created_jobs.append(
            {
                "id": job.id,
                "job_type": job.job,
                "subject": job.subject,
            }
        )
    if any_created:
        session.commit()

    return (
        jsonify(
            {
                "ok": True,
                "jobs": created_jobs,
                "message": f"Enqueued {len(created_jobs)} export job(s).",
            }
        ),
        201,
    )


@api_export_bp.route("/files", methods=["GET"])
def list_export_files():
    """Lists generated files and subdirectories inside Config.get_export_dir()."""
    try:
        export_service = DataExportService(session=get_session())
        root = export_service.get_export_root(create=True)
        entries = export_service.list_export_entries(export_root=root)
        return (
            jsonify(
                {
                    "ok": True,
                    "export_root": str(root),
                    "entries": entries,
                }
            ),
            200,
        )
    except Exception as err:
        logger.error("Failed to list export directory: %s", err)
        return jsonify({"ok": False, "error": str(err)}), 500


@api_export_bp.route("/download/<path:filepath>", methods=["GET"])
def download_export_file(filepath: str):
    """Streams a generated export file from Config.get_export_dir()."""
    try:
        resolved = DataExportService(session=get_session()).resolve_export_path(
            filepath, create_root=False
        )
    except ValueError as err:
        return jsonify({"ok": False, "error": str(err)}), 400

    if not resolved.is_file():
        return jsonify({"ok": False, "error": "File not found."}), 404

    return send_file(resolved, as_attachment=True, download_name=resolved.name)
