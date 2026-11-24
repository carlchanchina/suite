# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for content-block rendering.

`blocks.py` is imported once against a minimal `frappe` stub plus stub
`sources`/`ai_client` modules, so these tests run without a bench. The
Frappe-context functions (`render_blocks`, `publish_blocks`) are exercised on
the bench by test_generation.py.
"""

import importlib
import json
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


def test_fixed_block_drops_scripts_entirely():
    # Script content is code, not prose: dropping the element *and* its text
    # beats printing `alert(1)` in the middle of a contract.
    item = blocks.render_block(block(content="<script>alert(1)</script>检测"))
    assert item["status"] == "ok"
    assert "<script>" not in item["html"]
    assert "alert(1)" not in item["html"]
    assert item["html"] == "检测"


def test_fixed_block_keeps_formatting_tags():
    item = blocks.render_block(block(content="<b>重要</b>：<i>低温</i>试验"))
    assert item["html"] == "<b>重要</b>：<i>低温</i>试验"


def test_fixed_block_drops_attributes_and_unknown_tags():
    item = blocks.render_block(
        block(content='<span style="color:red" onclick="x()">红字</span><div>块</div>')
    )
    # The tags go, the words stay.
    assert item["html"] == "红字块"


def test_fact_block_values_are_still_escaped():
    # A customer name is data. `<B>` must never become a tag.
    item = blocks.render_block(
        block(block_type="fact", source_field="customer"),
        {"customer": "A<B>公司"},
    )
    assert "&lt;B&gt;" in item["html"]
    assert "<B>" not in item["html"]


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


def test_fact_block_prefers_link_title_over_id():
    # The snapshot keeps both, and a commission sheet must print the object's
    # name rather than its id.
    snapshot = {"test_object": "TOBJ-0007", "test_object__display": "发动机缸体"}
    item = blocks.render_block(block(block_type="fact", source_field="test_object"), snapshot)
    assert item["value"] == "发动机缸体"


def test_fact_block_falls_back_to_id_without_a_title():
    item = blocks.render_block(
        block(block_type="fact", source_field="test_object"),
        {"test_object": "TOBJ-0007"},
    )
    assert item["value"] == "TOBJ-0007"


def test_child_row_table_prints_link_titles():
    snapshot = {
        "items": [
            {"test_object": "TOBJ-1", "test_object__display": "发动机缸体"},
            {"test_object": "TOBJ-2", "test_object__display": "变速箱壳体"},
        ]
    }
    item = blocks.render_block(
        block(
            block_type="fact",
            source_field="items.test_object",
            table_fields="test_object",
        ),
        snapshot,
    )
    assert item["value"] == "发动机缸体、变速箱壳体"
    assert [row["test_object"] for row in item["rows"]] == ["发动机缸体", "变速箱壳体"]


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


# ── editor input validation ──────────────────────────────────────────────────
#
# Everything below covers `normalize_blocks`, the gate the template editor posts
# through. A row that fails must not reach the child table; a row that saves but
# would behave unexpectedly must come back as a warning instead.


def test_normalize_accepts_empty_input():
    assert blocks.normalize_blocks(None) == ([], [])
    assert blocks.normalize_blocks("") == ([], [])
    assert blocks.normalize_blocks([]) == ([], [])


def test_normalize_parses_json_payload_and_fills_defaults():
    clean, warnings = blocks.normalize_blocks(
        json.dumps([{"key": "customer_name", "block_type": "fact", "source_doctype": "Customer", "source_field": "customer_name"}])
    )
    assert warnings == []
    assert len(clean) == 1
    row = clean[0]
    assert row["key"] == "customer_name"
    assert row["format"] == "text"
    assert row["permlevel"] == 0
    assert row["max_chars"] == 600
    assert row["requires_review"] == 0


def test_normalize_keeps_display_order():
    clean, _ = blocks.normalize_blocks(
        [{"key": "b"}, {"key": "a"}, {"key": "c"}]
    )
    assert [row["key"] for row in clean] == ["b", "a", "c"]


def test_normalize_rejects_bad_json():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks("{not json")


def test_normalize_rejects_missing_key():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"block_type": "fixed"}])


def test_normalize_rejects_key_the_renderer_cannot_find():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"key": "has space"}])


def test_normalize_rejects_duplicate_keys_case_insensitively():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"key": "Amount"}, {"key": "amount"}])


def test_normalize_rejects_unknown_block_type():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"key": "k", "block_type": "magic"}])


def test_normalize_requires_source_for_fact_blocks():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"key": "k", "block_type": "fact", "source_doctype": "Quotation"}])


def test_normalize_rejects_source_outside_allowlist():
    with pytest.raises(blocks.frappe.PermissionError):
        blocks.normalize_blocks(
            [{"key": "k", "block_type": "fact", "source_doctype": "User", "source_field": "email"}]
        )


def test_normalize_clears_source_on_types_that_do_not_read_one():
    clean, warnings = blocks.normalize_blocks(
        [{"key": "k", "block_type": "fixed", "content": "x", "source_doctype": "Quotation", "source_field": "name"}]
    )
    assert clean[0]["source_doctype"] == ""
    assert clean[0]["source_field"] == ""
    assert any("does not read from a source" in warning for warning in warnings)


def test_normalize_keeps_table_fields_only_for_child_fact_blocks():
    clean, warnings = blocks.normalize_blocks(
        [
            {
                "key": "items",
                "block_type": "fact",
                "source_doctype": "Quotation",
                "source_field": "items.item_name",
                "table_fields": "item_name, qty , item_name",
            }
        ]
    )
    assert clean[0]["table_fields"] == "item_name,qty"
    assert warnings == []


def test_normalize_drops_table_fields_on_scalar_blocks():
    clean, warnings = blocks.normalize_blocks(
        [{"key": "amount", "block_type": "fact", "source_doctype": "Quotation", "source_field": "grand_total", "table_fields": "qty"}]
    )
    assert clean[0]["table_fields"] == ""
    assert any("table fields only apply" in warning for warning in warnings)


def test_normalize_turns_off_ai_editable_outside_ai_blocks():
    clean, warnings = blocks.normalize_blocks([{"key": "k", "block_type": "fixed", "ai_editable": 1}])
    assert clean[0]["ai_editable"] == 0
    assert any("only AI blocks can be AI-written" in warning for warning in warnings)


def test_normalize_forces_review_on_ai_blocks():
    clean, warnings = blocks.normalize_blocks(
        [{"key": "scope", "block_type": "ai", "ai_editable": 1, "requires_review": 0}]
    )
    assert clean[0]["requires_review"] == 1
    assert warnings == []


def test_normalize_warns_when_ai_block_cannot_write():
    clean, warnings = blocks.normalize_blocks([{"key": "scope", "block_type": "ai"}])
    assert clean[0]["ai_editable"] == 0
    assert any("AI editable" in warning for warning in warnings)


def test_normalize_falls_back_to_text_on_unknown_format():
    clean, warnings = blocks.normalize_blocks(
        [{"key": "amount", "block_type": "fact", "source_doctype": "Quotation", "source_field": "grand_total", "format": "currency"}]
    )
    assert clean[0]["format"] == "text"
    assert any("format currency is unknown" in warning for warning in warnings)


def test_normalize_rejects_permlevel_out_of_range():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"key": "k", "permlevel": 12}])


def test_normalize_rejects_non_numeric_max_chars():
    with pytest.raises(blocks.frappe.ValidationError):
        blocks.normalize_blocks([{"key": "k", "max_chars": "lots"}])


# ── body alignment ───────────────────────────────────────────────────────────


def test_block_refs_reads_keys_in_order():
    assert blocks.block_refs("<p>{{block:b}}</p>{{ block:a }}") == ["b", "a"]


def test_block_token_warnings_flag_reference_without_block():
    warnings = blocks.block_token_warnings([], "<p>{{block:customer}}</p>")
    assert any("no block has that key" in warning for warning in warnings)


def test_block_token_warnings_flag_block_missing_from_body():
    warnings = blocks.block_token_warnings([block(key="extra")], "<p>正文</p>")
    assert any("not referenced by the template body" in warning for warning in warnings)


def test_block_token_warnings_skip_review_blocks_missing_from_body():
    warnings = blocks.block_token_warnings([block(key="rv", block_type="review")], "<p>正文</p>")
    assert warnings == []


def test_block_token_warnings_flag_plain_tokens():
    warnings = blocks.block_token_warnings([], "<p>{{ customer_name }}</p>")
    assert any("has no value source" in warning for warning in warnings)


def test_block_token_warnings_accept_plain_tokens_fed_by_a_mapping():
    warnings = blocks.block_token_warnings(
        [], "<p>{{ customer_name }}</p>", mapped_tokens={"customer_name"}
    )
    assert warnings == []


def test_block_token_warnings_quiet_when_aligned():
    warnings = blocks.block_token_warnings(
        [block(key="customer")], "<p>{{block:customer}}</p>"
    )
    assert warnings == []


# ── mode D alignment ─────────────────────────────────────────────────────────
#
# A mode D template has no body worth reading: its tokens live inside the user's
# DOCX, and the editor passes those token names along. Without this branch every
# block of a perfectly aligned base document was reported as "not referenced by
# the template body", which is exactly the noise that hides real problems.


def test_block_token_warnings_read_base_tokens_instead_of_the_body():
    warnings = blocks.block_token_warnings([block(key="customer")], "", ["customer", "ghost"])
    assert len(warnings) == 1
    assert "ghost" in warnings[0]
    assert "not referenced by the template body" not in warnings[0]


def test_block_token_warnings_flag_block_with_no_token_in_base_document():
    warnings = blocks.block_token_warnings([block(key="extra")], "", ["customer"])
    assert any("no place in the base document" in warning for warning in warnings)


def test_block_token_warnings_quiet_when_base_tokens_match():
    warnings = blocks.block_token_warnings(
        [block(key="customer"), block(key="total")], "", ["customer", "total"]
    )
    assert warnings == []


def test_block_token_warnings_ignore_review_blocks_in_mode_d():
    warnings = blocks.block_token_warnings([block(key="rv", block_type="review")], "", ["rv"])
    assert warnings == []


# ── child-row tables ─────────────────────────────────────────────────────────


def test_table_html_escapes_cells_and_uses_labels():
    markup = blocks._table_html(
        [{"test_project": "<script>x</script>", "requested_quantity": "2"}],
        ["test_project", "requested_quantity"],
        {"test_project": "检测项目"},
    )
    assert "<th>检测项目</th>" in markup
    assert "<th>requested_quantity</th>" in markup
    assert "&lt;script&gt;x&lt;/script&gt;" in markup
    assert "<script>" not in markup


def test_table_html_falls_back_to_the_fieldname_without_a_label():
    markup = blocks._table_html([{"qty": "1"}], ["qty"])
    assert "<th>qty</th>" in markup
    assert "<td>1</td>" in markup
