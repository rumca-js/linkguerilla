"""
Import routes and view controller for YAFR.

Implements ImportView (/import) for browsing the dedicated import directory,
validating target files/directories, and enqueueing JOB_IMPORT_DATA jobs.
"""

from flask import Blueprint, render_template

from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataimport import ImportService
from yafr.config import Config
from yafr.db import get_session

JOB_IMPORT_DATA = BackgroundJobService.JOB_IMPORT_DATA

import_bp = Blueprint("import_view", __name__)


@import_bp.route("/import", methods=["GET"])
def import_view():
    """
    Renders ImportView displaying the configured import directory,
    discoverable JSON files/subdirectories, the import job form,
    and active/recent import jobs.
    """
    session = get_session()
    import_service = ImportService(session=session)
    import_root = import_service.get_import_root(
        import_root=Config.get_import_dir(), create=True
    )
    import_entries = import_service.list_import_entries(import_root=import_root)
    job_svc = BackgroundJobService(session=session)
    import_jobs = job_svc.list_jobs(job_type=JOB_IMPORT_DATA, limit=50)
    import_history = job_svc.list_history(job_type=JOB_IMPORT_DATA, limit=20)
    return render_template(
        "import/view.html",
        import_root=str(import_root),
        import_entries=import_entries,
        import_jobs=import_jobs,
        import_history=import_history,
    )
