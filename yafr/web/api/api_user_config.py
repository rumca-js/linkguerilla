"""
RESTful JSON API endpoints for User Configuration.

Manages per-user display styles, display types, alphas, presets, and pagination
settings stored in the userconfig table.
"""

import logging
from flask import Blueprint, jsonify, request
from linkarchivetools.services.userconfig import UserConfigService
from yafr.db import get_session
from yafr.web.shared import api_response

logger = logging.getLogger(__name__)

api_user_config_bp = Blueprint(
    "api_user_config", __name__, url_prefix="/api/user-config"
)


@api_user_config_bp.route("", methods=["GET"])
def get_user_config():
    """
    Retrieves the current default UserConfig as JSON.
    """
    try:
        session = get_session()
        data = UserConfigService(session=session).to_dict()
        return jsonify({"success": True, "user_config": data})
    except Exception as err:
        logger.error("Failed to fetch user configuration: %s", err)
        return api_response(success=False, error=str(err), status_code=500)


@api_user_config_bp.route("/style", methods=["POST"])
def update_style():
    """
    Quickly switches display style theme ('style-light' or 'style-dark').
    """
    try:
        payload = request.get_json(silent=True) or request.form.to_dict()
        display_style = payload.get("display_style", "").strip()

        if not display_style:
            return api_response(
                success=False,
                error="Field 'display_style' is required.",
                status_code=400,
            )

        session = get_session()
        user_config = UserConfigService(session=session).set_display_style(
            display_style
        )
        session.commit()
        return jsonify({"success": True, "display_style": user_config.display_style})
    except ValueError as val_err:
        return api_response(success=False, error=str(val_err), status_code=400)
    except Exception as err:
        logger.error("Failed to update user display style: %s", err)
        return api_response(success=False, error=str(err), status_code=500)


@api_user_config_bp.route("/display-type", methods=["POST"])
def update_display_type():
    """
    Switches entry layout card type ('gallery', 'standard', 'search-engine', etc.).
    """
    try:
        payload = request.get_json(silent=True) or request.form.to_dict()
        display_type = payload.get("display_type", "").strip()

        if not display_type:
            return api_response(
                success=False,
                error="Field 'display_type' is required.",
                status_code=400,
            )

        session = get_session()
        user_config = UserConfigService(session=session).set_display_type(display_type)
        session.commit()
        return jsonify({"success": True, "display_type": user_config.display_type})
    except ValueError as val_err:
        return api_response(success=False, error=str(val_err), status_code=400)
    except Exception as err:
        logger.error("Failed to update user display type: %s", err)
        return api_response(success=False, error=str(err), status_code=500)


@api_user_config_bp.route("/preset", methods=["POST"])
def apply_preset():
    """
    Applies a predefined UI display preset ('search-engine', 'gallery', or 'news').
    """
    try:
        payload = request.get_json(silent=True) or request.form.to_dict()
        preset_name = payload.get("preset", "").strip()

        if not preset_name:
            return api_response(
                success=False,
                error="Field 'preset' is required.",
                status_code=400,
            )

        session = get_session()
        user_config = UserConfigService(session=session).apply_preset(preset_name)
        session.commit()
        return jsonify(
            {
                "success": True,
                "preset": preset_name,
                "display_type": user_config.display_type,
                "message": f"Applied '{preset_name}' preset successfully.",
            }
        )
    except ValueError as val_err:
        return api_response(success=False, error=str(val_err), status_code=400)
    except Exception as err:
        logger.error("Failed to apply user preset: %s", err)
        return api_response(success=False, error=str(err), status_code=500)


@api_user_config_bp.route("/update", methods=["POST"])
def update_user_config():
    """
    Updates arbitrary UserConfig settings via JSON payload.
    """
    try:
        payload = request.get_json(silent=True) or request.form.to_dict()
        if not payload:
            return api_response(
                success=False,
                error="No user configuration payload provided.",
                status_code=400,
            )

        session = get_session()
        user_config = UserConfigService(session=session).update(payload)
        session.commit()
        return jsonify(
            {
                "success": True,
                "message": "User configuration updated successfully.",
                "display_style": user_config.display_style,
                "display_type": user_config.display_type,
            }
        )
    except Exception as err:
        logger.error("Failed to update user configuration: %s", err)
        return api_response(success=False, error=str(err), status_code=500)


@api_user_config_bp.route("/reset", methods=["POST"])
def reset_user_config():
    """
    Resets all UserConfig values to YAFR defaults.
    """
    try:
        session = get_session()
        UserConfigService(session=session).reset_defaults()
        session.commit()
        return jsonify(
            {
                "success": True,
                "message": "User configuration successfully reset to defaults.",
            }
        )
    except Exception as err:
        logger.error("Failed to reset user configuration: %s", err)
        return api_response(success=False, error=str(err), status_code=500)
