"""
Import routes and view controller for YAFR.

Implements ImportView (/import) for browsing the dedicated import directory,
validating target files/directories, and enqueueing JOB_IMPORT_FROM_FILES jobs.
"""

from flask import Blueprint, render_template

from yafr.services.import_service import ImportService

import_bp = Blueprint("import_view", __name__)


@import_bp.route("/import", methods=["GET"])
def import_view():
    """
    Renders ImportView displaying the configured import directory,
    discoverable JSON files/subdirectories, and the import job form.
    """
    import_root = ImportService.get_import_root(create=True)
    import_entries = ImportService.list_import_entries(import_root=import_root)
    return render_template(
        "import/view.html",
        import_root=str(import_root),
        import_entries=import_entries,
    )
