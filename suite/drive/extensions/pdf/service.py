"""Drive-owned PDF jobs over upstream Drive nodes. Engine credentials stay server-side."""

from __future__ import annotations

import json
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path

import frappe
from frappe.rate_limiter import rate_limit

from suite.drive._core import access, nodes
from suite.drive._core.errors import DriveForbidden, DriveNotFound
from suite.drive._core.roles import READ, UPLOAD
from suite.drive._core.roots import personal_root_for
from suite.drive.extensions.pdf.engine import OPERATIONS, Client, EngineError, operation_request, validate_pdf
from suite.drive.framework import is_drive_admin, principals_for, principals_for_request

DOCTYPE = "Drive PDF Job"
MAX_INPUTS = 20
EXECUTE_JOB_METHOD = "suite.drive.extensions.pdf.service.execute_job"


def _config():
    settings = frappe.get_single("Drive Integration Settings")

    def value(key, default=None):
        if key in frappe.conf:
            return frappe.conf[key]
        stored = settings.get(key)
        return default if stored is None else stored

    return {
        "enabled": bool(frappe.utils.cint(value("stirling_pdf_enabled", 0))),
        "url": (value("stirling_pdf_server_url", "") or "").strip(),
        "key": (
            frappe.conf.get("stirling_pdf_api_key")
            if "stirling_pdf_api_key" in frappe.conf
            else settings.get_password("stirling_pdf_api_key")
            if settings.get("stirling_pdf_api_key")
            else ""
        ),
        "max_bytes": min(
            max(int(frappe.conf.get("stirling_pdf_max_bytes", 100 * 1024 * 1024)), 1024), 512 * 1024 * 1024
        ),
        "timeout": min(max(int(frappe.conf.get("stirling_pdf_timeout", 600)), 10), 900),
    }


def _admin():
    if not is_drive_admin():
        raise DriveForbidden(frappe._("Only administrators can configure PDF tools"))


@frappe.whitelist()
def capabilities():
    return {"enabled": _config()["enabled"]}


@frappe.whitelist()
def get_settings():
    _admin()
    config = _config()
    return {
        "enabled": config["enabled"],
        "server_url": config["url"],
        "key_configured": bool(config["key"]),
        "overridden": any(
            k in frappe.conf
            for k in ("stirling_pdf_enabled", "stirling_pdf_server_url", "stirling_pdf_api_key")
        ),
    }


@frappe.whitelist(methods=["POST"])
def save_settings(enabled: bool, server_url: str, api_key: str | None = None):
    _admin()
    from suite.drive.extensions.pdf.engine import validate_url

    if server_url:
        try:
            server_url = validate_url(server_url.strip())
        except EngineError as error:
            frappe.throw(frappe._(str(error)))
    if frappe.utils.cint(enabled) and not server_url:
        frappe.throw(frappe._("Stirling-PDF server URL is required"))
    settings = frappe.get_single("Drive Integration Settings")
    settings.stirling_pdf_enabled = frappe.utils.cint(enabled)
    settings.stirling_pdf_server_url = server_url
    if api_key and api_key != "********":
        settings.stirling_pdf_api_key = api_key
    settings.save(ignore_permissions=True)
    return {"saved": True}


@frappe.whitelist(methods=["POST"])
def test_connection():
    _admin()
    config = _config()
    client = None
    try:
        client = Client(config["url"], config["key"], _admin, timeout=15)
        return client.health()
    except EngineError as error:
        frappe.throw(frappe._(str(error)))
    finally:
        if client:
            client.close()


def _sources(principals, names):
    if (
        not principals.user
        or principals.user == "Guest"
        or not frappe.db.get_value("User", principals.user, "enabled")
    ):
        raise DriveForbidden(frappe._("PDF processing permission was revoked"))
    files = []
    for name in names:
        try:
            row = nodes.get(principals, name)
        except (DriveForbidden, DriveNotFound) as exc:
            raise DriveForbidden(frappe._("PDF processing permission was revoked")) from exc
        if (
            row.kind != "file"
            or row.state != "Active"
            or row.content_doctype
            or Path(row.title).suffix.lower() != ".pdf"
        ):
            frappe.throw(frappe._("Only active uploaded PDF files can be processed"))
        if not access.check(row, READ, principals):
            raise DriveForbidden(frappe._("PDF processing permission was revoked"))
        files.append(row)
    return files


