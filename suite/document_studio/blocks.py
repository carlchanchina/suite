# Copyright (c) 2026, Suite contributors
# See license.txt

"""Content-block rendering for Document Studio templates.

A template body references blocks as ``{{block:key}}``. Each block declares its
own data source, permission level, AI editability and review requirement, so one
template can serve several generation modes without a second data model:

    A  fixed + fact                 (Frappe values only)
    B  A + quote                    (adds references to approved documents)
    C  B + ai                       (adds model-written text, always reviewed)
    D  base document                (fills tokens into a Drive DOCX the user owns)

Mode D is selected by the template carrying a ``base_document``. The document is
never rebuilt from the template body: the client's own file keeps its letterhead,
numbering and styling, and only ``{{block:key}}`` tokens are replaced
(``base_doc.fill``).

Nothing in this module writes to the database or to Drive: it returns canonical
HTML plus per-block provenance. Publication is handled by the API layer so the
permission checks stay in one place.

Block values are HTML-escaped. Model output is treated as untrusted text: it is
never allowed to emit markup and never allowed to fill a fact block.
"""

from __future__ import annotations

import html
import json
from datetime import date, datetime
from typing import Any, Callable

import frappe
from frappe import _

from suite.document_studio import ai_client, sources
from suite.document_studio.pattern import BLOCK_REF_PATTERN

BLOCK_TYPES = ("fixed", "fact", "quote", "ai", "review")
# Mode D keeps the user's own file, so only OOXML we can open and rewrite is
# accepted. PDF bases would need a different (overlay) implementation.
BASE_DOCUMENT_SUFFIXES = {".docx"}
BLOCK_REF_RE = BLOCK_REF_PATTERN
MAX_BLOCK_CHARS = 20000
AI_SYSTEM = (
    "你是检测认证机构的文档助手。只根据用户提供的已授权字段与引用片段起草文字，"
    "不得编造任何检测数据、限值、结论或标准条款编号。输出纯文本，不要 Markdown，"
    "不要解释，不要加标题符号。若信息不足，写出需要人工补充的内容。"
)


def _get(block: Any, key: str, default: Any = None) -> Any:
    """Read a field from a Frappe child Document or a plain dict."""
    if isinstance(block, dict):
        return block.get(key, default)
    getter = getattr(block, "get", None)
    if callable(getter):
        value = getter(key)
        return default if value is None else value
    return getattr(block, key, default)


def detect_mode(blocks: list[Any], base_document: Any = None) -> str:
    """Derive the generation mode from the template shape.

    A base document wins over the block mix: once the user supplies their own
    DOCX, the output is that file with tokens filled, so AI or quote blocks no
    longer change what kind of document is produced.
    """
    if str(base_document or "").strip():
        return "D"
    types = {str(_get(b, "block_type") or "").strip() for b in blocks}
    if "ai" in types:
        return "C"
    if "quote" in types:
        return "B"
    return "A"


def format_value(value: Any, fmt: str | None) -> str:
    """Render one source value according to the block format."""
    if value is None or value == "":
        return ""
    fmt = (fmt or "text").strip().lower()
    if fmt == "date":
        if isinstance(value, (date, datetime)):
            return value.strftime("%Y-%m-%d")
        return str(value)[:10]
    if fmt == "datetime":
        if isinstance(value, (date, datetime)):
            return value.strftime("%Y-%m-%d %H:%M")
        return str(value)[:16]
    if fmt == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            return str(value)
        text = f"{number:.4f}".rstrip("0").rstrip(".")
        return text or "0"
    return str(value)


def _inline(text: str) -> str:
    """Escape text and keep it inline.

    A block may sit inside the template's own <p> element, so it must not emit
    block-level tags of its own; blank lines become <br><br> instead.
    """
    chunks = [chunk.strip() for chunk in str(text or "").split("\n\n")]
    return "<br><br>".join(html.escape(chunk).replace("\n", "<br>") for chunk in chunks if chunk)


def _table_columns(block: Any) -> list[str]:
    """Child fieldnames to render as DOCX table columns (empty = inline join)."""
    raw = str(_get(block, "table_fields") or "")
    return [part.strip() for part in raw.replace("\n", ",").split(",") if part.strip()]


