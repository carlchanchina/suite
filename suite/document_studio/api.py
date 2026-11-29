# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

"""Whitelisted API for Document Studio template center and data mapping."""

import json
from typing import Any

import frappe
from frappe import _


@frappe.whitelist(allow_guest=True)
def get_translations() -> dict:
    """Return the merged translation dictionary for the current user's language.

    The suite's translation plugin is endpoint-agnostic: it only reads
    ``window.translatedMessages``. Every app runtime is responsible for filling
    that map once. Studio used to be the only app without a runtime, so its
    ``__()`` calls stayed identity functions and the whole UI rendered in
    English even on a ``zh`` site.

    Strings live in ``suite/translations/<lang>.csv`` — Frappe reads those
    directly, no gettext compilation needed.
    """

    from frappe.translate import get_all_translations

    if frappe.session.user != "Guest":
        language = frappe.db.get_value("User", frappe.session.user, "language")
        if not language:
            language = frappe.db.get_single_value("System Settings", "language")
    else:
        language = frappe.db.get_single_value("System Settings", "language")

    return get_all_translations(language)


@frappe.whitelist(methods=["GET"])
def document_processing_entry() -> dict:
    """Advertise the existing Wekona workbench only to eligible Studio users."""
    if (
        "wekona_documents" not in frappe.get_installed_apps()
        or not frappe.db.exists("DocType", "Incoming Document")
        or not frappe.has_permission("Incoming Document", "read")
    ):
        return {"available": False}
    return {"available": True, "route": "/desk/wekona-documents/document-workbench"}


@frappe.whitelist()
def extract_placeholders(content: str | None = "") -> list[str]:
    """Return the sorted, unique `{{ token }}` placeholders in `content`."""
    from suite.document_studio.rendering import extract_placeholders

    return extract_placeholders(content)


@frappe.whitelist()
def list_templates() -> list[dict]:
    """Active templates the current user can read."""
    templates = frappe.get_list(
        "DS Template",
        fields=[
            "name",
            "title",
            "description",
            "category",
            "content",
            "is_active",
            "placeholders",
            "base_document",
            "modified",
        ],
        filters={"is_active": 1},
        order_by="creation desc",
    )
    for template in templates:
        raw = template.get("placeholders")
        if isinstance(raw, str):
            template["placeholders"] = json.loads(raw or "[]")

    # One extra query for every listed template instead of one per row, so the
    # list can show the block count and the resulting mode.
    rows = frappe.get_all(
        "DS Template Block",
        filters={"parent": ("in", [template["name"] for template in templates])},
        fields=["parent", "block_type"],
    )
    types_by_template: dict[str, set[str]] = {}
    counts: dict[str, int] = {}
    for row in rows:
        types_by_template.setdefault(row["parent"], set()).add(str(row["block_type"] or ""))
        counts[row["parent"]] = counts.get(row["parent"], 0) + 1

    for template in templates:
        types = types_by_template.get(template["name"], set())
        template["block_count"] = counts.get(template["name"], 0)
        if template.get("base_document"):
            template["mode"] = "D"
        elif "ai" in types:
            template["mode"] = "C"
        elif "quote" in types:
            template["mode"] = "B"
        else:
            template["mode"] = "A"
    return templates


@frappe.whitelist()
def list_mappings(template: str | None = None) -> list[dict]:
    """Data mappings the current user can read, optionally for one template."""
    filters = {"template": template} if template else {}
    return frappe.get_list(
        "DS Data Mapping",
        fields=["name", "title", "template", "data_source", "modified"],
        filters=filters,
        order_by="creation desc",
    )


@frappe.whitelist()
def get_source_fields(doctype: str) -> list[dict]:
    """Fields of `doctype` the current user may map into.

    Delegates to the same allowlist + field-permission adapter used by the
    generation pipeline (V1.1 backlog C6): unknown doctypes, hidden fields
    and above-permlevel fields are excluded here too, so field discovery and
    field rendering cannot disagree about what a caller is allowed to see.
    """
    from suite.document_studio.sources import get_source_fields as discover

    return discover(doctype)


