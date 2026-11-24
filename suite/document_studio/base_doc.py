# Copyright (c) 2026, Suite contributors
# See license.txt

"""Mode D: fill blocks into an existing DOCX used as the document base.

Mode A/B/C build the document from the template body. Mode D starts from a
document the user already owns (a Drive DOCX) and only replaces the
``{{block:key}}`` tokens inside it, so the client's letterhead, numbering, cell
borders and fonts survive untouched.

The one non-obvious part is that Word splits a token across runs as soon as the
author types it, applies spell check or pastes styled text. ``runs[0].text ==
"{{block:customer}}"`` is the exception, not the rule, so replacing per run
loses matches. Every paragraph is therefore flattened to text, matched, and the
match is projected back onto the runs that cover it: the value lands in the
first run (keeping its formatting) and the covered remainder is cleared.

Like ``docx_render``, this module has no Frappe imports so it can be unit
tested without a site.
"""

from __future__ import annotations

import re
import zipfile
from io import BytesIO
from typing import Any, Iterable

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn

from suite.document_studio.pattern import BLOCK_REF_PATTERN

BLOCK_RE = re.compile(BLOCK_REF_PATTERN)

# Guard against a pathological document feeding us an endless replace loop:
# each pass consumes one token, so this only trips on a bug.
MAX_PASSES = 500


class BaseDocError(Exception):
    """The supplied bytes are not a readable DOCX."""


def _iter_paragraphs(document: Any) -> Iterable[Paragraph]:
    """Every paragraph in body, tables, text boxes and headers/footers.

    ``document.paragraphs`` alone misses table cells, so the XML is walked
    instead. Headers and footers are separate parts and need their own pass;
    a section linked to the previous one reuses that section's part, so it is
    skipped to avoid counting the same token twice.
    """
    for element in document.element.body.iter(qn("w:p")):
        yield Paragraph(element, document)

    seen: set[int] = set()
    for section in document.sections:
        for part in (
            section.header,
            section.footer,
            section.first_page_header,
            section.first_page_footer,
            section.even_page_header,
            section.even_page_footer,
        ):
            if part is None or part.is_linked_to_previous:
                continue
            if id(part.part) in seen:
                continue
            seen.add(id(part.part))
            for element in part._element.iter(qn("w:p")):
                yield Paragraph(element, part)


def _open(data: bytes) -> Any:
    if not data:
        raise BaseDocError("Base document is empty")
    try:
        return Document(BytesIO(data))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise BaseDocError(f"Base document is not a readable DOCX: {exc}") from exc


def describe(data: bytes) -> dict[str, Any]:
    """List the tokens a base document contains, without modifying it."""
    document = _open(data)
    counts: dict[str, int] = {}
    order: list[str] = []
    for paragraph in _iter_paragraphs(document):
        text = "".join(run.text for run in paragraph.runs)
        if "{{" not in text:
            continue
        for match in BLOCK_RE.finditer(text):
            key = match.group(1)
            if key not in counts:
                counts[key] = 0
                order.append(key)
            counts[key] += 1
    return {
        "keys": order,
        "counts": counts,
        "total": sum(counts.values()),
    }


def _last_replaceable(text: str, values: dict[str, str], missing: set[str]):
    """Return the right-most token that has a value, and record the others."""
    target = None
    for match in BLOCK_RE.finditer(text):
        if values.get(match.group(1)) is None:
            missing.add(match.group(1))
        else:
            target = match
    return target


def _run_index(offsets: list[int], lengths: list[int], position: int) -> int | None:
    """Which run covers ``position`` (a character offset in the flat text)."""
    for index, start in enumerate(offsets):
        if start <= position < start + lengths[index]:
            return index
    # Zero-length runs and a token closing exactly at a run boundary: fall back
    # to the last run that starts at or before the position.
    for index in range(len(offsets) - 1, -1, -1):
        if offsets[index] <= position:
            return index
    return None


def _replace_in_paragraph(paragraph: Paragraph, values: dict[str, str], stats: dict[str, Any]) -> None:
    runs = list(paragraph.runs)
    if not runs:
        return

    for _ in range(MAX_PASSES):
        texts = [run.text for run in runs]
        text = "".join(texts)
        if "{{" not in text:
            return
        target = _last_replaceable(text, values, stats["missing"])
        if target is None:
            return

        start, end = target.span()
        offsets: list[int] = []
        position = 0
        for chunk in texts:
            offsets.append(position)
            position += len(chunk)
        lengths = [len(chunk) for chunk in texts]

        first = _run_index(offsets, lengths, start)
        last = _run_index(offsets, lengths, max(start, end - 1))
        if first is None or last is None:
            return

        key = target.group(1)
        value = values[key]
        prefix = texts[first][: start - offsets[first]]
        suffix = texts[last][end - offsets[last] :]

        if first == last:
            runs[first].text = prefix + value + suffix
        else:
            runs[first].text = prefix + value
            for index in range(first + 1, last):
                runs[index].text = ""
            runs[last].text = suffix
        stats["replaced"].append(key)


def fill(
    data: bytes,
    values: dict[str, str],
    *,
    expected_keys: Iterable[str] | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Return ``(docx_bytes, report)`` with tokens replaced by ``values``.

    A token without a value is left in place and reported, never blanked: an
    unfilled token in the output is visible and safe, a silently emptied
    paragraph is not.
    """
    document = _open(data)
    values = {key: ("" if value is None else str(value)) for key, value in values.items()}
    stats: dict[str, Any] = {"replaced": [], "missing": set()}

    for paragraph in _iter_paragraphs(document):
        _replace_in_paragraph(paragraph, values, stats)

    # Second pass over the flattened text catches tokens a single paragraph
    # walk could not reach (for example a token split across two paragraphs,
    # which Word treats as two blocks and which we deliberately do not join).
    leftover: set[str] = set()
    for paragraph in _iter_paragraphs(document):
        text = "".join(run.text for run in paragraph.runs)
        for match in BLOCK_RE.finditer(text):
            leftover.add(match.group(1))

    buffer = BytesIO()
    document.save(buffer)

    replaced = sorted(set(stats["replaced"]))
    missing = sorted(stats["missing"] - set(replaced))
    report = {
        "replaced": replaced,
        "missing": missing,
        "leftover": sorted(leftover),
        "expected_missing": sorted(
            {key for key in (expected_keys or []) if key not in replaced and key not in missing}
        ),
    }
    return buffer.getvalue(), report
