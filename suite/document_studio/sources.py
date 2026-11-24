# Copyright (c) 2026, Suite contributors
# See license.txt

"""Read-only source adapters for the draft-generation pipeline.

Only the allowlisted quotation-source DocTypes may be snapshotted. The DEV
site may or may not have ERPNext installed, so doctype existence is verified
with `frappe.db.exists` at call time and surfaced as a clear
"source unavailable" error instead of failing at import time.

Every function here is read-only: source business documents are never
created, saved or deleted through this module.
"""

import json
from datetime import date, datetime
from hashlib import sha256
from typing import Any

import frappe
from frappe import _

from suite.document_studio.rendering import STANDARD_COLUMNS

# DocTypes a generation may read from. Extend only with review of the
# document-studio spec: everything not listed here is denied by default.
#
# Test Request is the Reli LIMS commission form ("委托单"). It is the source a
# lab contract or a commission sheet is generated from, and its fields are read
# exactly like a Quotation's: snapshot, permission and permlevel checks all
# apply unchanged.
ALLOWED_SOURCE_DOCTYPES = ("Customer", "Quotation", "Quotation Item", "Test Request")

# Parent -> child table relationships a mapping may traverse. Child rows are
# read only through their allowlisted parent, never as standalone documents,
# so a caller cannot enumerate another party's line items by name.
ALLOWED_CHILD_TABLES: dict[str, tuple[str, ...]] = {
    "Quotation": ("Quotation Item",),
    "Test Request": ("Test Request Item", "Test Request Sample"),
}

# A Link keeps its raw id under the field's own name: that is the value the
# source record stores, and it is what the snapshot digest covers. The human
# title a document should print ("低温试验" instead of "TPR-01541") goes under
# this suffix, so every renderer -- PDF table, DOCX table, inline join -- can
# prefer it without knowing what a Link is.
LINK_DISPLAY_SUFFIX = "__display"

# Ids resolved per query when turning Link values into titles. A commission
# form carries 20-40 line items; one query per row per Link field would mean
# hundreds of round trips for a single preview.
LINK_LOOKUP_CHUNK = 500

# Fieldtypes that carry no readable value of their own. Child tables are
# excluded because the snapshot covers scalar fields of the parent record.
NON_VALUE_FIELDTYPES = frozenset(
    {
        "Button",
        "Column Break",
        "Fold",
        "Heading",
        "HTML",
        "Section Break",
        "Tab Break",
        "Tab",
        "Table",
        "Table MultiSelect",
    }
)


class SourceUnavailableError(frappe.ValidationError):
    """The allowlisted source DocType or record does not exist on this site."""


class StaleSourceRecordError(frappe.ValidationError):
    """The source record changed since the caller last saw it."""


def ensure_allowlisted(doctype: str) -> None:
    """Reject doctypes outside the source allowlist."""
    if doctype not in ALLOWED_SOURCE_DOCTYPES:
        frappe.throw(
            _("Source doctype {0} is not in the allowlist: {1}").format(
                doctype, ", ".join(ALLOWED_SOURCE_DOCTYPES)
            ),
            frappe.PermissionError,
        )


def ensure_doctype_exists(doctype: str) -> None:
    """Fail with a clear error when the site does not have the source DocType.

    ERPNext may simply not be installed; that is an environment condition,
    not a permission or validation failure.
    """
    if not frappe.db.exists("DocType", doctype):
        frappe.throw(
            _("Source doctype {0} is unavailable on this site (is ERPNext installed?)").format(doctype),
            SourceUnavailableError,
        )


def source_doctype_options() -> list[dict]:
    """Source DocTypes an editor may pick, with site availability.

    Child tables are omitted on purpose: a quotation line or a commission item
    is read through its parent, never chosen as a standalone source.
    """
    child_doctypes = {child for kids in ALLOWED_CHILD_TABLES.values() for child in kids}
    return [
        {"doctype": doctype, "available": bool(frappe.db.exists("DocType", doctype))}
        for doctype in ALLOWED_SOURCE_DOCTYPES
        if doctype not in child_doctypes
    ]