@frappe.whitelist()
def save_template(
    name: str | None = None,
    title: str | None = None,
    description: str | None = None,
    category: str | None = None,
    content: str | None = None,
    is_active: int | None = 1,
    base_document: str | None = None,
    blocks: str | None = None,
    document_tokens: str | None = None,
) -> dict:
    """Create or update a DS Template; fields match the frontend form payload.

    ``base_document`` is a Drive File name. Passing an empty string clears it,
    which turns mode D off and falls back to the block mix (A/B/C).

    ``blocks`` is the child table as a JSON array from the block editor. When it
    is omitted the stored blocks are left alone, so saving the title from
    another screen cannot wipe them; passing ``[]`` clears them on purpose.

    ``document_tokens`` are the token names the editor read from the base
    document. They only shape the alignment warnings — the renderer reads and
    verifies the real token list itself, so this is never trusted for output.
    """
    from suite.document_studio.blocks import (
        block_token_warnings,
        detect_mode,
        normalize_blocks,
    )

    values = {
        "title": title,
        "description": description,
        "category": category,
        "content": content,
        "is_active": is_active,
    }
    if base_document is not None:
        values["base_document"] = base_document or None
    fields = {key: value for key, value in values.items() if value is not None}

    block_rows, warnings = (None, [])
    if blocks is not None:
        block_rows, warnings = normalize_blocks(blocks)

    base_keys: list[str] | None = None
    if document_tokens:
        try:
            parsed_tokens = json.loads(document_tokens) if isinstance(document_tokens, str) else document_tokens
        except ValueError:
            parsed_tokens = []
        if isinstance(parsed_tokens, list):
            base_keys = [str(token)[:64] for token in parsed_tokens if str(token).strip()]

    if name:
        doc = frappe.get_doc("DS Template", name)
        if not frappe.has_permission("DS Template", "write", doc=doc):
            frappe.throw(_("No permission to write DS Template"), frappe.PermissionError)
        doc.update(fields)
        if block_rows is not None:
            doc.set("blocks", block_rows)
        doc.save()
    else:
        doc = frappe.new_doc("DS Template")
        doc.update(fields)
        if block_rows is not None:
            doc.set("blocks", block_rows)
        doc.insert()

    if block_rows is not None:
        if doc.get("base_document"):
            # Mode D: the tokens live inside the DOCX, so the body says nothing.
            # Without a token list from the editor there is nothing to compare
            # against here; render_blocks does the authoritative check.
            if base_keys:
                warnings.extend(
                    block_token_warnings(doc.get("blocks") or [], base_keys=base_keys)
                )
        else:
            from suite.document_studio import mapping_fill

            warnings.extend(
                block_token_warnings(
                    doc.get("blocks") or [],
                    doc.get("content"),
                    mapped_tokens=mapping_fill.placeholders_for_template(doc.name),
                )
            )
    return {
        "name": doc.name,
        "mode": detect_mode(doc.get("blocks") or [], doc.get("base_document")),
        "block_count": len(doc.get("blocks") or []),
        "warnings": warnings,
    }


@frappe.whitelist()
def list_source_doctypes() -> list[dict]:
    """Source DocTypes a template or data mapping may read from."""
    from suite.document_studio.sources import source_doctype_options

    return source_doctype_options()


@frappe.whitelist()
def get_block_options() -> dict:
    """Choices the block editor offers: types, formats and readable sources.

    Field discovery reuses the same allowlist adapter as generation, so the
    editor can never suggest a source the renderer would reject. A source that
    is allowlisted but not installed on this site (no ERPNext) comes back with
    ``available: false`` instead of failing the whole call.
    """
    from suite.document_studio.blocks import BLOCK_FORMATS, BLOCK_TYPES
    from suite.document_studio.sources import (
        ALLOWED_CHILD_TABLES,
        ALLOWED_SOURCE_DOCTYPES,
        get_child_table_fields,
    )

    def describe(doctype: str, parent: str | None = None) -> dict:
        try:
            # A child table is read through its parent, so its fields come from
            # the relationship check rather than the standalone source allowlist.
            fields = (
                get_child_table_fields(parent, doctype)
                if parent
                else get_source_fields(doctype)
            )
            return {"available": True, "error": "", "fields": fields}
        except Exception as exc:  # any discovery failure is shown to the editor
            return {"available": False, "error": str(exc), "fields": []}

    def table_fieldname(parent: str, child: str) -> str:
        """The parent fieldname holding `child` rows, for `items.item_name`."""
        try:
            for df in frappe.get_meta(parent).get_table_fields():
                if df.options == child:
                    return df.fieldname
        except Exception:  # a missing child table is simply not offered
            return ""
        return ""

    child_doctypes = {child for kids in ALLOWED_CHILD_TABLES.values() for child in kids}
    sources = []
    for doctype in ALLOWED_SOURCE_DOCTYPES:
        if doctype in child_doctypes:
            # Offered under its parent instead: a block can only read child rows
            # through the record that owns them.
            continue
        info = describe(doctype)
        children = [
            {
                "doctype": child,
                "parent_field": table_fieldname(doctype, child),
                **describe(child, doctype),
            }
            for child in ALLOWED_CHILD_TABLES.get(doctype, ())
        ]
        sources.append({"doctype": doctype, "children": children, **info})

    return {
        "block_types": list(BLOCK_TYPES),
        "formats": list(BLOCK_FORMATS),
        "sources": sources,
    }


@frappe.whitelist()
def save_mapping(
    name: str | None = None,
    title: str | None = None,
    template: str | None = None,
    data_source: str | None = None,
    fields: list[dict] | str | None = None,
) -> dict:
    """Create or update a DS Data Mapping; fields match the frontend form payload."""
    if isinstance(fields, str):
        fields = json.loads(fields)
    values: dict[str, Any] = {"title": title, "template": template, "data_source": data_source}
    values = {key: value for key, value in values.items() if value is not None}
    if values.get("template"):
        template_doc = frappe.get_doc("DS Template", values["template"])
        if not frappe.has_permission("DS Template", "read", doc=template_doc):
            frappe.throw(_("No permission to read DS Template"), frappe.PermissionError)
    row_allowed = ("placeholder", "source_field", "format", "default_value")
    if fields is not None:
        values["fields"] = [{key: (row.get(key) or "") for key in row_allowed} for row in fields]

    if name:
        doc = frappe.get_doc("DS Data Mapping", name)
        if not frappe.has_permission("DS Data Mapping", "write", doc=doc):
            frappe.throw(_("No permission to write DS Data Mapping"), frappe.PermissionError)
        doc.update(values)
        doc.save()
    else:
        doc = frappe.new_doc("DS Data Mapping")
        doc.update(values)
        doc.insert()
    return {"name": doc.name}


