# 002 — AI Document Studio V1: architecture and delivery contract

Status: proposed; implementation and security review required  
Date: 2026-11-16  
Owner: Suite (`carlchanchina/suite`)  
Baseline: PR #4 head `30c8a36dcb9f00c2cbe9c97602621c9fff72e03f`; Gate 0 NO-GO, not merged.

## Goals and boundaries

Deliver a real `/studio` quotation-document workflow inside the existing Suite SPA. Reuse DS Template/Data Mapping, Sheets, Writer, Drive, Frappe identity/permissions, and Print Format. Do not create another workspace, template system, file store, user system, model gateway, or collaboration service. Keep source ERPNext business documents read-only throughout draft creation and editing.

V1 outcome: an authorized user selects a published quotation template and permitted business source, creates an editable draft, reviews AI-proposed changes, explicitly confirms changes, generates supported outputs, stores them in existing Drive, and reopens them. Unsupported renderers must return an explicit unsupported/blocked result; never substitute a mock or claim browser print is server-side PDF generation.

## Architecture decisions

1. **Suite owns workflow and authorization.** Frappe request identity and server-side permission checks govern every list, detail, source field, preview, save, generation, output retrieval, and Drive publication. Do not trust client/model company, user, site, permissions, or approval flags.
2. **Editors remain separate native formats.** Existing Suite Sheets documents keep their current format/editor. Univer documents use an explicit editor/format discriminator and a versioned Univer workbook snapshot; do not write Univer data into the legacy Sheets schema or silently migrate existing documents. Writer persists through Writer's native document model (including collaboration state), not HTML alone.
3. **Drive remains the file store.** Generated binaries use existing Drive `File`/FileManager and permission rules. Workflow metadata may use a small `DS Generation` record and child provenance rows; it is not a second file store. Never overwrite source files.
4. **Draft and formal are distinct.** Draft cell/text overrides never mutate Quotation, Quotation Item, Item Price, or workflow state. Formal Print Format output requires a server-fetched, permission-checked, authorized source record and explicit current record revision/state; a generated draft or client flag is not approval.
5. **Provider-agnostic AI client, no large second gateway.** AI features must not be bound or hard-coded to Anthropic, Claude, or any single model vendor. Implement a lightweight, configurable, extensible `ai_client` adapter inside Suite: first-class support for the OpenAI-compatible Chat Completions API (configurable base URL, API key, model ID, timeout, and model parameters), covering OpenAI, DeepSeek, Qwen, Ollama, and OpenAI-compatible gateways (New API, Magpie, etc.) through configuration alone. Keep the existing Sheets Anthropic native integration as an optional provider adapter, not the only implementation. Admin-configurable default model with per-task model selection reserved. API keys live only in server-side secure config or a Frappe Password field — never returned to the frontend, written to Git, or logged. Document AI tools stay decoupled from the vendor: template generation, field mapping, Univer editing, Writer editing, and validation share one unified tool contract. Detect tool-call/structured-output support per model; models without tool calls get a controlled JSON fallback, and unsupported combinations return an explicit result rather than pretending to succeed. No new large gateway and no re-implementation of New API/Magpie. No browser API keys, arbitrary methods, generic CRUD, shell, autonomous approval, or direct source writes.
6. **Univer selection is conditional.** Official repository showed v1.5.2 as latest on 2026-11-16, following v1.5.0 on 2026-11-14. Pin exact compatible package versions only after build/POC. Official license docs say Web SDK client features run without a signed license with watermarks on affected output; Exchange has a free tier of 10 exports/month and collaboration has a free tier of 1 node/3 connections. XLSX import/export requires a conversion backend; do not treat it as a browser-only feature. Verify package-by-package licenses and written commercial terms for production before enabling paid/Pro features. Do not assume Yjs/Hocuspocus compatibility.

## Reusable code and gaps (baseline audit)

