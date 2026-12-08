"""
DataExport Repository Implementation for YAFR.

Manages DataExport configuration profiles in the ``dataexport`` SQLite table.
"""

import logging
from typing import Any, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session
from linkarchivetools.model.definitions import DataExport

from yafr.db.base_repository import BaseRepository

logger = logging.getLogger(__name__)


class DataExportRepository(BaseRepository[DataExport]):
    """
    Data access repository for DataExport configuration profiles.
    """

    def __init__(self, session: Optional[Session] = None) -> None:
        super().__init__(session=session)

    def get_by_id(self, config_id: int) -> Optional[DataExport]:  # type: ignore[override]
        """Retrieves a DataExport profile by primary key ID."""
        return super().get_by_id(DataExport, config_id)

    def list_all(  # type: ignore[override]
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[DataExport]:
        """Lists all DataExport profiles ordered by ID."""
        stmt = select(DataExport).order_by(DataExport.id.asc())
        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.execute(stmt).scalars().all())

    def list_enabled(self) -> List[DataExport]:
        """Lists all enabled DataExport profiles ordered by ID."""
        stmt = (
            select(DataExport)
            .where(DataExport.enabled.is_(True))
            .order_by(DataExport.id.asc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def list_scheduled(self) -> List[DataExport]:
        """Lists all enabled DataExport profiles with a configured export_time."""
        stmt = (
            select(DataExport)
            .where(
                DataExport.enabled.is_(True),
                DataExport.export_time.is_not(None),
            )
            .order_by(DataExport.id.asc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def create(self, **kwargs: Any) -> DataExport:
        """Creates and flushes a new DataExport profile with safe defaults."""
        defaults = {
            "enabled": True,
            "export_type": "local",
            "export_data": "notime",
            "local_path": "",
            "remote_path": "",
            "credentials_id": None,
            "user_id": None,
            "export_time": None,
            "export_entries": True,
            "export_entries_bookmarks": False,
            "export_entries_permanents": False,
            "export_sources": False,
            "export_keywords": False,
            "format_json": True,
            "format_md": False,
            "format_rss": False,
            "format_html": False,
            "format_sources_opml": False,
            "output_zip": False,
            "output_sqlite": False,
        }
        defaults.update(kwargs)
        config = DataExport(**defaults)
        return self.add(config)

    def update(self, config: DataExport, **kwargs: Any) -> DataExport:  # type: ignore[override]
        """Updates fields on an existing DataExport profile and flushes."""
        for key, value in kwargs.items():
            if hasattr(config, key):
                setattr(config, key, value)
        return super().update(config)

    def delete(self, config_id_or_entity: Any) -> bool:  # type: ignore[override]
        """Deletes a DataExport profile by ID or entity instance."""
        if isinstance(config_id_or_entity, int):
            entity = self.get_by_id(config_id_or_entity)
            if entity is None:
                return False
            super().delete(entity)
            return True
        super().delete(config_id_or_entity)
        return True
