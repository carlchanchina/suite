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
    plain_text: int | None = 0,
) -> dict:
    """Render a permission-checked preview into a Writer document in Drive.

    ``plain_text=1`` creates a draft explicitly marked as plain text: the
    rendered HTML is flattened once, at creation, and only such drafts can be
    edited in the Univer text editor. Anything else keeps its structure and
    must be opened in Writer or Euro-Office.
    """
    from suite.document_studio import text_draft

    prepared = prepare_generation(template, source_doctype, source_name, expected_modified)
    if not frappe.has_permission("DS Generation", "create"):
        frappe.throw(_("No permission to create DS Generation"), frappe.PermissionError)

    wants_text = int(plain_text or 0) == 1
    template_doc = frappe.get_doc("DS Template", template)
    title = (
        f"{template_doc.title} - {source_name} (Plain text Draft)"
        if wants_text
        else f"{template_doc.title} - {source_name} (Draft)"
    )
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
    html = prepared["preview_html"]
    if wants_text:
        html = text_draft.html_to_plain_paragraphs(html)
    writer_doc.save_html(html)
    frappe.db.set_value(
        "DS Generation",
        provenance["name"],
        {
            "output_file": drive_file.name,
            "text_only": 1 if wants_text else 0,
        },
    )
    return {
        "generation": provenance["name"],
        "drive_file": drive_file.name,
        "title": title,
        "writer_route": f"/writer/w/{drive_file.name}",
        "docs_route": f"/studio/docs/{provenance['name']}",
        "classification": "draft",
        "text_only": wants_text,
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


# ── Print Format output → Drive (P2) ─────────────────────────────────────────
#
# Formal HTML/PDF rendering reuses Frappe's native Print Format pipeline
# (print_adapter) — Document Studio does not add a second template engine.
# The rendered bytes are stored through Drive's own file primitives behind an
# explicit authorization check, then linked back to the DS Generation row.
# The source business document is never written.


@frappe.whitelist(methods=["POST"])
def generate_print_output(
    doctype: str,
    name: str,
    print_format: str | None = None,
    output_type: str = "PDF",
    generation: str | None = None,
    title: str | None = None,
) -> dict:
    """Render an allowlisted source via Frappe Print Format into a Drive file.

    Requires read+print permission on the source (checked by print_adapter)
    and upload permission on the caller's Drive folder. If `generation` is
    given, the caller must own/have write access to that DS Generation row;
    its output_file pointer is set to the new Drive file on success.

    `classification` of the generation is left as-is: this function renders a
    faithful copy of the current source record; it is NOT an approval gate.
    """
    import os
    import tempfile
    from hashlib import sha256
    from pathlib import Path

    from suite.drive.api.permissions import user_has_permission
    from suite.drive.utils import create_drive_file, get_user_folder, update_file_size
    from suite.drive.utils.files import FileManager
    from suite.document_studio.print_adapter import render_pdf

    output_type = (output_type or "PDF").upper()
    if output_type != "PDF":
        frappe.throw(
            _("Output type {0} is not supported (only PDF in this batch)").format(output_type),
            frappe.ValidationError,
        )

    # Validate all write permissions before spending time rendering a business
    # document, and before creating any Drive row/blob.
    generation_doc = None
    if generation:
        generation_doc = frappe.get_doc("DS Generation", generation)
        if not generation_doc.has_permission("write"):
            frappe.throw(
                _("No permission to update DS Generation {0}").format(generation),
                frappe.PermissionError,
            )
        if generation_doc.source_doctype != doctype or generation_doc.source_name != name:
            frappe.throw(
                _("Generation {0} does not match the rendered source").format(generation),
                frappe.ValidationError,
            )

    folder = get_user_folder()
    if not user_has_permission(folder.name, "upload"):
        frappe.throw(_("No permission to upload to your Drive folder"), frappe.PermissionError)

    # Permission + allowlist + staleness-free read all happen in render_pdf.
    pdf = render_pdf(doctype, name, print_format)

    pf_label = print_format or "Standard"
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in f"{name}-{pf_label}")
    file_name = f"{safe_name}.pdf"[:140]

    manager = FileManager()
    fd, tmp_path = tempfile.mkstemp(prefix="ds-print-", suffix=".pdf")
    os.close(fd)
    frappe.db.after_rollback.add(lambda: _unlink_quiet(tmp_path))
    drive_file = None
    committed = {"value": False}

    def _cleanup_blob() -> None:
        if not committed["value"] and drive_file is not None:
            _delete_drive_blob_quiet(manager, drive_file)

    frappe.db.after_rollback.add(_cleanup_blob)
    frappe.db.after_commit.add(lambda: committed.__setitem__("value", True))
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(pdf)
        drive_file = create_drive_file(
            file_name,
            folder.name,
            "Document",
            lambda entity: "/" + str(manager.get_disk_path(entity)),
            mime_type="application/pdf",
            file_size=len(pdf),
            owner=frappe.session.user,
        )
        manager.upload_file(Path(tmp_path), drive_file, create_thumbnail=False)
        content_hash = sha256(pdf).hexdigest()
        drive_file.content_hash = content_hash
        drive_file.save(ignore_permissions=True)
        update_file_size(folder.name, len(pdf))
    except Exception:
        _cleanup_blob()
        _unlink_quiet(tmp_path)
        raise
    finally:
        _unlink_quiet(tmp_path)

    generation_name = None
    if generation_doc is not None:
        generation_doc.db_set({"output_file": drive_file.name, "state": "ready"})
        generation_name = generation_doc.name

    attached = announce_output(
        doctype,
        name,
        title=title or file_name,
        drive_file=drive_file.name,
        generation=generation_name,
    )

    return {
        "generation": generation_name,
        "drive_file": drive_file.name,
        "file_name": file_name,
        "title": title or file_name,
        "doctype": doctype,
        "name": name,
        "print_format": pf_label,
        "output_type": output_type,
        "file_size": len(pdf),
        "content_hash": content_hash,
        "drive_route": f"/drive/f/{drive_file.name}",
        "attached_to_source": attached,
    }