@frappe.whitelist()
def preview_mapping(mapping: str, record: str) -> dict[str, Any]:
    """Render a mapping's template against one source record.

    Denies access unless the user can read both the mapping and the record.
    Unresolved tokens (no mapping row, or empty value without a default) are
    left intact in `html` and listed in `unresolved`.
    """
    from suite.document_studio import mapping_fill
    from suite.document_studio import sources as source_adapters
    from suite.document_studio.rendering import render_content

    mapping_doc = frappe.get_doc("DS Data Mapping", mapping)
    if not frappe.has_permission("DS Data Mapping", "read", doc=mapping_doc):
        frappe.throw(_("No permission to read DS Data Mapping"), frappe.PermissionError)

    template_doc = frappe.get_doc("DS Template", mapping_doc.template)
    if not frappe.has_permission("DS Template", "read", doc=template_doc):
        frappe.throw(_("No permission to read DS Template"), frappe.PermissionError)

    record_doc = frappe.get_doc(mapping_doc.data_source, record)
    if not record_doc.has_permission("read"):
        frappe.throw(
            _("No permission to read {0} {1}").format(mapping_doc.data_source, record),
            frappe.PermissionError,
        )

    source_meta = {df.fieldname: df for df in frappe.get_meta(mapping_doc.data_source).fields}

    def read(field: str):
        df = source_meta.get(field)
        if df and (df.hidden or not record_doc.has_permlevel_access_to(df.fieldname, df, "read")):
            # Field is not visible/readable at the user's permlevel; treat it
            # like an empty source value instead of disclosing it.
            return None
        # Preview reads the document directly, so it has no snapshot to carry
        # a Link's title. Resolve it here so the preview shows the same text
        # the generated document will ("发动机缸体", not "TOBJ-0007").
        if df is not None and df.fieldtype == "Link":
            title = source_adapters.link_title(df.options, record_doc.get(field))
            if title:
                return title
        return record_doc.get(field)

    values = mapping_fill.build_values(mapping_doc, read)

    html, unresolved = render_content(template_doc.content, values)

    return {
        "title": f"{template_doc.title} - {record_doc.name}",
        "html": html,
        "unresolved": unresolved,
    }


# ── AI proposals (provider-agnostic, two-phase propose/confirm) ─────────────
#
# Configuration lives in the "DS AI Settings" singleton (module Document
# Studio); the provider, base URL, model and credential are selected there and
# resolved by suite.document_studio.ai_client. The key is a Password field —
# encrypted at rest, read server-side via get_password only at call time, and
# NEVER returned to the browser: get_ai_settings reports a keyIsSet boolean
# only. Proposals are never persisted: ai_propose returns a canonical payload
# bound to the user/site/target with a SHA-256 digest, and ai_confirm
# re-verifies the digest, the user binding and permissions before any change.

DS_AI_SETTINGS = "DS AI Settings"

MAX_INTENT_LEN = 2000
MAX_SELECTION_LEN = 4000
MAX_PAYLOAD_LEN = 100_000
PROPOSAL_TTL_SECONDS = 3600
MAX_CONTEXT_BYTES = 12_000
MAX_CONTENT_EXCERPT = 3000
MAX_MAPPING_ROWS = 200

_DS_EDITOR_TYPES = ("DS Template", "DS Data Mapping", "DS Univer Sheet")
_SELECTION_KEYS = ("cell", "range", "placeholder", "source_field", "doctype", "active", "sheet_id")


@frappe.whitelist()
def get_ai_settings() -> dict:
    """Expose the (non-secret) AI configuration. The key is never returned."""
    if "System Manager" not in frappe.get_roles():
        frappe.throw(_("Only System Managers can view AI settings"), frappe.PermissionError)
    doc = frappe.get_cached_doc(DS_AI_SETTINGS)
    return {
        "enabled": bool(doc.enabled),
        "provider": (doc.provider or "").strip() or "openai_compatible",
        "model": (doc.model or "").strip(),
        "base_url": doc.base_url or "",
        "supports_tools": bool(doc.supports_tools),
        "keyIsSet": bool(doc.get_password("api_key", raise_exception=False)),
    }


def _ds_ai_load_settings() -> dict:
    """Resolve DS AI Settings into the provider-agnostic client's dict form."""
    import frappe.utils

    doc = frappe.get_cached_doc(DS_AI_SETTINGS)
    params = doc.get("params")
    if isinstance(params, str):
        params = frappe.parse_json(params)
    return {
        "enabled": bool(doc.enabled),
        "provider": (doc.provider or "").strip() or "openai_compatible",
        "base_url": (doc.base_url or "").strip(),
        "model": (doc.model or "").strip(),
        "api_key": doc.get_password("api_key", raise_exception=False) or "",
        "supports_tools": bool(doc.supports_tools),
        "timeout": frappe.utils.cint(doc.timeout) or 60,
        "params": params if isinstance(params, dict) else {},
    }


