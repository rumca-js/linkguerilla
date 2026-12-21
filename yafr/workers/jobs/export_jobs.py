"""
Export Background Job Handler for YAFR.

Handles JOB_DATA_EXPORT ('data-export'), delegating execution to DataExportService
and recording audit summaries in applogging.
"""

import json
import logging
from typing import Any, Dict

from sqlalchemy.orm import Session
from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataexport import DataExportService
from linkarchivetools.model.definitions import BackgroundJob

from yafr.db.data_export_repository import DataExportRepository
from yafr.db.logging_repository import LoggingRepository
from yafr.workers.jobs.base import BaseJobHandler

logger = logging.getLogger(__name__)
JOB_DATA_EXPORT = BackgroundJobService.JOB_DATA_EXPORT


class ExportJobHandler(BaseJobHandler):
    """
    Handler for JOB_DATA_EXPORT ('data-export').

    Reads DataExport.id from job.subject and optional overrides ('export_root',
    'batch_size') from job.args JSON.
    """

    job_types = (JOB_DATA_EXPORT, "JOB_DATA_EXPORT")

    def execute(self, job: BackgroundJob, session: Session) -> Dict[str, Any]:
        """Executes a DataExport background job."""
        raw_subject = (job.subject or "").strip()
        try:
            config_id = int(raw_subject)
        except (TypeError, ValueError):
            err_msg = f"Invalid DataExport ID in job.subject: '{raw_subject}'"
            LoggingRepository(session).log(
                info_text="Export job failed (invalid config ID)",
                detail_text=err_msg,
                level=LoggingRepository.ERROR,
            )
            return {
                "success": False,
                "consume": True,
                "status": "error",
                "error": err_msg,
            }

        export_root = None
        batch_size = None
        if job.args and job.args.strip():
            try:
                parsed_args = json.loads(job.args)
                if isinstance(parsed_args, dict):
                    if parsed_args.get("export_root"):
                        export_root = str(parsed_args["export_root"]).strip()
                    if parsed_args.get("batch_size") is not None:
                        batch_size = int(parsed_args["batch_size"])
            except Exception as err:
                err_msg = f"Invalid JSON arguments for export job #{job.id}: {err}"
                LoggingRepository(session).log(
                    info_text="Export job failed (invalid arguments)",
                    detail_text=err_msg,
                    level=LoggingRepository.ERROR,
                )
                return {
                    "success": False,
                    "consume": True,
                    "status": "error",
                    "error": err_msg,
                }

        config = DataExportRepository(session).get_by_id(config_id)
        if config is None:
            err_msg = f"DataExport config #{config_id} not found."
            logger.warning(err_msg)
            LoggingRepository(session).log(
                info_text=f"Export skipped: config #{config_id} not found",
                detail_text=err_msg,
                level=LoggingRepository.WARNING,
            )
            return {
                "success": False,
                "consume": True,
                "status": "error",
                "error": err_msg,
            }

        if not config.enabled:
            msg = f"DataExport config #{config_id} is disabled; skipping."
            logger.info(msg)
            LoggingRepository(session).log(
                info_text=f"Export skipped: config #{config_id} disabled",
                detail_text=msg,
                level=LoggingRepository.WARNING,
            )
            return {
                "success": True,
                "consume": True,
                "status": "skipped",
                "message": msg,
            }

        try:
            kwargs: Dict[str, Any] = {}
            if export_root is not None:
                kwargs["export_root"] = export_root
            if batch_size is not None:
                kwargs["batch_size"] = batch_size
            summary = DataExportService(session=session).run_export(config, **kwargs)
        except Exception as err:
            err_msg = f"Export failed for config #{config_id}: {err}"
            logger.warning(err_msg)
            LoggingRepository(session).log(
                info_text=f"Export failed for config #{config_id}",
                detail_text=err_msg,
                level=LoggingRepository.ERROR,
            )
            return {
                "success": False,
                "consume": True,
                "status": "error",
                "error": err_msg,
            }

        exported = summary["exported"]
        files_written = summary["files_written"]
        errors = summary.get("errors", [])
        detail = (
            f"Export config #{config_id} ({config.export_data}) finished: "
            f"exported={exported}, files_written={files_written}"
        )
        if errors:
            detail += f", warnings={len(errors)} ({'; '.join(errors)})"

        LoggingRepository(session).log(
            info_text=f"Export completed for config #{config_id}: {exported} entries",
            detail_text=detail,
            level=LoggingRepository.WARNING if errors else LoggingRepository.NOTIFICATION,
        )

        return {
            "success": True,
            "consume": True,
            "status": "completed",
            "summary": summary,
        }
