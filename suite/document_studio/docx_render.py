# Copyright (c) 2026, Suite contributors
# See license.txt

"""DOCX output for Document Studio block templates.

The PDF path renders the template body to HTML and hands it to wkhtmltopdf.
That loses the editability the GenOffice / Euro-Office flow needs, so this
module renders the same canonical model — template body plus rendered blocks —
straight into OOXML with python-docx.

Scope is deliberately a small, explicit HTML subset produced by the Frappe
HTML editor: headings, paragraphs, bold/italic, line breaks, lists and tables.
Anything else is reported as a warning instead of being silently dropped.

No new template engine and no second template registry: the template is still
DS Template, the blocks are still DS Template Block, and the provenance record
is still DS Generation.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from io import BytesIO
from typing import Any

from suite.document_studio.pattern import BLOCK_REF_PATTERN

CJK_FONT = "Noto Sans CJK SC"
BODY_SIZE = 10.5

HEADING_SIZES = {"h1": 16, "h2": 14, "h3": 12, "h4": 11}
VOID_TAGS = {"br", "hr", "img", "meta", "link", "input", "col"}

# Tags that end the line they appear on. Everything else (b, i, u, s, br,
# plain text) stays inside the paragraph already being filled.
BLOCK_LEVEL_TAGS = {"p", "div", "ul", "ol", "li", "table", "hr"} | set(HEADING_SIZES)

BLOCK_RE = re.compile(BLOCK_REF_PATTERN)


class Node:
    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag: str, attrs: dict[str, str] | None = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list[Any] = []


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, {k: (v or "") for k, v in attrs}))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def parse_html(html: str) -> Node:
    builder = _TreeBuilder()
    builder.feed(html or "")
    builder.close()
    return builder.root


def _plain_text(node: Any) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, Node):
        return "".join(_plain_text(child) for child in node.children)
    return ""


def _iter_nodes(node: Node):
    for child in node.children:
        if isinstance(child, Node):
            yield child
            yield from _iter_nodes(child)


def _split_block_refs(text: str) -> list[tuple[str, str]]:
    """Split text into ("text", value) and ("block", key) segments."""
    parts: list[tuple[str, str]] = []
    cursor = 0
    for match in BLOCK_RE.finditer(text):
        if match.start() > cursor:
            parts.append(("text", text[cursor : match.start()]))
        parts.append(("block", match.group(1).strip()))
        cursor = match.end()
    if cursor < len(text):
        parts.append(("text", text[cursor:]))
    return parts or [("text", text)]


class _Writer:
    """Emit parsed template nodes into a python-docx document."""

    def __init__(self, document, blocks: dict[str, dict[str, Any]], labels: dict[str, str]):
        self.doc = document
        self.blocks = blocks
        self.labels = labels
        self.warnings: list[str] = []
        self.printed_blocks: set[str] = set()
        self.written_tables: set[str] = set()
        self.table_queue: list[str] = []
        # Blocks whose content starts a new paragraph (a <p> or a list) rather
        # than continuing the line they are referenced from.
        self.block_html_queue: list[list[Node]] = []
        self.template_root: Node | None = None
        self._referenced_cache: set[str] | None = None

    # -- text helpers -----------------------------------------------------
    def _style_run(self, run, bold: bool = False, italic: bool = False, size: float | None = None):
        run.bold = bold
        run.italic = italic
        if size:
            run.font.size = _pt(size)
        _apply_cjk(run)
        return run

    def _add_runs(self, paragraph, nodes, bold=False, italic=False, size=None):
        for node in nodes:
            if isinstance(node, str):
                # Once a reference on this line pulls in a paragraph or a list,
                # the text that follows it belongs after that block, not back
                # in the line being filled.
                after_block: list[Any] | None = None
                for kind, value in _split_block_refs(node):
                    if kind == "text":
                        if not value:
                            continue
                        if after_block is None:
                            self._style_run(
                                paragraph.add_run(value), bold=bold, italic=italic, size=size
                            )
                        else:
                            after_block.append(value)
                        continue
                    block = self.blocks.get(value)
                    if not block or block.get("type") == "review":
                        # Review requirements are metadata, never printed body.
                        continue
                    if block.get("rows") and block.get("table"):
                        # A child-row block becomes a real table after this
                        # paragraph; printing the joined text as well would
                        # duplicate every row.
                        self.table_queue.append(value)
                        continue
                    self.printed_blocks.add(value)
                    if self._write_block_content(paragraph, block, bold=bold, italic=italic, size=size):
                        after_block = after_block if after_block is not None else []
                if after_block:
                    trailing = Node("p")
                    trailing.children = after_block
                    self.block_html_queue.append([trailing])
                continue
            if not isinstance(node, Node):
                continue
            tag = node.tag.lower()
            if tag == "br":
                paragraph.add_run().add_break()
            elif tag in {"b", "strong"}:
                self._add_runs(paragraph, node.children, True, italic, size)
            elif tag in {"i", "em"}:
                self._add_runs(paragraph, node.children, bold, True, size)
            elif tag in {"u"}:
                run = paragraph.add_run(_plain_text(node))
                run.underline = True
                self._style_run(run, bold=bold, italic=italic, size=size)
            elif tag in {"script", "style"}:
                continue
            else:
                self._add_runs(paragraph, node.children, bold, italic, size)

    def _write_block_content(self, paragraph, block, bold=False, italic=False, size=None):
        """Write one block's content where its `{{block:key}}` reference sits.

        The block carries both ``value`` (plain text from the data mapping) and
        ``html`` (the same text plus the formatting its author typed, already
        sanitised server-side). This used to print ``value`` only, which
        silently dropped every bold run and every list -- the DOCX looked
        nothing like the PDF of the same template.
        """
        html = str(block.get("html") or "")
        nodes = parse_html(html).children if html else []
        if not nodes:
            text = str(block.get("value") or "")
            if text:
                self._style_run(paragraph.add_run(text), bold=bold, italic=italic, size=size)
            return

        inline: list[Any] = []
        after_block: list[Any] = []
        seen_block = False
        for node in nodes:
            if isinstance(node, Node) and node.tag.lower() in BLOCK_LEVEL_TAGS:
                if inline:
                    self._add_runs(paragraph, inline, bold, italic, size)
                    inline = []
                # A <p> or a list cannot live inside the paragraph we are
                # filling, so it is emitted right after this one closes.
                self.block_html_queue.append([node])
                seen_block = True
            elif seen_block:
                # Text that follows a list arrives after it, not before: the
                # paragraph being filled is already closed by then.
                after_block.append(node)
            else:
                inline.append(node)
        if inline:
            self._add_runs(paragraph, inline, bold, italic, size)
        if after_block:
            trailing = Node("p")
            trailing.children = after_block
            self.block_html_queue.append([trailing])
        return seen_block

    # -- block level ------------------------------------------------------
    def write(self, node: Node):
        for child in node.children:
            if isinstance(child, str):
                if child.strip():
                    paragraph = self.doc.add_paragraph()
                    self._add_runs(paragraph, [child])
                    # A block referenced between two paragraphs queues its own
                    # paragraphs; without this the list would be appended after
                    # the *next* paragraph instead of here.
                    self._flush_block_tables(paragraph)
                continue
            self.write_node(child)

    def write_node(self, node: Node):
        tag = node.tag.lower()
        if tag in HEADING_SIZES:
            paragraph = self.doc.add_paragraph()
            paragraph.paragraph_format.space_before = _pt(10)
            paragraph.paragraph_format.space_after = _pt(4)
            self._add_runs(paragraph, node.children, bold=True, size=HEADING_SIZES[tag])
            self._flush_block_tables(paragraph)
            return
        if tag == "p" or tag == "div":
            self._write_container(node)
            return
        if tag in {"ul", "ol"}:
            ordered = tag == "ol"
            for index, item in enumerate(n for n in node.children if isinstance(n, Node)):
                if item.tag.lower() != "li":
                    continue
                paragraph = self.doc.add_paragraph(
                    style="List Number" if ordered else "List Bullet"
                )
                self._add_runs(paragraph, item.children)
            self._flush_block_tables()
            return
        if tag == "table":
            self._write_table(node)
            return
        if tag in {"hr"}:
            self.doc.add_paragraph("_" * 60)
            return
        if tag == "img":
            self.warnings.append("image skipped: DOCX image embedding is not supported yet")
            return
        if tag in {"script", "style"}:
            return
        self.write(node)

    def _write_container(self, node: Node):
        paragraph = self.doc.add_paragraph()
        paragraph.paragraph_format.space_after = _pt(6)
        self._add_runs(paragraph, node.children)
        self._flush_block_tables(paragraph)

    def _flush_block_tables(self, paragraph=None):
        """Emit tables and block-level content queued by the last paragraph."""
        # Paragraphs from a rich-text block come first: they were referenced
        # before any table the same line may have queued.
        while self.block_html_queue:
            pending, self.block_html_queue = self.block_html_queue, []
            for nodes in pending:
                for node in nodes:
                    self.write_node(node)

        pending, self.table_queue = self.table_queue, []
        for key in pending:
            block = self.blocks.get(key)
            if not block or key in self.written_tables:
                continue
            self._write_block_table(block)
            self.written_tables.add(key)

    def _referenced_keys(self) -> set[str]:
        if self._referenced_cache is not None:
            return self._referenced_cache
        keys: set[str] = set()
        if self.template_root is not None:
            for text in re.findall(BLOCK_REF_PATTERN, _plain_text(self.template_root)):
                keys.add(text.strip())
        self._referenced_cache = keys
        return keys

    def _write_block_table(self, block: dict[str, Any]):
        columns = list(block["table"].get("columns") or [])
        rows = block.get("rows") or []
        if not columns or not rows:
            return
        table = self.doc.add_table(rows=1, cols=len(columns))
        _style_table(table)
        for index, column in enumerate(columns):
            cell = table.rows[0].cells[index]
            cell.text = ""
            run = cell.paragraphs[0].add_run(self.labels.get(column, column))
            self._style_run(run, bold=True)
        for row in rows:
            cells = table.add_row().cells
            for index, column in enumerate(columns):
                cells[index].text = ""
                run = cells[index].paragraphs[0].add_run(str(row.get(column, "")))
                self._style_run(run)

    def _write_table(self, node: Node):
        rows = [child for child in _iter_children(node) if child.tag.lower() == "tr"]
        if not rows:
            return
        width = max(len([c for c in row.children if isinstance(c, Node)]) for row in rows)
        if not width:
            return
        table = self.doc.add_table(rows=0, cols=width)
        _style_table(table)
        for row_index, row in enumerate(rows):
            cells = table.add_row().cells
            column = 0
            for cell in row.children:
                if not isinstance(cell, Node) or column >= width:
                    continue
                cells[column].text = ""
                paragraph = cells[column].paragraphs[0]
                self._add_runs(paragraph, cell.children, bold=row_index == 0)
                column += 1


def _iter_children(node: Node):
    for child in node.children:
        if isinstance(child, Node):
            if child.tag.lower() in {"thead", "tbody", "tfoot"}:
                yield from _iter_children(child)
            else:
                yield child


def _pt(size: float):
    from docx.shared import Pt

    return Pt(size)


def _apply_cjk(run):
    """Pin the East Asian font so CJK text does not fall back to a Latin face."""
    from docx.oxml.ns import qn

    run.font.name = CJK_FONT
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), CJK_FONT)
    rfonts.set(qn("w:ascii"), CJK_FONT)
    rfonts.set(qn("w:hAnsi"), CJK_FONT)


def _style_table(table):
    try:
        table.style = "Table Grid"
    except Exception:  # pragma: no cover - style availability is environment specific
        pass


def _add_page_footer(document, note: str):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    footer = document.sections[0].footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if note:
        run = paragraph.add_run(note + "    ")
        _apply_cjk(run)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    inner = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "1"
    inner.append(text)
    field.append(inner)
    paragraph._p.append(field)


def _add_header(document, text: str):
    if not text:
        return
    header = document.sections[0].header
    paragraph = header.paragraphs[0]
    run = paragraph.add_run(text)
    run.font.size = _pt(9)
    _apply_cjk(run)


def _new_document(title: str, header_text: str = "", footer_note: str = ""):
    from docx import Document
    from docx.shared import Cm

    document = Document()
    for section in document.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.2)
    normal = document.styles["Normal"]
    normal.font.name = CJK_FONT
    normal.font.size = _pt(BODY_SIZE)
    try:
        normal.element.rPr.rFonts.set(_qn_east_asia(), CJK_FONT)
    except Exception:
        pass
    if title:
        paragraph = document.add_paragraph()
        run = paragraph.add_run(title)
        run.bold = True
        run.font.size = _pt(18)
        _apply_cjk(run)
        paragraph.paragraph_format.space_after = _pt(12)
    _add_header(document, header_text)
    _add_page_footer(document, footer_note)
    return document


def _qn_east_asia():
    from docx.oxml.ns import qn

    return qn("w:eastAsia")


def collect_text(document) -> str:
    parts: list[str] = []
    for paragraph in document.paragraphs:
        parts.append(paragraph.text)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    for section in document.sections:
        for paragraph in section.header.paragraphs:
            parts.append(paragraph.text)
        for paragraph in section.footer.paragraphs:
            parts.append(paragraph.text)
    return "\n".join(parts)


def build_docx(
    html_body: str,
    blocks: dict[str, dict[str, Any]],
    title: str,
    header_text: str = "",
    footer_note: str = "",
    labels: dict[str, str] | None = None,
    core: dict[str, str] | None = None,
) -> tuple[bytes, list[str]]:
    """Build DOCX bytes from a template body plus already-rendered blocks.

    Pure apart from python-docx: no database or Drive access, so it is testable
    without a bench. ``blocks`` is keyed by block key and holds the ``value``,
    ``type``, ``rows`` and ``table`` produced by ``blocks.render_blocks``.
    """
    document = _new_document(title, header_text, footer_note)
    writer = _Writer(document, blocks, labels or {})
    tree = parse_html(html_body)
    writer.template_root = tree
    writer.write(tree)
    writer._flush_block_tables()

    # Blocks present in the template but never referenced inline are appended
    # rather than lost, matching the HTML path's behaviour.
    referenced = writer._referenced_keys()
    for key, block in blocks.items():
        if key in referenced or block.get("type") == "review":
            continue
        text = str(block.get("value") or "")
        if not text:
            continue
        paragraph = document.add_paragraph()
        writer._add_runs(paragraph, [text])

    remaining = re.findall(r"\{\{[^}\n]{0,40}\}\}", collect_text(document))
    warnings = list(writer.warnings)
    if remaining:
        warnings.append("unresolved placeholders: " + ", ".join(sorted(set(remaining))))

    if core:
        props = document.core_properties
        props.title = core.get("title", title)
        props.subject = core.get("subject", "")
        props.comments = core.get("comments", "")
        props.author = core.get("author", "")
        props.keywords = core.get("keywords", "")

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue(), warnings