def _ds_rate_limit(key: str, limit: int, seconds: int) -> None:
    """Per-user fixed-window counter (no Rate Limit doctype row required)."""
    import time

    import frappe

    window = int(time.time()) // seconds
    name = f"ds_ai_rl|{frappe.session.user}|{key}|{window}"
    cache = frappe.cache()
    count = frappe.utils.cint(cache.get_value(name))
    if count >= limit:
        frappe.throw("Too many AI requests — try again in a moment.", frappe.RateLimitExceededError)
    cache.set_value(name, count + 1, expires_in_sec=seconds + 5)


def _ds_clean_selection(selection: str | None) -> dict:
    """Bounded, allowlisted selection metadata (structure only, no values)."""
    if not selection or not str(selection).strip():
        return {}
    selection = str(selection)
    if len(selection) > MAX_SELECTION_LEN:
        frappe.throw("The selection is too large.")
    parsed = None
    try:
        parsed = json.loads(selection)
    except ValueError:
        frappe.throw("selection must be valid JSON.")
    if not isinstance(parsed, dict):
        frappe.throw("selection must be a JSON object.")
    cleaned = {}
    for key in _SELECTION_KEYS:
        value = parsed.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 200:
            continue
        cleaned[key] = value
    return cleaned


def _ds_ai_context(editor_type: str, editor_name: str, selection: dict) -> dict:
    """Minimal, structural context for the model — no business record values.

    The caller must already hold read permission on the editor document and
    (for mappings) on the referenced template; nothing the user could not see
    in the UI is sent upstream.
    """
    doc = frappe.get_doc(editor_type, editor_name)

    if editor_type == "DS Template":
        placeholders = doc.get("placeholders")
        if isinstance(placeholders, str):
            try:
                placeholders = json.loads(placeholders or "[]")
            except ValueError:
                placeholders = []
        content = doc.content or ""
        ctx = {
            "doctype": "DS Template",
            "name": doc.name,
            "title": doc.title or "",
            "category": doc.category or "",
            "placeholders": placeholders if isinstance(placeholders, list) else [],
            "content_excerpt": content[:MAX_CONTENT_EXCERPT],
            "content_truncated": len(content) > MAX_CONTENT_EXCERPT,
        }
    elif editor_type == "DS Data Mapping":
        rows = [
            {
                "placeholder": row.get("placeholder") or "",
                "source_field": row.get("source_field") or "",
                "format": row.get("format") or "",
                "default_value": row.get("default_value") or "",
            }
            for row in (doc.fields or [])[:MAX_MAPPING_ROWS]
        ]
        template_ctx = None
        if doc.template:
            template_doc = frappe.get_doc("DS Template", doc.template)
            if frappe.has_permission("DS Template", "read", doc=template_doc):
                template_ctx = {
                    "name": template_doc.name,
                    "title": template_doc.title or "",
                    "placeholders": _ds_template_placeholders(template_doc),
                }
        ctx = {
            "doctype": "DS Data Mapping",
            "name": doc.name,
            "title": doc.title or "",
            "data_source": doc.data_source or "",
            "template": template_ctx,
            "fields": rows,
        }
    else:  # DS Univer Sheet — send workbook structure and one selected cell only.
        from suite.sheets.doctype.sheet.storage import decode_sheets_data

        try:
            workbook = json.loads(decode_sheets_data(doc.snapshot))
        except (TypeError, ValueError):
            frappe.throw("The workbook snapshot is invalid.")
        sheets = workbook.get("sheets") if isinstance(workbook, dict) else {}
        sheet_id = selection.get("sheet_id") or next(iter(workbook.get("sheetOrder") or sheets), "")
        sheet = sheets.get(sheet_id) if isinstance(sheets, dict) else None
        if not isinstance(sheet, dict):
            frappe.throw("The selected worksheet does not exist.")
        selected_cell = (selection.get("cell") or "").strip().upper()
        current_value = None
        if selected_cell:
            from suite.document_studio.ai_validate import _CELL_RE, _parse_cell

            if not _CELL_RE.fullmatch(selected_cell):
                frappe.throw("The selected cell must use A1 notation.")

            row, col = _parse_cell(selected_cell)
            current_value = (sheet.get("cellData") or {}).get(str(row - 1), {}).get(str(col - 1), {})
            current_value = {key: current_value.get(key) for key in ("v", "f") if key in current_value}
        ctx = {
            "doctype": "DS Univer Sheet",
            "name": doc.name,
            "title": doc.title or "",
            "sheet_id": sheet_id,
            "sheet_name": sheet.get("name") or "",
            "row_count": int(sheet.get("rowCount") or 0),
            "column_count": int(sheet.get("columnCount") or 0),
            "selected_cell": selected_cell,
            "current_value": current_value,
            "workbook_modified": str(doc.modified),
        }

    ctx["selection"] = selection
    _ds_enforce_context_cap(ctx)
    return ctx


def _ds_template_placeholders(template_doc) -> list:
    raw = template_doc.get("placeholders")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "[]")
        except ValueError:
            raw = []
    return raw if isinstance(raw, list) else []


def _ds_enforce_context_cap(ctx: dict) -> None:
    """Drop mapping rows from the end until the serialized context fits."""
    while len(json.dumps(ctx, default=str)) > MAX_CONTEXT_BYTES and ctx.get("fields"):
        ctx["fields"].pop()


