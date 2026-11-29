"""Preview and publish page-level PDF edits using Drive permissions and storage."""

import hashlib
import json
import re
import secrets
import time
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import frappe
from frappe.rate_limiter import rate_limit

from suite.drive.api.stirling_pdf import (
    DOCTYPE,
    MAX_INPUTS,
    _config,
    _output_name,
    _save_outputs,
    _sources,
    _target,
)
from suite.drive.api.storage import acquire_owner_storage_lock
from suite.drive.stirling_pdf.engine import (
    OPERATIONS,
    Client,
    EngineError,
    operation_request,
    validate_pdf,
)
from suite.drive.stirling_pdf.page_plan import combine_preview, edit_pages
from suite.drive.utils.files import FileManager

MAX_BYTES = 16 * 1024 * 1024
MAX_PAGES = 500
TTL = 600
WORKSPACE_OPERATIONS = {"pages", "rotate", "merge", "split"}


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _cache_key():
    # One bounded candidate per user per site. Another preview replaces it.
    return "drive-pdf-workspace:" + _digest(frappe.session.user.encode())


def _validate_request(operation, names, options):
    if (
        operation not in WORKSPACE_OPERATIONS
        or not isinstance(names, list)
        or not 1 <= len(names) <= MAX_INPUTS
        or any(not isinstance(name, str) or not name or len(name) > 140 for name in names)
        or len(set(names)) != len(names)
        or (len(names) < 2 if operation == "merge" else len(names) != 1)
        or not isinstance(options, dict)
    ):
        raise EngineError("Invalid PDF editing request")
    allowed = {"pages": "order", "rotate": "angle", "split": "pages"}
    field = allowed.get(operation)
    values = {field: options.get(field)} if field else {}
    if operation != "pages":
        operation_request(operation, values)
        return values
    pages = values["order"]
    if (
        not isinstance(pages, list)
        or not 1 <= len(pages) <= MAX_PAGES
        or any(
            not isinstance(row, list)
            or len(row) != 2
            or any(type(value) is not int for value in row)
            or row[0] < 1
            or row[1] not in (0, 90, 180, 270)
            for row in pages
        )
        or len({row[0] for row in pages}) != len(pages)
    ):
        raise EngineError("Invalid page order or rotation")
    return values


def _read_sources(sources, limit):
    manager = FileManager()
    inputs = []
    remaining = limit
    for source in sources:
        if (source.file_size or 0) > remaining:
            raise EngineError("PDF inputs exceed the workspace size limit")
        with manager.get_file(source, stream=True) as stream:
            data = stream.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0:
            raise EngineError("PDF inputs exceed the workspace size limit")
        validate_pdf(data)
        inputs.append(data)
    return inputs


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=5, seconds=60)
def preview(operation: str, source_ids: list, options: dict | None = None):
    config = _config()
    if not config["enabled"]:
        frappe.throw(frappe._("PDF tools are not enabled"))
    try:
        values = _validate_request(operation, source_ids, options if options is not None else {})
        sources = _sources(source_ids)
        folder = sources[0].folder
        _target(folder)
        limit = min(config["max_bytes"], MAX_BYTES)
        inputs = _read_sources(sources, limit)
        if operation == "pages":
            outputs = [edit_pages(inputs[0], values["order"])]
        else:
            client = Client(
                config["url"],
                config["key"],
                lambda: _sources(source_ids),
                max_bytes=limit,
                timeout=min(45, config["timeout"]),
            )
            try:
                parts = [
                    (source.file_name, BytesIO(data))
                    for source, data in zip(sources, inputs, strict=True)
                ]
                outputs = client.process(operation, parts, values)
            finally:
                client.close()
        if sum(map(len, outputs)) > limit:
            raise EngineError("PDF output exceeds the workspace size limit")
        displayed = combine_preview(outputs)
        if len(displayed) > limit:
            raise EngineError("PDF preview exceeds the workspace size limit")
    except EngineError as error:
        frappe.throw(frappe._(str(error)))

    # No source bytes or credentials enter the cache. Saving consumes a hash of the
    # receipt via the audit row; raw receipts are never included in URLs or audit.
    token = secrets.token_hex(32)
    frappe.cache.set_value(
        _cache_key(),
        {
            "id": _digest(token.encode()),
            "expires": time.time() + TTL,
            "sources": source_ids,
            "hashes": [_digest(data) for data in inputs],
            "outputs": outputs,
            "folder": folder,
            "limit": limit,
            "operation": operation,
            "options": values,
            "output_name": Path(sources[0].file_name).stem[:154] + "-edited.pdf",
        },
        expires_in_sec=TTL,
    )
    frappe.local.response_headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-PDF-Preview": token,
            "X-PDF-Output-Count": str(len(outputs)),
        }
    )
    frappe.local.response.update(type="download", filename="preview.pdf", filecontent=displayed)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=60)
def save():
    receipt = frappe.get_request_header("X-PDF-Preview") or ""
    if not _config()["enabled"] or not re.fullmatch("[0-9a-f]{64}", receipt):
        raise frappe.PermissionError
    candidate = frappe.cache.get_value(_cache_key())
    if (
        not candidate
        or candidate["expires"] <= time.time()
        or candidate["id"] != _digest(receipt.encode())
    ):
        raise frappe.PermissionError(frappe._("PDF preview expired. Create a new preview."))
    audit_id = candidate["id"]
    acquire_owner_storage_lock(frappe.session.user)
    for name in sorted(candidate["sources"]):
        if not frappe.db.get_value("File", name, "name", for_update=True):
            raise frappe.PermissionError
    if frappe.db.get_value(DOCTYPE, audit_id, "name", for_update=True):
        # A retry after a lost response should recover the same result.
        from suite.drive.api.stirling_pdf import get_job

        return get_job(audit_id)
    sources = _sources(candidate["sources"])
    _target(candidate["folder"])
    if sources[0].folder != candidate["folder"]:
        frappe.throw(frappe._("The original PDF moved. Create a new preview."))
    try:
        inputs = _read_sources(sources, candidate["limit"])
    except EngineError as error:
        frappe.throw(frappe._(str(error)))
    if [_digest(data) for data in inputs] != candidate["hashes"]:
        frappe.throw(frappe._("The original PDF changed. Create a new preview."))

    job = SimpleNamespace(
        operation=candidate["operation"],
        source_file_ids=json.dumps(candidate["sources"]),
        folder=candidate["folder"],
        output_name=_output_name(candidate["operation"], sources[0], candidate["output_name"]),
    )
    outputs = _save_outputs(candidate["outputs"], job, sources)
    frappe.get_doc(
        {
            "doctype": DOCTYPE,
            "status": "Completed",
            "source_file_ids": job.source_file_ids,
            "folder": job.folder,
            "output_name": job.output_name,
            "stirling_operation": OPERATIONS.get(job.operation, "workspace-page-plan"),
            "operation": job.operation if job.operation not in {"pages", "rotate"} else None,
            "output_file_ids": json.dumps(outputs),
            "parameters": json.dumps(
                {
                    **candidate["options"],
                    "workspace_operation": job.operation,
                    "source_sha256": candidate["hashes"],
                    "output_sha256": [_digest(data) for data in candidate["outputs"]],
                }
            ),
        }
    ).insert(ignore_permissions=True, set_name=audit_id)
    return {
        "name": audit_id,
        "status": "Completed",
        "outputs": [
            {"name": name, "file_name": frappe.db.get_value("File", name, "file_name")}
            for name in outputs
        ],
    }