def _fact_value(
    block: Any, snapshot: dict[str, Any]
) -> tuple[str, list[str], list[dict[str, str]]]:
    """Resolve a fact block against the authorized snapshot.

    ``child_table.field`` collects that field from every child row; the values
    are joined for display so a quotation item list still prints in one block.
    Rows are returned separately so the DOCX renderer can build a real table.
    """
    field = str(_get(block, "source_field") or "").strip()
    if not field:
        return "", ["missing source_field"], []
    warnings: list[str] = []

    if "." in field:
        table, child_field = field.split(".", 1)
        snapshot_rows = snapshot.get(table)
        if not isinstance(snapshot_rows, list):
            return "", [f"child table {table} is not readable"], []
        values = []
        rows: list[dict[str, str]] = []
        columns = _table_columns(block)
        for row in snapshot_rows:
            if not isinstance(row, dict):
                continue
            rendered = format_value(row.get(child_field), _get(block, "format"))
            if rendered:
                values.append(rendered)
            if columns:
                rows.append(
                    {
                        col: format_value(row.get(col), _get(block, "format"))
                        for col in columns
                    }
                )
        return "、".join(values), warnings, rows

    if field not in snapshot:
        return "", [f"field {field} is not readable"], []
    return format_value(snapshot.get(field), _get(block, "format")), warnings, []


def render_block(
    block: Any,
    snapshot: dict[str, Any] | None = None,
    quote_resolver: Callable[[str], tuple[str, list[str]]] | None = None,
    ai_generator: Callable[[Any, dict[str, Any]], tuple[str, str, list[str]]] | None = None,
) -> dict[str, Any]:
    """Render one block. Pure apart from the injected resolvers."""
    snapshot = snapshot or {}
    key = str(_get(block, "key") or "").strip()
    block_type = str(_get(block, "block_type") or "fixed").strip()
    label = str(_get(block, "label") or key)
    content = str(_get(block, "content") or "")
    result: dict[str, Any] = {
        "key": key,
        "type": block_type,
        "label": label,
        "html": "",
        "value": "",
        "status": "ok",
        "source": "",
        "warnings": [],
        "requires_review": bool(int(_get(block, "requires_review") or 0)),
        "rows": [],
        "table": None,
    }

    if block_type == "fixed":
        result["value"] = content
        result["html"] = _inline(content)
        result["source"] = "fixed"
        return result

    if block_type == "fact":
        value, warnings, rows = _fact_value(block, snapshot)
        result["warnings"] = warnings
        result["source"] = f"{_get(block, 'source_doctype') or ''}.{_get(block, 'source_field') or ''}"
        columns = _table_columns(block)
        if rows and columns:
            result["rows"] = rows
            result["table"] = {
                "field": str(_get(block, "source_field") or "").split(".", 1)[0],
                "columns": columns,
            }
        if value:
            result["value"] = value
            result["html"] = _inline(value)
        else:
            # Never invent a value: fall back to the block's own prose or an em dash.
            fallback = content.strip() or "—"
            result["value"] = fallback
            result["html"] = _inline(fallback)
            result["status"] = "empty"
        return result

    if block_type == "quote":
        if quote_resolver is None:
            result["status"] = "missing_ref"
            result["warnings"].append("no reference supplied for this block")
            result["html"] = _inline(content.strip() or '—')
            return result
        value, warnings = quote_resolver(key)
        result["warnings"] = warnings
        result["source"] = "quote"
        if value:
            result["value"] = value
            result["html"] = _inline(value)
            return result
        result["status"] = "missing_ref"
        result["html"] = _inline(content.strip() or '—')
        return result

    if block_type == "ai":
        result["requires_review"] = True
        if not int(_get(block, "ai_editable") or 0):
            result["status"] = "blocked"
            result["warnings"].append("AI is not allowed to write this block")
            return result
        if ai_generator is None:
            result["status"] = "pending"
            result["warnings"].append("no AI generator available")
            return result
        text, status, warnings = ai_generator(block, snapshot)
        result["warnings"] = warnings
        result["status"] = status
        result["source"] = "ai"
        if status == "ok" and text:
            limit = int(_get(block, "max_chars") or 600)
            result["value"] = text[:limit]
            result["html"] = _inline(result["value"])
        else:
            # Draft stays empty on purpose — a human fills it in review.
            result["value"] = ""
            result["html"] = _inline(content.strip() or '［待人工补充］')
        return result

    if block_type == "review":
        result["requires_review"] = True
        result["status"] = "review"
        result["value"] = content.strip()
        result["source"] = "review"
        # Review requirements are metadata, never part of the printed body.
        return result

    result["status"] = "unsupported"
    result["warnings"].append(f"unknown block type {block_type}")
    return result


