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

import re

import frappe
from frappe import _

# External @import / url() references (e.g. Google Fonts) make wkhtmltopdf
# fail with HostNotFoundError on offline/air-gapped benches. Print PDFs fall
# back to system fonts, which is acceptable and deterministic.
_EXTERNAL_CSS_RE = re.compile(r"@import\s+url\((['\"]?)https?://[^)]+?\)\s*;?", re.IGNORECASE)
_EXTERNAL_URL_RE = re.compile(r"url\((['\"]?)https?://[^)]+?\1\)", re.IGNORECASE)
# Script/link tags pointing at server assets: wkhtmltopdf has no base URL when
# converting a raw HTML string and fails DNS resolution on these paths.
_EXTERNAL_ASSET_TAG_RE = re.compile(r"<(?:script|link)\b[^>]*(?:src|href)\s*=\s*[^>]*>\s*(?:</script>)?", re.IGNORECASE)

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
    """Render a Print Format to PDF bytes via wkhtmltopdf.

    Uses render_html() (Frappe's native Jinja print rendering, with its own
    permission checks) and feeds the resulting HTML to frappe.utils.pdf.get_pdf,
    which is a pure pdfkit/wkhtmltopdf path. This avoids get_print's optional
    Chrome engine that would download Chromium on first use on this bench.
    The business record is never written.
    """
    from frappe.utils.pdf import get_pdf

    html = render_html(doctype, name, print_format)["html"]
    if not html.strip():
        frappe.throw(_("Print renderer returned no HTML to convert"), frappe.ValidationError)
    # Strip external CSS references so an offline bench does not fail on DNS.
    html = _EXTERNAL_CSS_RE.sub("", html)
    html = _EXTERNAL_URL_RE.sub("url()", html)
    html = _EXTERNAL_ASSET_TAG_RE.sub("", html)
    pdf = get_pdf(html, options={"disable-javascript": "", "disable-local-file-access": ""})
    if isinstance(pdf, str):
        pdf = pdf.encode("utf-8")
    if not pdf:
        frappe.throw(_("Print renderer returned no PDF"), frappe.ValidationError)
    if len(pdf) > MAX_PDF_BYTES:
        frappe.throw(_("Rendered PDF is too large"), frappe.ValidationError)
    return pdf
