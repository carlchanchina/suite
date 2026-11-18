# Copyright (c) 2026, Suite contributors
# See license.txt

"""Draft-generation pipeline backend: preview preparation and provenance.

`prepare_generation` builds a permission-checked preview of a template
against one allowlisted source record; `create_generation` stores the
provenance record for the draft. No function here writes to the source
business documents — ERPNext quotations stay read-only throughout.
"""

import frappe
from frappe import _

from suite.document_studio import sources
from suite.document_studio.rendering import format_value, render_content
from suite.writer.api.docs import create_document as create_writer_document

EDITOR_TYPES = ("univer", "writer", "none")


@frappe.whitelist()
def prepare_generation(template: str, source_doctype: str, source_name: str, expected_modified: str) -> dict:
    """Build a read-only preview of `template` against one source record.

    Requires read permission on the active template, resolves the latest
    permission-filtered DS Data Mapping for template + source, snapshots the
    record via the allowlisted source adapter and renders the template with
    HTML-escaped values. Nothing is persisted.
    """
    sources.ensure_allowlisted(source_doctype)
    template_doc = frappe.get_doc("DS Template", template)
    if not frappe.has_permission("DS Template", "read", doc=template_doc):
        frappe.throw(_("No permission to read DS Template"), frappe.PermissionError)
    if not template_doc.is_active:
        frappe.throw(_("Template {0} is not active").format(template), frappe.ValidationError)

    mapping_doc = frappe.get_doc("DS Data Mapping", _latest_mapping_name(template, source_doctype))
    if not frappe.has_permission("DS Data Mapping", "read", doc=mapping_doc):
        frappe.throw(_("No permission to read DS Data Mapping"), frappe.PermissionError)

    snapshot = sources.build_snapshot(source_doctype, source_name, expected_modified)

    values: dict[str, str] = {}
    for row in mapping_doc.fields or []:
        # A source field the snapshot does not expose (unknown, hidden or
        # above the user's permlevel) is treated like an empty value and
        # falls back to the row's default, as preview_mapping does.
        raw = snapshot.get(row.source_field) if row.source_field in snapshot else None
        text = format_value(raw, row.format)
        values[row.placeholder] = text or (row.default_value or "")

    preview_html, unresolved = render_content(template_doc.content, values)

    return {
        "preview_html": preview_html,
        "unresolved": unresolved,
        "snapshot_hash": sources.snapshot_digest(snapshot),
        "template_modified": str(template_doc.modified),
        "mapping": mapping_doc.name,
        "source_modified": str(frappe.db.get_value(source_doctype, source_name, "modified")),
    }


@frappe.whitelist()
def create_generation(
    template: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
    editor_type: str = "none",
) -> dict:
    """Create a DS Generation provenance record for a prepared draft.

    Re-verifies template, mapping and source permissions through the same
    path as prepare_generation, stores the provenance row and returns its
    name. The source record is never created or modified.
    """
    if editor_type not in EDITOR_TYPES:
        frappe.throw(
            _("Editor type {0} is not supported (expected one of: {1})").format(
                editor_type, ", ".join(EDITOR_TYPES)
            ),
            frappe.ValidationError,
        )

    # Re-runs every permission and staleness check before anything is stored.
    prepared = prepare_generation(template, source_doctype, source_name, expected_modified)

    if not frappe.has_permission("DS Generation", "create"):
        frappe.throw(_("No permission to create DS Generation"), frappe.PermissionError)

    template_doc = frappe.get_doc("DS Template", template)
    doc = frappe.new_doc("DS Generation")
    doc.update(
        {
            "title": f"{template_doc.title} - {source_name}",
            "template": template,
            "mapping": prepared["mapping"],
            "source_doctype": source_doctype,
            "source_name": source_name,
            "source_modified": prepared["source_modified"],
            "snapshot_hash": prepared["snapshot_hash"],
            "editor_type": editor_type,
            "state": "draft",
            "classification": "draft",
        }
    )
    doc.insert()
    return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def create_writer_draft(
    template: str,
    source_doctype: str,
    source_name: str,
    expected_modified: str,
) -> dict:
    """Render a permission-checked preview into a Writer document in Drive."""
    prepared = prepare_generation(template, source_doctype, source_name, expected_modified)
    if not frappe.has_permission("DS Generation", "create"):
        frappe.throw(_("No permission to create DS Generation"), frappe.PermissionError)

    template_doc = frappe.get_doc("DS Template", template)
    title = f"{template_doc.title} - {source_name} (Draft)"
    provenance = create_generation(
        template=template,
        source_doctype=source_doctype,
        source_name=source_name,
        expected_modified=expected_modified,
        editor_type="writer",
    )

    drive_file = create_writer_document(title=title)
    writer_doc = frappe.get_doc("Writer Document", drive_file.content_docname)
    # Writer's native editor loads `html` for non-collaborative documents;
    # collab documents instead require a Yjs update, which this renderer does
    # not produce. Keep this generated draft in Writer's supported HTML mode.
    writer_doc.collab = 0
    writer_doc.save_html(prepared["preview_html"])
    frappe.db.set_value("DS Generation", provenance["name"], "output_file", drive_file.name)
    return {
        "generation": provenance["name"],
        "drive_file": drive_file.name,
        "title": title,
        "writer_route": f"/writer/w/{drive_file.name}",
        "classification": "draft",
        "unresolved": prepared["unresolved"],
    }


def _latest_mapping_name(template: str, source_doctype: str) -> str:
    """Latest DS Data Mapping for template + source the user can read."""
    mappings = frappe.get_list(
        "DS Data Mapping",
        fields=["name"],
        filters={"template": template, "data_source": source_doctype},
        order_by="creation desc",
        limit_page_length=1,
    )
    if not mappings:
        frappe.throw(
            _("No DS Data Mapping exists for template {0} and source {1}").format(template, source_doctype),
            frappe.ValidationError,
        )
    return mappings[0]["name"]
