"""
Import routes and view controller for YAFR.

Implements ImportView (/import) for browsing the dedicated import directory,
validating target files/directories, and enqueueing JOB_IMPORT_DATA jobs.
"""

from flask import Blueprint, render_template

from linkarchivetools.services.backgroundjobs import BackgroundJobService
from yafr.db import get_session
from yafr.services.import_service import ImportService
from yafr.services.job_service import JobService

JOB_IMPORT_DATA = BackgroundJobService.JOB_IMPORT_DATA

import_bp = Blueprint("import_view", __name__)


@import_bp.route("/import", methods=["GET"])
def import_view():
    """
    Renders ImportView displaying the configured import directory,
    discoverable JSON files/subdirectories, the import job form,
    and active/recent import jobs.
    """
    import_root = ImportService.get_import_root(create=True)
    import_entries = ImportService.list_import_entries(import_root=import_root)
    session = get_session()
    import_jobs = JobService.list_jobs(
        job_type=JOB_IMPORT_DATA, limit=50, session=session
    )
    import_history = JobService.list_history(
        job_type=JOB_IMPORT_DATA, limit=20, session=session
    )
    return render_template(
        "import/view.html",
        import_root=str(import_root),
        import_entries=import_entries,
        import_jobs=import_jobs,
        import_history=import_history,
    )