def get_source_fields(doctype: str) -> list[dict]:
    """Field descriptors of `doctype` the current user can actually read.

    Returns meta fields minus hidden fields, minus non-value layout/table
    fieldtypes, minus fields at permlevels the user has no read access to.
    Standard document columns (name, creation, modified, ...) are readable
    too but are not meta fielddefs; the snapshot includes them regardless.
    """
    ensure_allowlisted(doctype)
    ensure_doctype_exists(doctype)
    if not frappe.has_permission(doctype, "read"):
        frappe.throw(_("No permission to read {0}").format(doctype), frappe.PermissionError)

    readable_levels = _readable_permlevels(doctype)
    return [
        {
            "fieldname": df.fieldname,
            "label": df.label or df.fieldname,
            "fieldtype": df.fieldtype,
            "permlevel": df.permlevel or 0,
        }
        for df in frappe.get_meta(doctype).fields
        if df.fieldname
        and df.fieldtype not in NON_VALUE_FIELDTYPES
        and not df.hidden
        and (readable_levels is None or (df.permlevel or 0) in readable_levels)
    ]


def build_snapshot(doctype: str, name: str, expected_modified: str) -> dict[str, Any]:
    """Return a canonical fieldname -> value snapshot of one source record.

    Verifies, in order: the doctype is allowlisted and available, the record
    exists, the caller has read permission on the record, and the record has
    not changed since the caller saw it (`expected_modified`). Raises
    `StaleSourceRecordError` on a revision mismatch so callers can reject
    stale requests instead of silently mixing revisions.
    """
    ensure_allowlisted(doctype)
    ensure_doctype_exists(doctype)
    if not frappe.db.exists(doctype, name):
        frappe.throw(_("Record {0} of {1} does not exist").format(name, doctype), SourceUnavailableError)

    doc = frappe.get_doc(doctype, name)
    if not doc.has_permission("read"):
        frappe.throw(
            _("No permission to read {0} {1}").format(doctype, name),
            frappe.PermissionError,
        )

    if str(doc.modified) != str(expected_modified):
        frappe.throw(
            _("Record {0} of {1} changed since it was loaded (modified {2}, expected {3})").format(
                name, doctype, doc.modified, expected_modified
            ),
            StaleSourceRecordError,
        )

    snapshot: dict[str, Any] = {column: _canonical_value(doc.get(column)) for column in STANDARD_COLUMNS}
    link_fields: list[tuple[str, Any, Any]] = []
    for df in frappe.get_meta(doctype).fields:
        if not df.fieldname or df.fieldtype in NON_VALUE_FIELDTYPES or df.hidden:
            continue
        if not _doc_can_read_field(doc, df):
            continue
        snapshot[df.fieldname] = _canonical_value(doc.get(df.fieldname))
        if df.fieldtype == "Link":
            link_fields.append((df.fieldname, df, snapshot[df.fieldname]))

    _apply_link_titles(snapshot, _resolve_link_titles(link_fields))
    return snapshot


def snapshot_digest(snapshot: dict[str, Any]) -> str:
    """Stable sha256 of the canonical snapshot (key order independent).

    Resolved Link titles are excluded: they are a presentation convenience
    derived from *other* records, so renaming a test object must not change
    the digest of a commission form that never itself changed. The digest
    keeps covering exactly what the source record stores.
    """
    canonical = json.dumps(
        {key: value for key, value in snapshot.items() if not key.endswith(LINK_DISPLAY_SUFFIX)},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def _is_current_user_administrator() -> bool:
    return getattr(getattr(frappe, "session", None), "user", None) == "Administrator"


def _readable_permlevels(doctype: str) -> set[int] | None:
    """Permlevels at which the current user has doctype-level read access.

    `None` means "every permlevel". `frappe.has_permission` has no permlevel
    parameter in frappe 16/17, so this mirrors frappe's own
    `Document.get_permlevel_access("read")` over the same DocPerm rows.
    Permlevel 0 is always included: doctype-level read access was already
    verified with `frappe.has_permission` before this is consulted.
    """
    if _is_current_user_administrator():
        return None
    roles = set(frappe.get_roles())
    levels = {
        int(perm.permlevel or 0)
        for perm in frappe.get_meta(doctype).permissions or []
        if perm.role in roles and perm.get("read")
    }
    levels.add(0)
    return levels


def _doc_can_read_field(doc: Any, df: Any) -> bool:
    """Whether the current user may read one field of a loaded record."""
    if not (df.permlevel or 0):
        return True
    if _is_current_user_administrator():
        return True
    return bool(doc.has_permlevel_access_to(df.fieldname, df, "read"))


def _canonical_value(value: Any) -> Any:
    """Serialize a source value into the JSON-serializable canonical form."""
    if value is None:
        return ""
    if isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value)


