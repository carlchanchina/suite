# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

"""Server-side validation of Document Studio AI proposals.

The model — whichever provider backs it — is untrusted. Everything it emits
is clamped and shape-checked here before ``ai_propose`` returns it or
``ai_confirm`` applies it. Anything that does not exactly match the contract
below is dropped, not repaired:

  * ``propose_template_edit`` — replace a DS Template draft's HTML content
  * ``propose_mapping_field`` — bind one placeholder to one source field
  * ``propose_cell_edit``     — write one cell / bounded A1 range in a draft

Injection attempts (script tags, inline handlers, ``javascript:`` URIs,
control characters) and unknown keys are rejected outright. This module is
pure (no frappe import) so it can be unit-tested without a bench.
"""

import hashlib
import json
import re

_ALLOWED_ACTIONS = ("propose_template_edit", "propose_mapping_field", "propose_cell_edit")

_ACTION_KEYS = {
    "propose_template_edit": ("before", "after", "description"),
    "propose_mapping_field": (
        "placeholder",
        "source_field",
        "format",
        "default_value",
        "before",
        "after",
        "description",
    ),
    "propose_cell_edit": ("cell", "before", "after", "description"),
}

MAX_PROPOSALS = 20
MAX_TEXT_LEN = 20_000  # before/after template content
MAX_DESC_LEN = 500
MAX_CELL_VALUE_LEN = 1000  # written value of a cell edit
MAX_PLACEHOLDER_LEN = 64
MAX_FIELDNAME_LEN = 140
MAX_FORMAT_LEN = 40
MAX_RANGE_SPAN = 10_000  # cells covered by one A1 range

_CELL = r"[A-Z]{1,3}[1-9][0-9]{0,6}"
_CELL_RE = re.compile(rf"^{_CELL}$")
_RANGE_RE = re.compile(rf"^{_CELL}(:{_CELL})?$")
_PLACEHOLDER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9 _-]{0,63}$")
_FIELDNAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,139}$")
_INJECTION_RE = re.compile(r"<\s*script|javascript:|on[a-z]+\s*=|data:text/html", re.IGNORECASE)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_proposals(raw) -> list:
    """Return the subset of `raw` that is well-formed and safe; drop the rest."""
    if not isinstance(raw, list):
        return []
    out = []
    for p in raw[:MAX_PROPOSALS]:
        cleaned = _clean_one(p)
        if cleaned is not None:
            out.append(cleaned)
    return out


def _clean_one(p) -> dict | None:
    if not isinstance(p, dict):
        return None
    action = p.get("action")
    if action not in _ALLOWED_ACTIONS:
        return None
    allowed = {"action", *_ACTION_KEYS[action]}
    # Unknown / dangerous keys (anything not in the contract) reject the whole
    # proposal rather than being silently stripped — a model that emits keys we
    # did not ask for is off-script, and we do not guess its intent.
    if set(p) - allowed:
        return None

    cleaned = {"action": action}
    for key in _ACTION_KEYS[action]:
        value = p.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            return None
        if _CONTROL_RE.search(value):
            return None
        cleaned[key] = value

    if not _validate_strings(cleaned):
        return None
    if action == "propose_cell_edit":
        cleaned["cell"] = cleaned["cell"].strip().upper()
    return cleaned


