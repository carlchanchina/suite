# Copyright (c) 2026, Contributors
# For license information, please see license.txt

"""Signed ONLYOFFICE sessions over Drive's existing permissions and storage."""

import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlencode, urlsplit
from zipfile import BadZipFile, ZipFile

import frappe
import jwt
import requests
from werkzeug.utils import send_file
from werkzeug.wrappers import Response

from suite.drive.api.permissions import user_has_permission
from suite.drive.utils.files import FileManager

OFFICE_FORMATS = {
    "docx": "word",
    "doc": "word",
    "odt": "word",
    "rtf": "word",
    "xlsx": "cell",
    "xls": "cell",
    "ods": "cell",
    "pptx": "slide",
    "ppt": "slide",
    "odp": "slide",
}
EDITABLE_FORMATS = {"docx": "word/document.xml", "xlsx": "xl/workbook.xml", "pptx": "ppt/presentation.xml"}
SESSION_HOURS = 24
CALLBACK_PATH = "/api/method/suite.drive.api.onlyoffice.save_document"
READ_PATH = "/api/method/suite.drive.api.onlyoffice.read_file"


def _settings():
    settings = frappe.get_single("Drive Integration Settings")
    url = (settings.get("onlyoffice_server_url") or "").strip().rstrip("/")
    secret = settings.get_password("onlyoffice_jwt_secret") if settings.get("onlyoffice_jwt_secret") else ""
    return url, secret


def _extension(file):
    return Path(file.file_name).suffix.lower().lstrip(".")


def _get_office_file(entity_name):
    file = frappe.get_value(
        "File",
        entity_name,
        [
            "name",
            "file_name",
            "file_type",
            "file_url",
            "is_private",
            "mime_type",
            "modified",
            "content_hash",
            "status",
            "content_doctype",
            "attached_to_field",
        ],
        as_dict=True,
    )
    if (
        not file
        or file.status != "Active"
        or file.content_doctype
        or not file.file_url
        or _extension(file) not in OFFICE_FORMATS
    ):
        frappe.throw("This is not an uploaded Office file", frappe.DoesNotExistError)
    return file


def _mint_token(file, user, key, can_edit):
    _, secret = _settings()
    return jwt.encode(
        {
            "purpose": "onlyoffice-session",
            "file": file.name,
            "user": user,
            "key": key,
            "revision": str(file.modified),
            "write": can_edit,
            "exp": datetime.now(UTC) + timedelta(hours=SESSION_HOURS),
        },
        secret,
        algorithm="HS256",
    )


def _validate_token(entity_name, access_token):
    _, secret = _settings()
    try:
        claims = jwt.decode(
            access_token,
            secret,
            algorithms=["HS256"],
            options={
                "require": ["exp", "purpose", "file", "user", "key", "revision", "write"],
            },
        )
    except jwt.InvalidTokenError as exc:
        raise frappe.PermissionError("Invalid or expired Office session") from exc
    if claims["purpose"] != "onlyoffice-session" or claims["file"] != entity_name:
        raise frappe.PermissionError("Office session does not match this file")
    if not frappe.db.get_value("User", claims["user"], "enabled"):
        raise frappe.PermissionError("Office user is disabled")
    return claims


