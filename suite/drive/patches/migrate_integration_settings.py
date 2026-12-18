"""Move ONLYOFFICE / Stirling-PDF settings off the upstream Drive Disk Settings DocType.

Existing sites stored these values in ``tabSingles`` / ``__Auth`` under
``Drive Disk Settings``. Copy them once into ``Drive Integration Settings``;
leave the old rows in place so a rollback to the previous suite SHA still sees
the original values. The patch is idempotent and safe on fresh installs.
"""

import frappe
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password, set_encrypted_password

OLD_DOCTYPE = "Drive Disk Settings"
NEW_DOCTYPE = "Drive Integration Settings"
VALUE_FIELDS = (
    "onlyoffice_server_url",
    "stirling_pdf_enabled",
    "stirling_pdf_server_url",
)
PASSWORD_FIELDS = (
    "onlyoffice_jwt_secret",
    "stirling_pdf_api_key",
)


def _set_new_value(field, value):
    if field == "stirling_pdf_enabled":
        # The new Single DocType defaults this Check to 0, so "non-empty" is not
        # a reliable indicator that the value was already configured.
        if cint(value) and not cint(frappe.db.get_single_value(NEW_DOCTYPE, field)):
            frappe.db.set_single_value(NEW_DOCTYPE, field, cint(value), update_modified=False)
        return

    if frappe.db.get_single_value(NEW_DOCTYPE, field) in (None, ""):
        frappe.db.set_single_value(NEW_DOCTYPE, field, value, update_modified=False)


def _store_password(field, password):
    set_encrypted_password(NEW_DOCTYPE, NEW_DOCTYPE, password, field)
    # Match Frappe's Document._save_passwords(): Password fields keep a dummy
    # mask in tabSingles while the encrypted value lives in __Auth. Without this
    # row, settings.get(field) is None and callers skip get_password().
    frappe.db.set_single_value(NEW_DOCTYPE, field, "*" * len(password), update_modified=False)


def _legacy_password(field):
    try:
        password = get_decrypted_password(OLD_DOCTYPE, OLD_DOCTYPE, field, raise_exception=False)
    except Exception:
        # Old field is already gone from DocType meta; fall back to raw storage below.
        password = None
    if password:
        return password

    old_value = frappe.db.sql(
        """SELECT value FROM `tabSingles` WHERE doctype=%s AND field=%s""",
        (OLD_DOCTYPE, field),
    )
    if old_value and old_value[0][0] and "".join(set(old_value[0][0])) != "*":
        return old_value[0][0]
    return None


def execute():
    old_values = dict(
        frappe.db.sql(
            """SELECT field, value FROM `tabSingles` WHERE doctype=%s AND field IN %s""",
            (OLD_DOCTYPE, VALUE_FIELDS),
        )
    )
    for field, value in old_values.items():
        if value in (None, ""):
            continue
        _set_new_value(field, value)

    for field in PASSWORD_FIELDS:
        try:
            password = get_decrypted_password(NEW_DOCTYPE, NEW_DOCTYPE, field, raise_exception=False)
        except Exception:
            password = None
        if password:
            # Repair a mask missing from earlier partial migrations.
            if not frappe.db.get_single_value(NEW_DOCTYPE, field):
                frappe.db.set_single_value(NEW_DOCTYPE, field, "*" * len(password), update_modified=False)
            continue

        password = _legacy_password(field)
        if password:
            _store_password(field, password)