def compose_html(body: str, rendered: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Substitute ``{{block:key}}`` in the template body with rendered blocks.

    Blocks that are never referenced are appended at the end rather than
    silently dropped, and unresolved references are reported.
    """
    import re

    by_key = {item["key"]: item for item in rendered}
    used: set[str] = set()
    missing: list[str] = []

    def replace(match: re.Match) -> str:
        key = match.group(1).strip()
        item = by_key.get(key)
        if not item:
            missing.append(key)
            return match.group(0)
        used.add(key)
        return item["html"]

    out = re.sub(BLOCK_REF_RE, replace, body or "")
    tail = [
        f"<div class=\"ds-block\" data-block=\"{html.escape(item['key'])}\">{item['html']}</div>"
        for item in rendered
        if item["key"] not in used and item["type"] != "review" and item["html"]
    ]
    if tail:
        out = f"{out}\n<section class=\"ds-block-tail\">{''.join(tail)}</section>"
    return out, missing


def template_version(template_doc: Any) -> dict[str, Any]:
    """Immutable identity of the template revision used for a generation."""
    from hashlib import sha256

    content = str(_get(template_doc, "content") or "")
    blocks = [
        {
            "key": _get(b, "key"),
            "type": _get(b, "block_type"),
            "source": _get(b, "source_field"),
        }
        for b in (_get(template_doc, "blocks") or [])
    ]
    payload = json.dumps(
        {"content": content, "blocks": blocks}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return {
        "name": _get(template_doc, "name"),
        "modified": str(_get(template_doc, "modified") or ""),
        "hash": sha256(payload.encode("utf-8")).hexdigest(),
    }


# ── Frappe-context orchestration ─────────────────────────────────────────────
#
# Everything below touches the database. The pure functions above stay testable
# without a bench, which is why the resolvers are injected.


def _load_template(template_name: str) -> Any:
    doc = frappe.get_doc("DS Template", template_name)
    if not frappe.has_permission("DS Template", "read", doc=doc):
        frappe.throw(_("No permission to read DS Template"), frappe.PermissionError)
    if not int(doc.get("is_active") or 0):
        frappe.throw(_("Template {0} is not active").format(template_name), frappe.ValidationError)
    return doc


def _load_base_document(template_doc: Any) -> dict[str, Any] | None:
    """Read the template's Drive base document (DOCX) and list its tokens.

    Returns None when the template has no base document, which is what keeps
    modes A/B/C untouched. The bytes are read here rather than at publish time so
    the preview and the publication can never disagree about which tokens exist.

    The blob is returned to the caller but never serialised to the browser; see
    ``_public_base``.
    """
    from pathlib import Path

    from suite.document_studio import base_doc

    name = str(_get(template_doc, "base_document") or "").strip()
    if not name:
        return None

    file_doc = frappe.get_doc("File", name)
    if not frappe.has_permission("File", "read", doc=file_doc):
        frappe.throw(
            _("No permission to read base document {0}").format(name), frappe.PermissionError
        )

    suffix = Path(file_doc.file_name or "").suffix.lower()
    if suffix not in BASE_DOCUMENT_SUFFIXES:
        frappe.throw(
            _("Base document must be a DOCX file, got {0}").format(suffix or "unknown"),
            frappe.ValidationError,
        )

    from suite.drive.utils.files import FileManager

    buffer = FileManager().get_file(file_doc)
    data = buffer.read() if hasattr(buffer, "read") else buffer
    try:
        described = base_doc.describe(data)
    except base_doc.BaseDocError as exc:
        frappe.throw(
            _("Base document cannot be read: {0}").format(exc), frappe.ValidationError
        )

    return {
        "name": file_doc.name,
        "file_name": file_doc.file_name,
        "file_size": file_doc.file_size,
        "keys": described["keys"],
        "counts": described["counts"],
        "data": data,
    }


def _public_base(base_info: dict[str, Any] | None) -> dict[str, Any] | None:
    """The browser-safe half of the base document context."""
    if not base_info:
        return None
    return {key: value for key, value in base_info.items() if key != "data"}


def _content_block_keys(blocks: list[Any]) -> set[str]:
    """Keys that are supposed to land in the document body.

    ``review`` blocks are requirements for a human, not body text, so a base
    document is not expected to reserve a place for them.
    """
    keys: set[str] = set()
    for block in blocks:
        if str(_get(block, "block_type") or "").strip() == "review":
            continue
        key = str(_get(block, "key") or "").strip()
        if key:
            keys.add(key)
    return keys


def _base_alignment(blocks: list[Any], base_info: dict[str, Any]) -> list[str]:
    """Warnings for tokens and blocks that do not line up."""
    token_keys = set(base_info.get("keys") or [])
    block_keys = _content_block_keys(blocks)
    warnings: list[str] = []
    for key in sorted(token_keys - block_keys):
        warnings.append(
            f"Base document token {key} has no block; it will stay as {{{{block:{key}}}}} in the output."
        )
    for key in sorted(block_keys - token_keys):
        warnings.append(f"Block {key} has no place in the base document.")
    return warnings


def _base_placeholders(
    base_info: dict[str, Any], rendered: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Token-by-token view of the base document, joined with its block value."""
    by_key = {item["key"]: item for item in rendered}
    rows: list[dict[str, Any]] = []
    for key in base_info.get("keys") or []:
        item = by_key.get(key)
        rows.append(
            {
                "key": key,
                "count": int((base_info.get("counts") or {}).get(key) or 0),
                "block_type": item["type"] if item else None,
                "label": item["label"] if item else key,
                "value": item["value"] if item else "",
                "status": item["status"] if item else "no_block",
            }
        )
    return rows


def _base_preview_html(rows: list[dict[str, Any]], file_name: str) -> str:
    """Fallback preview for mode D: the DOCX cannot be shown in the browser.

    The user sees which token becomes which value before committing to a
    publication, instead of a blank frame that suggests nothing was generated.
    """
    cells = []
    for row in rows:
        value = row["value"] or "［待补充］"
        cells.append(
            "<tr>"
            f"<td><code>{{{{block:{html.escape(row['key'])}}}}}</code></td>"
            f"<td>{html.escape(row['label'])}</td>"
            f"<td>{html.escape(str(value))}</td>"
            f"<td>{html.escape(row['status'])}</td>"
            "</tr>"
        )
    return (
        f"<h2>底板：{html.escape(file_name or '')}</h2>"
        "<table><thead><tr><th>占位符</th><th>块</th><th>填充值</th><th>状态</th></tr></thead>"
        f"<tbody>{''.join(cells)}</tbody></table>"
    )


def _quote_resolver(quote_refs: dict[str, Any] | None):
    """Read approved document fragments through the allowlisted source adapter."""
    refs = quote_refs or {}

    def resolve(key: str) -> tuple[str, list[str]]:
        ref = refs.get(key) or {}
        doctype = str(ref.get("doctype") or "").strip()
        name = str(ref.get("name") or "").strip()
        field = str(ref.get("field") or "").strip()
        if not (doctype and name and field):
            return "", ["quote reference is incomplete (doctype/name/field)"]
        try:
            sources.ensure_allowlisted(doctype)
        except Exception:
            return "", [f"{doctype} is not an allowlisted source"]
        if not frappe.db.exists(doctype, name):
            return "", [f"referenced {doctype} {name} does not exist"]
        doc = frappe.get_doc(doctype, name)
        if not doc.has_permission("read"):
            return "", [f"no permission to read {doctype} {name}"]
        value = doc.get(field)
        if value in (None, ""):
            return "", [f"referenced field {field} is empty"]
        return str(value), []

    return resolve


def _ai_generator(settings: dict[str, Any]):
    """Draft one AI block from authorized facts only."""

    def generate(block: Any, snapshot: dict[str, Any]) -> tuple[str, str, list[str]]:
        if not settings.get("enabled") or not settings.get("model"):
            return "", "pending", ["AI is not configured for this site"]
        facts = {
            key: value
            for key, value in snapshot.items()
            if isinstance(value, (str, int, float)) and value not in (None, "")
        }
        instruction = str(_get(block, "content") or "").strip()
        limit = int(_get(block, "max_chars") or 600)
        prompt = (
            f"块说明：{instruction}\n"
            f"已授权字段：{json.dumps(facts, ensure_ascii=False, default=str)[:4000]}\n"
            f"字数上限：{limit}。只写这个块的正文。"
        )
        try:
            provider = ai_client.resolve_provider(settings)
            result = provider.generate(AI_SYSTEM, prompt, params=settings.get("params") or {})
        except Exception:
            return "", "pending", ["AI call failed"]
        if result.get("status") != "ok":
            return "", "pending", [str(result.get("reason") or "AI call failed")]
        text = str(result.get("text") or "").strip()
        if not text:
            return "", "pending", ["the model returned no text"]
        return text, "ok", []

    return generate


def _child_snapshots(
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    blocks: list[Any],
) -> dict[str, Any]:
    """Load allowlisted child tables that a ``table.field`` block refers to.

    ``build_snapshot`` skips Table fields by design (they are not scalar values),
    so child rows are fetched through the dedicated permission-checked adapter.
    """
    out: dict[str, Any] = {}
    allowed = getattr(sources, "ALLOWED_CHILD_TABLES", {}) or {}
    child_doctypes = allowed.get(source_doctype, ())
    if not child_doctypes:
        return out

    # ALLOWED_CHILD_TABLES lists child DocTypes ("Quotation Item"), while a
    # block refers to the parent's table field ("items.item_name"), so the
    # fieldname has to come from the parent's own meta.
    meta = frappe.get_meta(source_doctype)
    for df in meta.fields:
        if df.fieldtype not in ("Table", "Table MultiSelect"):
            continue
        if df.options not in child_doctypes:
            continue
        fieldname = df.fieldname
        wanted = any(
            str(_get(b, "source_field") or "").startswith(f"{fieldname}.") for b in blocks
        )
        if not wanted:
            continue
        try:
            out[fieldname] = sources.build_child_snapshot(
                source_doctype, source_name, df.options, expected_modified
            )
        except Exception:
            # A child table the caller cannot read stays absent, and the block
            # reports "not readable" instead of guessing.
            out[fieldname] = []
    return out


def render_blocks(
    template: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    quote_refs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a block template against one authorized source record.

    Read-only: no DS Generation row, no Drive file. ``status`` is ``ok``,
    ``no_blocks`` (legacy placeholder template) or ``partial`` (some block could
    not be filled). Unfilled blocks never receive invented content.
    """
    template_doc = _load_template(template)
    blocks = list(template_doc.get("blocks") or [])
    base_info = _load_base_document(template_doc)
    if not blocks:
        return {
            "status": "no_blocks",
            "mode": "D" if base_info else None,
            "html": "",
            "blocks": [],
            "warnings": ["This template has no content blocks yet."],
            "requires_review": False,
            "template_version": template_version(template_doc),
            "snapshot_hash": None,
            "base_document": _public_base(base_info),
            "base_placeholders": [],
        }

    mode = detect_mode(blocks, base_info and base_info["name"])
    types = {str(_get(b, "block_type") or "") for b in blocks}
    snapshot: dict[str, Any] = {}
    if types & {"fact", "ai"}:
        snapshot = sources.build_snapshot(source_doctype, source_name, expected_modified)
        snapshot.update(
            _child_snapshots(source_doctype, source_name, expected_modified, blocks)
        )

    resolver = _quote_resolver(quote_refs) if "quote" in types else None
    generator = _ai_generator(ai_client.load_settings()) if "ai" in types else None

    rendered = [render_block(block, snapshot, resolver, generator) for block in blocks]
    body, missing = compose_html(str(template_doc.get("content") or ""), rendered)

    warnings: list[str] = []
    for item in rendered:
        for warning in item["warnings"]:
            warnings.append(f"{item['key']}: {warning}")
    if missing:
        warnings.append("Unresolved block references: " + ", ".join(sorted(set(missing))))

    placeholders: list[dict[str, Any]] = []
    if base_info:
        warnings.extend(_base_alignment(blocks, base_info))
        placeholders = _base_placeholders(base_info, rendered)
        # The DOCX itself cannot be rendered in the browser, so mode D previews
        # the token-to-value mapping instead of pretending there is a body.
        body = _base_preview_html(placeholders, str(base_info.get("file_name") or ""))

    statuses = {item["status"] for item in rendered}
    if statuses & {"pending", "missing_ref", "blocked", "unsupported"}:
        status = "partial"
    else:
        status = "ok"

    return {
        "status": status,
        "mode": mode,
        "html": body,
        "blocks": rendered,
        "warnings": warnings,
        "requires_review": any(item["requires_review"] for item in rendered),
        "template_version": template_version(template_doc),
        "snapshot_hash": sources.snapshot_digest(snapshot) if snapshot else None,
        "source_doctype": source_doctype,
        "source_name": source_name,
        "base_document": _public_base(base_info),
        "base_placeholders": placeholders,
    }


def _wrap_document(html_body: str, title: str) -> str:
    """Minimal printable shell; block HTML is already escaped and trusted."""
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(title)}</title>"
        "<style>"
        "body{font-size:12px;line-height:1.7;color:#1f2937;}"
        "h1,h2,h3{line-height:1.3;}"
        "p{margin:0 0 8px;}"
        "table{border-collapse:collapse;width:100%;}"
        "td,th{border:1px solid #d1d5db;padding:4px 6px;}"
        "</style></head><body>"
        f"{html_body}</body></html>"
    )


def publish_blocks(
    template: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    approved: int = 0,
    quote_refs: dict[str, Any] | None = None,
    title: str | None = None,
    output_format: str = "pdf",
) -> dict[str, Any]:
    """Render a block template and publish it as a new Drive file.

    A template with any block that requires human review is refused unless the
    caller passes ``approved=1``; the flag alone never invents content, it only
    unlocks publication of a draft a human already saw via ``render_blocks``.
    The source business record is never written.

    ``output_format`` is ``pdf`` (print pipeline) or ``docx`` (editable OOXML),
    both writing through the same Drive and DS Generation primitives.
    """
    from hashlib import sha256

    from suite.document_studio.generation import store_file_to_drive, store_pdf_to_drive

    output_format = str(output_format or "pdf").strip().lower()
    if output_format not in {"pdf", "docx"}:
        frappe.throw(_("Unsupported output format {0}").format(output_format), frappe.ValidationError)

    result = render_blocks(template, source_doctype, source_name, expected_modified, quote_refs)
    if result["status"] == "no_blocks":
        return {**result, "published": False}

    if result["requires_review"] and not int(approved or 0):
        return {
            **result,
            "status": "needs_review",
            "published": False,
            "reason": "This template contains blocks that require human review.",
        }

    if not frappe.has_permission("DS Generation", "create"):
        frappe.throw(_("No permission to create DS Generation"), frappe.PermissionError)

    template_doc = _load_template(template)
    base_info = _load_base_document(template_doc) if result["mode"] == "D" else None
    if result["mode"] == "D" and base_info is None:
        frappe.throw(
            _("This template is a base-document template but its base document is gone"),
            frappe.ValidationError,
        )
    if base_info and output_format != "docx":
        # The base file is OOXML; rebuilding it as PDF here would bypass the
        # user's own layout, which is the whole point of mode D.
        frappe.throw(
            _("A base-document template can only be published as DOCX"),
            frappe.ValidationError,
        )

    doc_title = title or f"{template_doc.get('title')} - {source_name}"
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in doc_title)
    footer_note = f"{source_doctype} {source_name} · 待人工复核"

    if output_format == "docx":
        if base_info:
            from suite.document_studio import base_doc as base_doc_module

            # Empty values are deliberately withheld from the filler so the token
            # stays visible in the output instead of leaving a silent gap.
            values = {
                item["key"]: item["value"]
                for item in result["blocks"]
                if item["type"] != "review" and str(item["value"] or "").strip()
            }
            data, fill_report = base_doc_module.fill(
                base_info["data"], values, expected_keys=base_info["keys"]
            )
            result["base_fill"] = fill_report
            if fill_report["leftover"] and not int(approved or 0):
                return {
                    **result,
                    "status": "needs_review",
                    "published": False,
                    "reason": "The base document still has unfilled tokens: "
                    + ", ".join(fill_report["leftover"]),
                }
            if fill_report["leftover"]:
                result["warnings"] = list(result["warnings"]) + [
                    "Published with tokens left unfilled: "
                    + ", ".join(fill_report["leftover"])
                ]
            docx_warnings: list[str] = []
        else:
            from suite.document_studio import docx_render

            data, docx_warnings = docx_render.build_docx(
                str(template_doc.get("content") or ""),
                {item["key"]: item for item in result["blocks"]},
                doc_title,
                footer_note=footer_note,
                labels=_table_labels(source_doctype, result["blocks"]),
                core={
                    "title": doc_title,
                    "subject": f"{source_doctype} {source_name}",
                    "comments": (
                        f"template={template} template_hash={result['template_version']['hash']} "
                        f"snapshot={result['snapshot_hash'] or ''} mode={result['mode']}"
                    ),
                    "author": frappe.session.user,
                    "keywords": f"Document Studio,{result['mode']}",
                },
            )
        result["warnings"] = list(result["warnings"]) + docx_warnings
        stored = store_file_to_drive(
            f"{safe}.docx"[:140],
            data,
            doc_title,
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            suffix=".docx",
        )
        stored_type = "DOCX"
    else:
        from suite.document_studio.print_adapter import render_pdf_from_html

        pdf = render_pdf_from_html(_wrap_document(result["html"], doc_title))
        stored = store_pdf_to_drive(f"{safe}.pdf"[:140], pdf, doc_title)
        stored_type = "PDF"

    generation = frappe.new_doc("DS Generation")
    generation.update(
        {
            "title": doc_title,
            "template": template,
            "source_doctype": source_doctype,
            "source_name": source_name,
            "source_modified": str(expected_modified),
            "snapshot_hash": result["snapshot_hash"] or sha256(result["html"].encode("utf-8")).hexdigest(),
            "editor_type": "none",
            "output_file": stored["drive_file"],
            "output_type": stored_type,
            "state": "ready",
            "classification": "draft",
        }
    )
    generation.insert()

    return {
        **result,
        "output_format": output_format,
        "published": True,
        "generation": generation.name,
        "drive_file": stored["drive_file"],
        "drive_route": stored["drive_route"],
        "file_name": stored["file_name"],
        "file_size": stored["file_size"],
        "content_hash": stored["content_hash"],
        "reviewed_by": frappe.session.user if result["requires_review"] else None,
    }


def _table_labels(source_doctype: str, rendered: list[dict[str, Any]]) -> dict[str, str]:
    """Human labels for child-table columns, resolved from the child DocType."""
    labels: dict[str, str] = {}
    parent_meta = frappe.get_meta(source_doctype)
    for item in rendered:
        table = item.get("table") or {}
        fieldname = table.get("field")
        if not fieldname:
            continue
        child_doctype = next(
            (
                df.options
                for df in parent_meta.fields
                if df.fieldtype == "Table" and df.fieldname == fieldname
            ),
            None,
        )
        if not child_doctype:
            continue
        child_meta = frappe.get_meta(child_doctype)
        for column in table.get("columns") or []:
            df = child_meta.get_field(column)
            labels[column] = (df.label if df is not None else None) or column
    return labels

