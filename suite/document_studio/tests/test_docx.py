# Copyright (c) 2026, Suite contributors
# See license.txt

"""Tests for the DOCX renderer.

`docx_render.py` has no Frappe imports, so these run without a bench; the only
extra dependency is python-docx:
`uvx --with python-docx --from pytest pytest -q test_docx.py`
"""

import re
import sys
from io import BytesIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from suite.document_studio import docx_render  # noqa: E402

docx = pytest.importorskip("docx")


def _blocks():
    return {
        "title_fact": {
            "key": "title_fact",
            "type": "fact",
            "value": "SAL-QTN-2026-00002",
            "rows": [],
            "table": None,
        },
        "amount": {
            "key": "amount",
            "type": "fact",
            "value": "2500",
            "rows": [],
            "table": None,
        },
        "items": {
            "key": "items",
            "type": "fact",
            "value": "高低温试验服务、湿热试验服务",
            "rows": [
                {"item_name": "高低温试验服务", "qty": "1", "rate": "1500"},
                {"item_name": "湿热试验服务", "qty": "1", "rate": "1000"},
            ],
            "table": {"field": "items", "columns": ["item_name", "qty", "rate"]},
        },
        "purpose": {
            "key": "purpose",
            "type": "ai",
            "value": "本文件用于记录检测委托的基本信息。",
            "rows": [],
            "table": None,
        },
        "review_note": {
            "key": "review_note",
            "type": "review",
            "value": "需质量负责人复核",
            "rows": [],
            "table": None,
        },
    }


def _build(html_body: str, **kwargs):
    data, warnings = docx_render.build_docx(
        html_body, _blocks(), "报价单", header_text="苏州旭博检测", footer_note="内部草稿", **kwargs
    )
    return data, warnings


def test_docx_renders_paragraphs_and_facts():
    data, _ = _build(
        "<h1>报价摘要</h1><p>单号：{{block:title_fact}}</p><p>金额：{{block:amount}} 元</p>"
    )
    document = docx.Document(BytesIO(data))
    text = docx_render.collect_text(document)
    assert "报价摘要" in text
    assert "单号：SAL-QTN-2026-00002" in text
    assert "金额：2500 元" in text


def test_child_rows_become_a_real_table_not_duplicated_text():
    data, _ = _build("<p>明细：</p><p>{{block:items}}</p>")
    document = docx.Document(BytesIO(data))
    assert len(document.tables) == 1
    table = document.tables[0]
    assert len(table.rows) == 3  # header + 2 rows
    assert table.rows[0].cells[0].text == "item_name"
    assert table.rows[1].cells[0].text == "高低温试验服务"
    body_text = "\n".join(p.text for p in document.paragraphs)
    # the joined display string must not leak next to the table
    assert "高低温试验服务、湿热试验服务" not in body_text


def test_review_block_is_never_printed():
    data, _ = _build("<p>正文</p><p>{{block:review_note}}</p>")
    document = docx.Document(BytesIO(data))
    assert "需质量负责人复核" not in docx_render.collect_text(document)


def test_unresolved_placeholder_is_reported():
    data, warnings = _build("<p>{{customer_name}}</p>")
    document = docx.Document(BytesIO(data))
    assert "{{customer_name}}" in docx_render.collect_text(document)
    assert any("unresolved placeholders" in warning for warning in warnings)


def test_template_table_and_list_are_rendered():
    data, _ = _build(
        "<p>前言</p>"
        "<table><tr><td>项目</td><td>方法</td></tr><tr><td>高温</td><td>GJB150.3</td></tr></table>"
        "<ul><li>第一项</li><li>第二项</li></ul>"
    )
    document = docx.Document(BytesIO(data))
    assert len(document.tables) == 1
    assert document.tables[0].rows[1].cells[1].text == "GJB150.3"
    styles = [p.style.name for p in document.paragraphs]
    assert "List Bullet" in styles


def test_cjk_font_is_pinned_on_runs():
    data, _ = _build("<p>中文正文</p>")
    document = docx.Document(BytesIO(data))
    run = document.paragraphs[0].runs[0]
    assert run.font.name == docx_render.CJK_FONT


def test_unreferenced_block_is_appended():
    data, _ = _build("<p>只有正文</p>")
    document = docx.Document(BytesIO(data))
    text = docx_render.collect_text(document)
    assert "2500" in text
    assert not re.search(r"\{\{block:[^}]+\}\}", text)


def test_core_properties_are_set():
    data, _ = _build("<p>正文</p>", core={"title": "报价单", "comments": "gen=1"})
    document = docx.Document(BytesIO(data))
    assert document.core_properties.comments == "gen=1"
