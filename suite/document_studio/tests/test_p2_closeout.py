# Copyright (c) 2026, Suite contributors
# See license.txt

"""Regression tests for the P1/P2 closeout review findings."""

import importlib
import json
import sys
import types
from types import SimpleNamespace

import pytest


def _fake_frappe():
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
    return fake


def _field(fieldname, permlevel=0, hidden=0, fieldtype="Data", options=None):
    return SimpleNamespace(
        fieldname=fieldname,
        permlevel=permlevel,
        hidden=hidden,
        fieldtype=fieldtype,
        options=options,
    )


@pytest.fixture
def adapter(monkeypatch):
    fake = _fake_frappe()
    fake.get_meta = lambda doctype: SimpleNamespace(
        fields=(
            [
                _field("name"),
                _field("customer_name", hidden=1),
                _field("secret", permlevel=2),
                _field("items", fieldtype="Table", options="Quotation Item"),
            ]
            if doctype == "Quotation"
            else [_field("item_code"), _field("cost", permlevel=2)]
        )
    )
    fake.get_roles = lambda *a, **k: ["Sales User"]
    fake.db = SimpleNamespace(exists=lambda *a, **k: True, get_value=lambda *a, **k: None)
    fake.get_doc = lambda doctype, name: SimpleNamespace(
        name=name,
        doc_type="Quotation",
        format_data="{}",
        html="",
    )

    sources = types.ModuleType("suite.document_studio.sources")
    sources._readable_permlevels = lambda doctype: {0}
    monkeypatch.setitem(sys.modules, "frappe", fake)
    monkeypatch.setitem(sys.modules, "suite.document_studio.sources", sources)
    sys.modules.pop("suite.document_studio.print_adapter", None)
    module = importlib.import_module("suite.document_studio.print_adapter")
    return module, fake


def test_print_format_with_above_permlevel_field_is_denied(adapter):
    module, fake = adapter
    pf = SimpleNamespace(
        name="Leaky Format",
        get=lambda key, default=None: {
            "format_data": json.dumps({"sections": [{"fields": [{"fieldname": "secret"}]}]}),
            "html": "",
        }.get(key, default),
    )
    with pytest.raises(fake.PermissionError, match="secret"):
        module._assert_format_fields_readable("Quotation", pf)


def test_print_format_with_readable_fields_passes(adapter):
    module, _fake = adapter
    pf = SimpleNamespace(
        name="Safe Format",
        get=lambda key, default=None: {
            "format_data": json.dumps({"sections": [{"fields": [{"fieldname": "item_code"}]}]}),
            "html": "",
        }.get(key, default),
    )
    module._assert_format_fields_readable("Quotation", pf)


def test_hidden_but_permitted_field_is_allowed_in_print(adapter):
    module, _fake = adapter
    pf = SimpleNamespace(
        name="Hidden Field Format",
        get=lambda key, default=None: {
            "format_data": json.dumps({"fields": [{"fieldname": "customer_name"}]}),
            "html": "",
        }.get(key, default),
    )
    assert getattr(module, "_assert_format_fields_readable")("Quotation", pf) is None


def test_cjk_font_override_is_injected(adapter):
    module, _fake = adapter
    html = module._inject_cjk_font("<html><head></head><body>中文</body></html>")
    assert "Noto Sans CJK SC" in html
    assert "action-banner" in html
    assert html.index("Noto Sans CJK SC") < html.index("</head>")


def test_list_print_formats_hides_leaky_format(adapter, monkeypatch):
    module, fake = adapter
    rows = [
        {"name": "Safe Format", "print_format_type": "Jinja", "modified": "now"},
        {"name": "Leaky Format", "print_format_type": "Jinja", "modified": "now"},
    ]
    fake.get_list = lambda *a, **k: rows

    def get_doc(doctype, name):
        refs = ["secret"] if name == "Leaky Format" else ["name"]
        return SimpleNamespace(
            name=name,
            get=lambda key, default=None: {
                "format_data": json.dumps({"fields": [{"fieldname": ref} for ref in refs]}),
                "html": "",
            }.get(key, default),
        )

    fake.get_doc = get_doc
    assert [row["name"] for row in module.list_print_formats("Quotation")] == ["Safe Format"]
