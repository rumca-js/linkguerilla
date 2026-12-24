"""
Database routes and view controller for YAFR.

Implements DatabaseView for displaying database statistics, table row counts,
storage usage, table clearing actions, and remote database replacement.
"""

from flask import Blueprint, render_template
from linkarchivetools.services.database import DatabaseService
from yafr.config import Config
from yafr.db.session import get_engine, get_session

database_bp = Blueprint("database", __name__)


@database_bp.route("/database", methods=["GET"])
def database_view():
    """
    Renders DatabaseView displaying active SQLite storage metrics, table row counts,
    and administrative tools (clear caches, download & replace database).
    """
    session = get_session()
    db_info = DatabaseService(session=session).get_database_info(
        engine=get_engine(),
        default_title=Config.INSTANCE_TITLE,
        default_description=Config.INSTANCE_DESCRIPTION,
    )
    return render_template(
        "database/view.html",
        db_info=db_info,
    )