@frappe.whitelist()
def test_connection() -> dict:
    """One real minimal call against the configured provider (System Manager).

    Proves the settings (base URL, key, model) actually reach the provider.
    The API key is used server-side only and is never returned or logged.
    """
    if "System Manager" not in frappe.get_roles():
        frappe.throw(_("Only System Managers can test the AI connection"), frappe.PermissionError)
    _ds_rate_limit("test_connection", 6, 60)

    from suite.document_studio import ai_client

    return ai_client.test_connection(_ds_ai_load_settings())


@frappe.whitelist()
def ai_propose(intent: str, editor_type: str, editor_name: str, selection: str | None = None) -> dict:
    """Turn a plain-language request into validated Document-Studio proposals.

    Two-phase contract (no persistence): the response carries a canonical
    payload bound to the current user/site/target plus its SHA-256 digest;
    ``ai_confirm`` re-verifies both before touching anything. If no provider
    is configured — or the model cannot answer in the required shape — the
    result is an explicit ``unconfigured``/``unsupported`` status; proposals
    are never mocked.
    """
    _ds_rate_limit("ai_propose", 12, 60)

    if editor_type not in _DS_EDITOR_TYPES:
        frappe.throw(_("Unsupported editor type {0}").format(editor_type), frappe.PermissionError)
    frappe.has_permission(editor_type, "read", doc=editor_name, throw=True)

    intent = (intent or "").strip()
    if not intent:
        frappe.throw("Describe the change you'd like first.")
    if len(intent) > MAX_INTENT_LEN:
        frappe.throw("That request is too long.")

    sel = _ds_clean_selection(selection)
    ctx = _ds_ai_context(editor_type, editor_name, sel)

    from suite.document_studio import ai_client

    result = ai_client.generate_proposal(intent, ctx, _ds_ai_load_settings())
    if result.get("status") != "ok":
        return {
            "status": result.get("status") or "error",
            "reason": result.get("reason") or "",
            "proposals": [],
            "digest": None,
            "warnings": [],
        }

    from suite.document_studio import ai_validate

    raw_proposals = result.get("proposals") or []
    clean = ai_validate.clean_proposals(raw_proposals)
    warnings = []
    if len(clean) < len(raw_proposals):
        warnings.append(f"{len(raw_proposals) - len(clean)} proposal(s) dropped by server-side validation.")
    if not clean:
        warnings.append("No valid proposals were returned.")

    from datetime import timedelta

    issued = frappe.utils.now_datetime()
    expires = issued + timedelta(seconds=PROPOSAL_TTL_SECONDS)
    payload_obj = {
        "editor_name": editor_name,
        "editor_type": editor_type,
        "editor_modified": str(frappe.db.get_value(editor_type, editor_name, "modified")),
        "expires_at": expires.isoformat(),
        "intent": intent,
        "issued_at": issued.isoformat(),
        "model": result.get("model") or "",
        "proposals": clean,
        "provider": result.get("provider") or "",
        "selection": sel,
        "site": frappe.local.site,
        "user": frappe.session.user,
    }
    canonical = ai_validate.canonical_json(payload_obj)
    digest = ai_validate.digest_payload(canonical)
    frappe.cache().set_value(
        f"ds_ai_proposal|{digest}",
        canonical,
        expires_in_sec=PROPOSAL_TTL_SECONDS,
    )

    return {
        "status": "ok",
        "proposal_id": digest,
        "digest": digest,
        "proposals": clean,
        "model": result.get("model") or "",
        "provider": result.get("provider") or "",
        "warnings": warnings,
        "payload": canonical,
        "expires_at": expires.isoformat(),
    }


