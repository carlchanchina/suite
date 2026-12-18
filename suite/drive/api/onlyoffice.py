"""Stable Frappe endpoint facade for the self-contained ONLYOFFICE extension.

Implementation lives in ``suite.drive.extensions.office.onlyoffice`` and can be
moved to a private L3 app later without changing frontend URLs or hooks.
"""

from suite.drive.extensions.office.onlyoffice import (
    CALLBACK_PATH,
    EDITABLE_FORMATS,
    OFFICE_FORMATS,
    READ_PATH,
    SESSION_HOURS,
    _callback_payload,
    _download_and_save,
    _get_office_file,
    _mint_token,
    _origin,
    _rewindable,
    _server_payload,
    _settings,
    _validate_download_url,
    _validate_saved_format,
    _validate_token,
    _write_back,
    authenticate_callback,
    get_config,
    read_file,
    save_document,
)

__all__ = [
    "CALLBACK_PATH",
    "EDITABLE_FORMATS",
    "OFFICE_FORMATS",
    "READ_PATH",
    "SESSION_HOURS",
    "authenticate_callback",
    "get_config",
    "read_file",
    "save_document",
]