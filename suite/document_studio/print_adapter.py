# Copyright (c) 2026, Suite contributors
# See license.txt

"""Read-only adapter for Frappe's native Print Format rendering.

Document Studio does not implement its own DOCX/Jinja renderer for formal
output. It reuses Frappe's own print pipeline (``get_print``), which:
  - honours the DocType's print permission and the caller's read permission,
  - renders standard Jinja Print Formats (Quotation Classic/Modern/etc.),
  - produces HTML or PDF via the site's configured generator.

This module is deliberately free of Drive writes and provenance; those live
in ``generation.py``. Nothing here creates or mutates a business record.
"""

from __future__ import annotations

import frappe
from frappe import _

# DocTypes a Print Format may be rendered against. Same allowlist family as
# sources.ALLOWED_SOURCE_DOCTYPES; formal output is intentionally narrow.
PRINT_ALLOWED_DOCTYPES = ("Quotation", "Customer")
MAX_HTML_BYTES = 2_000_000
MAX_PDF_BYTES = 10_000_000


def _guard(doctype: str, name: str, print_format: str | None) -> tuple[str, object]:
    """Verify allowlist, existence, read permission and print-format scope.

    Returns the resolved print format name and the loaded, permission-checked
    document. Frappe's own get_print re-checks print permission; doing it here
    too gives a clear error and keeps the allowlist authoritative.
    """
    if doctype not in PRINT_ALLOWED_DOCTYPES:
        frappe.throw(
            _("Print output for {0} is not supported").format(doctype),
            frappe.PermissionError,
        )
    if not frappe.db.exists("DocType", doctype):
        frappe.throw(_("Source doctype {0} is unavailable on this site").format(doctype), frappe.ValidationError)
    if not frappe.db.exists(doctype, name):
        frappe.throw(_("Record {0} of {1} does not exist").format(name, doctype), frappe.ValidationError)

    doc = frappe.get_doc(doctype, name)
    if not doc.has_permission("read"):
        frappe.throw(_("No permission to read {0} {1}").format(doctype, name), frappe.PermissionError)

    resolved = print_format
    if resolved and not frappe.db.exists("Print Format", resolved):
        frappe.throw(_("Print Format {0} does not exist").format(resolved), frappe.ValidationError)
    if resolved:
        pf = frappe.get_doc("Print Format", resolved)
        if pf.doc_type != doctype:
            frappe.throw(
                _("Print Format {0} is for {1}, not {2}").format(resolved, pf.doc_type, doctype),
                frappe.PermissionError,
            )
    return resolved or "", doc


def list_print_formats(doctype: str) -> list[dict]:
    """Print formats the caller may use for an allowlisted doctype."""
    if doctype not in PRINT_ALLOWED_DOCTYPES:
        frappe.throw(_("Print formats for {0} are not supported").format(doctype), frappe.PermissionError)
    return frappe.get_list(
        "Print Format",
        fields=["name", "print_format_type", "modified"],
        filters={"doc_type": doctype},
        order_by="name asc",
        limit_page_length=100,
    )


def render_html(doctype: str, name: str, print_format: str | None = None) -> dict:
    """Render a Print Format to HTML without writing any file."""
    from frappe.utils.print_utils import get_print

    resolved, _doc = _guard(doctype, name, print_format)
    html = get_print(doctype=doctype, name=name, print_format=resolved or None, as_pdf=False)
    if isinstance(html, bytes):
        html = html.decode("utf-8", errors="replace")
    html = html or ""
    if len(html.encode("utf-8")) > MAX_HTML_BYTES:
        frappe.throw(_("Rendered print format is too large"), frappe.ValidationError)
    return {
        "doctype": doctype,
        "name": name,
        "print_format": resolved,
        "html": html,
    }


def render_pdf(doctype: str, name: str, print_format: str | None = None) -> bytes:
    """Render a Print Format to PDF bytes. Frappe re-checks print permission."""
    from frappe.utils.print_utils import get_print

    resolved, _doc = _guard(doctype, name, print_format)
    # Pin wkhtmltopdf: it is the generator shipped with this bench, whereas a
    # site-level "chrome" setting would trigger an on-demand Chromium download
    # on first use. Both render the same Jinja Print Format; pinning keeps the
    # Studio output deterministic and offline-capable.
    #
    # get_print reads frappe.local.form_dict["pdf_generator"] *before* its
    # pdf_generator argument, so set it explicitly and restore afterwards to
    # avoid leaking the override into the surrounding request.
    form_dict = getattr(frappe, "local", None).form_dict
    previous = form_dict.get("pdf_generator")
    form_dict.pdf_generator = "wkhtmltopdf"
    try:
        pdf = get_print(
            doctype=doctype,
            name=name,
            print_format=resolved or None,
            as_pdf=True,
            pdf_generator="wkhtmltopdf",
        )
    finally:
        if previous is None:
            form_dict.pop("pdf_generator", None)
        else:
            form_dict.pdf_generator = previous
    if isinstance(pdf, str):
        pdf = pdf.encode("utf-8")
    if not pdf:
        frappe.throw(_("Print renderer returned no PDF"), frappe.ValidationError)
    if len(pdf) > MAX_PDF_BYTES:
        frappe.throw(_("Rendered PDF is too large"), frappe.ValidationError)
    return pdf
