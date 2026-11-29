# Copyright (c) 2026, Suite contributors
# See license.txt

"""P3: grounded AI test-outline drafting.

The AI only proposes procedure steps and descriptions. It never writes
results, conclusions or measured values: any numeric-with-unit token that is
not present in the authorized Frappe snapshot is rejected before a draft can
be confirmed. Confirmation requires explicit human approval and persists a
Drive PDF plus a DS Generation provenance row; no new DocType is introduced.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import timedelta

import frappe
from frappe import _

from suite.document_studio import ai_client, sources
from suite.document_studio.rendering import render_content

MAX_STEPS = 12
MAX_TITLE = 120
MAX_DESCRIPTION = 800
MAX_EVIDENCE = 200
MAX_INTENT = 1000
MAX_TEMPLATE_EXCERPT = 3000
PROPOSAL_TTL_SECONDS = 1800
OUTLINE_SOURCE_DOCTYPES = ("Quotation", "Test Request")

_NUMBER_UNIT_RE = re.compile(
    r"(?<![\d.])\d+(?:\.\d+)?\s*(?:℃|°C|%)|(?<![\d.])\d+(?:\.\d+)?\s+(?:V|A|Hz|MPa|N|dB|h|min|s|G|g|rpm)\b",
    re.IGNORECASE,
)
_RESULT_CLAIM_RE = re.compile(r"(实测结果|测得结果|检测结果为|结论为|判定结果为|合格结论|不合格结论)")
_PLACEHOLDER_RE = re.compile(r"^(?:\.{2,}|…+|示例|样例|todo|n/?a|无|[-—]+)$", re.IGNORECASE)
_PLACEHOLDER_TOKEN_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")

_SYSTEM = (
    "You draft a TEST OUTLINE for an ISO/IEC 17025 laboratory. "
    "Return one JSON object only: {\"steps\":[{\"title\":...,\"description\":...,\"evidence\":...}]}. "
    "Write in Chinese. Use only the authorized_fields supplied by the user. "
    "Propose 4-8 procedure steps and descriptions. NEVER invent measured results, "
    "pass/fail conclusions, standards, sample IDs, or numeric values with units. "
    "A numeric value with a unit is allowed only if the exact token appears in authorized_fields. "
    "If the authorized context is insufficient, return an empty steps list."
)


def _canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_token(value: str) -> str:
    return re.sub(r"\s+", "", value).lower().replace("℃", "°c")


def _allowed_tokens(values: dict[str, object]) -> set[str]:
    tokens: set[str] = set()
    for value in values.values():
        tokens.update(_normalize_token(match) for match in _NUMBER_UNIT_RE.findall(str(value)))
    return tokens


def validate_steps(steps: object, allowed_values: dict[str, object]) -> tuple[list[dict], list[str]]:
    """Return only safe AI suggestions; never silently keep fabricated data."""
    warnings: list[str] = []
    if not isinstance(steps, list):
        return [], ["Model reply did not contain a steps list."]
    allowed = _allowed_tokens(allowed_values)
    clean: list[dict] = []
    for index, raw in enumerate(steps, start=1):
        if not isinstance(raw, dict):
            warnings.append(f"Step {index} is not an object; dropped.")
            continue
        title = str(raw.get("title") or "").strip()
        description = str(raw.get("description") or "").strip()
        evidence = str(raw.get("evidence") or "").strip()
        if not title or not description:
            warnings.append(f"Step {index} is missing title or description; dropped.")
            continue
        if len(title) > MAX_TITLE or len(description) > MAX_DESCRIPTION:
            warnings.append(f"Step {index} is too long; dropped.")
            continue
        if _PLACEHOLDER_RE.match(title) or _PLACEHOLDER_RE.match(description):
            warnings.append(f"Step {index} is a placeholder; dropped.")
            continue
        text = f"{title} {description} {evidence}"
        if _RESULT_CLAIM_RE.search(text):
            warnings.append(f"Step {index} stated a result/conclusion; dropped.")
            continue
        bad = [
            token
            for token in _NUMBER_UNIT_RE.findall(text)
            if _normalize_token(token) not in allowed
        ]
        if bad:
            warnings.append(f"Step {index} used unauthorised numeric values ({', '.join(bad)}); dropped.")
            continue
        clean.append(
            {
                "title": title,
                "description": description,
                "evidence": evidence[:MAX_EVIDENCE],
                "origin": "ai-suggestion",
                "status": "draft",
            }
        )
        if len(clean) >= MAX_STEPS:
            break
    return clean, warnings


def _deterministic_steps(context: dict) -> list[dict]:
    """Conservative, data-free outline skeleton used when the model cannot help.

    It only names the procedural stages of an environmental test. It never
    states measured values, standard clause numbers or pass/fail verdicts, so a
    human reviewer can still produce a compliant outline with zero AI output.
    """
    skeleton = [
        (
            "确认委托信息与样品接收状态",
            "核对委托单中的样品名称、型号、数量与委托方要求，记录样品接收与外观状态，具体判据由检测人员确认。",
            "委托单授权字段",
        ),
        (
            "确认试验依据与试验条件",
            "由授权人员依据委托要求确认所采用的环境试验标准与试验条件，本大纲不预设任何具体参数。",
            "委托单授权字段",
        ),
        (
            "试验前初始检查",
            "对样品进行试验前外观与功能检查并留存记录，检查项目与判据待人工审核确认。",
            "人工审核确认",
        ),
        (
            "执行高低温试验并记录过程",
            "按确认后的试验条件执行试验，如实记录过程现象与原始记录，本步骤仅记录过程，不对结果作任何判定。",
            "原始记录",
        ),
        (
            "试验后检查与结果整理",
            "试验结束后进行外观与功能复检，结果由检测人员依据原始记录如实填写。",
            "原始记录",
        ),
        (
            "报告编制与审核签批",
            "由授权人员依据原始记录编制检测报告并履行审核签批流程。",
            "人工审核确认",
        ),
    ]
    return [
        {
            "title": title,
            "description": description,
            "evidence": evidence,
            "origin": "deterministic-skeleton",
            "status": "draft",
        }
        for title, description, evidence in skeleton
    ][:MAX_STEPS]


def _read_doc(doctype: str, name: str, permtype: str = "read"):
    doc = frappe.get_doc(doctype, name)
    if not frappe.has_permission(doctype, permtype, doc=doc):
        frappe.throw(_("No permission to {0} {1} {2}").format(permtype, doctype, name), frappe.PermissionError)
    return doc


def _template_version(template) -> dict:
    return {
        "name": template.name,
        "modified": str(template.modified),
        "hash": _digest(template.content or ""),
    }


def build_context(template_name, mapping_name, source_doctype, source_name, expected_modified, intent) -> dict:
    """Build a minimal, permission-checked context for the model."""
    if source_doctype not in OUTLINE_SOURCE_DOCTYPES:
        frappe.throw(_("AI outline requires a Quotation or Test Request"), frappe.PermissionError)
    intent = (intent or "").strip()
    if not intent or len(intent) > MAX_INTENT:
        frappe.throw(_("Please provide a shorter drafting instruction."), frappe.ValidationError)

    template = _read_doc("DS Template", template_name)
    if not template.is_active:
        frappe.throw(_("Template {0} is not active").format(template_name), frappe.ValidationError)
    mapping = _read_doc("DS Data Mapping", mapping_name)
    if mapping.template != template.name or mapping.data_source != source_doctype:
        frappe.throw(_("Mapping {0} does not match the template and source").format(mapping_name), frappe.ValidationError)

    expected_modified = str(expected_modified).replace("T", " ", 1)
    snapshot = sources.build_snapshot(source_doctype, source_name, expected_modified)
    values: dict[str, str] = {}
    authorized_fields = []
    for row in mapping.fields or []:
        fieldname = row.source_field
        if not fieldname or fieldname not in snapshot:
            continue
        value = str(snapshot.get(fieldname) or "")
        values[row.placeholder or fieldname] = value
        authorized_fields.append(
            {"placeholder": row.placeholder or fieldname, "fieldname": fieldname, "value": value}
        )
    if not authorized_fields:
        frappe.throw(_("The selected mapping exposes no readable source fields."), frappe.ValidationError)

    template_hash = _digest(template.content or "")
    mapping_hash = _digest(_canonical([{k: r.get(k) for k in ("placeholder", "source_field", "format")} for r in mapping.fields or []]))
    return {
        "intent": intent,
        "authorized_fields": authorized_fields,
        "template": {
            "name": template.name,
            "title": template.title or "",
            "placeholders": [row.get("placeholder") for row in authorized_fields],
            "content_excerpt": (template.content or "")[:MAX_TEMPLATE_EXCERPT],
        },
        "template_version": {**_template_version(template), "hash": template_hash},
        "mapping_version": {"name": mapping.name, "modified": str(mapping.modified), "hash": mapping_hash},
        "source": {
            "doctype": source_doctype,
            "name": source_name,
            "modified": expected_modified,
            "snapshot_hash": sources.snapshot_digest(snapshot),
        },
        "values": values,
    }


def _extract_steps(text: str) -> list:
    """Find the last usable JSON steps object (reasoning often echoes examples first)."""
    if not isinstance(text, str):
        return []
    found: list[list] = []
    decoder = json.JSONDecoder()
    for match in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL):
        try:
            parsed = json.loads(match.group(1))
        except ValueError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("steps"), list):
            found.append(parsed["steps"])
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            parsed, _end = decoder.raw_decode(text[index:])
        except ValueError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("steps"), list):
            found.append(parsed["steps"])
    return found[-1] if found else []


def _parse_steps(text: str) -> list:
    return _extract_steps(text)


def propose_outline(
    template, mapping, source_doctype, source_name, expected_modified, intent
) -> dict:
    context = build_context(
        template, mapping, source_doctype, source_name, expected_modified, intent
    )
    settings = ai_client.load_settings()
    steps: list[dict] = []
    warnings: list[str] = []
    ai_status = "degraded"
    ai_reason = None
    model_name = (settings.get("model") or "") or "deterministic-skeleton"
    provider_name = "deterministic-skeleton"

    if not settings.get("enabled") or not (settings.get("model") or "").strip():
        ai_reason = "AI is not configured on this site."
    else:
        try:
            timeout = int(settings.get("timeout") or 30)
            provider = ai_client.resolve_provider({**settings, "timeout": timeout})
            prompt = _canonical(
                {
                    "intent": context["intent"],
                    "authorized_fields": context["authorized_fields"],
                    "template": context["template"],
                }
            )
            ai_params = {**(settings.get("params") or {}), "max_tokens": 1024}
            result = provider.generate(_SYSTEM, prompt, tools=None, params=ai_params)
            provider_name = provider.provider_name
            model_name = result.get("model") or model_name
            if result.get("status") != "ok":
                ai_reason = result.get("reason") or "AI provider did not answer."
            else:
                raw_steps = _parse_steps(result.get("text") or "") or _parse_steps(
                    result.get("reasoning") or ""
                )
                steps, warnings = validate_steps(raw_steps, context["values"])
                if steps:
                    ai_status = "ok"
                else:
                    ai_reason = "The model returned no usable grounded outline steps."
        except Exception as exc:  # noqa: BLE001 - degrade instead of failing the flow
            ai_reason = f"AI call failed: {type(exc).__name__}: {exc}"[:300]

    if not steps:
        steps = _deterministic_steps(context)
        if not steps:
            return {
                "status": "unsupported",
                "reason": "No verifiable outline steps could be produced.",
                "steps": [],
                "warnings": warnings,
            }

    issued = frappe.utils.now_datetime()
    payload = {
        "ai_reason": ai_reason,
        "ai_status": ai_status,
        "context": context,
        "expires_at": (issued + timedelta(seconds=PROPOSAL_TTL_SECONDS)).isoformat(),
        "issued_at": issued.isoformat(),
        "model": model_name,
        "provider": provider_name,
        "site": frappe.local.site,
        "steps": steps,
        "user": frappe.session.user,
    }
    canonical = _canonical(payload)
    digest = _digest(canonical)
    frappe.cache().set_value(
        f"ds_outline_proposal|{digest}", canonical, expires_in_sec=PROPOSAL_TTL_SECONDS
    )
    return {
        "status": "ok",
        "ai_status": ai_status,
        "ai_reason": ai_reason,
        "digest": digest,
        "payload": canonical,
        "steps": steps,
        "warnings": warnings,
        "template_version": context["template_version"],
        "source": context["source"],
        "allowed_fields": [row["fieldname"] for row in context["authorized_fields"]],
    }


def _same_modified(left: object, right: object) -> bool:
    try:
        return frappe.utils.get_datetime(str(left)) == frappe.utils.get_datetime(str(right))
    except Exception:
        return str(left) == str(right)


def _verify_payload(digest: str, payload: str) -> dict:
    import hmac

    if not digest or not payload or not hmac.compare_digest(_digest(payload), digest):
        frappe.throw(_("The proposal digest does not match its payload."), frappe.PermissionError)
    issued = frappe.cache().get_value(f"ds_outline_proposal|{digest}")
    if isinstance(issued, bytes):
        issued = issued.decode("utf-8")
    if not issued or not hmac.compare_digest(str(issued).encode("utf-8"), payload.encode("utf-8")):
        frappe.throw(_("This proposal was not issued by the server or has expired."), frappe.PermissionError)
    obj = json.loads(payload)
    if obj.get("user") != frappe.session.user or obj.get("site") != frappe.local.site:
        frappe.throw(_("This proposal belongs to another user or site."), frappe.PermissionError)
    expires = frappe.utils.get_datetime(obj.get("expires_at"))
    if expires < frappe.utils.now_datetime():
        frappe.throw(_("This proposal has expired. Generate a new draft."), frappe.ValidationError)
    return obj


def _collapse_unresolved(body: str, unresolved: list[str]) -> str:
    """Replace leftover placeholders with an em dash so no raw token ships."""
    if not unresolved:
        return body
    pending = set(unresolved)
    return _PLACEHOLDER_TOKEN_RE.sub(
        lambda match: "—" if match.group(1) in pending else match.group(0),
        body,
    )


def _render_outline_html(context: dict, steps: list[dict], provenance: dict) -> tuple[bytes, list[str]]:
    from frappe.utils.pdf import get_pdf

    from suite.document_studio.print_adapter import _inject_cjk_font

    template = frappe.get_doc("DS Template", context["template_version"]["name"])
    body, unresolved = render_content(template.content or "", context["values"])
    body = _collapse_unresolved(body, unresolved)
    rows = "".join(
        "<tr><td>{}</td><td><strong>{}</strong><br/>{}<br/><small>{}</small></td></tr>".format(
            index,
            html.escape(step.get("title") or ""),
            html.escape(step.get("description") or ""),
            html.escape(step.get("evidence") or ""),
        )
        for index, step in enumerate(steps, start=1)
    )
    footer = (
        "<h2>试验大纲</h2>"
        "<table border='1' cellpadding='6' cellspacing='0' style='width:100%;border-collapse:collapse'>"
        "<thead><tr><th>序号</th><th>步骤</th></tr></thead><tbody>{}</tbody></table>"
        "<p>模板版本：{}；数据来源：{} / {}；快照摘要：{}</p>"
        "<p class='print-hide'>Print / Get PDF</p>"
    ).format(
        rows,
        html.escape(str(context["template_version"].get("modified"))),
        html.escape(context["source"]["doctype"]),
        html.escape(context["source"]["name"]),
        html.escape(provenance["snapshot_hash"]),
    )
    document = (
        "<!DOCTYPE html><html><head><meta charset='UTF-8'>"
        "<style>@page{size:A4;margin:12mm}body{font-family:'Noto Sans CJK SC',sans-serif;color:#111}"
        "h1,h2{font-size:18px}table{font-size:11px}</style></head><body>"
        + body
        + footer
        + "</body></html>"
    )
    return get_pdf(_inject_cjk_font(document)), unresolved


def _prepare_review(payload, digest, steps):
    obj = _verify_payload(digest, payload)
    context = obj["context"]
    template_name = context["template_version"]["name"]
    mapping_name = context["mapping_version"]["name"]
    template = _read_doc("DS Template", template_name)
    mapping = _read_doc("DS Data Mapping", mapping_name)
    source = context["source"]
    expected_modified = str(source["modified"]).replace("T", " ", 1)
    snapshot = sources.build_snapshot(source["doctype"], source["name"], expected_modified)
    if (
        not template.is_active
        or not _same_modified(template.modified, context["template_version"]["modified"])
        or not _same_modified(mapping.modified, context["mapping_version"]["modified"])
        or sources.snapshot_digest(snapshot) != source["snapshot_hash"]
    ):
        frappe.throw(_("The template, mapping or source changed after the draft was issued."), frappe.ValidationError)

    final_steps = obj["steps"]
    human_edits = False
    if steps:
        edited = json.loads(steps) if isinstance(steps, str) else steps
        final_steps = validate_steps(edited, context["values"])[0]
        if not final_steps:
            frappe.throw(_("The edited outline contains no safe steps."), frappe.ValidationError)
        human_edits = True
    return obj, final_steps, human_edits


def _review_provenance(obj, digest, final_steps, human_edits):
    context = obj["context"]
    reviewed_by = frappe.session.user
    return {
        "proposal_digest": digest,
        "template_version": context["template_version"],
        "mapping_version": context["mapping_version"],
        "source": context["source"],
        "reviewed_by": reviewed_by,
        "ai_status": obj.get("ai_status", "ok"),
        "ai_reason": obj.get("ai_reason"),
        "human_edits": human_edits,
        "steps_hash": _digest(_canonical(final_steps)),
        "snapshot_hash": _digest(
            "|".join(
                [
                    digest,
                    context["template_version"]["hash"],
                    context["mapping_version"]["hash"],
                    _digest(_canonical(final_steps)),
                ]
            )
        ),
    }


def preview_outline(payload: str, digest: str, steps: str | None = None):
    obj, final_steps, human_edits = _prepare_review(payload, digest, steps)
    provenance = _review_provenance(obj, digest, final_steps, human_edits)
    pdf, _ = _render_outline_html(obj["context"], final_steps, provenance)
    return pdf


def confirm_outline(payload: str, digest: str, approved: int = 0, steps: str | None = None) -> dict:
    obj, final_steps, human_edits = _prepare_review(payload, digest, steps)
    context = obj["context"]
    if not int(approved or 0):
        return {
            "status": "pending-review",
            "steps": final_steps,
            "template_version": context["template_version"],
        }

    from suite.document_studio.generation import store_pdf_to_drive
    from suite.drive.api.storage import acquire_owner_storage_lock, validate_quota

    if not frappe.has_permission("DS Generation", "create"):
        frappe.throw(_("No permission to create DS Generation"), frappe.PermissionError)
    provenance = _review_provenance(obj, digest, final_steps, human_edits)
    source = context["source"]
    template_name = context["template_version"]["name"]
    mapping_name = context["mapping_version"]["name"]
    acquire_owner_storage_lock(frappe.session.user)
    existing = frappe.db.get_value(
        "DS Generation",
        {"owner": frappe.session.user, "snapshot_hash": provenance["snapshot_hash"], "state": "ready"},
        ["name", "output_file"],
        as_dict=True,
        for_update=True,
    )
    if existing and existing.output_file:
        from suite.drive.api.permissions import user_has_permission

        if not user_has_permission(existing.output_file, "read"):
            raise frappe.PermissionError
        file = frappe.get_doc("File", existing.output_file)
        return _published_outline(
            existing.name,
            {"drive_file": file.name, "drive_route": f"/drive/f/{file.name}",
             "file_size": file.file_size, "content_hash": file.content_hash},
            final_steps,
            provenance,
        )

    pdf, unresolved = _render_outline_html(context, final_steps, provenance)
    if unresolved:
        provenance["unresolved_fields"] = unresolved
    stem = f"{source['name']}-AI试验大纲-{template_name}".replace(" ", "_")[:120]
    validate_quota(incoming_size=len(pdf))
    output = store_pdf_to_drive(f"{stem}-{provenance['snapshot_hash'][:12]}.pdf", pdf)

    generation = frappe.new_doc("DS Generation")
    generation.title = (
        f"AI 试验大纲 - {source['name']} - {template_name}@{context['template_version']['modified']}"
    )
    generation.template = template_name
    generation.mapping = mapping_name
    generation.source_doctype = source["doctype"]
    generation.source_name = source["name"]
    generation.source_modified = source["modified"]
    generation.snapshot_hash = provenance["snapshot_hash"]
    generation.editor_type = "none"
    generation.output_file = output["drive_file"]
    generation.state = "ready"
    generation.classification = "draft"
    generation.insert()

    return _published_outline(generation.name, output, final_steps, provenance)


def _published_outline(generation_name, output, final_steps, provenance):
    return {
        "status": "saved",
        "generation": generation_name,
        "drive_file": output["drive_file"],
        "drive_route": output["drive_route"],
        "file_size": output["file_size"],
        "content_hash": output["content_hash"],
        "steps": len(final_steps),
        "reviewed_by": provenance["reviewed_by"],
        "ai_status": provenance.get("ai_status"),
        "provenance": provenance,
    }