def _validate_strings(p: dict) -> bool:
    description = p.get("description")
    if description is not None and (not description.strip() or len(description) > MAX_DESC_LEN):
        return False

    before, after = p.get("before"), p.get("after")
    if p["action"] == "propose_template_edit":
        for text in (before, after):
            if text is not None and len(text) > MAX_TEXT_LEN:
                return False
            if text is not None and _INJECTION_RE.search(text):
                return False
        if after is not None and not after.strip():
            return False

    elif p["action"] == "propose_mapping_field":
        placeholder = p.get("placeholder")
        if placeholder is not None and (
            not _PLACEHOLDER_RE.match(placeholder) or len(placeholder) > MAX_PLACEHOLDER_LEN
        ):
            return False
        source_field = p.get("source_field")
        if source_field is not None and (
            not _FIELDNAME_RE.match(source_field) or len(source_field) > MAX_FIELDNAME_LEN
        ):
            return False
        fmt = p.get("format")
        if fmt is not None and fmt != "" and (not _FIELDNAME_RE.match(fmt) or len(fmt) > MAX_FORMAT_LEN):
            return False
        default = p.get("default_value")
        if default is not None and len(default) > MAX_CELL_VALUE_LEN:
            return False
        for text in (before, after):
            if text is not None and len(text) > MAX_CELL_VALUE_LEN:
                return False

    else:  # propose_cell_edit
        cell = p.get("cell")
        if cell is None or not _range_ok(cell):
            return False
        if after is None or not after.strip() or len(after) > MAX_CELL_VALUE_LEN:
            return False
        if before is not None and len(before) > MAX_CELL_VALUE_LEN:
            return False
    return True


def _range_ok(cell: str) -> bool:
    """Single A1 cell or bounded A1:Z9 range (both ends ordered, span capped)."""
    cell = cell.strip().upper()
    if not _RANGE_RE.match(cell):
        return False
    if ":" not in cell:
        return True
    r1, c1 = _parse_cell(cell.split(":")[0])
    r2, c2 = _parse_cell(cell.split(":")[1])
    if (r1, c1) > (r2, c2):
        return False
    return (abs(r2 - r1) + 1) * (abs(c2 - c1) + 1) <= MAX_RANGE_SPAN


def _parse_cell(a1: str) -> tuple[int, int]:
    m = re.match(r"^([A-Z]{1,3})([0-9]+)$", a1)
    if not m:  # only reachable with strings already matched by _RANGE_RE
        return (0, 0)
    col = 0
    for ch in m.group(1):
        col = col * 26 + (ord(ch) - 64)
    return int(m.group(2)), col


def apply_cell_proposals(workbook: dict, sheet_id: str, proposals: list[dict]) -> dict:
    """Return a copy of a workbook with validated cell proposals applied.

    Coordinates are checked against the selected sheet's declared dimensions;
    this pure helper is also covered without a running Frappe bench.
    """
    if not isinstance(workbook, dict) or not isinstance(workbook.get("sheets"), dict):
        raise ValueError("Invalid workbook structure")
    sheet = workbook["sheets"].get(sheet_id)
    if not isinstance(sheet, dict):
        raise ValueError("The selected worksheet no longer exists")
    row_count = int(sheet.get("rowCount") or 0)
    column_count = int(sheet.get("columnCount") or 0)

    for proposal in clean_proposals(proposals):
        if proposal.get("action") != "propose_cell_edit":
            raise ValueError("Only cell edit proposals can be applied to a workbook")
        start, *end = proposal["cell"].split(":")
        start_row, start_col = _parse_cell(start)
        end_row, end_col = _parse_cell(end[0]) if end else (start_row, start_col)
        if end_row > row_count or end_col > column_count:
            raise ValueError("The proposed cell is outside the worksheet bounds")
        for row in range(start_row, end_row + 1):
            for col in range(start_col, end_col + 1):
                cell = (
                    sheet.setdefault("cellData", {}).setdefault(str(row - 1), {}).setdefault(str(col - 1), {})
                )
                cell.pop("f", None)
                if proposal["after"].startswith("="):
                    cell["v"] = None
                    cell["f"] = proposal["after"]
                else:
                    cell["v"] = proposal["after"]
    return workbook


# ── canonical payload binding ────────────────────────────────────────────────


def canonical_json(obj) -> str:
    """Deterministic serialization used to bind a proposal payload to its digest."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest_payload(canonical: str) -> str:
    """SHA-256 hex digest of a canonical payload string."""
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
