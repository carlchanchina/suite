# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for placeholder substitution."""

from suite.document_studio.rendering import extract_placeholders, format_value, render_content


def test_render_fills_a_declared_value():
    html, unresolved = render_content("<p>{{ customer }}</p>", {"customer": "苏州旭博"})
    assert html == "<p>苏州旭博</p>"
    assert unresolved == []


def test_render_escapes_source_markup():
    html, _ = render_content("<p>{{ x }}</p>", {"x": "<script>alert(1)</script>"})
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_render_leaves_a_declared_but_empty_token_blank():
    # The author asked for this field; an empty source value must not leave a
    # literal {{contact}} in a document that goes to a customer.
    html, unresolved = render_content("<p>{{ contact }}</p>", {"contact": ""})
    assert html == "<p></p>"
    assert unresolved == []


def test_render_reports_a_token_with_no_declared_value():
    html, unresolved = render_content("<p>{{ ghost }}</p>", {})
    assert html == "<p>{{ ghost }}</p>"
    assert unresolved == ["ghost"]


def test_render_handles_whitespace_inside_tokens():
    html, _ = render_content("<p>{{  customer  }}</p>", {"customer": "A"})
    assert html == "<p>A</p>"


def test_extract_placeholders_is_sorted_and_unique():
    assert extract_placeholders("{{b}} {{a}} {{b}}") == ["a", "b"]


def test_format_value_trims_datetimes_to_the_day():
    from datetime import datetime

    assert format_value(datetime(2026, 11, 21, 13, 26), "date") == "2026-11-21"
    assert format_value(None, "date") == ""
    assert format_value(2468.0, "number") == "2468.0"
