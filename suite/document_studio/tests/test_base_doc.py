# Copyright (c) 2026, Suite contributors
# See license.txt

"""Tests for the Mode D base-document filler.

`base_doc.py` has no Frappe imports, so these run without a bench:
`uvx --with python-docx --from pytest pytest -q test_base_doc.py`
"""

import sys
from io import BytesIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from suite.document_studio import base_doc  # noqa: E402

docx = pytest.importorskip("docx")
Document = docx.Document


def _document_bytes(build):
    document = Document()
    build(document)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _texts(data):
    document = Document(BytesIO(data))
    return [(p.text.strip(), [run.text for run in p.runs]) for p in document.paragraphs if p.text.strip()]


def test_single_run_token_is_replaced():
    data = _document_bytes(lambda d: d.add_paragraph("委托单位：{{block:customer}}"))

    filled, report = base_doc.fill(data, {"customer": "苏州旭博检测"})

    assert report["replaced"] == ["customer"]
    assert report["missing"] == []
    assert report["leftover"] == []
    assert _texts(filled)[0][0] == "委托单位：苏州旭博检测"


def test_token_split_across_runs_is_replaced():
    """Word splits tokens on spell check / styling; the filler must survive it."""

    def build(document):
        paragraph = document.add_paragraph()
        paragraph.add_run("委托单位：")
        paragraph.add_run("{{block:")
        paragraph.add_run("customer")
        paragraph.add_run("}}")
        paragraph.add_run("（以下简称甲方）")

    data = _document_bytes(build)
    filled, report = base_doc.fill(data, {"customer": "诺特标检"})

    assert report["replaced"] == ["customer"]
    assert report["leftover"] == []
    assert _texts(filled)[0][0] == "委托单位：诺特标检（以下简称甲方）"


def test_run_formatting_is_preserved():
    def build(document):
        paragraph = document.add_paragraph()
        paragraph.add_run("编号：")
        bold = paragraph.add_run("{{block:doc_no}}")
        bold.bold = True
        paragraph.add_run(" 号")

    data = _document_bytes(build)
    filled, _ = base_doc.fill(data, {"doc_no": "NTBLN-2026-001"})

    document = Document(BytesIO(filled))
    paragraph = document.paragraphs[0]
    assert paragraph.text == "编号：NTBLN-2026-001 号"
    bold_runs = [run for run in paragraph.runs if run.bold]
    assert bold_runs and bold_runs[0].text == "NTBLN-2026-001"


def test_table_cell_token_is_replaced():
    def build(document):
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "项目"
        table.cell(0, 1).text = "条件"
        table.cell(1, 0).text = "高温贮存"
        table.cell(1, 1).text = "{{block:temp}}"

    data = _document_bytes(build)
    filled, report = base_doc.fill(data, {"temp": "+85℃ / 24h"})

    assert report["replaced"] == ["temp"]
    document = Document(BytesIO(filled))
    assert document.tables[0].cell(1, 1).text == "+85℃ / 24h"


def test_header_token_is_replaced():
    def build(document):
        document.sections[0].header.paragraphs[0].text = "报告编号 {{block:report_no}}"
        document.add_paragraph("正文")

    data = _document_bytes(build)
    filled, report = base_doc.fill(data, {"report_no": "NTBLN-2026-118"})

    assert report["replaced"] == ["report_no"]
    document = Document(BytesIO(filled))
    assert document.sections[0].header.paragraphs[0].text == "报告编号 NTBLN-2026-118"


def test_missing_value_keeps_token_visible():
    data = _document_bytes(lambda d: d.add_paragraph("结论：{{block:conclusion}}"))

    filled, report = base_doc.fill(data, {})

    assert report["replaced"] == []
    assert report["missing"] == ["conclusion"]
    assert report["leftover"] == ["conclusion"]
    assert _texts(filled)[0][0] == "结论：{{block:conclusion}}"


def test_multiple_tokens_in_one_paragraph():
    data = _document_bytes(
        lambda d: d.add_paragraph("{{block:party}} / {{block:item}} / {{block:amount}}")
    )

    filled, report = base_doc.fill(
        data, {"party": "禾丰", "item": "高温试验", "amount": "2468.00"}
    )

    assert report["replaced"] == ["amount", "item", "party"]
    assert report["leftover"] == []
    assert _texts(filled)[0][0] == "禾丰 / 高温试验 / 2468.00"


def test_repeated_token_is_replaced_everywhere():
    def build(document):
        document.add_paragraph("甲方：{{block:party}}")
        document.add_paragraph("再次确认甲方：{{block:party}}")

    data = _document_bytes(build)
    filled, report = base_doc.fill(data, {"party": "苏州禾丰"})

    assert report["replaced"] == ["party"]
    assert [row[0] for row in _texts(filled)] == ["甲方：苏州禾丰", "再次确认甲方：苏州禾丰"]


def test_unknown_token_is_left_alone():
    data = _document_bytes(lambda d: d.add_paragraph("{{block:typo_key}} 与 {{block:party}}"))

    filled, report = base_doc.fill(data, {"party": "禾丰"})

    assert report["replaced"] == ["party"]
    assert report["leftover"] == ["typo_key"]
    assert _texts(filled)[0][0] == "{{block:typo_key}} 与 禾丰"


def test_expected_keys_reports_tokens_absent_from_document():
    data = _document_bytes(lambda d: d.add_paragraph("{{block:party}}"))

    _, report = base_doc.fill(data, {"party": "禾丰"}, expected_keys=["party", "unused_block"])

    assert report["expected_missing"] == ["unused_block"]


def test_describe_lists_tokens_with_counts():
    def build(document):
        document.add_paragraph("{{block:party}}")
        document.add_paragraph("{{block:party}} 与 {{block:total}}")
        document.add_table(rows=1, cols=1).cell(0, 0).text = "{{block:party}}"

    data = _document_bytes(build)
    described = base_doc.describe(data)

    assert described["keys"] == ["party", "total"]
    assert described["counts"] == {"party": 3, "total": 1}
    assert described["total"] == 4


def test_describe_on_document_without_tokens():
    described = base_doc.describe(_document_bytes(lambda d: d.add_paragraph("纯文本底板")))
    assert described == {"keys": [], "counts": {}, "total": 0}


def test_rejects_non_docx_bytes():
    with pytest.raises(base_doc.BaseDocError):
        base_doc.fill(b"not a docx", {"a": "b"})

    with pytest.raises(base_doc.BaseDocError):
        base_doc.describe(b"")


def test_empty_value_blanks_only_the_token():
    data = _document_bytes(lambda d: d.add_paragraph("备注：{{block:note}}（完）"))

    filled, report = base_doc.fill(data, {"note": ""})

    assert report["replaced"] == ["note"]
    assert _texts(filled)[0][0] == "备注：（完）"
