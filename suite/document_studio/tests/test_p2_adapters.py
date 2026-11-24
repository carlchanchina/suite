# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for the P2 adapters, without a running bench.

print_adapter and the child-table source helpers are imported against a
minimal frappe stub. Integration coverage against real ERPNext documents
Print Formats and Drive lives in test_p2_integration.py.
"""

import importlib
import sys
import types
from types import SimpleNamespace

import pytest


def _make_fake_frappe():
    fake = types.ModuleType("frappe")

    class ValidationError(Exception):
        pass

    class PermissionError(ValidationError):
        pass

    fake.ValidationError = ValidationError
    fake.PermissionError = PermissionError
    fake._ = lambda msg: msg

    def throw(msg, exc=None):
        raise (exc or ValidationError)(msg)

    fake.throw = throw
    return fake


def _load(name):
    fake = _make_fake_frappe()
    saved_f = sys.modules.pop("frappe", None)
    saved_m = sys.modules.pop(name, None)
    sys.modules["frappe"] = fake
    try:
        module = importlib.import_module(name)
    finally:
        sys.modules.pop("frappe", None)
        if saved_f is not None:
            sys.modules["frappe"] = saved_f
        if saved_m is not None:
            sys.modules[name] = saved_m
    return module, fake


print_adapter, fake_print = _load("suite.document_studio.print_adapter")


class FakeField:
    def __init__(self, fieldname, fieldtype="Data", label=None, hidden=0, permlevel=0):
        self.fieldname = fieldname
        self.fieldtype = fieldtype
        self.label = label
        self.hidden = hidden
        self.permlevel = permlevel


class FakeMeta:
    def __init__(self, fields, permissions=()):
        self.fields = fields
        self.permissions = list(permissions)


class FakeDoc:
    def __init__(self, values=None, modified="2026-11-22 10:00:00.000000", can_read=True, doc_type=None):
        self.values = dict(values or {})
        self.modified = modified
        self.can_read = can_read
        self.doc_type = doc_type

    def has_permission(self, permtype="read", **kwargs):
        return self.can_read

    def get(self, fieldname):
        return self.values.get(fieldname)


@pytest.fixture
def pf(monkeypatch):
    monkeypatch.setattr(
        fake_print,
        "db",
        SimpleNamespace(exists=lambda doctype, name=None: True, get_value=lambda *a, **k: None),
        raising=False,
    )
    monkeypatch.setattr(fake_print, "get_doc", lambda doctype, name: FakeDoc(), raising=False)
    monkeypatch.setattr(fake_print, "get_roles", lambda *a, **k: ["System Manager"], raising=False)
    return fake_print


class TestPrintAdapterAllowlist:
    def test_disallowed_doctype_rejected(self, pf):
        with pytest.raises(pf.PermissionError, match="not supported"):
            print_adapter._guard("Lead", "LEAD-1", None)

    def test_allowed_doctypes_exact(self):
        # Test Request joined the print allowlist with the commission form
        # (委托单); the tuple is exact so an unvetted doctype cannot slip in.
        assert print_adapter.PRINT_ALLOWED_DOCTYPES == ("Quotation", "Customer", "Test Request")

    def test_missing_record_rejected(self, pf, monkeypatch):
        monkeypatch.setattr(
            pf.db, "exists", lambda doctype, name=None: not (doctype == "Quotation" and name == "Q-MISSING")
        )
        with pytest.raises(pf.ValidationError, match="does not exist"):
            print_adapter._guard("Quotation", "Q-MISSING", None)

    def test_unreadable_record_rejected(self, pf, monkeypatch):
        monkeypatch.setattr(pf, "get_doc", lambda doctype, name: FakeDoc(can_read=False))
        with pytest.raises(pf.PermissionError, match="No permission"):
            print_adapter._guard("Quotation", "Q-1", None)

    def test_print_format_wrong_doctype_rejected(self, pf, monkeypatch):
        def get_doc(doctype, name):
            if doctype == "Print Format":
                return FakeDoc(doc_type="Customer")
            return FakeDoc()

        monkeypatch.setattr(pf, "get_doc", get_doc)
        with pytest.raises(pf.PermissionError, match="not Customer|for Customer"):
            print_adapter._guard("Quotation", "Q-1", "Customer Classic")

    def test_list_print_formats_denies_unknown(self, pf):
        with pytest.raises(pf.PermissionError, match="not supported"):
            print_adapter.list_print_formats("Lead")
