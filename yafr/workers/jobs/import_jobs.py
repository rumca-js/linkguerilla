"""
Import Background Job Handler for YAFR.

Handles JOB_IMPORT_DATA ('data-import'), delegating file/directory
parsing and database persistence to ImportService and recording audit summaries
in applogging.
"""

import json
import logging
from typing import Any, Dict

from sqlalchemy.orm import Session
from linkarchivetools.model.definitions import BackgroundJob
from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataimport import ImportService

from yafr.config import Config
from yafr.db.logging_repository import LoggingRepository
from yafr.workers.jobs.base import BaseJobHandler

logger = logging.getLogger(__name__)
JOB_IMPORT_DATA = BackgroundJobService.JOB_IMPORT_DATA


class ImportJobHandler(BaseJobHandler):
    """
    Handler for JOB_IMPORT_DATA ('data-import').

    Reads target path from job.subject (relative to the configured import directory)
    and JSON options ('target', 'conflict_strategy') from job.args.
    """

    job_types = (JOB_IMPORT_DATA, "JOB_IMPORT_DATA", "import-from-files")

    def execute(self, job: BackgroundJob, session: Session) -> Dict[str, Any]:
        """
        Executes a file/directory data import background task.

        :param job: BackgroundJob record
        :param session: Active SQLAlchemy session
        :return: Execution result dictionary
        """
        raw_path = (job.subject or ".").strip() or "."
        target = "auto"
        conflict_strategy = "skip"
        import_root = None
        delete_after_import = False

        if job.args and job.args.strip():
            try:
                parsed_args = json.loads(job.args)
                if isinstance(parsed_args, dict):
                    target = str(parsed_args.get("target") or "auto").strip()
                    conflict_strategy = str(
                        parsed_args.get("conflict_strategy") or "skip"
                    ).strip()
                    if parsed_args.get("import_root"):
                        import_root = str(parsed_args["import_root"]).strip()
                    delete_after_import = bool(
                        parsed_args.get("delete_after_import", False)
                    )
            except Exception as err:
                err_msg = f"Invalid JSON arguments for import job #{job.id}: {err}"
                LoggingRepository(session).log(
                    info_text="Import job failed (invalid arguments)",
                    detail_text=err_msg,
                    level=LoggingRepository.ERROR,
                )
                return {
                    "success": False,
                    "consume": True,
                    "status": "error",
                    "error": err_msg,
                }

        import_service = ImportService(session=session)
        resolved_root = import_root or Config.get_import_dir()

        try:
            summary = import_service.import_path(
                path=raw_path,
                target=target,
                conflict_strategy=conflict_strategy,
                import_root=resolved_root,
                commit=True,
            )
        except Exception as err:
            err_msg = f"Import failed for '{raw_path}': {err}"
            logger.warning(err_msg)
            LoggingRepository(session).log(
                info_text=f"Import failed for '{raw_path}'",
                detail_text=err_msg,
                level=LoggingRepository.ERROR,
            )
            return {
                "success": False,
                "consume": True,
                "status": "error",
                "error": err_msg,
            }

        imported = summary["imported"]
        skipped = summary["skipped"]
        failed = summary["failed"]
        files_processed = summary["files_processed"]

        if delete_after_import and files_processed > 0:
            try:
                resolved = import_service.resolve_import_path(
                    raw_path, import_root=resolved_root
                )
                if resolved.is_file():
                    resolved.unlink()
            except Exception as cleanup_err:
                logger.warning(
                    "Failed to delete processed batch import file '%s': %s",
                    raw_path,
                    cleanup_err,
                )
        msg = (
            f"Import completed for '{raw_path}': "
            f"{imported} imported, {skipped} skipped, {failed} failed "
            f"across {files_processed} file(s)."
        )

        log_level = (
            LoggingRepository.WARNING
            if (failed > 0 or summary.get("errors"))
            else LoggingRepository.NOTIFICATION
        )
        detail = (
            "\n".join(summary["errors"][:20]) if summary.get("errors") else msg
        )
        LoggingRepository(session).log(
            info_text=msg,
            detail_text=detail,
            level=log_level,
        )

        return {
            "success": True,
            "consume": True,
            "status": "completed",
            "message": msg,
            "imported": imported,
            "skipped": skipped,
            "failed": failed,
            "files_processed": files_processed,
            "errors": summary["errors"],
        }