def _link_title_field(doctype: str | None) -> str | None:
    """Title field a Link shows instead of the raw id, or None when it shows the id.

    Mirrors Frappe's own display rule: a doctype only substitutes a title when
    it opts in with ``show_title_field_in_link``. That opt-in is exactly the
    line we want to respect -- a test object prints "发动机缸体" while a source
    quotation still prints "SAL-QTN-2026-00058", because Quotation does not
    opt in and a document number is the right thing to show for it.
    """
    if not doctype:
        return None
    try:
        meta = frappe.get_meta(doctype)
    except Exception:
        # A Link can point at a doctype this site does not have (optional
        # integrations, dynamic links). Printing the stored id beats failing
        # the whole snapshot over a decoration.
        return None
    if not getattr(meta, "show_title_field_in_link", 0):
        return None
    return getattr(meta, "title_field", None) or None


def _resolve_link_titles(items: list[tuple[str, Any, Any]]) -> dict[tuple[str, str], str]:
    """Resolve ``(fieldname, df, value)`` Link values to their display titles.

    Titles are looked up in batched queries grouped by target doctype, never
    one query per row: a commission form has 20-40 line items and would
    otherwise issue hundreds of round trips per preview.

    Lookups run with the caller's own permissions (``frappe.get_all`` without
    ``ignore_permissions``), so a record the user cannot read stays unlabeled
    and falls back to its id -- the document never reveals a title the user
    could not have opened.

    Returns ``{(fieldname, str(value)): title}``. Anything unresolvable is
    absent, and callers keep the raw id.
    """
    grouped: dict[tuple[str, str], set[str]] = {}
    keyed: list[tuple[str, str, str, str]] = []
    for fieldname, df, value in items:
        if value in (None, ""):
            continue
        title_field = _link_title_field(getattr(df, "options", None))
        if not title_field:
            continue
        raw = str(value)
        grouped.setdefault((df.options, title_field), set()).add(raw)
        keyed.append((fieldname, raw, df.options, title_field))

    titles: dict[tuple[str, str], str] = {}
    for (doctype, title_field), ids in grouped.items():
        ordered = sorted(ids)
        for start in range(0, len(ordered), LINK_LOOKUP_CHUNK):
            chunk = ordered[start : start + LINK_LOOKUP_CHUNK]
            try:
                rows = frappe.get_all(
                    doctype,
                    filters={"name": ("in", chunk)},
                    fields=["name", title_field],
                    limit_page_length=len(chunk),
                )
            except Exception:
                # A broken or unreadable target table must not take the
                # document down; those ids simply stay as ids.
                continue
            for row in rows or []:
                label = row.get(title_field)
                if label not in (None, ""):
                    titles[(doctype, str(row.get("name")))] = str(label)

    resolved: dict[tuple[str, str], str] = {}
    for fieldname, raw, doctype, _title_field in keyed:
        label = titles.get((doctype, raw))
        if label:
            resolved[(fieldname, raw)] = label
    return resolved


def link_title(doctype: str | None, value: Any) -> str | None:
    """Human title for a single Link value, or None when the id is right.

    Used by the mapping preview, which reads the document directly instead of
    building a snapshot. The batched resolver below is the snapshot path; both
    ask ``_link_title_field`` the same question so they can never disagree.
    """
    title_field = _link_title_field(doctype)
    if not title_field or value in (None, ""):
        return None
    try:
        label = frappe.db.get_value(doctype, str(value), title_field)
    except Exception:
        return None
    return str(label) if label not in (None, "") else None


def _apply_link_titles(snapshot: dict[str, Any], resolved: dict[tuple[str, str], str]) -> None:
    """Write resolved titles next to the ids they belong to."""
    for (fieldname, raw), label in resolved.items():
        if snapshot.get(fieldname) != raw:
            continue
        if label != raw:
            snapshot[fieldname + LINK_DISPLAY_SUFFIX] = label


