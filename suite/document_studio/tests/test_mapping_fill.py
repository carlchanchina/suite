# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for the legacy placeholder -> data mapping bridge.

`mapping_fill` is the reason a template written before content blocks can still
produce a file: the block pipeline renders its blocks, then hands the remaining
placeholders to the template's DS Data Mapping. These tests pin the value
resolution rules without a bench.
"""

import importlib
import sys
import types
from datetime import date

import pytest


def _make_fake_frappe():
    fake = types.ModuleType("frappe")
    fake._ = lambda msg: msg
    return fake


@pytest.fixture(scope="module")
def mapping_fill():
    saved = {name: sys.modules.get(name) for name in ("frappe", "suite.document_studio.mapping_fill")}
    sys.modules.setdefault("frappe", _make_fake_frappe())
    sys.modules.pop("suite.document_studio.mapping_fill", None)
    module = importlib.import_module("suite.document_studio.mapping_fill")
    yield module
    for name, original in saved.items():
        if original is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = original


def _mapping(*rows):
    """A DS Data Mapping stands in as a dict: both the document and its child
    rows expose `.get(field)`, which is all `build_values` relies on."""
    return {"fields": list(rows)}


def test_build_values_reads_every_row(mapping_fill):
    doc = _mapping(
        {"placeholder": "customer", "source_field": "party_name", "format": "text", "default_value": ""},
        {"placeholder": "quotation_name", "source_field": "name", "format": "text", "default_value": ""},
    )
    values = mapping_fill.build_values(doc, {"party_name": "苏州旭博", "name": "SAL-QTN-1"}.get)
    assert values == {"customer": "苏州旭博", "quotation_name": "SAL-QTN-1"}


def test_build_values_prefers_a_link_title_over_its_id(mapping_fill):
    # A snapshot carries both; the document prints the object name.
    doc = _mapping(
        {"placeholder": "object", "source_field": "test_object", "format": "text", "default_value": ""}
    )
    snapshot = {"test_object": "TOBJ-0007", "test_object__display": "发动机缸体"}
    values = mapping_fill.build_values(doc, snapshot.get)
    assert values["object"] == "发动机缸体"


def test_build_values_keeps_the_id_when_no_title_was_resolved(mapping_fill):
    doc = _mapping(
        {"placeholder": "object", "source_field": "test_object", "format": "text", "default_value": ""}
    )
    values = mapping_fill.build_values(doc, {"test_object": "TOBJ-0007"}.get)
    assert values["object"] == "TOBJ-0007"


def test_build_values_formats_dates(mapping_fill):
    doc = _mapping(
        {"placeholder": "sign_date", "source_field": "transaction_date", "format": "date", "default_value": ""}
    )
    values = mapping_fill.build_values(doc, {"transaction_date": date(2026, 11, 21)}.get)
    assert values["sign_date"] == "2026-11-21"


def test_build_values_falls_back_to_the_default_text(mapping_fill):
    doc = _mapping(
        {
            "placeholder": "terms",
            "source_field": "terms",
            "format": "text",
            "default_value": "按双方确认的报价单执行。",
        }
    )
    values = mapping_fill.build_values(doc, lambda field: "")
    assert values["terms"] == "按双方确认的报价单执行。"


def test_build_values_skips_rows_without_a_source_field(mapping_fill):
    doc = _mapping({"placeholder": "orphan", "source_field": "", "format": "text", "default_value": "x"})
    assert mapping_fill.build_values(doc, lambda field: "v") == {}


def test_build_values_skips_rows_without_a_placeholder(mapping_fill):
    doc = _mapping({"placeholder": "", "source_field": "name", "format": "text", "default_value": ""})
    assert mapping_fill.build_values(doc, lambda field: "v") == {}


def test_build_values_treats_a_missing_field_as_empty(mapping_fill):
    doc = _mapping({"placeholder": "ghost", "source_field": "not_a_field", "format": "text", "default_value": ""})
    assert mapping_fill.build_values(doc, {}.get) == {"ghost": ""}


def test_unmapped_tokens_ignores_block_references(mapping_fill):
    assert mapping_fill.unmapped_tokens(["customer", "block:total", "BLOCK:x"]) == ["customer"]
