# Copyright (c) 2026, Suite contributors
# See license.txt

"""Plain-text draft helpers.

The Univer Docs editor in Studio is a text editor, not a Word engine: it reads a
text stream and writes text back. Anything with structure (tables, images,
headings, lists, headers or footers) would be flattened on save, so a draft may
only be opened there when it is explicitly a plain-text draft *and* its stored
HTML is still plain.

This module holds the pure classification/conversion helpers so the rule can be
tested without a bench and reused by both the generation and editor paths.
"""

from __future__ import annotations

from html import escape

# Tags that carry no structure of their own. Everything else counts as rich
# content: it would not survive a text round-trip.
PLAIN_TAGS = frozenset({"p", "br"})
MAX_PLAIN_LINES = 5000


def is_plain_html(html: str | None) -> bool:
    """True when the HTML is only paragraphs, line breaks and text.

    Attributes are rejected too: a class, style or data attribute means the
    document was produced by a rich editor and must not be flattened.
    """
    from bs4 import BeautifulSoup, NavigableString, Tag

    if not html or not str(html).strip():
        return True
    soup = BeautifulSoup(str(html), "html.parser")
    for node in soup.children:
        if isinstance(node, NavigableString):
            if str(node).strip():
                return False
            continue
        if not isinstance(node, Tag):
            continue
        if node.name not in PLAIN_TAGS or node.attrs:
            return False
        if node.name == "br":
            continue
        for child in node.children:
            if isinstance(child, NavigableString):
                continue
            if isinstance(child, Tag) and child.name == "br" and not child.attrs:
                continue
            return False
    return True


def html_to_plain_paragraphs(html: str | None) -> str:
    """Flatten HTML to one escaped ``<p>`` per line.

    Only used when the caller has already decided the draft is plain text (or
    when a new plain-text draft is being created from rendered output).
    """
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(str(html or ""), "html.parser")
    for node in soup(["script", "style", "template"]):
        node.decompose()
    text = soup.get_text("\n")
    lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "".join(f"<p>{escape(line)}</p>" for line in lines[:MAX_PLAIN_LINES])


def text_to_html(text: str | None) -> str:
    """Escape a text buffer (one line per paragraph) into plain HTML."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    if "\x00" in raw:
        raise ValueError("NUL byte in text")
    lines = raw.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return "".join(f"<p>{escape(line)}</p>" for line in lines[:MAX_PLAIN_LINES])


def html_to_text(html: str | None) -> str:
    """Extract a line-per-paragraph text buffer for the editor."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(str(html or ""), "html.parser")
    for node in soup(["script", "style", "template"]):
        node.decompose()
    paragraphs = soup.find_all("p")
    if paragraphs and all(not p.find() for p in paragraphs):
        return "\n".join(p.get_text() for p in paragraphs)
    return soup.get_text("\n", strip=True)
