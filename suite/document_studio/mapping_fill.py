# Copyright (c) 2026, Suite contributors
# See license.txt

"""Fill plain ``{{ token }}`` placeholders from a DS Data Mapping.

Templates written before content blocks existed carry plain placeholders whose
values come from a DS Data Mapping. Block rendering replaced that mechanism,
which left every such template unable to produce a file at all. This module
bridges the two: the block pipeline renders its blocks first, then hands the
remaining placeholders to the template's mapping.

Nothing here returns HTML: values are plain text and the caller escapes them
(`rendering.render_content`). A field the user cannot read never reaches this
module, because the caller passes a permission-filtered snapshot.
"""

from __future__ import annotations

from typing import Any, Callable

import frappe

from suite.document_studio.rendering import format_value


def find_mapping(template: str, source_doctype: str) -> Any | None:
    """Newest readable DS Data Mapping for this template and source, if any.

    Uses ``get_list`` so a mapping the caller cannot read is simply not found,
    rather than raising: a template without a usable mapping is a normal state.
    """
    if not template or not source_doctype:
        return None
    rows = frappe.get_list(
        "DS Data Mapping",
        filters={"template": template, "data_source": source_doctype},
        fields=["name"],
        order_by="modified desc",
        limit=1,
    )
    if not rows:
        return None
    return frappe.get_doc("DS Data Mapping", rows[0]["name"])


def build_values(mapping_doc: Any, get_value: Callable[[str], Any]) -> dict[str, str]:
    """Placeholder -> text for every row of `mapping_doc`.

    `get_value` is the caller's field reader: the generation path passes a
    permission-filtered snapshot, the preview path passes the document itself.
    A row whose source field is empty falls back to its default text, which is
    the documented behaviour of DS Data Mapping.
    """
    values: dict[str, str] = {}
    for row in mapping_doc.get("fields") or []:
        placeholder = str(row.get("placeholder") or "").strip()
        field = str(row.get("source_field") or "").strip()
        if not placeholder or not field:
            continue
        # A snapshot keeps a Link's id and its human title separately; the
        # title is what belongs in a contract line ("发动机缸体", not "TOBJ-0007").
        # Readers that have no titles simply return None here and the id wins.
        raw = get_value(field)
        display = get_value(f"{field}__display")
        text = format_value(display if display not in (None, "") else raw, row.get("format"))
        values[placeholder] = text or str(row.get("default_value") or "")
    return values


def unmapped_tokens(tokens: list[str]) -> list[str]:
    """Drop block references left in the body; they are reported separately."""
    return [token for token in tokens if not token.lower().startswith("block:")]


def placeholders_for_template(template: str) -> set[str]:
    """Every placeholder declared by any mapping of this template.

    Used by the editor to decide whether a plain ``{{token}}`` in the body has
    a value source; a token no mapping declares would print as written.
    """
    if not template:
        return set()
    names = frappe.get_list("DS Data Mapping", filters={"template": template}, pluck="name")
    if not names:
        return set()
    rows = frappe.get_all(
        "DS Data Mapping Field",
        filters={"parent": ("in", names)},
        pluck="placeholder",
    )
    return {str(row).strip() for row in rows if str(row or "").strip()}
