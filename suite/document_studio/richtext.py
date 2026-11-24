# Copyright (c) 2026, Suite contributors
# See license.txt

"""Whitelist sanitiser for author-written block content.

Block content used to be plain text and was escaped whole. A contract needs
emphasis and paragraphs, so an author may now type light HTML into a block.

Only that content is treated as markup. Values coming from a source record and
text coming back from the AI are still escaped by the caller: they are data,
and a customer name containing ``<`` is not a tag. Keeping the two apart is
what makes this safe -- everything that survives this module was written by
someone who could already edit the template, and it is still reduced to a
handful of formatting tags with no attributes at all.

The output feeds a print pipeline that renders real HTML, so the policy is
deliberately small: no links, no images, no styles, no embedded documents.
"""

from html import escape
from html.parser import HTMLParser

# Formatting only. `br` is a void tag; the rest must be balanced, and the
# sanitiser closes anything the author left open so the surrounding template
# is never broken by a missing `</b>`.
ALLOWED_TAGS = frozenset({"b", "strong", "i", "em", "u", "s", "br", "p", "ul", "ol", "li"})

# Dropped together with everything inside them: their text is not content.
DROP_WITH_CONTENT = frozenset({"script", "style", "iframe", "object", "embed", "template", "noscript"})

VOID_TAGS = frozenset({"br"})

# A block that reaches 20k characters of markup is not a block any more.
MAX_CHARS = 20_000


class _Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._stack: list[str] = []
        self._dropping = 0

    def handle_starttag(self, tag, attrs):  # noqa: ARG002 - attributes are never kept
        tag = tag.lower()
        if tag in DROP_WITH_CONTENT:
            self._dropping += 1
            return
        if self._dropping:
            return
        if tag not in ALLOWED_TAGS:
            # Unknown tag: drop the tag, keep the words inside it.
            return
        self._out.append(f"<{tag}>")
        if tag not in VOID_TAGS:
            self._stack.append(tag)

    def handle_startendtag(self, tag, attrs):  # noqa: ARG002
        tag = tag.lower()
        if self._dropping or tag not in ALLOWED_TAGS:
            return
        # `<br/>` and friends arrive here.
        self._out.append(f"<{tag}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in DROP_WITH_CONTENT:
            self._dropping = max(0, self._dropping - 1)
            return
        if self._dropping or tag not in ALLOWED_TAGS or tag in VOID_TAGS:
            return
        if tag not in self._stack:
            return
        # Close back to the matching open tag, so `<b><i>x</b>` cannot leave
        # an `<i>` open around the rest of the document.
        while self._stack:
            open_tag = self._stack.pop()
            self._out.append(f"</{open_tag}>")
            if open_tag == tag:
                break

    def handle_data(self, data):
        if self._dropping:
            return
        self._out.append(escape(data, quote=False).replace("\n", "<br>"))

    def finish(self) -> str:
        while self._stack:
            self._out.append(f"</{self._stack.pop()}>")
        return "".join(self._out)


def sanitize(text: str) -> str:
    """Return `text` reduced to the formatting tags above.

    Text that contains no tags comes back escaped with newlines preserved, so
    a plain-typed block keeps printing exactly as it did before.
    """
    raw = str(text or "")
    if "<" not in raw:
        chunks = [chunk.strip() for chunk in raw[:MAX_CHARS].split("\n\n")]
        return "<br><br>".join(escape(chunk).replace("\n", "<br>") for chunk in chunks if chunk)
    parser = _Sanitizer()
    parser.feed(raw[:MAX_CHARS])
    parser.close()
    return parser.finish()
