# 001 — Template Center (模板中心)

Status: accepted
Date: 2026-11-15
Scope: Suite backend module `document_studio` + frontend app `studio`.

## Context

Document Studio is a planned module inside Suite. Suite already has Writer (TipTap/Yjs) with a
simple `Writer Template` doctype. Template Center adds document templates as first-class,
mapping-ready objects, without touching Writer or Drive internals.

This spec deliberately stays minimal and reversible:

- New module + new DocTypes + new frontend app only. No changes to Writer, Drive, Sheets,
  realtime, or any existing engine.
- No Univer / commercial packages.
- Deleting the module + frontend app dir + registry entry reverts everything.

## Data model

### DocType `DS Template` (module Document Studio)

| field        | type         | notes                                        |
|--------------|--------------|----------------------------------------------|
| title        | Data, reqd   | in list view                                 |
| description  | Small Text   |                                              |
| category     | Data         | in list view                                 |
| content      | HTML Editor, reqd | document body; supports `{{ token }}`   |
| placeholders | JSON         | extracted on validate, sorted unique         |
| is_active    | Check        | in list view, default 1                      |

- autoname: hash; permissions mirror `Writer Template`: System Manager (full) and Suite User
  (read/create/write/delete/report/share).
- On validate: extract placeholders from `content` with `{{ token }}` syntax
  (regex `\{\{\s*([^{}]+?)\s*\}\}`) and store them sorted/unique in `placeholders`.

### DocType `DS Data Mapping` (module Document Studio)

| field       | type            | notes                                    |
|-------------|-----------------|------------------------------------------|
| title       | Data, reqd      | in list view                             |
| template    | Link DS Template, reqd | in list view                      |
| data_source | Link DocType, reqd | Frappe DocType the data comes from    |
| fields      | Table DS Data Mapping Field |                              |

### Child DocType `DS Data Mapping Field`

| field         | type         | notes                                      |
|---------------|--------------|--------------------------------------------|
| placeholder   | Data, reqd   | token name as in the template              |
| source_field  | Data, reqd   | fieldname of `data_source`                 |
| format        | Select       | text / date / datetime / number            |
| default_value | Data         | used when the source value is empty        |

- Permissions mirror `DS Template`.

## Whitelisted API (`suite/document_studio/api.py`)

- `extract_placeholders(content) -> [str]`
- `list_templates() -> [dict]` (active templates the user can read)
- `list_mappings(template: str | None = None) -> [dict]`
- `get_source_fields(doctype: str) -> [{fieldname, label, fieldtype}]` — only DocTypes the
  current user has `read` permission on.
- `preview_mapping(mapping: str, record: str) -> {title, html, unresolved: [str]}`
  - Resolves each mapping field against the record via `frappe.get_doc`.
  - Permission: user must have `read` on both the mapping/doc and the source record
    (`doc.has_permission("read")`); deny otherwise.
  - Formatting: `date` → `%Y-%m-%d`, `datetime` → `%Y-%m-%d %H:%M`, `number` → `str(value)`,
    `text` (default) → `str(value)`. Empty source value → `default_value`; still empty →
    leave the token and add it to `unresolved`.
  - Unknown placeholders in the template (no mapping row) are left intact and reported in
    `unresolved`.

## Non-goals (this PR)

- Generating Writer Documents from rendered output (needs the Drive folder/create flow) —
  follow-up spec.
- DOCX/PDF export — later via the existing office/Stirling pipeline.
- Versioning, approval flow, sharing beyond role permissions.

## Acceptance

1. Frappe tests pass on a clean Suite site for the new module
   (`bench --site <site> run-tests --module suite.document_studio...`), including a
   permission-denial case as a non-Administrator user.
2. Frontend app `studio` registered in `frontend/src/apps/registry.ts`, reachable at
   `/studio`, with template center and mapping editor pages; `yarn test` passes.