def list_source_records(doctype: str, search: str | None = None, customer: str | None = None) -> list[dict]:
    """List a bounded set of readable allowlisted source records for Studio."""
    ensure_allowlisted(doctype)
    ensure_doctype_exists(doctype)
    if not frappe.has_permission(doctype, "read"):
        frappe.throw(_("No permission to read {0}").format(doctype), frappe.PermissionError)
    candidates = ()
    if doctype == "Customer":
        candidates = ("name", "customer_name", "customer_group", "territory")
    elif doctype == "Quotation":
        candidates = ("name", "party_name", "transaction_date", "grand_total", "docstatus", "modified")
    elif doctype == "Test Request":
        # `title` is the commission's own name ("委托名称") and is what an
        # operator actually searches for, so it is shown next to the record id.
        candidates = (
            "name",
            "title",
            "customer",
            "request_date",
            "delivery_date",
            "business_stage",
            "quotation",
            "modified",
        )
    else:
        frappe.throw(
            _("{0} records are read through their parent document").format(doctype),
            frappe.ValidationError,
        )

    readable = {field["fieldname"] for field in get_source_fields(doctype)}
    fields = [field for field in candidates if field in ("name", "modified") or field in readable]
    filters = []
    if customer and doctype in ("Quotation", "Test Request"):
        customer_doc = frappe.get_doc("Customer", customer)
        if not customer_doc.has_permission("read"):
            frappe.throw(_("No permission to read Customer {0}").format(customer), frappe.PermissionError)
        if doctype == "Quotation":
            filters.extend(
                [
                    ["Quotation", "quotation_to", "=", "Customer"],
                    ["Quotation", "party_name", "=", customer],
                ]
            )
        else:
            filters.append(["Test Request", "customer", "=", customer])
    query = (search or "").strip()
    or_filters = []
    if query:
        if len(query) > 100:
            frappe.throw(_("Search text is too long"), frappe.ValidationError)
        pattern = f"%{query}%"
        if doctype == "Test Request":
            or_filters = [
                [doctype, "name", "like", pattern],
                [doctype, "title", "like", pattern],
                [doctype, "customer", "like", pattern],
            ]
        else:
            filters.append([doctype, "name", "like", pattern])
    return frappe.get_list(
        doctype,
        fields=fields,
        filters=filters,
        or_filters=or_filters or None,
        order_by="modified desc" if "modified" in fields else "name asc",
        limit_page_length=50,
    )


def get_quotation_workbook_data(name: str, expected_modified: str) -> dict[str, Any]:
    """Return permission-checked Quotation header and safe line-item values.

    This is a read-only adapter for the Studio quotation workbook. Child
    values are limited to visible scalar fields; the parent Quotation
    permission and stale revision are verified before any data is returned.
    """
    ensure_doctype_exists("Quotation Item")
    snapshot = build_snapshot("Quotation", name, expected_modified)
    doc = frappe.get_doc("Quotation", name)
    if str(doc.modified) != str(expected_modified):
        frappe.throw(
            _("Quotation {0} changed while its workbook data was being loaded").format(name),
            StaleSourceRecordError,
        )
    items = doc.get("items") or []
    if len(items) > 100:
        frappe.throw(
            _("Quotation {0} has more than 100 rows and cannot be loaded into this workbook").format(name),
            frappe.ValidationError,
        )
    item_fields = ("item_code", "item_name", "description", "qty", "rate", "amount")
    meta = frappe.get_meta("Quotation Item")
    defs = {df.fieldname: df for df in meta.fields if df.fieldname}
    rows = []
    for item in items:
        values = {}
        for field in item_fields:
            df = defs.get(field)
            if not df or df.hidden or (df.permlevel or 0):
                continue
            values[field] = _canonical_value(item.get(field))
        rows.append(values)
    return {
        "doctype": "Quotation",
        "name": name,
        "modified": str(doc.modified),
        "customer": snapshot.get("party_name", ""),
        "transaction_date": snapshot.get("transaction_date", ""),
        "grand_total": snapshot.get("grand_total", ""),
        "items": rows,
    }


# ── Child table support (P2) ─────────────────────────────────────────────────
#
# Child rows are never addressable on their own. The caller passes an
# allowlisted parent doctype + parent name; the parent's read permission is
# verified, then its child table is read through the loaded document. Field
# descriptors use the same hidden/permlevel filtering as the parent adapter,
# so `describe_source` and generation rendering agree on what is readable.

MAX_CHILD_ROWS = 100


