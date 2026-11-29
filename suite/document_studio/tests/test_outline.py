# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for grounded AI outline validation."""

import importlib
import sys
import types

import pytest


@pytest.fixture
def outline(monkeypatch):
    fake = types.ModuleType("frappe")

    class ValidationError(Exception):
        pass

    class PermissionError(ValidationError):
        pass

    fake.ValidationError = ValidationError
    fake.PermissionError = PermissionError
    fake._ = lambda msg: msg
    fake.throw = lambda msg, exc=None: (_ for _ in ()).throw((exc or ValidationError)(msg))

    ai_client = types.ModuleType("suite.document_studio.ai_client")
    ai_client.load_settings = lambda: {"enabled": True, "model": "test"}
    ai_client.resolve_provider = lambda settings: None
    sources = types.ModuleType("suite.document_studio.sources")
    sources.snapshot_digest = lambda snapshot: "hash"
    rendering = types.ModuleType("suite.document_studio.rendering")
    rendering.render_content = lambda content, values: (content, [])

    for name, module in {
        "frappe": fake,
        "suite.document_studio.ai_client": ai_client,
        "suite.document_studio.sources": sources,
        "suite.document_studio.rendering": rendering,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    sys.modules.pop("suite.document_studio.outline", None)
    return importlib.import_module("suite.document_studio.outline")


def bench_outline_debug(template, mapping, source_name, intent):
    """Return the raw AI reply for a P3 prompt (bench diagnostics only)."""
    import frappe
    from suite.document_studio import ai_client, outline

    expected_modified = frappe.db.get_value("Quotation", source_name, "modified")
    context = outline.build_context(
        template, mapping, "Quotation", source_name, str(expected_modified), intent
    )
    settings = ai_client.load_settings()
    provider = ai_client.resolve_provider({**settings, "timeout": 180})
    prompt = outline._canonical(
        {
            "intent": context["intent"],
            "authorized_fields": context["authorized_fields"],
            "template": context["template"],
        }
    )
    ai_params = {**(settings.get("params") or {}), "max_tokens": 2048}
    result = provider.generate(outline._SYSTEM, prompt, tools=None, params=ai_params)
    steps = outline._parse_steps(result.get("text") or "") or outline._parse_steps(
        result.get("reasoning") or ""
    )
    clean, warnings = outline.validate_steps(steps, context["values"])
    return {
        "provider_result": result,
        "parsed_steps": steps,
        "clean_steps": clean,
        "warnings": warnings,
    }


def bench_outline_e2e(template, mapping, source_name, intent):
    """Bench-side end-to-end check with the site's real AI provider."""
    import json

    import frappe
    from suite.document_studio.api import outline_confirm, outline_propose

    expected_modified = frappe.db.get_value("Quotation", source_name, "modified")
    proposal = outline_propose(
        template, mapping, "Quotation", source_name, str(expected_modified), intent
    )
    if proposal.get("status") != "ok":
        return {"proposal": proposal, "saved": None}
    saved = outline_confirm(
        proposal["digest"],
        proposal["payload"],
        1,
        json.dumps(proposal["steps"], ensure_ascii=False),
    )
    return {
        "proposal": {
            "status": proposal["status"],
            "digest": proposal["digest"],
            "steps": proposal["steps"],
            "warnings": proposal.get("warnings"),
            "template_version": proposal.get("template_version"),
        },
        "saved": saved,
    }


def test_reasoning_tail_json_can_be_parsed(outline):
    text = 'Thinking...\n{"steps":[{"title":"步骤一","description":"检查样品状态。"}]}\nDone.'
    assert outline._parse_steps(text)[0]["title"] == "步骤一"


def test_placeholder_steps_are_rejected(outline):
    steps, warnings = outline.validate_steps(
        [{"title": "...", "description": "...", "evidence": "..."}], {}
    )
    assert steps == []
    assert "placeholder" in warnings[0]


def test_last_json_object_wins_in_reasoning(outline):
    text = 'Example {"steps":[{"title":"...","description":"..."}]} Final {"steps":[{"title":"步骤一","description":"核对样品。"}]}'
    assert outline._parse_steps(text)[0]["title"] == "步骤一"


def test_grounded_numeric_value_is_allowed(outline):
    values = {"condition": "85℃ / GJB150.3A-2009"}
    steps, warnings = outline.validate_steps(
        [{"title": "高温试验", "description": "按授权条件设置 85℃ 并保温。", "evidence": "condition"}],
        values,
    )
    assert len(steps) == 1
    assert warnings == []


def test_fabricated_numeric_value_is_rejected(outline):
    values = {"condition": "85℃"}
    steps, warnings = outline.validate_steps(
        [{"title": "高温试验", "description": "设置 120℃ 并记录。", "evidence": ""}],
        values,
    )
    assert steps == []
    assert "unauthorised numeric values" in warnings[0]


def test_standard_code_is_not_a_fabricated_measurement(outline):
    steps, warnings = outline.validate_steps(
        [{"title": "依据标准", "description": "按 GJB150.3A-2009 执行。", "evidence": ""}],
        {},
    )
    assert len(steps) == 1
    assert warnings == []


def test_result_claim_is_rejected(outline):
    steps, warnings = outline.validate_steps(
        [{"title": "判定", "description": "检测结果为合格。", "evidence": ""}],
        {},
    )
    assert steps == []
    assert "result/conclusion" in warnings[0]


def test_missing_title_or_description_is_rejected(outline):
    steps, warnings = outline.validate_steps(
        [{"title": "只有标题", "description": ""}, {"title": "有效步骤", "description": "执行检查。"}],
        {},
    )
    assert [step["title"] for step in steps] == ["有效步骤"]
    assert warnings


def test_deterministic_skeleton_is_safe(outline):
    steps = outline._deterministic_steps({})
    assert len(steps) >= 4
    assert all(step["origin"] == "deterministic-skeleton" for step in steps)
    for step in steps:
        text = f"{step['title']} {step['description']} {step['evidence']}"
        assert not outline._NUMBER_UNIT_RE.search(text)
        assert not outline._RESULT_CLAIM_RE.search(text)
    clean, warnings = outline.validate_steps(steps, {})
    assert len(clean) == len(steps)
    assert not warnings


def test_unresolved_placeholders_are_collapsed(outline):
    body = "<p>委托方：{{ customer }}</p><p>日期：{{ test_date }}</p>"
    out = outline._collapse_unresolved(body, ["customer"])
    assert "{{ customer }}" not in out
    assert "—" in out
    assert "{{ test_date }}" in out


def test_propose_degrades_when_provider_raises(outline, monkeypatch):
    import datetime
    import types as _types

    fake = sys.modules["frappe"]
    fake.local = _types.SimpleNamespace(site="test.localhost")
    fake.session = _types.SimpleNamespace(user="tester@example.com")
    fake.utils = _types.SimpleNamespace(
        now_datetime=lambda: datetime.datetime(2026, 11, 22, 12, 0, 0)
    )
    store = {}
    fake.cache = lambda: _types.SimpleNamespace(
        set_value=lambda key, value, expires_in_sec=0: store.__setitem__(key, value)
    )

    context = {
        "intent": "生成大纲",
        "authorized_fields": [
            {"placeholder": "customer", "fieldname": "party_name", "value": "测试客户"}
        ],
        "template": {"name": "t1", "title": "T", "placeholders": ["customer"], "content_excerpt": ""},
        "template_version": {"name": "t1", "modified": "2026-01-01 00:00:00", "hash": "h"},
        "mapping_version": {"name": "m1", "modified": "2026-01-01 00:00:00", "hash": "h"},
        "source": {"doctype": "Quotation", "name": "Q1", "modified": "2026-01-01 00:00:00", "snapshot_hash": "s"},
        "values": {"customer": "测试客户"},
    }
    monkeypatch.setattr(outline, "build_context", lambda *a, **k: context)

    def _boom(*args, **kwargs):
        raise RuntimeError("provider timeout")

    monkeypatch.setattr(
        outline.ai_client,
        "load_settings",
        lambda: {"enabled": True, "model": "test-model", "timeout": 5},
    )
    monkeypatch.setattr(
        outline.ai_client,
        "resolve_provider",
        lambda settings: _types.SimpleNamespace(provider_name="test-provider", generate=_boom),
    )

    result = outline.propose_outline("t1", "m1", "Quotation", "Q1", "2026-01-01 00:00:00", "生成大纲")
    assert result["status"] == "ok"
    assert result["ai_status"] == "degraded"
    assert "provider timeout" in (result["ai_reason"] or "")
    assert len(result["steps"]) >= 4
    assert all(step["origin"] == "deterministic-skeleton" for step in result["steps"])


def bench_set_mapping_field(mapping, placeholder, source_field):
    """Bench-only helper: repoint one mapping row to a different source field."""
    import frappe

    doc = frappe.get_doc("DS Data Mapping", mapping)
    changed = False
    for row in doc.fields or []:
        if row.placeholder == placeholder and row.source_field != source_field:
            row.source_field = source_field
            changed = True
    if changed:
        doc.save()
    return {
        "mapping": mapping,
        "changed": changed,
        "fields": [
            {"placeholder": row.placeholder, "source_field": row.source_field}
            for row in doc.fields or []
        ],
    }


def test_test_request_outline_contains_only_mapped_readable_fields(outline, monkeypatch):
    template = types.SimpleNamespace(name="outline", title="Outline", is_active=1, modified="t", content="<p>{{ title }}</p>")
    mapping = types.SimpleNamespace(
        name="mapping", template=template.name, data_source="Test Request", modified="m",
        fields=[types.SimpleNamespace(placeholder="title", source_field="title", get=lambda key: None)],
    )
    monkeypatch.setattr(outline, "_read_doc", lambda dt, name: template if dt == "DS Template" else mapping)
    monkeypatch.setattr(
        outline.sources, "build_snapshot",
        lambda dt, name, modified: {"title": "Synthetic request", "modified": modified, "internal": "not mapped"},
        raising=False,
    )
    context = outline.build_context(
        "outline", "mapping", "Test Request", "REQ-1", "2026-11-29T08:00:00", "Draft a procedure"
    )
    assert context["source"]["doctype"] == "Test Request"
    assert context["source"]["name"] == "REQ-1"
    assert context["source"]["modified"] == "2026-11-29 08:00:00"
    assert context["values"] == {"title": "Synthetic request"}


def test_review_rechecks_business_snapshot_before_rendering(outline, monkeypatch):
    context = {
        "template_version": {"name": "outline", "modified": "same"},
        "mapping_version": {"name": "mapping", "modified": "same"},
        "source": {"doctype": "Test Request", "name": "REQ-1", "modified": "same", "snapshot_hash": "previous"},
    }
    monkeypatch.setattr(outline, "_verify_payload", lambda digest, payload: {"context": context})
    monkeypatch.setattr(outline, "_read_doc", lambda dt, name: types.SimpleNamespace(modified="same", is_active=1))
    monkeypatch.setattr(outline.sources, "build_snapshot", lambda *args: {}, raising=False)
    with pytest.raises(outline.frappe.ValidationError, match="changed"):
        outline.preview_outline("payload", "digest")


def test_document_processing_entry_checks_app_and_read_permission(outline, monkeypatch):
    outline.frappe.whitelist = lambda fn=None, **_kw: fn if callable(fn) else (lambda f: f)
    sys.modules.pop("suite.document_studio.api", None)
    api = importlib.import_module("suite.document_studio.api")

    monkeypatch.setattr(api.frappe, "get_installed_apps", lambda: ["frappe", "suite"], raising=False)
    assert api.document_processing_entry() == {"available": False}

    monkeypatch.setattr(api.frappe, "get_installed_apps", lambda: ["frappe", "suite", "wekona_documents"], raising=False)
    monkeypatch.setattr(
        api.frappe, "db", types.SimpleNamespace(exists=lambda dt, name=None: True), raising=False
    )
    monkeypatch.setattr(api.frappe, "has_permission", lambda dt, ptype="read": False, raising=False)
    assert api.document_processing_entry() == {"available": False}

    monkeypatch.setattr(api.frappe, "has_permission", lambda dt, ptype="read": True, raising=False)
    assert api.document_processing_entry() == {
        "available": True,
        "route": "/desk/wekona-documents/document-workbench",
    }