- `suite/document_studio/api.py`: template/mapping list, save, field discovery, and preview; current preview does not explicitly authorize linked template or individual fields.
- `suite/document_studio/rendering.py`: literal placeholder substitution; existing HTML preview is unescaped and unsafe to reuse unchanged.
- `suite/sheets/api.py`, `suite/sheets/versioning/save.py`, `suite/sheets/doctype/sheet/storage.py`: existing Sheets authorization, persistence and history; schema is Suite-specific.
- `suite/writer/api/docs.py`, Writer Document: create/read/save and versioning exist; template association does not server-render business data, and HTML alone is not complete collaborative state.
- `suite/drive/api/files.py`, `suite/drive/api/permissions.py`, `suite/drive/utils/files.py`: existing Drive storage and permission boundary. Internal `create_drive_file` bypasses permission checks and must only be called behind an authorized wrapper.
- `suite/drive/api/office_conversion.py`: records browser-side Office conversion; its status is not proof content imported. Stirling has PDF processing, not a general Writer/Quotation-to-PDF generation API.
- No Suite Print Format invocation or ERPNext Quotation generator was found in the audited snapshot. Verify the installed Frappe/ERPNext version and endpoint at implementation time.

## Data model

Retain `DS Template`, `DS Data Mapping`, and `DS Data Mapping Field`; extend only when the implementation requires explicit format, publication state, or immutable revision/hash. Templates and mappings used for generation must be readable by the requester, in the same approved scope, and version-pinned for each generation.

Add a minimal `DS Generation` workflow record (or equivalent immutable audit structure) with:

- `owner`, site/company scope derived server-side, state (`draft`, `ready`, `failed`), classification (`draft` or `formal_record_render`), idempotency key;
- source references (`doctype`, `name`, `modified`, `docstatus`/workflow state) and canonical allowed-field snapshot/hash;
- template and mapping references plus immutable revision/content hashes;
- editor type and native document reference/revision (`Writer` or `Univer`), with draft overrides kept separate from source snapshot;
- requested output types, warning/unresolved-field list, renderer/version, timestamps;
- output Drive File IDs, MIME types, content hashes, and permission/publication decision.

The metadata record is not itself an approval. Formal approval evidence must come from the formal ERPNext workflow and be rechecked server-side. Avoid storing unnecessary raw business data in AI logs or audit rows.

## Unified API contract (proposed; Frappe methods under `suite.document_studio.api`)

All IDs are opaque Frappe document names. All mutations are authenticated POSTs with CSRF protection. Every operation rechecks effective Frappe/Drive permissions and approved company scope on the server.

| Operation | Input | Result / effect |
|---|---|---|
| `list_catalog(kind?, cursor?)` | optional kind/filter | Permission-filtered published templates and the caller's files/generations; bounded summaries only. |
| `describe_source(doctype)` | allowlisted source DocType | Fields actually readable by the caller; exclude sensitive/hidden fields and child tables unless the adapter explicitly supports them. |
| `prepare_generation(template, source_refs[], expected_modified[])` | template + authorized Customer/Quotation refs | Validates source permissions, allowed fields, template/mapping revisions and scope; returns canonical preview data, unresolved tokens and warnings; no writes to source. |
| `create_draft(template, source_refs[], expected_modified[], editor_type, destination_folder, idempotency_key)` | source refs and destination | Creates a new DS Generation plus a native Writer/Sheet draft; returns generation/document IDs and initial revision. Never edits the source. |
| `save_draft(generation, expected_revision, patch)` | native document changes | Permission- and revision-checked save to existing Writer/Sheets native persistence. Do not accept arbitrary DocType or server method names. |
| `preview_generation(generation, expected_revision)` | generation and revision | Deterministic preview and validation warnings; no publication. |
| `generate_output(generation, expected_revision, output_types[], destination_folder)` | requested supported renderers | Rechecks source state/authorization and draft revision; creates new Drive outputs and provenance. Unsupported formats return explicit unsupported status. Formal rendering only from eligible source snapshot/state. |
| `get_generation(generation)` | ID | Permission-filtered status, provenance summary and outputs. |
| AI `propose_*` operations | bounded intent plus editor context | Return untrusted structured proposal, canonical before/after diff, warnings, digest and expiry; no persistence. |
| UI-only `confirm_proposal(proposal_id, digest, idempotency_key)` | authenticated user confirmation | Rechecks user/site/scope, digest, expiry, target revision and permissions; only then invokes the narrow save operation. Never callable by the model. |

