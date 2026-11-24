# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for the block-content sanitiser.

Author-written block content may carry light formatting; everything else --
attributes, links, images, scripts -- is removed before it can reach the print
pipeline. These tests pin the policy without a bench.
"""

from suite.document_studio import richtext


def test_plain_text_keeps_its_shape():
    assert richtext.sanitize("第一段\n第二行") == "第一段<br>第二行"


def test_blank_line_becomes_a_paragraph_break():
    assert richtext.sanitize("第一段\n\n第二段") == "第一段<br><br>第二段"


def test_empty_input_is_empty():
    assert richtext.sanitize("") == ""
    assert richtext.sanitize(None) == ""


def test_formatting_tags_survive():
    assert richtext.sanitize("<b>粗</b><strong>也粗</strong>") == "<b>粗</b><strong>也粗</strong>"
    assert richtext.sanitize("<i>斜</i><em>也斜</em><u>下划线</u><s>删除</s>") == (
        "<i>斜</i><em>也斜</em><u>下划线</u><s>删除</s>"
    )


def test_lists_and_paragraphs_survive():
    html = "<p>段落</p><ul><li>一</li><li>二</li></ul><ol><li>甲</li></ol>"
    assert richtext.sanitize(html) == html


def test_attributes_are_dropped_but_text_stays():
    assert richtext.sanitize('<b class="x" onclick="steal()">重点</b>') == "<b>重点</b>"


def test_unknown_tags_are_unwrapped():
    assert richtext.sanitize("<div><span>文字</span></div>") == "文字"


def test_scripts_and_styles_are_dropped_with_their_content():
    assert richtext.sanitize("<script>alert(1)</script>正常") == "正常"
    assert richtext.sanitize("<style>body{display:none}</style>正常") == "正常"


def test_event_handlers_cannot_survive_as_text():
    # The tag is removed; the payload must not be re-emitted as visible text.
    assert "javascript:" not in richtext.sanitize('<a href="javascript:alert(1)">点我</a>')


def test_images_and_embeds_are_removed():
    assert richtext.sanitize('前<img src="x" onerror="alert(1)">后') == "前后"
    assert richtext.sanitize("<iframe src=\"//evil\"></iframe>正文") == "正文"


def test_unclosed_tag_is_closed_so_it_cannot_leak_into_the_template():
    # A block is substituted into the template's own markup; an unclosed <b>
    # would bold the rest of the contract.
    assert richtext.sanitize("<b>半截") == "<b>半截</b>"


def test_crossed_tags_close_in_order():
    assert richtext.sanitize("<b><i>x</b></i>") == "<b><i>x</i></b>"


def test_br_is_void_and_never_opens_a_scope():
    assert richtext.sanitize("上<br>下<br/>再") == "上<br>下<br>再"


def test_text_that_merely_contains_an_angle_bracket_is_escaped():
    # Plain text with a `<` but no tag still has to be safe.
    assert richtext.sanitize("公差 <0.5mm") == "公差 &lt;0.5mm"


def test_long_input_is_capped():
    assert len(richtext.sanitize("长" * (richtext.MAX_CHARS + 5000))) <= richtext.MAX_CHARS + 20
