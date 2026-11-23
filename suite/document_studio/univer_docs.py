"""Text-mode Univer editing for generated Writer drafts.

Univer Docs is embedded as a *text* editor: it loads a text stream and saves a
text stream. That is only safe for drafts that were explicitly generated as
plain text. Rich drafts (tables, images, headings, lists, headers, footers) are
read-only here and must be opened in Writer or Euro-Office; flattening them
through this API would silently destroy structure.

Guards, all enforced server-side:

1. ``DS Generation.text_only`` must be set — a draft is opt-in plain text.
2. The stored Writer HTML must still be plain at load *and* at save time.
3. The caller must prove it saw the current revision: ``expected_modified``
   (row lock) and ``expected_hash`` (sha256 of the HTML at load) both match.
4. Write permission is checked against the Drive entity, not just the doctype.
"""

from hashlib import sha256

import frappe
from frappe import _

from suite.document_studio import text_draft
from suite.drive.api.permissions import get_entity_with_permissions, user_has_permission

MAX_TEXT_CHARS = 100_000


def _content_hash(html: str | None) -> str:
    return sha256(str(html or "").encode("utf-8")).hexdigest()


def _open_draft(generation: str):
    """Load the DS Generation + Drive entity, enforcing Writer draft shape."""
    draft = frappe.get_doc("DS Generation", generation)
    draft.check_permission("read")
    if draft.editor_type != "writer" or draft.state != "draft" or not draft.output_file:
        frappe.throw(_("Select a generated Writer draft."), frappe.ValidationError)
    file = get_entity_with_permissions(draft.output_file)
    if file["content_doctype"] != "Writer Document":
        frappe.throw(_("The draft does not reference a Writer document."), frappe.ValidationError)
    writer = frappe.get_doc("Writer Document", file["content_docname"])
    if writer.collab:
        frappe.throw(_("Open collaborative drafts in Writer."), frappe.ValidationError)
    return draft, file, writer


@frappe.whitelist(methods=["GET"])
def load_draft(generation: str):
    """Return the text buffer plus whether this draft may be saved from here."""
    draft, file, writer = _open_draft(generation)
    writer.check_permission("read")
    html = writer.html or ""
    plain = text_draft.is_plain_html(html)
    text_only = bool(int(draft.get("text_only") or 0))
    can_write = user_has_permission(file["name"], "write")
    save_mode = "plain" if plain and text_only else ("rich" if not plain else "unmarked")
    reason = ""
    if save_mode == "rich":
        reason = _(
            "This draft contains tables, images or other formatting. Open it in Writer "
            "or Euro-Office; saving plain text here would remove that content."
        )
    elif save_mode == "unmarked":
        reason = _(
            "This draft was not generated as plain text, so the text editor is read-only. "
            "Use Writer or Euro-Office for the final file."
        )
    return {
        "title": file["file_name"],
        "text": text_draft.html_to_text(html),
        "modified": str(writer.modified),
        "content_hash": _content_hash(html),
        "save_mode": save_mode,
        "text_only": text_only,
        "can_write": can_write,
        "can_save": can_write and save_mode == "plain",
        "reason": reason,
        "editor_routes": {
            "writer": f"/writer/w/{file['name']}",
            "drive": f"/drive/f/{file['name']}",
        },
    }


@frappe.whitelist(methods=["POST"])
def save_draft(generation: str, text: str, expected_modified: str, expected_hash: str):
    """Save the text buffer, refusing anything that would destroy structure."""
    raw = str(text or "")
    if len(raw) > MAX_TEXT_CHARS:
        frappe.throw(_("The draft exceeds the text limit."), frappe.ValidationError)

    draft, file, writer = _open_draft(generation)
    if not int(draft.get("text_only") or 0):
        frappe.throw(
            _(
                "This draft is not marked as plain text. Saving text here would remove "
                "tables, images and formatting. Use Writer or Euro-Office instead."
            ),
            frappe.PermissionError,
        )
    if not user_has_permission(file["name"], "write"):
        frappe.throw(_("You do not have write access to this draft."), frappe.PermissionError)

    # Row lock: the revision check and the write must observe the same row.
    current = frappe.db.get_value(
        "Writer Document",
        file["content_docname"],
        ["modified", "html", "collab"],
        for_update=True,
        as_dict=True,
    ) or {}
    current_html = current.get("html") or ""
    if int(current.get("collab") or 0):
        frappe.throw(_("Open collaborative drafts in Writer."), frappe.ValidationError)
    if str(current.get("modified")) != str(expected_modified):
        frappe.throw(_("The draft changed. Reopen it before saving."), frappe.TimestampMismatchError)
    if _content_hash(current_html) != str(expected_hash or ""):
        frappe.throw(
            _("The draft content changed since it was opened. Reopen it before saving."),
            frappe.ValidationError,
        )
    if not text_draft.is_plain_html(current_html):
        frappe.throw(
            _(
                "This document contains rich content that the text editor cannot preserve. "
                "Open it in Writer or Euro-Office instead."
            ),
            frappe.ValidationError,
        )

    try:
        html = text_draft.text_to_html(raw)
    except ValueError:
        frappe.throw(_("The draft contains characters that cannot be stored."), frappe.ValidationError)

    writer.save_html(html)
    return {
        "modified": str(writer.modified),
        "content_hash": _content_hash(html),
        "save_mode": "plain",
    }