Do not accept a client-supplied `approved=true`, identity, company scope, source values, provenance, Drive ACL, permission override, or formal status. Reject stale `expected_modified`/`expected_revision` rather than silently mixing revisions.

## AI proposal and safety contract

Available tools are narrow domain actions only: inspect an allowlisted DocType schema, propose a template draft, suggest mappings from authorized field descriptors, preview, propose Sheet/Writer draft edits, validate, and compare revisions. Tools are not generic CRUD. The model receives only approved schema and minimum necessary user-authorized context; prefer rendering business values server-side. Treat model output, template markup, and source values as untrusted. Escape substitutions and sanitize preview HTML before rendering. Enforce output size, time/tool budgets, rate limits, redacted audit logs, and idempotency.

Proposal payloads are canonicalized server-side and bound to user, site, company scope, target/revision, digest, and expiry. Any edit invalidates the confirmation. Permission revocation or stale revision before confirmation denies the write. Source business records remain read-only.

## Delivery order and gates

1. **Foundation/security:** patch template and field authorization, output escaping/sanitization, mapping detail contract, and normal-user tests. Resolve Gate 0 separately; PR #4 remains unmerged until required checks/branch protection allow it.
2. **Contract and data model:** review this spec, then implement compatible API/DocType changes with migration tests and no production migration.
3. **Univer POC:** isolated worktree/branch; confirm current stable tag/package licenses; embed SDK in the existing Sheets SPA; create/edit/save/reopen a versioned native snapshot; test worker/build/lifecycle and permissions. XLSX and realtime collaboration are excluded until separate entitlement/protocol gates pass.
4. **Business generation:** isolated worktree/branch; Quotation/Customer/Quotation Item allowlist, field authorization, loop/format/render rules, provenance, editable Writer and Sheet drafts, then supported output adapters. Verify Print Format and installed ERPNext behavior rather than assuming an endpoint.
5. **AI proposals:** verify the existing Sheets Anthropic integration's key storage, tenancy, rate limiting, and request boundaries as one optional adapter. Implement the provider-agnostic client above, then add proposals/diffs/confirm flow with authorization and per-tenant controls. Acceptance must exercise at least one OpenAI-compatible provider end to end; a second provider is tested when one is reachable, proving vendor switching requires no business-code change.
6. **Unified UX and DEV acceptance:** workbench/catalog/workspace/history in `/studio`; real browser end-to-end on Carl DEV, non-admin access and tenant isolation, re-open Drive output, prove the ERPNext source is unchanged. No production release without explicit user approval.

## Required acceptance evidence

- Unit and Frappe tests for allowlist, source/template/field/Drive authorization, injection, stale revisions, idempotency, no source writes, proposal tamper/replay, and normal-user denial.
- Frontend tests/build; Univer browser edit/save/reopen evidence for the exact pinned version.
- Verified package license inventory, deployment requirements, converter fidelity report, and explicit unsupported-format messages.
- Real browser run against `http://suite-dev.lan:8000/studio`; record actual running source identity and ensure no fixture remains.
- CI status against the actual PR head; no merging or production deployment under an unresolved Gate 0 NO-GO.

## Official Univer references checked 2026-11-16

- Releases: https://github.com/dream-num/univer/releases (v1.5.2 shown as latest; v1.5.0 release notes published 2026-11-14)
- License and free-tier behavior: https://docs.univer.ai/server/license
- Sheets import/export and conversion-backend requirement: https://docs.univer.ai/guides/sheets/features/import-export
- Sheets feature scope and OSS markings: https://docs.univer.ai/overview/features/sheets
