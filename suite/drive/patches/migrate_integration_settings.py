"""Move ONLYOFFICE / Stirling-PDF settings off the upstream Drive Disk Settings DocType.

Existing sites stored these values in ``tabSingles`` / ``__Auth`` under
``Drive Disk Settings``. Copy them once into ``Drive Integration Settings``;
leave the old rows in place so a rollback to the previous suite SHA still sees
the original values. The patch is idempotent and safe on fresh installs.
"""

import frappe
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


def execute():
    old_values = dict(
        frappe.db.sql(
            """SELECT field, value FROM `tabSingles` WHERE doctype=%s AND field IN %s""",
            (OLD_DOCTYPE, VALUE_FIELDS),
        )
    )
    for field, value in old_values.items():
        if value in (None, "") or frappe.db.get_single_value(NEW_DOCTYPE, field) not in (None, ""):
            continue
        frappe.db.set_single_value(NEW_DOCTYPE, field, value, update_modified=False)

    for field in PASSWORD_FIELDS:
        try:
            if get_decrypted_password(NEW_DOCTYPE, NEW_DOCTYPE, field, raise_exception=False):
                continue
            password = get_decrypted_password(OLD_DOCTYPE, OLD_DOCTYPE, field, raise_exception=False)
        except Exception:
            # Old field is already gone from DocType meta; fall back to raw storage below.
            password = None
        if password:
            set_encrypted_password(NEW_DOCTYPE, NEW_DOCTYPE, password, field)
            continue
        old_value = frappe.db.sql(
            """SELECT value FROM `tabSingles` WHERE doctype=%s AND field=%s""",
            (OLD_DOCTYPE, field),
        )
        if old_value and old_value[0][0] and old_value[0][0] != "********":
            frappe.db.set_single_value(NEW_DOCTYPE, field, old_value[0][0], update_modified=False)