def _target(principals, folder):
    try:
        row = nodes.stored(folder)
    except DriveNotFound as exc:
        raise DriveForbidden(frappe._("You need upload permission in the output folder")) from exc
    if row.kind not in ("root", "folder") or row.state != "Active":
        frappe.throw(frappe._("The output folder is unavailable"))
    try:
        access.require(row, UPLOAD, principals)
    except (DriveForbidden, DriveNotFound) as exc:
        raise DriveForbidden(frappe._("You need upload permission in the output folder")) from exc
    return row


def _arguments(operation, source_ids, options):
    names = frappe.parse_json(source_ids) if isinstance(source_ids, str) else source_ids
    values = frappe.parse_json(options) if isinstance(options, str) else options or {}
    if (
        not isinstance(names, list)
        or not names
        or len(names) > MAX_INPUTS
        or any(not isinstance(n, str) or not n or len(n) > 140 for n in names)
        or len(set(names)) != len(names)
        or (operation != "merge" and len(names) != 1)
        or (operation == "merge" and len(names) < 2)
    ):
        frappe.throw(frappe._("Select one PDF, or at least two PDFs to merge"))
    if not isinstance(values, dict) or operation == "rotate":
        frappe.throw(frappe._("Invalid PDF tool options"))
    values = {k: v for k, v in values.items() if k in ("pages", "languages", "text")}
    try:
        operation_request(operation, values)
    except EngineError as error:
        frappe.throw(frappe._(str(error)))
    return names, values


def _output_name(operation, source, name, index=0, count=1):
    extension = {"word": ".docx", "excel": ".xlsx"}.get(operation, ".pdf")
    if not name:
        stem = Path(source.title).stem
        suffix = {
            "compress": frappe._("Compressed"),
            "ocr": "OCR",
            "watermark": frappe._("Watermarked"),
            "split": frappe._("Split"),
        }.get(operation, "")
        name = (
            frappe._("Merged file") + "-" + frappe.utils.nowdate().replace("-", "")
            if operation == "merge"
            else stem + ("-" + suffix if suffix else "")
        ) + extension
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 180
        or any(ord(c) < 32 or c in "/\\" for c in name)
        or name.startswith(".")
    ):
        frappe.throw(frappe._("Invalid output file name"))
    stem = name.strip()
    if stem.lower().endswith(extension):
        stem = stem[: -len(extension)]
    return stem + (f"-{index + 1}" if count > 1 else "") + extension


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=5, seconds=60)
def start_job(
    operation: str,
    source_ids: str,
    options: str | None = None,
    output_name: str = "",
    folder: str | None = None,
):
    config = _config()
    if not config["enabled"]:
        frappe.throw(frappe._("PDF tools are not enabled"))
    names, values = _arguments(operation, source_ids, options)
    principals = principals_for_request()
    sources = _sources(principals, names)
    if folder == "__personal__":
        folder = personal_root_for(principals.user)
    folder = folder or sources[0].parent_node
    _target(principals, folder)
    name = _output_name(operation, sources[0], output_name)
    job = frappe.get_doc(
        {
            "doctype": DOCTYPE,
            "operation": operation,
            "source_file_ids": json.dumps(names),
            "folder": folder,
            "parameters": json.dumps(values),
            "output_name": name,
            "status": "Queued",
            "stirling_operation": OPERATIONS[operation],
        }
    )
    job.insert(ignore_permissions=True)
    frappe.enqueue(
        EXECUTE_JOB_METHOD,
        queue="long",
        timeout=1200,
        enqueue_after_commit=True,
        job_id="drive-pdf-" + job.name,
        pdf_job_name=job.name,
    )
    return {"name": job.name, "status": job.status}


@frappe.whitelist()
def get_job(job_name: str):
    job = frappe.get_doc(DOCTYPE, job_name)
    if job.owner != frappe.session.user:
        raise DriveForbidden(frappe._("You do not have access to this PDF job"))
    principals = principals_for_request()
    _sources(principals, json.loads(job.source_file_ids))
    outputs = json.loads(job.output_file_ids or "[]")
    result = []
    for output in outputs:
        try:
            row = nodes.get(principals, output)
        except (DriveForbidden, DriveNotFound) as exc:
            raise DriveForbidden(frappe._("PDF processing permission was revoked")) from exc
        if not access.check(row, READ, principals):
            raise DriveForbidden(frappe._("PDF processing permission was revoked"))
        result.append({"name": output, "file_name": row.title})
    return {
        "name": job.name,
        "status": job.status,
        "error": job.error_message,
        "outputs": result,
    }


