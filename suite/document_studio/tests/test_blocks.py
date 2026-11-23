# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for content-block rendering.

`blocks.py` is imported once against a minimal `frappe` stub plus stub
`sources`/`ai_client` modules, so these tests run without a bench. The
Frappe-context functions (`render_blocks`, `publish_blocks`) are exercised on
the bench by test_generation.py.
"""

import importlib
import sys
import types

import pytest


def _make_fake_frappe():
    fake = types.ModuleType("frappe")

    class ValidationError(Exception):
        pass

    class PermissionError(ValidationError):
        pass

    def throw(msg, exc=None):
        raise (exc or ValidationError)(msg)

    fake.ValidationError = ValidationError
    fake.PermissionError = PermissionError
    fake._ = lambda msg: msg
    fake.throw = throw
    fake.session = types.SimpleNamespace(user="tester@example.com")
    return fake


def _stub_module(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


def _load_blocks():
    fake = _make_fake_frappe()
    stub_sources = _stub_module(
        "suite.document_studio.sources",
        ALLOWED_SOURCE_DOCTYPES=("Customer", "Quotation", "Quotation Item"),
        ensure_allowlisted=lambda doctype: None,
        build_snapshot=lambda *a, **k: {},
        snapshot_digest=lambda snapshot: "digest",
    )
    stub_ai = _stub_module(
        "suite.document_studio.ai_client",
        load_settings=lambda: {"enabled": False, "model": ""},
        resolve_provider=lambda settings: None,
    )

    saved = {
        name: sys.modules.get(name)
        for name in (
            "frappe",
            "suite.document_studio.sources",
            "suite.document_studio.ai_client",
            "suite.document_studio.blocks",
        )
    }
    sys.modules["frappe"] = fake
    sys.modules["suite.document_studio.sources"] = stub_sources
    sys.modules["suite.document_studio.ai_client"] = stub_ai
    sys.modules.pop("suite.document_studio.blocks", None)
    try:
        module = importlib.import_module("suite.document_studio.blocks")
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
    return module


blocks = _load_blocks()


def block(**kwargs):
    base = {
        "key": "k",
        "block_type": "fixed",
        "label": "",
        "content": "",
        "source_doctype": "Quotation",
        "source_field": "",
        "format": "text",
        "ai_editable": 0,
        "requires_review": 0,
        "max_chars": 600,
    }
    base.update(kwargs)
    return base


# ── mode detection ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "types_, expected",
    [
        (["fixed", "fact"], "A"),
        (["fixed", "fact", "quote"], "B"),
        (["fixed", "fact", "ai"], "C"),
        (["fixed", "quote", "ai"], "C"),
        (["review"], "A"),
    ],
)
def test_detect_mode(types_, expected):
    assert blocks.detect_mode([block(block_type=t) for t in types_]) == expected


def test_detect_mode_with_base_document_is_d():
    """A base document overrides the block mix: the output is that file."""
    assert blocks.detect_mode([block(block_type="fixed")], "abc123") == "D"
    assert blocks.detect_mode([block(block_type="ai")], "abc123") == "D"
    assert blocks.detect_mode([block(block_type="ai")], "") == "C"
    assert blocks.detect_mode([block(block_type="ai")], None) == "C"


def test_content_block_keys_skips_review_blocks():
    """Review blocks are instructions for a human, not body text."""
    assert blocks._content_block_keys(
        [
            block(key="party", block_type="fact"),
            block(key="signoff", block_type="review"),
            block(key="", block_type="fixed"),
        ]
    ) == {"party"}


def test_base_alignment_reports_both_directions():
    warnings = blocks._base_alignment(
        [block(key="party", block_type="fact"), block(key="extra", block_type="fact")],
        {"keys": ["party", "orphan_token"], "counts": {}},
    )
    assert any("orphan_token" in w for w in warnings)
    assert any("extra" in w for w in warnings)
    assert not any("party" in w for w in warnings)


def test_base_placeholders_joins_values_to_tokens():
    rows = blocks._base_placeholders(
        {"keys": ["party", "missing"], "counts": {"party": 2, "missing": 1}},
        [
            {
                "key": "party",
                "type": "fact",
                "label": "委托单位",
                "value": "苏州禾丰",
                "status": "ok",
            }
        ],
    )
    assert rows[0] == {
        "key": "party",
        "count": 2,
        "block_type": "fact",
        "label": "委托单位",
        "value": "苏州禾丰",
        "status": "ok",
    }
    assert rows[1]["status"] == "no_block"
    assert rows[1]["block_type"] is None


# ── value formatting ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "value, fmt, expected",
    [
        ("2500.0", "number", "2500"),
        ("2500.5678", "number", "2500.5678"),
        ("2026-11-22 15:25:25.343585", "date", "2026-11-22"),
        ("2026-11-22 15:25:25.343585", "datetime", "2026-11-22 15:25"),
        ("中文测试客户", "text", "中文测试客户"),
        (None, "text", ""),
        ("not-a-number", "number", "not-a-number"),
    ],
)
def test_format_value(value, fmt, expected):
    assert blocks.format_value(value, fmt) == expected


# ── fixed blocks ─────────────────────────────────────────────────────────────


def test_fixed_block_escapes_markup():
    item = blocks.render_block(block(content="<script>alert(1)</script>检测"))
    assert item["status"] == "ok"
    assert "<script>" not in item["html"]
    assert "&lt;script&gt;" in item["html"]


def test_fixed_block_splits_paragraphs():
    item = blocks.render_block(block(content="第一段\n\n第二段"))
    assert "<br><br>" in item["html"]
    assert "<p>" not in item["html"]


# ── fact blocks ──────────────────────────────────────────────────────────────


def test_fact_block_reads_authorized_snapshot():
    item = blocks.render_block(
        block(block_type="fact", source_field="customer_name"),
        {"customer_name": "中文测试客户"},
    )
    assert item["value"] == "中文测试客户"
    assert item["status"] == "ok"
    assert item["source"] == "Quotation.customer_name"


def test_fact_block_missing_field_never_invents_value():
    item = blocks.render_block(block(block_type="fact", source_field="customer_name"), {})
    assert item["status"] == "empty"
    assert item["value"] == "—"
    assert item["warnings"]


def test_fact_block_falls_back_to_its_own_prose():
    item = blocks.render_block(
        block(block_type="fact", source_field="customer_name", content="客户名称待补充"),
        {},
    )
    assert item["value"] == "客户名称待补充"


def test_fact_block_joins_child_rows():
    snapshot = {"items": [{"item_name": "高温试验"}, {"item_name": "振动试验"}]}
    item = blocks.render_block(
        block(block_type="fact", source_field="items.item_name"), snapshot
    )
    assert item["value"] == "高温试验、振动试验"


def test_fact_block_child_table_not_readable():
    item = blocks.render_block(block(block_type="fact", source_field="items.item_name"), {})
    assert item["status"] == "empty"
    assert "not readable" in item["warnings"][0]


def test_fact_block_number_formatting():
    item = blocks.render_block(
        block(block_type="fact", source_field="grand_total", format="number"),
        {"grand_total": 2500.0},
    )
    assert item["value"] == "2500"


# ── quote blocks ─────────────────────────────────────────────────────────────


def test_quote_block_without_resolver_reports_missing_ref():
    item = blocks.render_block(block(block_type="quote", content="引用片段"), {})
    assert item["status"] == "missing_ref"
    assert "引用片段" in item["html"]


def test_quote_block_uses_resolver_value():
    item = blocks.render_block(
        block(block_type="quote"),
        {},
        quote_resolver=lambda key: ("已批准的试验方案：GB/T 2423.1", []),
    )
    assert item["status"] == "ok"
    assert "GB/T" in item["html"]


def test_quote_block_resolver_failure_is_visible():
    item = blocks.render_block(
        block(block_type="quote"),
        {},
        quote_resolver=lambda key: ("", ["no permission to read Quotation X"]),
    )
    assert item["status"] == "missing_ref"
    assert item["warnings"]


# ── ai blocks ────────────────────────────────────────────────────────────────


def test_ai_block_without_generator_stays_pending():
    item = blocks.render_block(block(block_type="ai", ai_editable=1, content="起草说明"), {})
    assert item["status"] == "pending"
    assert item["value"] == ""
    assert item["requires_review"] is True


def test_ai_block_rejects_when_not_editable():
    item = blocks.render_block(block(block_type="ai", ai_editable=0), {}, ai_generator=lambda b, s: ("x", "ok", []))
    assert item["status"] == "blocked"


def test_ai_block_truncates_to_max_chars():
    item = blocks.render_block(
        block(block_type="ai", ai_editable=1, max_chars=10),
        {},
        ai_generator=lambda b, s: ("一二三四五六七八九十十一", "ok", []),
    )
    assert item["status"] == "ok"
    assert item["value"] == "一二三四五六七八九十"


def test_ai_block_escapes_model_output():
    item = blocks.render_block(
        block(block_type="ai", ai_editable=1),
        {},
        ai_generator=lambda b, s: ("<img src=x onerror=alert(1)>", "ok", []),
    )
    assert "<img" not in item["html"]


# ── review blocks ────────────────────────────────────────────────────────────


def test_review_block_never_enters_body():
    item = blocks.render_block(block(block_type="review", content="需授权签字人复核"))
    assert item["status"] == "review"
    assert item["html"] == ""
    assert item["requires_review"] is True


# ── composition ──────────────────────────────────────────────────────────────


def test_compose_replaces_references():
    rendered = [blocks.render_block(block(key="customer", block_type="fact", source_field="customer_name"), {"customer_name": "客户A"})]
    html, missing = blocks.compose_html("<p>{{block:customer}}</p>", rendered)
    assert "客户A" in html
    assert missing == []


def test_compose_reports_missing_reference():
    html, missing = blocks.compose_html("<p>{{block:nope}}</p>", [])
    assert missing == ["nope"]
    assert "{{block:nope}}" in html


def test_compose_appends_unreferenced_blocks():
    rendered = [blocks.render_block(block(key="extra", block_type="fixed", content="追加内容"))]
    html, _ = blocks.compose_html("<p>正文</p>", rendered)
    assert "追加内容" in html
    assert "ds-block-tail" in html


def test_compose_skips_review_blocks_in_tail():
    rendered = [blocks.render_block(block(key="rv", block_type="review", content="复核要求"))]
    html, _ = blocks.compose_html("<p>正文</p>", rendered)
    assert "复核要求" not in html
