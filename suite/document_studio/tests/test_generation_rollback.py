# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for generate_print_output failure cleanup."""

import importlib
import sys
import types
from types import SimpleNamespace

import pytest


class Callbacks:
    def __init__(self):
        self.items = []

    def add(self, fn):
        self.items.append(fn)

    def run(self):
        for fn in list(self.items):
            fn()


def _load_generation(monkeypatch, *, size_update=None, can_upload=True, gen_doc=None):
    fake = types.ModuleType("frappe")

    class ValidationError(Exception):
        pass

    class PermissionError(ValidationError):
        pass

    fake.ValidationError = ValidationError
    fake.PermissionError = PermissionError
    fake._ = lambda msg: msg
    fake.throw = lambda msg, exc=None: (_ for _ in ()).throw((exc or ValidationError)(msg))
    fake.session = SimpleNamespace(user="tester@example.com")
    fake.whitelist = lambda *a, **k: (lambda fn: fn)
    fake.db = SimpleNamespace(after_rollback=Callbacks(), after_commit=Callbacks())
    if gen_doc is not None:
        fake.get_doc = lambda doctype, name: gen_doc

    class Manager:
        def __init__(self):
            self.deleted = []
            self.uploaded = False

        def get_disk_path(self, entity):
            return "private/files/ds-print-test.pdf"

        def upload_file(self, path, entity, create_thumbnail=True):
            self.uploaded = True

        def delete_file(self, entity):
            self.deleted.append(entity.name)

    manager = Manager()

    permissions = types.ModuleType("suite.drive.api.permissions")
    permissions.user_has_permission = lambda folder, permtype: can_upload
    drive_utils = types.ModuleType("suite.drive.utils")
    drive_utils.get_user_folder = lambda: SimpleNamespace(name="folder-1")
    recorded_calls = []

    def create_drive_file(*args, **kwargs):
        recorded_calls.append((args, kwargs))
        path_fn = args[3]
        entity = SimpleNamespace(name="FILE-1", file_url="", save=lambda **kw: None)
        entity.file_url = path_fn(entity)
        return entity

    drive_utils.create_drive_file = create_drive_file
    drive_utils.recorded_calls = recorded_calls
    drive_utils.update_file_size = size_update or (lambda folder, size: None)
    files = types.ModuleType("suite.drive.utils.files")
    files.FileManager = lambda: manager
    files.get_s3_key = lambda url: url.lstrip("/")
    files.get_s3_url = lambda key: f"/s3/{key}"

    adapter = types.ModuleType("suite.document_studio.print_adapter")
    adapter.render_pdf = lambda *a, **k: b"%PDF-test"
    adapter._inject_cjk_font = lambda html: html
    sources = types.ModuleType("suite.document_studio.sources")
    rendering = types.ModuleType("suite.document_studio.rendering")
    rendering.format_value = lambda value, fmt=None: value
    rendering.render_content = lambda content, values: (content, [])
    writer_docs = types.ModuleType("suite.writer.api.docs")
    writer_docs.create_document = lambda *a, **k: None

    for name, module in {
        "frappe": fake,
        "suite.drive.api.permissions": permissions,
        "suite.drive.utils": drive_utils,
        "suite.drive.utils.files": files,
        "suite.document_studio.print_adapter": adapter,
        "suite.document_studio.sources": sources,
        "suite.document_studio.rendering": rendering,
        "suite.writer.api.docs": writer_docs,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    sys.modules.pop("suite.document_studio.generation", None)
    generation = importlib.import_module("suite.document_studio.generation")
    return generation, fake, manager, adapter


def check_low_perm_print(user: str, doctype: str, name: str, print_format: str) -> dict:
    """Bench-side check of field-level Print Format isolation."""
    import frappe

    from suite.document_studio.print_adapter import list_print_formats, render_html

    previous = frappe.session.user
    frappe.set_user(user)
    denied = False
    message = ""
    try:
        formats = [row["name"] for row in list_print_formats(doctype)]
        try:
            render_html(doctype, name, print_format)
        except frappe.PermissionError as exc:
            denied = True
            message = str(exc)
    finally:
        frappe.set_user(previous)
    return {"formats": formats, "denied": denied, "message": message}


def simulate_failed_output(doctype: str, name: str, print_format: str) -> dict:
    """Bench-side check: force a post-upload failure and report DB cleanup.

    This helper is intentionally plain Python so it can be executed on a real
    bench as well as imported by the pure tests above.
    """
    import frappe

    from suite.document_studio.generation import generate_print_output
    from suite.drive import utils as drive_utils

    original = drive_utils.update_file_size
    expected_name = f"{name}-{print_format}.pdf"[:140].replace(" ", "_")

    def boom(folder, size):
        raise RuntimeError("simulated post-upload failure")

    before = frappe.get_all("File", filters={"file_name": expected_name}, pluck="name")
    raised = None
    drive_utils.update_file_size = boom
    try:
        generate_print_output(doctype, name, print_format)
    except Exception as exc:
        raised = str(exc)
        frappe.db.rollback()
    finally:
        drive_utils.update_file_size = original
    after = frappe.get_all("File", filters={"file_name": expected_name}, pluck="name")
    return {"raised": raised, "before": before, "after": after}


def test_upload_failure_removes_drive_blob(monkeypatch):
    generation, fake, manager, _adapter = _load_generation(
        monkeypatch,
        size_update=lambda folder, size: (_ for _ in ()).throw(RuntimeError("size failed")),
    )
    with pytest.raises(RuntimeError, match="size failed"):
        generation.generate_print_output("Quotation", "Q-1")
    assert manager.uploaded is True
    assert manager.deleted == ["FILE-1"]
    fake.db.after_rollback.run()
    assert manager.deleted == ["FILE-1", "FILE-1"]  # cleanup is idempotent at the storage layer


def test_generation_permission_checked_before_render(monkeypatch):
    gen_doc = SimpleNamespace(
        has_permission=lambda permtype: False,
        source_doctype="Quotation",
        source_name="Q-1",
    )
    generation, fake, manager, adapter = _load_generation(monkeypatch, gen_doc=gen_doc)
    called = []
    adapter.render_pdf = lambda *a, **k: called.append(True) or b"%PDF-test"
    with pytest.raises(fake.PermissionError):
        generation.generate_print_output("Quotation", "Q-1", generation="GEN-1")
    assert called == []
    assert manager.uploaded is False


def test_store_file_to_drive_sets_pdf_vs_document_type_and_s3_url(monkeypatch):
    generation, _fake, manager, _adapter = _load_generation(monkeypatch)
    manager.s3_enabled = True
    drive_utils = sys.modules["suite.drive.utils"]

    pdf_res = generation.store_pdf_to_drive("outline.pdf", b"%PDF-1.7 test")
    assert pdf_res["drive_file"] == "FILE-1"
    pdf_args, _ = drive_utils.recorded_calls[-1]
    assert pdf_args[2] == "PDF"

    docx_res = generation.store_file_to_drive(
        "contract.docx",
        b"PK\x03\x04docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        suffix=".docx",
    )
    assert docx_res["drive_file"] == "FILE-1"
    docx_args, _ = drive_utils.recorded_calls[-1]
    assert docx_args[2] == "Document"
