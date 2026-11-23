# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for the plain-text draft guard.

`text_draft.py` has no Frappe imports, so these run without a bench:
`uvx --with beautifulsoup4 --from pytest pytest -q test_text_draft.py`
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

pytest.importorskip("bs4")

from suite.document_studio import text_draft  # noqa: E402


@pytest.mark.parametrize(
    "html",
    [
        "",
        None,
        "<p>第一行</p><p>第二行</p>",
        "<p>a<br>b</p>",
        "<p></p>",
    ],
)
def test_plain_html_is_accepted(html):
    assert text_draft.is_plain_html(html) is True


@pytest.mark.parametrize(
    "html",
    [
        "<table><tr><td>1</td></tr></table>",
        "<h1>标题</h1><p>正文</p>",
        "<ul><li>项目</li></ul>",
        "<p><img src='x.png'></p>",
        "<p class='lead'>带属性</p>",
        "<p><strong>粗体</strong></p>",
        "<div><p>嵌套</p></div>",
        "纯文本节点",
    ],
)
def test_rich_html_is_rejected(html):
    assert text_draft.is_plain_html(html) is False


def test_text_to_html_escapes_markup():
    html = text_draft.text_to_html("第一行\n<b>不是标签</b>")
    assert html == "<p>第一行</p><p>&lt;b&gt;不是标签&lt;/b&gt;</p>"
    assert text_draft.is_plain_html(html) is True


def test_text_round_trip_keeps_lines():
    html = text_draft.text_to_html("第一行\n第二行\n第三行")
    assert text_draft.html_to_text(html) == "第一行\n第二行\n第三行"


def test_nul_byte_is_refused():
    with pytest.raises(ValueError):
        text_draft.text_to_html("bad\x00text")


def test_flatten_keeps_text_but_drops_structure():
    html = "<h1>标题</h1><table><tr><td>单元格</td></tr></table>"
    flattened = text_draft.html_to_plain_paragraphs(html)
    assert text_draft.is_plain_html(flattened) is True
    assert "标题" in flattened and "单元格" in flattened
    assert "<table>" not in flattened


def test_script_content_is_dropped():
    html = text_draft.html_to_plain_paragraphs("<p>正文</p><script>alert(1)</script>")
    assert "alert" not in html
