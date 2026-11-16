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
def save_template(
    name: str | None = None,
    title: str | None = None,
    description: str | None = None,
    category: str | None = None,
    content: str | None = None,
    is_active: int | None = 1,
) -> dict:
    """Create or update a DS Template; fields match the frontend form payload."""
    values = {
        "title": title,
        "description": description,
        "category": category,
        "content": content,
        "is_active": is_active,
    }
    fields = {key: value for key, value in values.items() if value is not None}

    if name:
        doc = frappe.get_doc("DS Template", name)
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
    from suite.document_studio.rendering import format_value, render_content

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

    values: dict[str, str] = {}
    source_meta = {df.fieldname: df for df in frappe.get_meta(mapping_doc.data_source).fields}
    for row in mapping_doc.fields or []:
        df = source_meta.get(row.source_field)
        if df and (df.hidden or not record_doc.has_permission("read", permlevel=df.permlevel or 0)):
            # Field is not visible/readable at the user's permlevel; treat it
            # like an empty source value instead of disclosing it.
            raw = None
        else:
            raw = record_doc.get(row.source_field)
        text = format_value(raw, row.format)
        values[row.placeholder] = text or (row.default_value or "")

    html, unresolved = render_content(template_doc.content, values)

    return {
        "title": f"{template_doc.title} - {record_doc.name}",
        "html": html,
        "unresolved": unresolved,
    }