def _save_outputs(principals, outputs, job, sources):
    names = []
    source_names = json.loads(job.source_file_ids)
    for i, content in enumerate(outputs):
        _sources(principals, source_names)
        _target(principals, job.folder)
        title = _output_name(job.operation, sources[0], job.output_name, i, len(outputs))
        names.append(nodes.store_file(principals, job.folder, title, BytesIO(content)))
    return names


def execute_job(pdf_job_name):
    """RQ entry point. Never expose upstream response bodies or exception details."""
    previous = frappe.session.user
    client = None
    isolation = None
    try:
        job = frappe.get_doc(DOCTYPE, pdf_job_name, for_update=True)
        if job.status != "Queued":
            return
        frappe.set_user(job.owner)
        principals = principals_for(job.owner)
        names = json.loads(job.source_file_ids)
        sources = _sources(principals, names)
        _target(principals, job.folder)
        job.status = "Running"
        job.save(ignore_permissions=True)
        isolation = _set_read_committed()
        frappe.db.commit()
        config = _config()
        if not config["enabled"]:
            raise EngineError("PDF tools are not enabled")
        client = Client(
            config["url"],
            config["key"],
            lambda: (_sources(principals, names), _target(principals, job.folder)),
            max_bytes=config["max_bytes"],
            timeout=config["timeout"],
        )
        total, inputs = 0, []
        with ExitStack() as stack:
            for source in sources:
                if (source.size or 0) > config["max_bytes"] - total:
                    raise EngineError("PDF inputs exceed the size limit")
                stream, _mime = nodes.read_file(principals, source.name)
                try:
                    data = stream.read(config["max_bytes"] - total + 1)
                finally:
                    stream.close()
                total += len(data)
                if total > config["max_bytes"]:
                    raise EngineError("PDF inputs exceed the size limit")
                validate_pdf(data)
                inputs.append((source.title, stack.enter_context(BytesIO(data))))
            outputs = client.process(job.operation, inputs, json.loads(job.parameters))
        job.output_file_ids = json.dumps(_save_outputs(principals, outputs, job, sources))
        job.status = "Completed"
        job.error_message = ""
        job.save(ignore_permissions=True)
    except Exception as error:
        frappe.db.rollback()
        # Do not stringify requests/Frappe exceptions: either may embed credentials or URLs.
        message = (
            str(error)
            if isinstance(error, EngineError)
            else (
                "PDF processing permission was revoked"
                if isinstance(error, (frappe.PermissionError, DriveForbidden))
                else "PDF processing failed; no output files were published"
            )
        )
        frappe.db.set_value(DOCTYPE, pdf_job_name, {"status": "Failed", "error_message": frappe._(message)})
    finally:
        if client:
            client.close()
        if isolation:
            _set_isolation(isolation)
        frappe.set_user(previous)


def _set_isolation(level):
    allowed = {"READ UNCOMMITTED", "READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"}
    level = level.upper().replace("-", " ")
    if level not in allowed:
        raise EngineError("Unsupported database isolation level")
    statement = (
        "SET SESSION CHARACTERISTICS AS TRANSACTION ISOLATION LEVEL "
        if frappe.conf.get("db_type") == "postgres"
        else "SET SESSION TRANSACTION ISOLATION LEVEL "
    )
    frappe.db.sql(statement + level)


def _set_read_committed():
    query = (
        "SHOW transaction_isolation" if frappe.conf.get("db_type") == "postgres" else "SELECT @@tx_isolation"
    )
    previous = frappe.db.sql(query)[0][0]
    _set_isolation("READ COMMITTED")
    return previous


def expire_stale_jobs():
    """Reconcile hard-killed workers without replaying or duplicating outputs."""
    now = frappe.utils.now_datetime()
    for status, field, seconds in [("Running", "modified", 1800), ("Queued", "creation", 86400)]:
        cutoff = frappe.utils.add_to_date(now, seconds=-seconds)
        filters = {"status": status, field: ["<", cutoff]}
        for name in frappe.get_all(DOCTYPE, filters=filters, pluck="name"):
            frappe.db.set_value(
                DOCTYPE,
                {"name": name, **filters},
                {"status": "Failed", "error_message": frappe._("PDF job expired; please start a new job")},
            )
