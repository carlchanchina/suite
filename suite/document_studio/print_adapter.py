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

import json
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
# The bench ships Noto Sans CJK SC; pin it so Chinese PDFs keep SC glyphs and
# searchable text instead of falling back to the JP font subset.
_CJK_FONT_OVERRIDE = (
    "<style>html,body,.print-format{font-family:'Noto Sans CJK SC','Microsoft YaHei',"
    "sans-serif !important;}"
    ".action-banner,.print-hide,.no-print,.page-actions{display:none !important;}"
    "</style></head>"
)
_DOC_FIELD_RE = re.compile(r"\bdoc\.([a-z_][a-z0-9_]*)", re.IGNORECASE)
_ROW_FIELD_RE = re.compile(r"\brow\.([a-z_][a-z0-9_]*)", re.IGNORECASE)
_FORMAT_FIELD_RE = re.compile(r'"fieldname"\s*:\s*"([^"]+)"')

# DocTypes a Print Format may be rendered against. Same allowlist family as
# sources.ALLOWED_SOURCE_DOCTYPES; formal output is intentionally narrow.
PRINT_ALLOWED_DOCTYPES = ("Quotation", "Customer", "Test Request")
MAX_HTML_BYTES = 2_000_000
MAX_PDF_BYTES = 10_000_000


def _format_fields(pf: object) -> tuple[set[str], set[str], set[str]]:
    """Field names referenced by a Print Format (format data, doc., row.)."""
    data_refs: set[str] = set()
    raw = pf.get("format_data") if hasattr(pf, "get") else None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except ValueError:
            raw = {}
    if isinstance(raw, dict):
        data_refs.update(_FORMAT_FIELD_RE.findall(json.dumps(raw)))
    html = (pf.get("html") or "") if hasattr(pf, "get") else ""
    doc_refs = set(_DOC_FIELD_RE.findall(html))
    row_refs = set(_ROW_FIELD_RE.findall(html))
    return data_refs, doc_refs, row_refs


def _readable_field_sets(doctype: str) -> tuple[set[str], set[str], set[str], set[str]]:
    """Return (parent_all, parent_readable, child_all, child_readable)."""
    from suite.document_studio.sources import _readable_permlevels

    parent_levels = _readable_permlevels(doctype)
    parent_all: set[str] = set()
    parent_readable: set[str] = set()
    child_tables: set[str] = set()
    for df in frappe.get_meta(doctype).fields:
        if not getattr(df, "fieldname", None):
            continue
        parent_all.add(df.fieldname)
        # Hidden fields are still legitimate Print Format data (e.g.
        # Quotation.customer_name); only permlevel is a confidentiality gate.
        if parent_levels is None or (df.permlevel or 0) in parent_levels:
            parent_readable.add(df.fieldname)
        if df.fieldtype == "Table" and df.options:
            child_tables.add(df.options)

    child_all: set[str] = set()
    child_readable: set[str] = set()
    for child_doctype in child_tables:
        levels = _readable_permlevels(child_doctype)
        for df in frappe.get_meta(child_doctype).fields:
            if not getattr(df, "fieldname", None):
                continue
            child_all.add(df.fieldname)
            if levels is None or (df.permlevel or 0) in levels:
                child_readable.add(df.fieldname)
    return parent_all, parent_readable, child_all, child_readable