@frappe.whitelist()
def ai_confirm(proposal_digest: str, payload: str, apply: int | None = 0) -> dict:
    """Re-verify a proposal's digest/user/permission, then optionally apply it.

    Applying is POC-bounded: only a single ``propose_template_edit`` on a
    DS Template the user can write. Anything else returns the re-validated
    proposal marked ``pending-integration`` — no silent partial application.
    """
    _ds_rate_limit("ai_confirm", 30, 60)

    import hmac

    from suite.document_studio import ai_validate

    payload = (payload or "").strip()
    if not payload or len(payload) > MAX_PAYLOAD_LEN:
        frappe.throw("The proposal payload is missing or too large.")
    proposal_digest = (proposal_digest or "").strip()
    if not proposal_digest:
        frappe.throw("A proposal digest is required.")

    computed = ai_validate.digest_payload(payload)
    if not hmac.compare_digest(computed, proposal_digest):
        frappe.throw("The proposal digest does not match its payload — it may have been tampered with.")

    # The client digest alone is not an authenticity proof: a caller can hash
    # an edited payload. Require the exact server-issued payload from cache.
    issued_payload = frappe.cache().get_value(f"ds_ai_proposal|{proposal_digest}")
    if isinstance(issued_payload, bytes):
        issued_payload = issued_payload.decode("utf-8")
    if not issued_payload or not hmac.compare_digest(str(issued_payload), payload):
        frappe.throw(
            "This proposal was not issued by the server or has already expired.", frappe.PermissionError
        )

    obj = None
    try:
        obj = json.loads(payload)
    except ValueError:
        frappe.throw("The proposal payload is not valid JSON.")
    if not isinstance(obj, dict):
        frappe.throw("The proposal payload is not a proposal object.")

    if obj.get("user") != frappe.session.user:
        frappe.throw("This proposal was issued to a different user.", frappe.PermissionError)

    editor_type = obj.get("editor_type")
    editor_name = obj.get("editor_name")
    if editor_type not in _DS_EDITOR_TYPES:
        frappe.throw(_("Unsupported editor type {0}").format(editor_type), frappe.PermissionError)
    frappe.has_permission(editor_type, "read", doc=editor_name, throw=True)

    expires = None
    try:
        expires = frappe.utils.get_datetime(obj.get("expires_at"))
    except Exception:
        frappe.throw("The proposal payload is malformed.")
    if expires and expires < frappe.utils.now_datetime():
        frappe.throw("This proposal has expired — request a new one.")

    raw_proposals = obj.get("proposals")
    clean = ai_validate.clean_proposals(raw_proposals)
    warnings = []
    if isinstance(raw_proposals, list) and len(clean) < len(raw_proposals):
        warnings.append("The payload no longer passes validation; nothing will be applied.")

    applying = int(apply or 0)
    applied = False
    status = "pending-integration"
    if applying and warnings:
        applying = False
        warnings.append("Apply skipped because the payload failed re-validation.")
    if applying:
        if (
            editor_type == "DS Template"
            and len(clean) == 1
            and clean[0].get("action") == "propose_template_edit"
        ):
            doc = frappe.get_doc("DS Template", editor_name)
            if not frappe.has_permission("DS Template", "write", doc=doc):
                frappe.throw(_("No permission to write DS Template"), frappe.PermissionError)
            doc.content = clean[0].get("after") or ""
            doc.save()
            applied = True
            status = "applied"
        elif (
            editor_type == "DS Univer Sheet"
            and clean
            and all(proposal.get("action") == "propose_cell_edit" for proposal in clean)
        ):
            sheet_doc = frappe.get_doc("DS Univer Sheet", editor_name)
            if not frappe.has_permission("DS Univer Sheet", "write", doc=sheet_doc):
                frappe.throw(_("No permission to write this spreadsheet"), frappe.PermissionError)
            if str(sheet_doc.modified) != str(obj.get("editor_modified")):
                frappe.throw("The workbook changed after this proposal. Request a fresh proposal.")
            _ds_apply_cell_proposals(sheet_doc, clean, obj.get("selection") or {})
            applied = True
            status = "applied"
        else:
            warnings.append("Applying this proposal type is pending integration; it was validated only.")

    frappe.cache().delete_value(f"ds_ai_proposal|{proposal_digest}")

    return {
        "applied": applied,
        "status": status,
        "proposals": clean,
        "model": obj.get("model") or "",
        "provider": obj.get("provider") or "",
        "warnings": warnings,
    }


def _ds_apply_cell_proposals(sheet_doc, proposals: list[dict], selection: dict) -> None:
    """Apply bounded AI cell edits to a saved workbook after explicit confirm."""
    from suite.document_studio.ai_validate import apply_cell_proposals
    from suite.sheets.doctype.sheet.storage import decode_sheets_data, encode_sheets_data

    workbook = json.loads(decode_sheets_data(sheet_doc.snapshot))
    sheets = workbook.get("sheets") or {}
    sheet_id = selection.get("sheet_id") or next(iter(workbook.get("sheetOrder") or sheets), "")
    try:
        apply_cell_proposals(workbook, sheet_id, proposals)
    except ValueError as exc:
        frappe.throw(str(exc))
    sheet_doc.snapshot = encode_sheets_data(json.dumps(workbook, ensure_ascii=False, separators=(",", ":")))
    sheet_doc.save()


@frappe.whitelist()
def list_source_records(doctype: str, search: str | None = None, customer: str | None = None) -> list[dict]:
    """Permission-checked, bounded source choices for the Studio UI."""
    from suite.document_studio.sources import list_source_records as list_records

    return list_records(doctype, search, customer)


@frappe.whitelist()
def get_quotation_workbook_data(name: str, expected_modified: str) -> dict:
    """Return safe Quotation values for filling a draft workbook."""
    from suite.document_studio.sources import get_quotation_workbook_data as get_data

    return get_data(name, expected_modified)


# ── Workbench home ───────────────────────────────────────────────────────────
#
# The workbench is a read-only aggregate view. It never queries the File table
# directly: recent/favourite files come from Drive's own permission-filtered
# list API, so enterprise isolation and share rules stay in exactly one place.
# All Studio counts also go through frappe.get_list, which applies the
# DocType permissions (including `if_owner` on DS sheets/generations).

_WORKBENCH_LIST_LIMIT = 5


def _safe_recent(kind: str) -> list[dict]:
    """Return Drive's recent/favourite files for the current user, or [] on error.

    Drive owns the permission model for files. If the Drive API is unavailable
    or returns nothing for this user, the workbench still renders its Studio
    sections; a file query failure must never break the whole home page.
    """
    from suite.drive.api.list import favourites, recents

    fn = recents if kind == "recents" else favourites
    try:
        rows = fn(limit=_WORKBENCH_LIST_LIMIT) or []
    except Exception:
        # File visibility is already enforced by Drive; on failure show none
        # rather than risk surfacing rows outside the caller's scope.
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        result.append(
            {
                "name": row.get("name"),
                "title": row.get("title") or row.get("file_name") or row.get("name"),
                "file_type": row.get("file_type"),
                "is_folder": bool(row.get("is_folder")),
                "modified": row.get("modified"),
            }
        )
    return result


