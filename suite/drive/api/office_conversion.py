"""Drive upload → native Writer/Sheets conversion audit API.

The browser owns the parsing (mammoth / SheetJS); this API only records the
source→output relationship. Every pair is re-validated server-side so a client
cannot claim a conversion that would expose content to a wider audience or
overwrite someone else's document.
"""

import frappe

from suite.drive.api.office_conversion_rules import (
    KINDS,
    MAX_ERROR_LENGTH,
    STATUSES,
    ConversionRuleError,
    clean_warnings,
    persisted_pair,
    validate_conversion_pair,
)
from suite.drive.api.permissions import user_has_permission

DOCTYPE = "Drive Conversion Job"
FILE_FIELDS = [
    "name",
    "owner",
    "folder",
    "is_private",
    "status",
    "content_doctype",
    "file_name",
]


def _file_row(name, label):
    # Writer's create_document returns the Drive File name; Sheets'
    # create_sheet returns the Sheet id, whose backing File is linked by
    # content_docname. Accept either so the caller needs no extra lookup.
    row = frappe.db.get_value("File", name, FILE_FIELDS, as_dict=True)
    if not row:
        row = frappe.db.get_value("File", {"content_docname": name}, FILE_FIELDS, as_dict=True)
    if not row:
        frappe.throw(f"{label} not found", frappe.DoesNotExistError)
    return row


@frappe.whitelist(methods=["POST"])
def record(
    source: str,
    output: str,
    kind: str,
    warnings: str = "[]",
    status: str = "Completed",
    error_message: str = "",
) -> dict:
    """Persist one conversion. Idempotent for the same (source, output) pair."""
    user = frappe.session.user
    if user == "Guest":
        raise frappe.PermissionError("Login required")
    if kind not in KINDS:
        frappe.throw("Unsupported conversion kind")
    if status not in STATUSES:
        frappe.throw("Unsupported conversion status")

    src = _file_row(source, "Source file")
    out = _file_row(output, "Output file")
    try:
        validate_conversion_pair(
            src,
            out,
            user,
            lambda name: bool(user_has_permission(name, "read")),
        )
    except ConversionRuleError as exc:
        frappe.throw(str(exc))

    # ``output`` can be a Sheet id, which is not a valid File link. Persist the
    # names of the resolved File rows so the Link fields always validate.
    src_name, out_name = persisted_pair(source, output, src, out)

    existing = frappe.db.get_value(
        DOCTYPE, {"source_file": src_name, "output_file": out_name}, "name"
    )
    if existing:
        return {"name": existing, "duplicate": True}

    job = frappe.get_doc(
        {
            "doctype": DOCTYPE,
            "status": status,
            "kind": kind,
            "source_file": src_name,
            "output_file": out_name,
            "folder": src.folder,
            "warnings": clean_warnings(warnings),
            "error_message": (error_message or "")[:MAX_ERROR_LENGTH],
        }
    )
    job.insert(ignore_permissions=True)
    return {"name": job.name, "duplicate": False}


@frappe.whitelist()
def recent(source: str) -> list:
    """Completed conversions for a source, visible only to their creator."""
    user = frappe.session.user
    if user == "Guest" or not user_has_permission(source, "read"):
        raise frappe.PermissionError("No access to this file")
    rows = frappe.get_all(
        DOCTYPE,
        filters={"source_file": source, "status": "Completed"},
        fields=["name", "output_file", "kind", "creation", "owner"],
        order_by="creation desc",
        limit_page_length=10,
        ignore_permissions=True,
    )
    return [row for row in rows if row.owner == user]
