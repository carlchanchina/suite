"""Plain-text Univer editing for generated Writer drafts."""
from html import escape

from bs4 import BeautifulSoup

import frappe
from frappe import _

from suite.drive.api.permissions import get_entity_with_permissions, user_has_permission


def _get_draft(generation: str):
    draft = frappe.get_doc("DS Generation", generation)
    draft.check_permission("read")
    if draft.editor_type != "writer" or draft.state != "draft" or not draft.output_file:
        frappe.throw(_("Select a generated Writer draft."))
    file = get_entity_with_permissions(draft.output_file)
    if file["content_doctype"] != "Writer Document":
        frappe.throw(_("The draft does not reference a Writer document."))
    return file


def _get_writer(file):
    doc = frappe.get_doc("Writer Document", file["content_docname"])
    if doc.collab:
        frappe.throw(_("Open collaborative drafts in Writer."))
    return doc


@frappe.whitelist(methods=["GET"])
def load_draft(generation: str):
    file = _get_draft(generation)
    doc = _get_writer(file)
    doc.check_permission("read")
    soup = BeautifulSoup(doc.html or "", "html.parser")
    for node in soup(["script", "style", "template"]):
        node.decompose()
    paragraphs = soup.find_all("p", recursive=False)
    plain = all(node.name == "p" and node.find() is None for node in soup.children)
    return {
        "title": file["file_name"],
        "text": "\n".join(p.get_text() for p in paragraphs) if plain else soup.get_text("\n", strip=True),
        "modified": str(doc.modified),
        "can_write": user_has_permission(file["name"], "write"),
    }


@frappe.whitelist(methods=["POST"])
def save_draft(generation: str, text: str, expected_modified: str):
    if len(text) > 100_000:
        frappe.throw(_("The draft exceeds the text limit."))
    file = _get_draft(generation)
    if not user_has_permission(file["name"], "write"):
        frappe.throw(_("You do not have write access to this draft."), frappe.PermissionError)
    current = frappe.db.get_value("Writer Document", file["content_docname"], "modified", for_update=True)
    if str(current) != expected_modified:
        frappe.throw(_("The draft changed. Reopen it before saving."), frappe.TimestampMismatchError)
    doc = _get_writer(file)
    doc.save_html("".join(f"<p>{escape(line)}</p>" for line in text.split("\n")))
    return {"modified": str(doc.modified)}