def _assert_format_fields_readable(doctype: str, pf: object | None) -> None:
    """Deny Print Formats that expose fields above the caller's permlevel."""
    if pf is None:
        return
    data_refs, doc_refs, row_refs = _format_fields(pf)
    if not (data_refs or doc_refs or row_refs):
        return
    parent_all, parent_readable, child_all, child_readable = _readable_field_sets(doctype)
    unreadable: set[str] = set()
    for name in data_refs:
        if (name in parent_all and name not in parent_readable) or (
            name in child_all and name not in child_readable
        ):
            unreadable.add(name)
    unreadable.update(name for name in doc_refs if name in parent_all and name not in parent_readable)
    unreadable.update(name for name in row_refs if name in child_all and name not in child_readable)
    if unreadable:
        frappe.throw(
            _("Print Format {0} references fields you are not allowed to read: {1}").format(
                getattr(pf, "name", "Print Format"), ", ".join(sorted(unreadable))
            ),
            frappe.PermissionError,
        )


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

    resolved = print_format or (frappe.get_meta(doctype).default_print_format or "")
    pf = None
    if resolved and resolved != "Standard":
        if not frappe.db.exists("Print Format", resolved):
            frappe.throw(_("Print Format {0} does not exist").format(resolved), frappe.ValidationError)
        pf = frappe.get_doc("Print Format", resolved)
        if pf.doc_type != doctype:
            frappe.throw(
                _("Print Format {0} is for {1}, not {2}").format(resolved, pf.doc_type, doctype),
                frappe.PermissionError,
            )
        _assert_format_fields_readable(doctype, pf)
    return ("" if resolved == "Standard" else resolved) or "", doc


def list_print_formats(doctype: str) -> list[dict]:
    """Print formats the caller may use for an allowlisted doctype."""
    if doctype not in PRINT_ALLOWED_DOCTYPES:
        frappe.throw(_("Print formats for {0} are not supported").format(doctype), frappe.PermissionError)
    formats = frappe.get_list(
        "Print Format",
        fields=["name", "print_format_type", "modified"],
        filters={"doc_type": doctype},
        order_by="name asc",
        limit_page_length=100,
    )
    readable = []
    for row in formats:
        pf = frappe.get_doc("Print Format", row["name"])
        try:
            _assert_format_fields_readable(doctype, pf)
        except frappe.PermissionError:
            continue
        readable.append(row)
    return readable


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


def _inject_cjk_font(html: str) -> str:
    """Pin a local CJK font so Chinese PDFs stay readable and searchable."""
    if "</head>" in html.lower():
        return re.sub(r"</head>", _CJK_FONT_OVERRIDE, html, count=1, flags=re.IGNORECASE)
    return _CJK_FONT_OVERRIDE.replace("</style></head>", "</style>") + html


def render_pdf_from_html(html: str) -> bytes:
    """Convert already-escaped HTML to PDF with the same hardening as render_pdf.

    Callers must build the HTML themselves (Document Studio block templates do)
    and must have escaped every substitution before calling this. External CSS,
    external URLs and remote script/link tags are stripped so an offline bench
    cannot block on DNS, and the CJK font override is applied so Chinese text
    stays readable and searchable.
    """
    from frappe.utils.pdf import get_pdf

    if not (html or "").strip():
        frappe.throw(_("Renderer returned no HTML to convert"), frappe.ValidationError)
    # Strip external CSS references so an offline bench does not fail on DNS.
    html = _EXTERNAL_CSS_RE.sub("", html)
    html = _EXTERNAL_URL_RE.sub("url()", html)
    html = _EXTERNAL_ASSET_TAG_RE.sub("", html)
    html = _inject_cjk_font(html)
    pdf = get_pdf(html, options={"disable-javascript": "", "disable-local-file-access": ""})
    if isinstance(pdf, str):
        pdf = pdf.encode("utf-8")
    if not pdf:
        frappe.throw(_("Renderer returned no PDF"), frappe.ValidationError)
    if len(pdf) > MAX_PDF_BYTES:
        frappe.throw(_("Rendered PDF is too large"), frappe.ValidationError)
    return pdf


def render_pdf(doctype: str, name: str, print_format: str | None = None) -> bytes:
    """Render a Print Format to PDF bytes via wkhtmltopdf.

    Uses render_html() (Frappe's native Jinja print rendering, with its own
    permission checks) and feeds the resulting HTML to frappe.utils.pdf.get_pdf,
    which is a pure pdfkit/wkhtmltopdf path. This avoids get_print's optional
    Chrome engine that would download Chromium on first use on this bench.
    The business record is never written.
    """
    html = render_html(doctype, name, print_format)["html"]
    return render_pdf_from_html(html)

