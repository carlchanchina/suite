"""Authenticated manual handoff to a configured PDF editor."""

import hashlib
import json
import secrets
import time
from types import SimpleNamespace
from urllib.parse import quote

import frappe
from frappe.rate_limiter import rate_limit

from suite.drive.extensions.host import FileManager, acquire_owner_storage_lock, user_has_permission
from suite.drive.extensions.pdf.engine import validate_pdf, validate_url
from suite.drive.extensions.pdf.service import DOCTYPE, _config, _save_outputs, _sources, _target

TTL = 30 * 60
MAX_BYTES = 32 * 1024 * 1024


def _editor_url():
    url = frappe.conf.get("stirling_pdf_editor_url")
    if not url or not _config()["enabled"]:
        return None
    if "{host}" in url:
        request = getattr(frappe.local, "request", None)
        host = (getattr(request, "host", None) or "").split(":", 1)[0]
        if not host:
            return None
        url = url.replace("{host}", host)
    return validate_url(url)


@frappe.whitelist(methods=["GET"])
def availability():
    return {"enabled": frappe.session.user != "Guest" and bool(_editor_url())}


def _source(file_id):
    source = _sources([file_id])[0]
    if not user_has_permission(source, "write") or not frappe.has_permission(
        "File", "write", doc=source
    ):
        raise frappe.PermissionError
    return source


def _bytes(source):
    stream = FileManager().get_file(source, stream=True)
    try:
        data = stream.read(MAX_BYTES + 1)
    finally:
        stream.close()
    if len(data) > MAX_BYTES:
        frappe.throw(frappe._("PDF exceeds the editing size limit"))
    validate_pdf(data)
    return data


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=5, seconds=60)
def begin(file_id: str):
    url = _editor_url()
    if not url:
        frappe.throw(frappe._("PDF editing is not configured"))
    source = _source(file_id)
    _target(source.folder)
    data = _bytes(source)
    token = secrets.token_hex(32)
    frappe.cache.set_value(
        _cache_key(token),
        {
            "user": frappe.session.user,
            "file": source.name,
            "folder": source.folder,
            "hash": hashlib.sha256(data).hexdigest(),
            "started_at": frappe.utils.now(),
            "expires": time.time() + TTL,
        },
        expires_in_sec=TTL,
    )
    base = url.rstrip("/")
    editor_url = f"{base}/_suite_stirling_open?ticket={token}&name={quote(source.file_name, safe='')}"
    return {"ticket": token, "editor_url": editor_url}


def _cache_key(ticket):
    return "pdf-edit:" + hashlib.sha256(ticket.encode()).hexdigest()


def _ticket(ticket):
    if not _editor_url():
        raise frappe.PermissionError
    if (
        not isinstance(ticket, str)
        or len(ticket) != 64
        or any(char not in "0123456789abcdef" for char in ticket)
    ):
        raise frappe.PermissionError
    key = _cache_key(ticket)
    session = frappe.cache.get_value(key)
    if not session or session["user"] != frappe.session.user or session["expires"] <= time.time():
        raise frappe.PermissionError
    return key, session


def _snapshot(session):
    source = _source(session["file"])
    _target(session["folder"])
    data = _bytes(source)
    if source.folder != session["folder"] or hashlib.sha256(data).hexdigest() != session["hash"]:
        frappe.throw(frappe._("The original PDF changed. Start a new editing session."))
    return source, data


@frappe.whitelist(methods=["POST"])
def download(ticket: str):
    _, session = _ticket(ticket)
    source, data = _snapshot(session)
    frappe.local.response_headers["Cache-Control"] = "private, no-store"
    frappe.local.response.update(type="download", filename=source.file_name, filecontent=data)


@frappe.whitelist(methods=["GET"])
def open_document(ticket: str):
    """GET handoff used by the same-origin Stirling bridge page (ticket-bound)."""
    _, session = _ticket(ticket)
    source, data = _snapshot(session)
    frappe.local.response_headers["Cache-Control"] = "private, no-store"
    frappe.local.response.update(type="download", filename=source.file_name, filecontent=data)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=5, seconds=60)
def checkin(ticket: str):
    key, session = _ticket(ticket)
    upload = frappe.request.files.get("file")
    data = upload.stream.read(MAX_BYTES + 1) if upload else b""
    if len(data) > MAX_BYTES:
        frappe.throw(frappe._("PDF exceeds the editing size limit"))
    validate_pdf(data)
    acquire_owner_storage_lock(frappe.session.user)
    frappe.db.get_value("File", session["file"], "name", for_update=True)
    _ticket(ticket)
    try:
        consumed = frappe.db.get_value(DOCTYPE, key.removeprefix("pdf-edit:"), "name", for_update=True)
    except frappe.QueryDeadlockError as exc:
        raise frappe.PermissionError(frappe._("PDF editing session is no longer available")) from exc
    if consumed:
        raise frappe.PermissionError(frappe._("PDF editing session is no longer available"))
    source, _ = _snapshot(session)
    return _publish(key, session, source, data)


def _publish(key, session, source, data):
    audit_id = key.removeprefix("pdf-edit:")
    job = SimpleNamespace(
        operation="manual_edit",
        source_file_ids=json.dumps([source.name]),
        folder=session["folder"],
        output_name=source.file_name.rsplit(".", 1)[0][:160] + "-edited.pdf",
    )
    outputs = _save_outputs([data], job, [source])
    audit = frappe.get_doc(
        {
            "doctype": DOCTYPE,
            "status": "Completed",
            "stirling_operation": "manual-edit-handoff",
            "source_file_ids": job.source_file_ids,
            "folder": job.folder,
            "output_name": job.output_name,
            "output_file_ids": json.dumps(outputs),
            "parameters": json.dumps(
                {
                    "source_sha256": session["hash"],
                    "output_sha256": hashlib.sha256(data).hexdigest(),
                    "started_at": session["started_at"],
                    "checked_in_at": frappe.utils.now(),
                    "editor": frappe.session.user,
                }
            ),
        }
    ).insert(ignore_permissions=True, set_name=audit_id)
    frappe.db.after_commit.add(lambda: frappe.cache.delete_value(key))
    return {"file": outputs[0], "job": audit.name}