@frappe.whitelist()
def get_config(entity_name: str, editor_type: str = "desktop"):
    if editor_type not in ("desktop", "mobile"):
        frappe.throw("Invalid Office editor type")
    server_url, secret = _settings()
    if not server_url or not secret:
        frappe.throw("ONLYOFFICE is not configured")
    if not user_has_permission(entity_name, "read"):
        raise frappe.PermissionError("You cannot open this file")
    file = _get_office_file(entity_name)
    extension = _extension(file)
    can_edit = bool(
        user_has_permission(entity_name, "write")
        and extension in EDITABLE_FORMATS
        and not file.file_url.startswith(("http:", "https:"))
        and file.is_private
        and not file.attached_to_field
    )
    base = (frappe.conf.get("onlyoffice_internal_base_url") or frappe.utils.get_url()).rstrip("/")
    _origin(base)
    key = hashlib.sha256(f"{file.name}:{file.modified}:{file.content_hash}:{base}".encode()).hexdigest()
    access_token = _mint_token(file, frappe.session.user, key, can_edit)
    query = urlencode({"entity_name": entity_name, "access_token": access_token})
    config = {
        "type": editor_type,
        "documentType": OFFICE_FORMATS[extension],
        "document": {
            "fileType": extension,
            "title": file.file_name,
            "key": key,
            "url": f"{base}/api/method/suite.drive.api.onlyoffice.read_file?{query}",
            "permissions": {"edit": can_edit, "download": True, "print": True},
        },
        "editorConfig": {
            "mode": "edit" if can_edit else "view",
            "lang": "zh-CN" if (frappe.local.lang or "").startswith("zh") else (frappe.local.lang or "en"),
            "callbackUrl": f"{base}{CALLBACK_PATH}?{query}",
            "user": {
                "id": frappe.session.user,
                "name": frappe.get_value("User", frappe.session.user, "full_name") or frappe.session.user,
            },
            "customization": {"autosave": True, "forcesave": True, "compactHeader": False},
        },
    }
    config["token"] = jwt.encode(config, secret, algorithm="HS256")
    return {"serverUrl": server_url, "config": config}


def _rewindable(stream):
    """Buffer forward-only storage streams (S3 bodies) so send_file can serve them.

    werkzeug's conditional send_file needs tell/seek; object-storage bodies only
    read once, which surfaced as a bare 500 and an empty editor.
    """
    if getattr(stream, "seekable", lambda: True)():
        return stream
    return BytesIO(stream.read())


@frappe.whitelist(allow_guest=True)
def read_file(entity_name: str, access_token: str):
    claims = _validate_token(entity_name, access_token)
    if not user_has_permission(entity_name, "read", user=claims["user"]):
        raise frappe.PermissionError("Office read access was revoked")
    file = _get_office_file(entity_name)
    if not file.is_private:
        return Response(status=302, headers={"Location": file.file_url})
    return send_file(
        _rewindable(FileManager().get_file(file)),
        as_attachment=False,
        conditional=True,
        download_name=file.file_name,
        environ=frappe.request.environ,
    )


def _server_payload(signed):
    _, secret = _settings()
    try:
        decoded = jwt.decode(signed or "", secret, algorithms=["HS256"])
    except jwt.InvalidTokenError as exc:
        raise frappe.PermissionError("Invalid Office server signature") from exc
    payload = decoded.get("payload", decoded)
    if not isinstance(payload, dict):
        raise frappe.PermissionError("Invalid Office server payload")
    return payload


def _callback_payload(claims):
    body = frappe.request.get_json(silent=True) or {}
    header = frappe.request.headers.get("Authorization", "")
    signed = header[7:] if header.lower().startswith("bearer ") else body.get("token")
    payload = _server_payload(signed)
    if payload.get("key") != claims["key"] or "status" not in payload:
        raise frappe.PermissionError("Office callback does not match this document")
    return payload


def authenticate_callback():
    """Recognize server JWTs only on the two scoped Office file routes."""
    request = frappe.request
    header = request.headers.get("Authorization", "")
    is_download = (
        request.path == READ_PATH and request.method == "GET" and header.lower().startswith("bearer ")
    )
    is_callback = request.path == CALLBACK_PATH and request.method == "POST"
    if not (is_download or is_callback):
        return
    access_token = request.args.get("access_token")
    claims = _validate_token(request.args.get("entity_name"), access_token)
    if is_download:
        payload = _server_payload(header[7:])
        url = urlsplit(payload.get("url") or "")
        query = parse_qs(url.query)
        if (
            url.path != READ_PATH
            or query.get("entity_name") != [claims["file"]]
            or query.get("access_token") != [access_token]
        ):
            raise frappe.PermissionError("Office download signature does not match this file")
    else:
        _callback_payload(claims)
    # set_user clears form_dict; retain the already parsed whitelisted arguments.
    arguments = frappe.local.form_dict
    frappe.set_user(claims["user"])
    frappe.local.form_dict = arguments


