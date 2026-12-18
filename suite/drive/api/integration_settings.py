"""Wekona Drive integration settings (ONLYOFFICE / Stirling-PDF).

Kept in an independent Single DocType so upstream ``Drive Disk Settings`` and
``suite.drive.api.product.disk_settings`` stay byte-identical to the baseline.
Only site administrators (write access to Drive Disk Settings) can edit it.
"""

import frappe

from suite.drive.api.product import is_drive_site_admin

SETTINGS_DOCTYPE = "Drive Integration Settings"
JWT_SECRET_MASK = "********"


def _require_admin():
    if not is_drive_site_admin():
        raise frappe.PermissionError(frappe._("Only administrators can configure Office integration"))


def get_integration_settings():
    settings = frappe.get_single(SETTINGS_DOCTYPE)
    return {
        "onlyoffice_server_url": (settings.get("onlyoffice_server_url") or "").strip().rstrip("/"),
        "onlyoffice_jwt_secret": JWT_SECRET_MASK if settings.get("onlyoffice_jwt_secret") else "",
        "stirling_pdf_enabled": bool(settings.get("stirling_pdf_enabled")),
        "stirling_pdf_server_url": settings.get("stirling_pdf_server_url") or "",
        "stirling_pdf_api_key": JWT_SECRET_MASK if settings.get("stirling_pdf_api_key") else "",
    }


@frappe.whitelist()
def get_settings():
    _require_admin()
    settings = frappe.get_single(SETTINGS_DOCTYPE)
    return {
        "onlyoffice_server_url": (settings.get("onlyoffice_server_url") or "").strip().rstrip("/"),
        "onlyoffice_jwt_secret": JWT_SECRET_MASK if settings.get("onlyoffice_jwt_secret") else "",
    }


@frappe.whitelist(methods=["POST"])
def save_settings(
    onlyoffice_server_url: str | None = None,
    onlyoffice_jwt_secret: str | None = None,
):
    _require_admin()
    settings = frappe.get_single(SETTINGS_DOCTYPE)
    if onlyoffice_server_url is not None:
        settings.set("onlyoffice_server_url", (onlyoffice_server_url or "").strip().rstrip("/"))
    if onlyoffice_jwt_secret and onlyoffice_jwt_secret != JWT_SECRET_MASK:
        settings.set("onlyoffice_jwt_secret", onlyoffice_jwt_secret)
    settings.save(ignore_permissions=True)
    return {"saved": True}