def announce_output(
    source_doctype: str,
    source_name: str,
    *,
    title: str,
    drive_file: str,
    generation: str | None = None,
) -> bool:
    """Leave a pointer to a generated file on the source record.

    A file that only lives in the author's own Drive folder is invisible to the
    colleague who prints the contract, so every generation also writes a
    timeline entry linking to it. The Drive File is deliberately NOT re-pointed
    with ``attached_to_*``: its ``file_url`` is a Drive entity path, and
    Frappe's attachment downloader would turn that into a dead link.

    Best effort by design — the file is already stored, so a failure here is
    reported as False instead of failing a successful generation.
    """
    from html import escape as html_escape

    from frappe.utils import get_url

    if not source_doctype or not source_name or not drive_file:
        return False
    try:
        if not frappe.db.exists(source_doctype, source_name):
            return False
        if not frappe.has_permission(source_doctype, "read", doc=source_name):
            return False
        url = get_url(f"/drive/f/{drive_file}")
        lines = [
            _("Generated document: {0}").format(
                f'<a href="{url}" target="_blank">{html_escape(str(title))}</a>'
            )
        ]
        if generation:
            lines.append(_("Generation {0}").format(generation))
        frappe.get_doc(
            {
                "doctype": "Comment",
                "comment_type": "Comment",
                "reference_doctype": source_doctype,
                "reference_name": source_name,
                "content": "<br>".join(lines),
            }
        ).insert(ignore_permissions=True)
        return True
    except Exception:
        frappe.logger("document_studio").warning(
            "Could not announce output on %s %s", source_doctype, source_name, exc_info=True
        )
        return False


def store_pdf_to_drive(file_name: str, pdf: bytes, title: str | None = None) -> dict:
    """Store caller-rendered PDF bytes in the caller's Drive folder."""
    return store_file_to_drive(file_name, pdf, title=title)


def store_file_to_drive(
    file_name: str,
    content: bytes,
    title: str | None = None,
    mime_type: str = "application/pdf",
    suffix: str = ".pdf",
) -> dict:
    """Store caller-rendered bytes in the caller's Drive folder.

    Shared by the Print Format path, the block-template PDF path and the DOCX
    path so all write through the same Drive primitives, permission check and
    rollback hooks. The caller owns rendering and escaping; this function only
    persists bytes.
    """
    from hashlib import sha256

    import os
    import tempfile
    from pathlib import Path

    from suite.drive.api.permissions import user_has_permission
    from suite.drive.utils import create_drive_file, get_user_folder, update_file_size
    from suite.drive.utils.files import FileManager

    if not content:
        frappe.throw(_("Nothing to store"), frappe.ValidationError)

    folder = get_user_folder()
    if not user_has_permission(folder.name, "upload"):
        frappe.throw(_("No permission to upload to your Drive folder"), frappe.PermissionError)

    manager = FileManager()
    fd, tmp_path = tempfile.mkstemp(prefix="ds-blocks-", suffix=suffix)
    os.close(fd)
    frappe.db.after_rollback.add(lambda: _unlink_quiet(tmp_path))
    drive_file = None
    committed = {"value": False}

    def _cleanup_blob() -> None:
        if not committed["value"] and drive_file is not None:
            _delete_drive_blob_quiet(manager, drive_file)

    frappe.db.after_rollback.add(_cleanup_blob)
    frappe.db.after_commit.add(lambda: committed.__setitem__("value", True))
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(content)
        drive_file = create_drive_file(
            file_name,
            folder.name,
            "Document",
            lambda entity: "/" + str(manager.get_disk_path(entity)),
            mime_type=mime_type,
            file_size=len(content),
            owner=frappe.session.user,
        )
        manager.upload_file(Path(tmp_path), drive_file, create_thumbnail=False)
        content_hash = sha256(content).hexdigest()
        drive_file.content_hash = content_hash
        drive_file.save(ignore_permissions=True)
        update_file_size(folder.name, len(content))
    except Exception:
        _cleanup_blob()
        _unlink_quiet(tmp_path)
        raise
    finally:
        _unlink_quiet(tmp_path)

    return {
        "drive_file": drive_file.name,
        "file_name": file_name,
        "title": title or file_name,
        "file_size": len(content),
        "content_hash": content_hash,
        "drive_route": f"/drive/f/{drive_file.name}",
    }


def _delete_drive_blob_quiet(manager, drive_file) -> None:
    """Remove an uploaded blob when its DB transaction will not commit."""
    try:
        manager.delete_file(drive_file)
    except Exception:
        # Cleanup is best-effort; never mask the original generation failure.
        pass


def _unlink_quiet(path: str) -> None:
    """Best-effort removal of a temporary render file."""
    import os

    try:
        os.unlink(path)
    except OSError:
        pass
