"""
User Configuration Service for YAFR.

Provides business logic for retrieving, updating, and resetting per-user display
and pagination settings, applying UI presets, and ensuring the default user exists.
"""

import logging
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from linkarchivetools.services.configurationentry import ConfigurationEntryService
from linkarchivetools.model.definitions import UserConfig
from yafr.db.user_config_repository import UserConfigRepository

logger = logging.getLogger(__name__)


class UserConfigService:
    """
    Domain service for default user configuration operations.
    """

    @staticmethod
    def ensure_default_config(session: Optional[Session] = None) -> UserConfig:
        """
        Ensures the default User and UserConfig record exist with YAFR defaults.
        """
        repo = UserConfigRepository(session=session)
        return repo.get_config()

    @staticmethod
    def get_config_model(session: Optional[Session] = None) -> UserConfig:
        """
        Retrieves the active default UserConfig ORM instance.
        """
        repo = UserConfigRepository(session=session)
        return repo.get_config()

    @staticmethod
    def get_config_dict(session: Optional[Session] = None) -> Dict[str, Any]:
        """
        Returns all UserConfig attributes as a key-value dictionary.
        """
        repo = UserConfigRepository(session=session)
        return repo.to_dict()

    @staticmethod
    def update_config(
        data: Dict[str, Any], session: Optional[Session] = None
    ) -> UserConfig:
        """
        Updates multiple UserConfig attributes on the default user configuration.

        :param data: Key-value dictionary of settings to update
        :param session: Optional SQLAlchemy session
        :return: Updated UserConfig instance
        """
        repo = UserConfigRepository(session=session)
        logger.info("Updating user configuration with %d attributes", len(data))
        return repo.update_config(**data)

    @staticmethod
    def set_display_style(
        style: str, session: Optional[Session] = None
    ) -> UserConfig:
        """
        Sets the active display style theme ('style-dark' or 'style-light').
        """
        valid_styles = (
            ConfigurationEntryService.DISPLAY_STYLE_DARK,
            ConfigurationEntryService.DISPLAY_STYLE_LIGHT,
        )
        if style not in valid_styles:
            raise ValueError(f"Invalid display style: '{style}'")
        repo = UserConfigRepository(session=session)
        return repo.update_config(display_style=style)

    @staticmethod
    def set_display_type(
        display_type: str, session: Optional[Session] = None
    ) -> UserConfig:
        """
        Sets the active card layout type (gallery, standard, search-engine, etc.).
        """
        valid_types = (
            ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
            ConfigurationEntryService.DISPLAY_TYPE_STANDARD,
            ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
            ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
            ConfigurationEntryService.DISPLAY_TYPE_LINKS_ONLY,
            ConfigurationEntryService.DISPLAY_TYPE_ACCORDION,
            ConfigurationEntryService.DISPLAY_TYPE_COMPACT,
        )
        if display_type not in valid_types:
            raise ValueError(f"Invalid display type: '{display_type}'")
        repo = UserConfigRepository(session=session)
        return repo.update_config(display_type=display_type)

    @staticmethod
    def apply_preset(
        preset_name: str, session: Optional[Session] = None
    ) -> UserConfig:
        """
        Applies a predefined UI preset (Search Engine, Gallery, News).
        """
        repo = UserConfigRepository(session=session)
        return repo.apply_preset(preset_name)

    @staticmethod
    def reset_defaults(session: Optional[Session] = None) -> UserConfig:
        """
        Resets all UserConfig options to YAFR defaults.
        """
        repo = UserConfigRepository(session=session)
        return repo.reset_defaults()
