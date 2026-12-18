"""Wekona Drive integration settings for ONLYOFFICE and Stirling-PDF.

Kept in a dedicated Single DocType so the upstream Drive settings and storage
configuration remain unchanged.
"""

from __future__ import annotations

import frappe

from suite.drive._core.errors import DriveForbidden
from suite.drive.framework import is_drive_admin

SETTINGS_DOCTYPE = "Drive Integration Settings"
SECRET_MASK = "********"


def require_integration_admin() -> None:
    if not is_drive_admin():
        raise DriveForbidden(frappe._("Only administrators can configure integrations"))


def integration_settings() -> dict:
    settings = frappe.get_single(SETTINGS_DOCTYPE)
    return {
        "onlyoffice_server_url": (settings.get("onlyoffice_server_url") or "").strip().rstrip("/"),
        "onlyoffice_jwt_secret_configured": bool(settings.get("onlyoffice_jwt_secret")),
        "stirling_pdf_enabled": bool(settings.get("stirling_pdf_enabled")),
        "stirling_pdf_server_url": (settings.get("stirling_pdf_server_url") or "").strip(),
        "stirling_pdf_api_key_configured": bool(settings.get("stirling_pdf_api_key")),
    }


@frappe.whitelist()
def get_settings() -> dict:
    require_integration_admin()
    settings = frappe.get_single(SETTINGS_DOCTYPE)
    return {
        "onlyoffice_server_url": (settings.get("onlyoffice_server_url") or "").strip().rstrip("/"),
        "onlyoffice_jwt_secret": SECRET_MASK if settings.get("onlyoffice_jwt_secret") else "",
        "stirling_pdf_enabled": bool(settings.get("stirling_pdf_enabled")),
        "stirling_pdf_server_url": (settings.get("stirling_pdf_server_url") or "").strip(),
        "stirling_pdf_api_key": SECRET_MASK if settings.get("stirling_pdf_api_key") else "",
        "stirling_pdf_api_key_configured": bool(settings.get("stirling_pdf_api_key")),
    }


@frappe.whitelist(methods=["POST"])
def save_settings(
    onlyoffice_server_url: str | None = None,
    onlyoffice_jwt_secret: str | None = None,
    stirling_pdf_enabled: bool | int | None = None,
    stirling_pdf_server_url: str | None = None,
    stirling_pdf_api_key: str | None = None,
) -> dict:
    require_integration_admin()
    settings = frappe.get_single(SETTINGS_DOCTYPE)
    if onlyoffice_server_url is not None:
        settings.set("onlyoffice_server_url", (onlyoffice_server_url or "").strip().rstrip("/"))
    if onlyoffice_jwt_secret and onlyoffice_jwt_secret != SECRET_MASK:
        settings.set("onlyoffice_jwt_secret", onlyoffice_jwt_secret)
    if stirling_pdf_enabled is not None:
        settings.set("stirling_pdf_enabled", frappe.utils.cint(stirling_pdf_enabled))
    if stirling_pdf_server_url is not None:
        raw_url = (stirling_pdf_server_url or "").strip()
        if raw_url:
            from suite.drive.extensions.pdf.engine import EngineError, validate_url

            try:
                raw_url = validate_url(raw_url)
            except EngineError as error:
                frappe.throw(frappe._(str(error)))
        settings.set("stirling_pdf_server_url", raw_url)
    if stirling_pdf_api_key and stirling_pdf_api_key != SECRET_MASK:
        settings.set("stirling_pdf_api_key", stirling_pdf_api_key)
    if frappe.utils.cint(settings.get("stirling_pdf_enabled")) and not settings.get(
        "stirling_pdf_server_url"
    ):
        frappe.throw(frappe._("Stirling-PDF server URL is required"))
    settings.save(ignore_permissions=True)
    return {"saved": True}
