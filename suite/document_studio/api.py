# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

"""Whitelisted API for Document Studio template center and data mapping."""

import json
from typing import Any

import frappe
from frappe import _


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
        fields=["name", "title", "description", "category", "is_active", "placeholders", "modified"],
        filters={"is_active": 1},
        order_by="creation desc",
    )
    for template in templates:
        raw = template.get("placeholders")
        if isinstance(raw, str):
            template["placeholders"] = json.loads(raw or "[]")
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
    """Fields of `doctype` the current user may map into, latest allowed only."""
    if not frappe.has_permission(doctype, "read"):
        frappe.throw(
            _("No permission to read {0}").format(doctype),
            frappe.PermissionError,
        )
    meta = frappe.get_meta(doctype)
    return [
        {"fieldname": df.fieldname, "label": df.label or df.fieldname, "fieldtype": df.fieldtype}
        for df in meta.fields
        if df.fieldname and df.fieldtype not in ("Table", "Table MultiSelect")
    ]


@frappe.whitelist()
def save_template(template: str | None = None, values: dict | None = None) -> dict:
    """Create or update a DS Template from a controlled field allowlist."""
    from suite.document_studio.doctype.ds_template.ds_template import DSTemplate

    values = values or {}
    allowed = ("title", "description", "category", "content", "is_active")
    fields = {key: values[key] for key in allowed if key in values}

    if template:
        doc = frappe.get_doc("DS Template", template)
        if not frappe.has_permission("DS Template", "write", doc=doc):
            frappe.throw(_("No permission to write DS Template"), frappe.PermissionError)
        doc.update(fields)
        doc.save()
    else:
        doc = frappe.new_doc("DS Template")
        doc.update(fields)
        doc.insert()
    return {"name": doc.name}


@frappe.whitelist()
def save_mapping(mapping: str | None = None, values: dict | None = None) -> dict:
    """Create or update a DS Data Mapping from a controlled field allowlist."""
    values = values or {}
    allowed = ("title", "template", "data_source")
    row_allowed = ("placeholder", "source_field", "format", "default_value")
    fields = {key: values[key] for key in allowed if key in values}

    if "fields" in values:
        fields["fields"] = [
            {key: (row.get(key) or "") for key in row_allowed} for row in values["fields"] or []
        ]

    if mapping:
        doc = frappe.get_doc("DS Data Mapping", mapping)
        if not frappe.has_permission("DS Data Mapping", "write", doc=doc):
            frappe.throw(_("No permission to write DS Data Mapping"), frappe.PermissionError)
        doc.update(fields)
        doc.save()
    else:
        doc = frappe.new_doc("DS Data Mapping")
        doc.update(fields)
        doc.insert()
    return {"name": doc.name}


@frappe.whitelist()
def preview_mapping(mapping: str, record: str) -> dict[str, Any]:
    """Render a mapping's template against one source record.

    Denies access unless the user can read both the mapping and the record.
    Unresolved tokens (no mapping row, or empty value without a default) are
    left intact in `html` and listed in `unresolved`.
    """
    from suite.document_studio.rendering import format_value, render_content

    mapping_doc = frappe.get_doc("DS Data Mapping", mapping)
    if not frappe.has_permission("DS Data Mapping", "read", doc=mapping_doc):
        frappe.throw(_("No permission to read DS Data Mapping"), frappe.PermissionError)

    record_doc = frappe.get_doc(mapping_doc.data_source, record)
    if not record_doc.has_permission("read"):
        frappe.throw(
            _("No permission to read {0} {1}").format(mapping_doc.data_source, record),
            frappe.PermissionError,
        )

    values: dict[str, str] = {}
    for row in mapping_doc.fields or []:
        raw = record_doc.get(row.source_field)
        text = format_value(raw, row.format)
        values[row.placeholder] = text or (row.default_value or "")

    template_doc = frappe.get_doc("DS Template", mapping_doc.template)
    html, unresolved = render_content(template_doc.content, values)

    return {
        "title": f"{template_doc.title} - {record_doc.name}",
        "html": html,
        "unresolved": unresolved,
    }
