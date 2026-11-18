# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure rendering primitives for Document Studio templates.

Kept free of whitelisted-API and doctype concerns so both the API layer and
doctype controllers can use it.
"""

import re
from datetime import date, datetime
from html import escape as html_escape
from typing import Any

PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")

DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M"

# Fields every Frappe document has that are not meta fielddefs but are still
# legitimate mapping sources.
STANDARD_COLUMNS = {
    "name",
    "owner",
    "creation",
    "modified",
    "modified_by",
    "docstatus",
    "idx",
}


def extract_placeholders(content: str | None) -> list[str]:
    """Return the sorted, unique `{{ token }}` placeholders in `content`."""
    if not content:
        return []
    return sorted({match.strip() for match in PLACEHOLDER_RE.findall(content)})


def render_content(content: str, values: dict[str, str]) -> tuple[str, list[str]]:
    """Fill `content` with `values`.

    Tokens without a non-empty value are left intact and reported as
    unresolved. Values are HTML-escaped so source data cannot inject
    markup into the rendered preview. Returns (html, unresolved_tokens).
    """
    unresolved: set[str] = set()

    def replace(match: re.Match) -> str:
        token = match.group(1).strip()
        value = values.get(token)
        if value:
            return html_escape(value, quote=True)
        unresolved.add(token)
        return match.group(0)

    html = PLACEHOLDER_RE.sub(replace, content)
    return html, sorted(unresolved)


def format_value(value: Any, fmt: str = "text") -> str:
    """Render a source value as text according to the mapping row's format."""
    if value in (None, ""):
        return ""
    if fmt == "date":
        if isinstance(value, datetime):
            return value.strftime(DATE_FORMAT)
        if isinstance(value, date):
            return value.strftime(DATE_FORMAT)
        return str(value)
    if fmt == "datetime":
        if isinstance(value, datetime | date):
            return value.strftime(DATETIME_FORMAT)
        return str(value)
    return str(value)
