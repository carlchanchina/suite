"""Pure rules for pairing an uploaded Office file with a native Suite document.

Kept free of Frappe imports so the permission/visibility guarantees can be
tested without a bench site. The whitelisted API (``office_conversion.py``)
loads the two File docs, then calls these rules before recording anything.
"""

import json

WARNING_FIELDS = ("kind", "sheet", "cell", "detail", "count")
MAX_FIELD_LENGTH = 200
MAX_ERROR_LENGTH = 500
KINDS = ("docx", "xlsx")
STATUSES = ("Completed", "Failed")


class ConversionRuleError(ValueError):
    """A conversion would widen access, damage the original, or is malformed."""


def _require(condition, message):
    if not condition:
        raise ConversionRuleError(message)


def validate_conversion_pair(source, output, user, can_read):
    """Reject any pairing that would expose content beyond the source's scope.

    ``source`` / ``output`` are dict-like File rows, ``can_read`` is a callable
    taking a File name and returning whether the current user may read it.
    """
    _require(user and user != "Guest", "Login is required to record a conversion")

    _require(source.get("status") == "Active", "Source file is not active")
    _require(output.get("status") == "Active", "Output file is not active")

    _require(
        can_read(source.get("name")) and can_read(output.get("name")),
        "Read access is required on both files",
    )

    # The original must be an uploaded Office file, never a native document.
    _require(not source.get("content_doctype"), "Source must be an uploaded Office file")
    # The product must be a real native Writer/Sheets document with a backing File.
    _require(bool(output.get("content_doctype")), "Output must be a native Suite document")

    # Drive permissions inherit from the folder. A different folder can carry a
    # different Drive Permission set, so creating there could widen visibility.
    _require(
        source.get("folder") == output.get("folder"),
        "Output must stay in the source folder",
    )
    _require(output.get("owner") == user, "Output must be owned by the requesting user")
    _require(bool(output.get("is_private")), "Output must remain private")


def persisted_pair(source, output, src_row, out_row):
    """Return the canonical File names to store on the audit row.

    ``source`` / ``output`` are caller-supplied ids. ``create_document`` hands
    back a File name, but ``create_sheet`` hands back a *Sheet* id whose backing
    File was resolved via ``content_docname``. Link fields point at ``File``, so
    only the resolved rows' names are safe to persist (and to use for the
    idempotency lookup).
    """

    src_name = (src_row or {}).get("name")
    out_name = (out_row or {}).get("name")
    _require(bool(src_name and out_name), "Resolved File names are required")
    return src_name, out_name


def clean_warnings(raw, limit=200):
    """Return a bounded, whitelisted JSON array safe to store and display."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, TypeError):
            return "[]"
    if not isinstance(raw, list):
        return "[]"

    cleaned = []
    for row in raw[:limit]:
        if not isinstance(row, dict):
            continue
        item = {}
        for key in WARNING_FIELDS:
            value = row.get(key)
            if value is None:
                continue
            if key == "count":
                try:
                    item[key] = int(value)
                except (TypeError, ValueError):
                    continue
            else:
                item[key] = str(value)[:MAX_FIELD_LENGTH]
        cleaned.append(item)
    return json.dumps(cleaned, ensure_ascii=False)
