"""Drive-owned PDF jobs. Engine credentials and temporary results stay server-side."""

import hashlib
import json
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import frappe
from frappe.rate_limiter import rate_limit
from werkzeug.datastructures import FileStorage

from suite.drive.extensions.host import (
    FileManager,
    acquire_owner_storage_lock,
    apply_file_size_delta,
    create_drive_file,
    get_new_file_name,
    get_s3_key,
    get_s3_url,
    get_user_folder,
    is_drive_site_admin,
    user_has_permission,
    validate_quota,
)
from suite.drive.extensions.pdf.engine import OPERATIONS, Client, EngineError, operation_request, validate_pdf

DOCTYPE = "Drive PDF Job"
MAX_INPUTS = 20
# Pass a dotted path (not the callable) to frappe.enqueue: RQ deserializes job
# data before the worker enters the site context, so importing this module at
# unpickle time would evaluate Drive's module-level frappe.qb.DocType calls.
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
    if not is_drive_site_admin():
        raise frappe.PermissionError(frappe._("Only administrators can configure PDF tools"))


@frappe.whitelist()
def capabilities():
    # No engine URL, key or credential-bearing config is returned to ordinary users.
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


def _sources(names):
    if frappe.session.user == "Guest" or not frappe.db.get_value("User", frappe.session.user, "enabled"):
        raise frappe.PermissionError(frappe._("PDF processing permission was revoked"))
    files = []
    for name in names:
        if not user_has_permission(name, "read"):
            raise frappe.PermissionError(frappe._("PDF processing permission was revoked"))
        file = frappe.get_doc("File", name)
        if (
            file.status != "Active"
            or file.is_folder
            or file.content_doctype
            or Path(file.file_name).suffix.lower() != ".pdf"
            or not file.file_url
            or file.file_url.startswith(("http:", "https:"))
        ):
            frappe.throw(frappe._("Only active uploaded PDF files can be processed"))
        files.append(file)
    return files


def _target(folder):
    if not user_has_permission(folder, "upload"):
        raise frappe.PermissionError(frappe._("You need upload permission in the output folder"))
    doc = frappe.get_doc("File", folder)
    if not doc.is_folder or doc.status != "Active":
        frappe.throw(frappe._("The output folder is unavailable"))
    return doc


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
        stem = Path(source.file_name).stem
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
def start_job(operation: str, source_ids, options=None, output_name: str = "", folder: str | None = None):
    config = _config()
    if not config["enabled"]:
        frappe.throw(frappe._("PDF tools are not enabled"))
    names, values = _arguments(operation, source_ids, options)
    sources = _sources(names)
    folder = get_user_folder().name if folder == "__personal__" else folder or sources[0].folder
    _target(folder)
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
        raise frappe.PermissionError
    _sources(json.loads(job.source_file_ids))
    outputs = json.loads(job.output_file_ids or "[]")
    for output in outputs:
        if not user_has_permission(output, "read"):
            raise frappe.PermissionError
    return {
        "name": job.name,
        "status": job.status,
        "error": job.error_message,
        "outputs": [{"name": n, "file_name": frappe.db.get_value("File", n, "file_name")} for n in outputs],
    }


def _save_outputs(outputs, job, sources):
    """Follow Drive's upload contract: validators, owner quota, FileManager, folder rollups."""
    manager = FileManager()
    acquire_owner_storage_lock(frappe.session.user)
    validate_quota(incoming_size=sum(map(len, outputs)))
    names = []
    with TemporaryDirectory(prefix="drive-pdf-") as directory:
        for i, content in enumerate(outputs):
            _sources(json.loads(job.source_file_ids))
            _target(job.folder)
            name = _output_name(job.operation, sources[0], job.output_name, i, len(outputs))
            name = get_new_file_name(name, job.folder)
            scratch = Path(directory) / f"output-{i}{Path(name).suffix}"
            scratch.write_bytes(content)
            for validator in frappe.get_hooks("validate_drive_upload"):
                with scratch.open("rb") as stream:
                    result = frappe.call(
                        validator, file=FileStorage(stream=stream, filename=name), parent=job.folder, embed=0
                    )
                    if result is not None and result is not True:
                        frappe.throw(frappe._("PDF output was rejected by an upload validator"))
            mime, file_type = {
                "word": (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "Document",
                ),
                "excel": (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "Spreadsheet",
                ),
            }.get(job.operation, ("application/pdf", "PDF"))
            file = create_drive_file(
                name,
                job.folder,
                file_type,
                lambda doc: "/" + str(manager.get_disk_path(doc).with_name(doc.name + Path(name).suffix)),
                mime,
                len(content),
            )
            # Only newly allocated objects are cleaned on rollback; sources are never touched.
            frappe.db.after_rollback.add(lambda file=file: manager.delete_file(file))
            manager.upload_file(scratch, file, create_thumbnail=False)
            if manager.s3_enabled:
                file.file_url = get_s3_url(get_s3_key(file.file_url))
            file.content_hash = hashlib.sha256(content).hexdigest()
            file.save(ignore_permissions=True)
            apply_file_size_delta(job.folder, len(content))
            names.append(file.name)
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
        names = json.loads(job.source_file_ids)
        sources = _sources(names)
        _target(job.folder)
        job.status = "Running"
        job.save(ignore_permissions=True)
        # Frappe begins another transaction after commit. Change only this worker
        # connection's next transaction, and restore its default in finally.
        isolation = _set_read_committed()
        frappe.db.commit()
        config = _config()
        if not config["enabled"]:
            raise EngineError("PDF tools are not enabled")
        client = Client(
            config["url"],
            config["key"],
            lambda: _sources(names),
            max_bytes=config["max_bytes"],
            timeout=config["timeout"],
        )
        total, inputs = 0, []
        with ExitStack() as stack:
            manager = FileManager()
            for source in sources:
                if (source.file_size or 0) > config["max_bytes"] - total:
                    raise EngineError("PDF inputs exceed the size limit")
                stream = manager.get_file(source, stream=True)
                try:
                    data = stream.read(config["max_bytes"] - total + 1)
                finally:
                    stream.close()
                total += len(data)
                if total > config["max_bytes"]:
                    raise EngineError("PDF inputs exceed the size limit")
                validate_pdf(data)
                inputs.append((source.file_name, stack.enter_context(BytesIO(data))))
            outputs = client.process(job.operation, inputs, json.loads(job.parameters))
        job.output_file_ids = json.dumps(_save_outputs(outputs, job, sources))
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
                if isinstance(error, frappe.PermissionError)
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