def get_child_table_fields(parent_doctype: str, child_table: str) -> list[dict]:
    """Readable scalar fields of `child_table` reached through `parent_doctype`.

    Rejects relationships outside ALLOWED_CHILD_TABLES. Field enumeration uses
    the same visible/permlevel rules as get_source_fields.
    """
    allowed = ALLOWED_CHILD_TABLES.get(parent_doctype, ())
    if child_table not in allowed:
        frappe.throw(
            _("Child table {0} is not reachable from {1}").format(child_table, parent_doctype),
            frappe.PermissionError,
        )
    ensure_doctype_exists(child_table)
    if not frappe.has_permission(parent_doctype, "read"):
        frappe.throw(_("No permission to read {0}").format(parent_doctype), frappe.PermissionError)
    readable_levels = _readable_permlevels(child_table)
    return [
        {
            "fieldname": df.fieldname,
            "label": df.label or df.fieldname,
            "fieldtype": df.fieldtype,
            "permlevel": df.permlevel or 0,
        }
        for df in frappe.get_meta(child_table).fields
        if df.fieldname
        and df.fieldtype not in NON_VALUE_FIELDTYPES
        and not df.hidden
        and (readable_levels is None or (df.permlevel or 0) in readable_levels)
    ]


def build_child_snapshot(parent_doctype: str, parent_name: str, child_table: str, expected_modified: str) -> list[dict]:
    """Return permission-checked, canonical rows of a child table of a parent.

    Verifies the parent relationship is allowlisted, the parent record exists
    and is readable, and its revision matches `expected_modified` (stale
    requests are rejected). Caps row count and fields to bounded, safe values.
    """
    allowed = ALLOWED_CHILD_TABLES.get(parent_doctype, ())
    if child_table not in allowed:
        frappe.throw(
            _("Child table {0} is not reachable from {1}").format(child_table, parent_doctype),
            frappe.PermissionError,
        )
    ensure_doctype_exists(parent_doctype)
    if not frappe.db.exists(parent_doctype, parent_name):
        frappe.throw(
            _("Record {0} of {1} does not exist").format(parent_name, parent_doctype),
            SourceUnavailableError,
        )

    parent = frappe.get_doc(parent_doctype, parent_name)
    if not parent.has_permission("read"):
        frappe.throw(
            _("No permission to read {0} {1}").format(parent_doctype, parent_name),
            frappe.PermissionError,
        )
    if str(parent.modified) != str(expected_modified):
        frappe.throw(
            _("Record {0} of {1} changed since it was loaded").format(parent_name, parent_doctype),
            StaleSourceRecordError,
        )

    # Child rows live on the parent under a *fieldname* (e.g. "items"), which
    # is not necessarily the doctype name ("Quotation Item"). Resolve it from
    # the parent meta; deny if the relationship is declared but no table field
    # actually points at it.
    table_fields = [
        df.fieldname
        for df in frappe.get_meta(parent_doctype).fields
        if df.fieldtype == "Table" and df.options == child_table
    ]
    if not table_fields:
        frappe.throw(
            _("Parent {0} has no table field for {1}").format(parent_doctype, child_table),
            frappe.ValidationError,
        )
    rows = parent.get(table_fields[0]) or []
    if len(rows) > MAX_CHILD_ROWS:
        frappe.throw(
            _("{0} has more than {1} rows and cannot be loaded").format(child_table, MAX_CHILD_ROWS),
            frappe.ValidationError,
        )

    descriptors = {d["fieldname"]: d for d in get_child_table_fields(parent_doctype, child_table)}
    # Full field definitions, not just descriptors: a Link row must print the
    # object's name ("发动机缸体") rather than its id ("TOBJ-0007"), and only
    # the definition knows what the Link points at.
    field_defs = {
        df.fieldname: df
        for df in frappe.get_meta(child_table).fields
        if df.fieldname in descriptors
    }
    # Keep permlevel filtering consistent with get_child_table_fields: a field
    # above the caller's permlevel never reaches the snapshot.
    readable_levels = _readable_permlevels(child_table)
    result = []
    link_items: list[tuple[str, Any, Any]] = []
    for row in rows:
        values = {}
        for fieldname, desc in descriptors.items():
            if desc.get("permlevel") and readable_levels is not None and desc["permlevel"] not in readable_levels:
                continue
            values[fieldname] = _canonical_value(row.get(fieldname))
            definition = field_defs.get(fieldname)
            if definition is not None and definition.fieldtype == "Link":
                link_items.append((fieldname, definition, values[fieldname]))
        result.append(values)

    if link_items:
        resolved = _resolve_link_titles(link_items)
        for values in result:
            _apply_link_titles(values, resolved)
    return result
