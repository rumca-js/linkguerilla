"""
Export routes and view controller for YAFR.

Implements ExportView (/export) for managing DataExport profiles,
triggering JOB_DATA_EXPORT tasks, and browsing/downloading exported files.
"""

from flask import Blueprint, render_template

from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataexport import DataExportService
from yafr.db import DataExportRepository, get_session
from yafr.services.job_service import JobService

JOB_DATA_EXPORT = BackgroundJobService.JOB_DATA_EXPORT

export_bp = Blueprint("export_view", __name__)


@export_bp.route("/export", methods=["GET"])
def export_view():
    """Renders ExportView for DataExport profile management and file browsing."""
    session = get_session()
    export_service = DataExportService(session=session)
    export_root = export_service.get_export_root(create=True)
    export_entries = export_service.list_export_entries(export_root=export_root)
    export_configs = DataExportRepository(session).list_all()
    export_jobs = JobService.list_jobs(
        job_type=JOB_DATA_EXPORT, limit=50, session=session
    )
    export_history = JobService.list_history(
        job_type=JOB_DATA_EXPORT, limit=20, session=session
    )
    return render_template(
        "export/view.html",
        export_root=str(export_root),
        export_configs=export_configs,
        export_entries=export_entries,
        export_jobs=export_jobs,
        export_history=export_history,
    )