@frappe.whitelist(allow_guest=True, methods=["POST"])
def save_document(entity_name: str | None = None, access_token: str | None = None):
    # JSON RPC bodies do not include URL arguments in Frappe's form_dict.
    entity_name = frappe.request.args.get("entity_name") or entity_name
    access_token = frappe.request.args.get("access_token") or access_token
    claims = _validate_token(entity_name, access_token)
    payload = _callback_payload(claims)
    status = str(payload["status"])
    if status in ("2", "6"):
        if not claims["write"] or not user_has_permission(entity_name, "write", user=claims["user"]):
            raise frappe.PermissionError("Office write access was revoked")
        file = _get_office_file(entity_name)
        if not file.is_private or file.attached_to_field:
            raise frappe.PermissionError("Field-bound or public attachments are view-only")
        if _extension(file) not in EDITABLE_FORMATS:
            raise frappe.PermissionError("This Office format is view-only")
        _download_and_save(file, claims, payload.get("url"))
    elif status in ("3", "7"):
        frappe.log_error(title="ONLYOFFICE save failed", message=f"File {entity_name}, status {status}")
    return Response(json.dumps({"error": 0}), mimetype="application/json")


def _origin(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid Office download URL")
    return parsed.scheme, parsed.hostname.lower(), parsed.port or (443 if parsed.scheme == "https" else 80)


def _validate_download_url(url):
    server_url, _ = _settings()
    try:
        if _origin(url) != _origin(server_url):
            raise ValueError("Office download must come from the configured Document Server")
    except (ValueError, TypeError, AttributeError) as exc:
        frappe.throw(str(exc), frappe.ValidationError)


def _download_and_save(file, claims, url):
    _validate_download_url(url)
    limit = int(frappe.conf.get("onlyoffice_max_download_bytes") or 100 * 1024 * 1024)
    revision_key = f"onlyoffice-revision:{file.name}:{claims['key']}"
    expected = frappe.cache.get_value(revision_key) or claims["revision"]
    manager = FileManager()
    directory = manager.site_folder / "private" / "files"
    with TemporaryDirectory(prefix="onlyoffice-", dir=directory) as temp:
        scratch = Path(temp) / f"document.{_extension(file)}"
        with requests.get(url, timeout=(10, 120), stream=True, allow_redirects=False) as response:
            response.raise_for_status()
            if 300 <= response.status_code < 400:
                frappe.throw("Office download redirects are not allowed")
            size = 0
            with scratch.open("wb") as stream:
                for chunk in response.iter_content(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        frappe.throw("Edited Office file exceeds the download limit")
                    stream.write(chunk)
        _validate_saved_format(scratch)
        modified = _write_back(file.name, scratch, claims["user"], expected)
        # Failed transactions must not authorize a later stale overwrite.
        frappe.db.after_commit.add(
            lambda: frappe.cache.set_value(revision_key, modified, expires_in_sec=SESSION_HOURS * 3600)
        )


def _validate_saved_format(path):
    try:
        with ZipFile(path) as archive:
            if EDITABLE_FORMATS[path.suffix.lstrip(".")] not in archive.namelist():
                raise BadZipFile("Missing Office document content")
    except BadZipFile as exc:
        frappe.throw(f"Invalid edited Office document: {exc}")


def _write_back(entity_name, scratch, actor, expected_modified):
    from suite.drive.webdav.put import overwrite_file

    return overwrite_file(
        entity_name, scratch, actor=actor, expected_modified=expected_modified, source="ONLYOFFICE"
    )
