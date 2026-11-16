# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

"""Whitelisted API for Univer spreadsheet snapshots in Document Studio.

The wire contract matches ``suite.document_studio.api``: the client speaks
plain JSON and the API returns plain JSON. At rest the snapshot is wrapped in
the same gzip + base64 envelope the Sheets app uses
(``suite.sheets.doctype.sheet.storage``), so a workbook snapshot costs a
fraction of its raw size on disk and the size guards (gzip-bomb ceiling)
come for free.

Storage model: one row of the ``DS Univer Sheet`` DocType per spreadsheet.
Suite User access is owner-only (``if_owner`` on the doctype permissions);
System Managers see everything.
"""

import frappe
from frappe import _

from suite.sheets.doctype.sheet.storage import MAX_SHEETS_DATA_BYTES

_DOCTYPE = "DS Univer Sheet"


@frappe.whitelist()
def save_univer_snapshot(
    name: str | None = None,
    title: str | None = None,
    data: str | None = None,
) -> dict:
    """Create or update a DS Univer Sheet from a plain snapshot JSON string."""
    from suite.sheets.doctype.sheet.storage import encode_sheets_data

    if not (title or "").strip():
        frappe.throw(_("Title is required"))
    if not data:
        frappe.throw(_("Snapshot data is required"))
    if len(data.encode("utf-8")) > MAX_SHEETS_DATA_BYTES:
        limit_mb = MAX_SHEETS_DATA_BYTES // (1024 * 1024)
        frappe.throw(_("This spreadsheet is too large to save (over {0} MB uncompressed).").format(limit_mb))

    values = {"title": title.strip(), "snapshot": encode_sheets_data(data)}

    if name:
        doc = frappe.get_doc(_DOCTYPE, name)
        if not frappe.has_permission(_DOCTYPE, "write", doc=doc):
            frappe.throw(_("No permission to write DS Univer Sheet"), frappe.PermissionError)
        doc.update(values)
        doc.save()
    else:
        doc = frappe.new_doc(_DOCTYPE)
        doc.update(values)
        doc.insert()
    return {"name": doc.name, "title": doc.title}


@frappe.whitelist()
def get_univer_snapshot(name: str) -> dict:
    """Return one spreadsheet's plain snapshot JSON, title and metadata."""
    from suite.sheets.doctype.sheet.storage import decode_sheets_data

    doc = frappe.get_doc(_DOCTYPE, name)
    if not frappe.has_permission(_DOCTYPE, "read", doc=doc):
        frappe.throw(_("No permission to read DS Univer Sheet"), frappe.PermissionError)
    return {
        "name": doc.name,
        "title": doc.title,
        "data": decode_sheets_data(doc.snapshot),
        "modified": doc.modified,
    }


@frappe.whitelist()
def list_univer_sheets() -> list[dict]:
    """Spreadsheets the current user can read, newest first."""
    return frappe.get_list(
        _DOCTYPE,
        fields=["name", "title", "modified", "creation"],
        order_by="creation desc",
    )