@frappe.whitelist()
def get_workbench() -> dict:
    """Counts and short lists for the Studio home, scoped to the current user.

    Every value here is permission-filtered at query time:
      - templates: DS Template read permission,
      - workbooks/generations: DS DocType permissions (`if_owner` for Suite User),
      - recent/favourite files: Drive's own list API (enterprise isolation,
        sharing and trash rules are not re-implemented here).
    """
    templates = frappe.get_list(
        "DS Template",
        fields=["name", "title", "category", "modified"],
        filters={"is_active": 1},
        order_by="modified desc",
        limit_page_length=_WORKBENCH_LIST_LIMIT,
    )
    mappings = frappe.get_list(
        "DS Data Mapping",
        fields=["name", "title", "data_source", "modified"],
        order_by="modified desc",
        limit_page_length=_WORKBENCH_LIST_LIMIT,
    )
    sheets = frappe.get_list(
        "DS Univer Sheet",
        fields=["name", "title", "modified"],
        order_by="modified desc",
        limit_page_length=_WORKBENCH_LIST_LIMIT,
    )
    generations = frappe.get_list(
        "DS Generation",
        fields=["name", "title", "state", "editor_type", "output_file", "modified"],
        order_by="modified desc",
        limit_page_length=_WORKBENCH_LIST_LIMIT,
    )
    return {
        "templates": templates,
        "mappings": mappings,
        "sheets": sheets,
        "generations": generations,
        "recent_files": _safe_recent("recents"),
        "favourite_files": _safe_recent("favourites"),
        "is_admin": "System Manager" in frappe.get_roles(),
    }


# ── P2: Print Format + child-table mapping API ────────────────────────────────


@frappe.whitelist()
def list_print_formats(doctype: str) -> list[dict]:
    """Print formats the caller may use for an allowlisted source doctype."""
    from suite.document_studio.print_adapter import list_print_formats as list_formats

    return list_formats(doctype)


@frappe.whitelist()
def preview_print_html(doctype: str, name: str, print_format: str | None = None) -> dict:
    """Render a Print Format to HTML for in-app preview. No Drive write."""
    from suite.document_studio.print_adapter import render_html

    return render_html(doctype, name, print_format)


@frappe.whitelist(methods=["POST"])
def generate_print_output(
    doctype: str,
    name: str,
    print_format: str | None = None,
    output_type: str = "PDF",
    generation: str | None = None,
    title: str | None = None,
) -> dict:
    """Render a Print Format into a Drive PDF and link it to a generation."""
    from suite.document_studio.generation import generate_print_output as generate

    return generate(doctype, name, print_format, output_type, generation, title)


@frappe.whitelist()
def describe_child_fields(parent_doctype: str, child_table: str) -> list[dict]:
    """Readable scalar fields of an allowlisted child table."""
    from suite.document_studio.sources import get_child_table_fields

    return get_child_table_fields(parent_doctype, child_table)


@frappe.whitelist()
def get_child_rows(
    parent_doctype: str,
    parent_name: str,
    child_table: str,
    expected_modified: str,
) -> list[dict]:
    """Permission-checked child rows of a parent record for mapping preview."""
    from suite.document_studio.sources import build_child_snapshot

    return build_child_snapshot(parent_doctype, parent_name, child_table, expected_modified)


# ── Content blocks (modes A/B/C) ─────────────────────────────────────────────
#
# A template body references blocks as {{block:key}}. The block mix decides the
# generation mode, so there is no second template engine and no per-mode API.


def _parse_quote_refs(quote_refs: Any) -> dict | None:
    """Accept a JSON object from the client; never accept a file path."""
    if not quote_refs:
        return None
    if isinstance(quote_refs, str):
        quote_refs = json.loads(quote_refs)
    if not isinstance(quote_refs, dict):
        frappe.throw(_("quote_refs must be an object keyed by block key"), frappe.ValidationError)
    if len(quote_refs) > 50:
        frappe.throw(_("Too many quote references"), frappe.ValidationError)
    clean: dict[str, dict] = {}
    for key, ref in quote_refs.items():
        if not isinstance(ref, dict):
            frappe.throw(_("Each quote reference must be an object"), frappe.ValidationError)
        clean[str(key)] = {
            "doctype": str(ref.get("doctype") or "")[:64],
            "name": str(ref.get("name") or "")[:140],
            "field": str(ref.get("field") or "")[:140],
        }
    return clean


@frappe.whitelist()
def list_template_blocks(template: str) -> list[dict]:
    """Readable blocks of one template, in display order."""
    from suite.document_studio.blocks import _load_template

    doc = _load_template(template)
    return [
        {
            "key": row.key,
            "block_type": row.block_type,
            "label": row.label,
            "source_doctype": row.source_doctype,
            "source_field": row.source_field,
            "table_fields": row.get("table_fields") or "",
            "format": row.format,
            "permlevel": row.permlevel,
            "ai_editable": row.ai_editable,
            "requires_review": row.requires_review,
            "max_chars": row.max_chars,
        }
        for row in doc.get("blocks") or []
    ]


