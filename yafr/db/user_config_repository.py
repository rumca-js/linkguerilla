"""
User Configuration Repository for YAFR.

Manages per-user display and pagination settings persisted in the userconfig table,
such as themes, display styles, alpha transparencies, and page sizes.
"""

import logging
from typing import Any, Optional, Tuple
from sqlalchemy.orm import Session
from linkarchivetools.services.configurationentry import ConfigurationEntryService
from linkarchivetools.model.definitions import UserConfig
from linkarchivetools.services.userconfig import UserConfigService as LinkUserConfigService
from yafr.db.base_repository import BaseRepository

logger = logging.getLogger(__name__)

USER_CONFIG_DEFAULTS = {
    "time_zone": -100,
    "display_style": ConfigurationEntryService.DISPLAY_STYLE_DARK,
    "display_type": ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
    "show_icons": True,
    "small_icons": False,
    "thumbnails_as_icons": True,
    "entries_direct_links": False,
    "highlight_bookmarks": True,
    "click_behavior_modal_window": True,
    "links_per_page": 25,
    "sources_per_page": 25,
    "entries_visit_alpha": 0.6,
    "entries_dead_alpha": 0.4,
}

USER_CONFIG_FIELDS = frozenset(USER_CONFIG_DEFAULTS.keys())


def coerce_column_value(column: Any, value: Any) -> Any:
    """Coerces a raw value to match the SQLAlchemy column type."""
    col_type = str(column.type)
    if "BOOLEAN" in col_type:
        if isinstance(value, str):
            return value.lower() in ("true", "1", "yes", "on", "t")
        return bool(value)
    if "INTEGER" in col_type:
        return int(value)
    if "FLOAT" in col_type:
        return float(value)
    return str(value) if value is not None else ""


class UserConfigRepository(BaseRepository[UserConfig]):
    """
    Data access repository for default user configuration entries.
    """

    DEFAULTS = USER_CONFIG_DEFAULTS

    def __init__(self, session: Optional[Session] = None) -> None:
        super().__init__(session=session)

    def get_config(self) -> UserConfig:
        """
        Retrieves the default UserConfig record, initializing YAFR defaults if unset.

        :return: Active default UserConfig instance
        """
        user_config = LinkUserConfigService(self.session).get_default_config()
        if not user_config.display_style and not user_config.display_type:
            for key, value in USER_CONFIG_DEFAULTS.items():
                setattr(user_config, key, value)
            self.session.commit()
            logger.info("Initialized YAFR defaults on UserConfig (id=%s)", user_config.id)
        return user_config

    def to_dict(self) -> dict:
        """
        Serializes active UserConfig attributes into a dictionary.

        :return: Dict representation of UserConfig attributes
        """
        user_config = self.get_config()
        return {
            col.name: getattr(user_config, col.name)
            for col in UserConfig.__table__.columns
        }

    def update_config(self, **kwargs) -> UserConfig:
        """
        Updates fields on the default UserConfig with automatic type coercion.

        :param kwargs: Key-value attributes to update
        :return: Updated UserConfig instance
        """
        user_config = self.get_config()
        columns = UserConfig.__table__.columns
        for key, value in kwargs.items():
            if key in columns:
                try:
                    setattr(user_config, key, coerce_column_value(columns[key], value))
                except (ValueError, TypeError):
                    continue
            else:
                logger.warning("UserConfig has no attribute '%s'", key)

        self.session.commit()
        return user_config

    def apply_preset(self, preset_name: str) -> UserConfig:
        """
        Applies a predefined UI display preset (Search Engine, Gallery, News).

        :param preset_name: 'search-engine', 'gallery', or 'news'
        :return: Updated UserConfig instance
        """
        preset_key = preset_name.lower().replace(" ", "-").replace("_", "-")
        if preset_key in ("search-engine", "search"):
            return self.update_config(
                display_type=ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
                show_icons=False,
                thumbnails_as_icons=False,
                small_icons=True,
                click_behavior_modal_window=False,
            )
        if preset_key == "gallery":
            return self.update_config(
                display_type=ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
                show_icons=True,
                thumbnails_as_icons=True,
                small_icons=False,
                click_behavior_modal_window=True,
            )
        if preset_key in ("news", "content-centric"):
            return self.update_config(
                display_type=ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
                show_icons=True,
                thumbnails_as_icons=True,
                small_icons=True,
                click_behavior_modal_window=False,
            )
        raise ValueError(f"Unknown preset name: '{preset_name}'")

    def reset_defaults(self) -> UserConfig:
        """
        Resets all UserConfig display and pagination options to YAFR defaults.

        :return: Reset UserConfig instance
        """
        return self.update_config(**USER_CONFIG_DEFAULTS)

    def get_display_style(self) -> str:
        """
        Returns the active display theme style (e.g., 'style-dark', 'style-light').
        """
        user_config = self.get_config()
        return user_config.display_style or ConfigurationEntryService.DISPLAY_STYLE_DARK

    def get_display_type(self) -> str:
        """
        Returns the active layout card type (e.g., 'gallery', 'standard', 'search-engine').
        """
        user_config = self.get_config()
        return user_config.display_type or ConfigurationEntryService.DISPLAY_TYPE_GALLERY

    def get_alphas(self) -> Tuple[float, float]:
        """
        Returns the configured transparency alphas for visited and dead entries.

        :return: Tuple of (entries_visit_alpha, entries_dead_alpha)
        """
        user_config = self.get_config()
        visit_alpha = float(
            user_config.entries_visit_alpha
            if user_config.entries_visit_alpha is not None
            else 0.6
        )
        dead_alpha = float(
            user_config.entries_dead_alpha
            if user_config.entries_dead_alpha is not None
            else 0.4
        )
        return visit_alpha, dead_alpha