@frappe.whitelist()
def inspect_base_document(file: str) -> dict:
    """List the ``{{block:key}}`` tokens inside a Drive DOCX.

    Takes a File name rather than a template so the template editor can tell the
    user which blocks to create right after they upload the base document, before
    anything is saved.
    """
    from suite.document_studio import base_doc

    file_doc = frappe.get_doc("File", file)
    if not frappe.has_permission("File", "read", doc=file_doc):
        frappe.throw(_("No permission to read this file"), frappe.PermissionError)

    from suite.drive.utils.files import FileManager

    buffer = FileManager().get_file(file_doc)
    data = buffer.read() if hasattr(buffer, "read") else buffer
    try:
        described = base_doc.describe(data)
    except base_doc.BaseDocError as exc:
        frappe.throw(_("Cannot read this DOCX: {0}").format(exc), frappe.ValidationError)

    return {
        "file": file_doc.name,
        "file_name": file_doc.file_name,
        "file_size": file_doc.file_size,
        **described,
    }


@frappe.whitelist()
def preview_blocks(
    template: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    quote_refs: str | None = None,
) -> dict:
    """Render a block template read-only. Nothing is stored."""
    from suite.document_studio.blocks import render_blocks

    return render_blocks(
        template,
        source_doctype,
        source_name,
        expected_modified,
        _parse_quote_refs(quote_refs),
    )


@frappe.whitelist(methods=["POST"])
def generate_blocks(
    template: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    approved: int | None = 0,
    quote_refs: str | None = None,
    title: str | None = None,
    output_format: str = "pdf",
) -> dict:
    """Render a block template into a Drive PDF/DOCX plus a DS Generation row."""
    from suite.document_studio.blocks import publish_blocks

    return publish_blocks(
        template,
        source_doctype,
        source_name,
        expected_modified,
        approved or 0,
        _parse_quote_refs(quote_refs),
        title,
        output_format,
    )
# ── P3: grounded AI test-outline workflow ────────────────────────────────────


@frappe.whitelist()
def outline_propose(
    template: str,
    mapping: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    intent: str,
) -> dict:
    """Propose a grounded trial outline. Nothing is persisted on this call."""
    from suite.document_studio.outline import propose_outline

    return propose_outline(template, mapping, source_doctype, source_name, expected_modified, intent)


@frappe.whitelist(methods=["POST"])
def outline_preview(payload: str, digest: str, steps: str | None = None):
    """Render the authorized draft PDF without publishing it to Drive."""
    from suite.document_studio.outline import preview_outline

    data = preview_outline(payload, digest, steps)
    frappe.local.response_headers["Cache-Control"] = "private, no-store"
    frappe.local.response.update(type="download", filename="outline-preview.pdf", filecontent=data)


@frappe.whitelist(methods=["POST"])
def outline_confirm(
    digest: str,
    payload: str,
    approved: int | None = 0,
    steps: str | None = None,
) -> dict:
    """Verify the proposal and, after explicit approval, save PDF + generation."""
    from suite.document_studio.outline import confirm_outline

    return confirm_outline(payload, digest, approved, steps)


@frappe.whitelist()
def latest_output(source_doctype: str, source_name: str) -> dict:
    """The newest generated document for one record, for its own form.

    This is what "write the result back to the record" means here, without a
    schema change. `Test Request` cannot even run `updatedb` on a site that
    installs Reli as-is -- it ships a field that is hidden *and* mandatory
    with no default, which fails Doctype validation -- so a custom-field
    write-back would be a per-site manual migration and a silent no-op
    everywhere else. Reading the attachment and the generation row instead
    keeps the business record untouched and works on any site.

    Returns an empty dict when nothing was ever generated, so the form can
    render nothing rather than an empty panel.
    """
    from suite.document_studio import sources

    if source_doctype not in sources.ALLOWED_SOURCE_DOCTYPES:
        return {}
    if not frappe.db.exists(source_doctype, source_name):
        return {}
    if not frappe.has_permission(source_doctype, "read", doc=source_name):
        return {}

    generation = frappe.get_all(
        "DS Generation",
        filters={"source_doctype": source_doctype, "source_name": source_name, "state": "ready"},
        fields=["name", "title", "output_file", "output_type", "creation"],
        order_by="creation desc",
        limit=1,
    )
    attachment = frappe.get_all(
        "File",
        filters={
            "attached_to_doctype": source_doctype,
            "attached_to_name": source_name,
            "is_folder": 0,
        },
        fields=["name", "file_name", "file_url", "creation"],
        order_by="creation desc",
        limit=1,
    )
    if not generation and not attachment:
        return {}

    row = generation[0] if generation else {}
    file_row = attachment[0] if attachment else {}
    drive_route = f"/drive/f/{row['output_file']}" if row.get("output_file") else ""
    return {
        "title": row.get("title") or file_row.get("file_name") or "",
        "generation": row.get("name") or "",
        "output_type": row.get("output_type") or "",
        "file_name": file_row.get("file_name") or "",
        "file_url": file_row.get("file_url") or "",
        "drive_route": drive_route,
        "when": str(row.get("creation") or file_row.get("creation") or ""),
    }
