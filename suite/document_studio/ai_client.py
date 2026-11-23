# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

"""Provider-agnostic AI client adapter for Document Studio.

Unified contract: ``generate_proposal(intent, context, settings)`` returns a
result dict with an explicit ``status`` — never a mocked proposal:

  * ``ok``           — ``proposals`` holds the model's raw (unvalidated) output
  * ``unconfigured`` — AI disabled / no model / missing key or SDK; the caller
                       must surface this, not paper over it
  * ``unsupported``  — the model (or gateway) cannot return the requested
                       structured shape and the JSON-fallback parse failed
  * ``error``        — provider/network failure; details are generic, request
                       bodies are never echoed back

Providers:

  * ``OpenAICompatibleProvider`` (first-class) — any Chat Completions server:
    OpenAI, DeepSeek, Qwen, Ollama, New API/Magpie-style gateways. Fully
    configuration-driven (``base_url``, ``api_key``, ``model``, ``timeout``,
    ``params``); Ollama needs no key, so ``api_key`` is optional here.
  * ``AnthropicProvider`` (optional) — native Messages API, mirroring the
    audited ``suite/sheets/ai/client.py`` pattern (forced tool call, lazy
    SDK import, key never logged).

Controlled degradation: when the configured provider does not support tool
calls (``supports_tools`` off, or the server rejects a tools request), we
re-send with a JSON-strict instruction and parse a single JSON object; an
unparseable reply is an explicit ``unsupported`` result, never a fabrication.

Frappe is imported lazily: everything except ``load_settings`` is pure so it
can be exercised without a bench.
"""

import json
import re

DS_AI_SETTINGS = "DS AI Settings"

DEFAULT_PROVIDER = "openai_compatible"
DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4.1-mini"
MAX_TOKENS = 2048
DEFAULT_TIMEOUT = 60

_REQUEST_KEYS = {  # user-supplied params must not override these
    "model",
    "messages",
    "tools",
    "tool_choice",
    "stream",
    "n",
}

_DS_SYSTEM = (
    "You are a document-generation assistant embedded in Document Studio, a "
    "template/mapping tool built on Frappe. The user describes, in plain "
    "language, an edit they want to a template draft, a data mapping, or a "
    "spreadsheet-style document draft. You respond ONLY through the "
    "propose_* tools.\n\n"
    "Rules:\n"
    "- Every proposal carries `before` (the current value verbatim, or '' if "
    "there is none), `after` (the proposed replacement) and a one-sentence "
    "`description`.\n"
    "- propose_template_edit: `after` is the complete revised HTML template "
    "content. Keep existing {{ placeholder }} tokens intact; never invent "
    "placeholders that are not in the provided context.\n"
    "- propose_mapping_field: bind an existing placeholder to one of the "
    "source fields listed in the provided context. Never invent field names.\n"
    "- propose_cell_edit: target one cell or a small A1 range in the draft "
    "worksheet; `after` is the literal value or a formula starting with '='.\n"
    "- Only propose changes you are confident about. If nothing sensible can "
    "be proposed, return an empty proposals list."
)

# The three Document-Studio tool schemas (OpenAI function-call format; the
# Anthropic adapter converts these to its own input_schema form).
DS_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose_template_edit",
            "description": "Propose a revision of a DS Template draft's HTML content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "before": {"type": "string", "description": "Current content, verbatim ('' if none)."},
                    "after": {"type": "string", "description": "Proposed full replacement content."},
                    "description": {
                        "type": "string",
                        "description": "One-sentence explanation of the change.",
                    },
                },
                "required": ["after", "description"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_mapping_field",
            "description": "Propose binding a template placeholder to a source data field.",
            "parameters": {
                "type": "object",
                "properties": {
                    "placeholder": {"type": "string", "description": "Existing {{ placeholder }} name."},
                    "source_field": {
                        "type": "string",
                        "description": "Fieldname from the authorized source doctype.",
                    },
                    "format": {"type": "string", "description": "Optional value format."},
                    "default_value": {
                        "type": "string",
                        "description": "Optional default when the source is empty.",
                    },
                    "before": {"type": "string", "description": "Current binding, verbatim ('' if none)."},
                    "after": {"type": "string", "description": "Proposed binding description."},
                    "description": {"type": "string", "description": "One-sentence explanation."},
                },
                "required": ["placeholder", "source_field", "description"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_cell_edit",
            "description": "Propose writing one cell (or a small A1 range) in a document draft.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cell": {
                        "type": "string",
                        "description": "Target cell or range in A1 notation, e.g. 'B2' or 'B2:B10'.",
                    },
                    "before": {"type": "string", "description": "Current value, verbatim ('' if empty)."},
                    "after": {"type": "string", "description": "Proposed value or '=' formula."},
                    "description": {"type": "string", "description": "One-sentence explanation."},
                },
                "required": ["cell", "after", "description"],
                "additionalProperties": False,
            },
        },
    },
]

_DS_TOOL_NAMES = {tool["function"]["name"] for tool in DS_TOOLS}

_DEGRADED_INSTRUCTION = (
    "\n\nThis provider does not support function/tool calls. Respond with a "
    "SINGLE JSON object and nothing else (no prose, no code fences outside a "
    'single ```json block if you must): {"proposals": [ ... ]}. Each entry '
    'is one proposal object with an "action" key set to exactly one of '
    '"propose_template_edit", "propose_mapping_field" or '
    '"propose_cell_edit", plus the fields of that tool\'s schema '
    "(before/after/description; placeholder+source_field; cell+after). Use an "
    "empty list if nothing should be proposed."
)


def load_settings() -> dict:
    """Read the DS AI Settings singleton (frappe context only).

    The API key is decrypted server-side via the Password field and is never
    included in any whitelisted response.
    """
    import frappe

    doc = frappe.get_cached_doc(DS_AI_SETTINGS)
    params = doc.get("params")
    if isinstance(params, str):
        params = frappe.parse_json(params)
    return {
        "enabled": bool(doc.enabled),
        "provider": (doc.provider or "").strip() or DEFAULT_PROVIDER,
        "base_url": (doc.base_url or "").strip(),
        "model": (doc.model or "").strip(),
        "api_key": doc.get_password("api_key", raise_exception=False) or "",
        "supports_tools": bool(doc.supports_tools),
        "timeout": int(doc.timeout or 0) or DEFAULT_TIMEOUT,
        "params": params if isinstance(params, dict) else {},
    }


def resolve_provider(settings: dict):
    """Build the provider object described by `settings`."""
    provider = (settings.get("provider") or DEFAULT_PROVIDER).strip()
    if provider == "anthropic":
        return AnthropicProvider(
            api_key=settings.get("api_key") or "",
            model=settings.get("model") or "",
            timeout=settings.get("timeout") or DEFAULT_TIMEOUT,
            params=settings.get("params") or {},
        )
    return OpenAICompatibleProvider(
        api_key=settings.get("api_key") or "",
        model=settings.get("model") or "",
        base_url=settings.get("base_url") or DEFAULT_BASE_URL,
        timeout=settings.get("timeout") or DEFAULT_TIMEOUT,
        params=settings.get("params") or {},
    )


class OpenAICompatibleProvider:
    """Chat Completions client for any OpenAI-compatible server."""

    provider_name = "openai_compatible"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "",
        timeout: int = DEFAULT_TIMEOUT,
        params: dict | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.params = params or {}

    def _url(self, path: str) -> str:
        """Request URL built purely from the settings-provided base_url."""
        return f"{self.base_url}{path}"

    def _build_headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _build_body(
        self, system: str, prompt: str, tools: list | None = None, params: dict | None = None
    ) -> dict:
        merged = {**self.params, **(params or {})}
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": merged.pop("max_tokens", MAX_TOKENS),
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        for key, value in merged.items():
            if key not in _REQUEST_KEYS:
                body[key] = value
        return body

    def generate(
        self, system: str, prompt: str, tools: list | None = None, params: dict | None = None
    ) -> dict:
        try:
            import requests
        except ImportError:
            return {
                "status": "unconfigured",
                "reason": "The 'requests' package is not installed on the server.",
            }

        body = self._build_body(system, prompt, tools=tools, params=params)
        try:
            resp = requests.post(
                self._url("/chat/completions"),
                headers=self._build_headers(),
                json=body,
                timeout=self.timeout,
            )
        except requests.Timeout:
            return {"status": "error", "reason": "The AI provider timed out.", "provider": self.provider_name}
        except requests.ConnectionError:
            return {
                "status": "error",
                "reason": "Could not reach the AI provider.",
                "provider": self.provider_name,
            }

        if resp.status_code != 200:
            # Never echo the response body — it can include request details.
            reason = f"The AI provider returned HTTP {resp.status_code}."
            result = {
                "status": "error",
                "reason": reason,
                "provider": self.provider_name,
                "status_code": resp.status_code,
            }
            if resp.status_code in (400, 404, 422) and tools:
                # Some gateways reject the `tools` parameter entirely; report
                # it so the caller can retry in degraded (no-tools) mode.
                result["reason"] = reason
                result["degrade"] = True
            return result

        try:
            payload = resp.json()
        except ValueError:
            return {
                "status": "error",
                "reason": "The AI provider returned an unreadable response.",
                "provider": self.provider_name,
            }
        return self._parse_response(payload)

    def test_connection(self) -> dict:
        """One real minimal call (GET /models) to prove the endpoint works."""
        try:
            import requests
        except ImportError:
            return {"ok": False, "error": "The 'requests' package is not installed on the server."}
        try:
            resp = requests.get(
                self._url("/models"), headers=self._build_headers(), timeout=min(self.timeout, 10)
            )
        except requests.Timeout:
            return {"ok": False, "error": "The AI provider timed out."}
        except requests.ConnectionError:
            return {"ok": False, "error": "Could not reach the AI provider."}
        if resp.status_code != 200:
            return {"ok": False, "error": f"The AI provider returned HTTP {resp.status_code}."}
        try:
            resp.json()
        except ValueError:
            return {"ok": False, "error": "The AI provider returned an unreadable response."}
        return {"ok": True, "error": ""}

    @staticmethod
    def _parse_response(payload: dict) -> dict:
        try:
            message = payload["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            return {"status": "error", "reason": "The AI provider returned an unreadable response."}

        tool_calls = []
        for tc in message.get("tool_calls") or []:
            function = tc.get("function") or {}
            arguments = function.get("arguments")
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = {"_raw": arguments}
            tool_calls.append({"name": function.get("name") or "", "arguments": arguments})

        return {
            "status": "ok",
            "text": message.get("content") or "",
            "reasoning": message.get("reasoning") or message.get("reasoning_content") or "",
            "tool_calls": tool_calls,
            "model": payload.get("model") or "",
            "provider": OpenAICompatibleProvider.provider_name,
            "usage": payload.get("usage") or {},
        }


class AnthropicProvider:
    """Native Anthropic Messages API adapter (mirrors suite/sheets/ai/client.py)."""

    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout: int = DEFAULT_TIMEOUT, params: dict | None = None):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.params = params or {}

    @staticmethod
    def _anthropic_tools(tools: list | None) -> list:
        if not tools:
            return []
        return [
            {
                "name": tool["function"]["name"],
                "description": tool["function"]["description"],
                "input_schema": tool["function"]["parameters"],
            }
            for tool in tools
        ]

    def test_connection(self) -> dict:
        """One real minimal call (model list) to prove the key works."""
        try:
            import anthropic
        except ImportError:
            return {"ok": False, "error": "The 'anthropic' Python package is not installed on the server."}
        if not self.api_key:
            return {"ok": False, "error": "No Anthropic API key is configured."}
        client = anthropic.Anthropic(api_key=self.api_key)
        try:
            client.models.list()
        except anthropic.AuthenticationError:
            return {"ok": False, "error": "The Anthropic API key is invalid or has been revoked."}
        except anthropic.RateLimitError:
            return {"ok": False, "error": "The Anthropic service is rate-limited right now."}
        except anthropic.APIStatusError as e:
            return {"ok": False, "error": f"The Anthropic request failed (HTTP {e.status_code})."}
        except anthropic.APIConnectionError:
            return {"ok": False, "error": "Could not reach the Anthropic service."}
        return {"ok": True, "error": ""}

    def generate(
        self, system: str, prompt: str, tools: list | None = None, params: dict | None = None
    ) -> dict:
        try:
            import anthropic
        except ImportError:
            return {
                "status": "unconfigured",
                "reason": "The 'anthropic' Python package is not installed on the server.",
                "provider": self.provider_name,
            }
        if not self.api_key:
            return {
                "status": "unconfigured",
                "reason": "No Anthropic API key is configured.",
                "provider": self.provider_name,
            }

        client = anthropic.Anthropic(api_key=self.api_key)
        merged = {**self.params, **(params or {})}
        body = {
            "model": self.model,
            "max_tokens": merged.pop("max_tokens", MAX_TOKENS),
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        for key, value in merged.items():
            if key not in _REQUEST_KEYS | {"temperature", "top_p"}:
                continue
            body[key] = value
        if tools:
            body["tools"] = self._anthropic_tools(tools)
            body["tool_choice"] = {"type": "any"}

        try:
            resp = client.messages.create(**body)
        except anthropic.AuthenticationError:
            return {
                "status": "error",
                "reason": "The Anthropic API key is invalid or has been revoked.",
                "provider": self.provider_name,
            }
        except anthropic.RateLimitError:
            return {
                "status": "error",
                "reason": "The Anthropic service is rate-limited right now.",
                "provider": self.provider_name,
            }
        except anthropic.APIStatusError as e:
            return {
                "status": "error",
                "reason": f"The Anthropic request failed (HTTP {e.status_code}).",
                "provider": self.provider_name,
            }
        except anthropic.APIConnectionError:
            return {
                "status": "error",
                "reason": "Could not reach the Anthropic service.",
                "provider": self.provider_name,
            }

        tool_calls = [
            {"name": block.name, "arguments": block.input}
            for block in resp.content
            if getattr(block, "type", None) == "tool_use"
        ]
        text = "".join(block.text for block in resp.content if getattr(block, "type", None) == "text")
        return {
            "status": "ok",
            "text": text,
            "tool_calls": tool_calls,
            "model": getattr(resp, "model", "") or "",
            "provider": self.provider_name,
        }


# ── proposal orchestration ───────────────────────────────────────────────────


def generate_proposal(intent: str, context: dict, settings: dict, provider=None) -> dict:
    """Ask the configured provider for Document-Studio proposals.

    Returns {"status", "proposals", "model", "provider", "reason"?, "warnings"}.
    The proposals are raw model output — callers must run them through
    ``suite.document_studio.ai_validate.clean_proposals`` before use.
    """
    settings = settings if isinstance(settings, dict) else {}
    if not settings.get("enabled"):
        return _unconfigured("AI is not enabled for this site.")
    model = (settings.get("model") or "").strip()
    if not model:
        return _unconfigured("No AI model is configured.")
    if (settings.get("provider") or DEFAULT_PROVIDER) == "anthropic" and not settings.get("api_key"):
        return _unconfigured("No Anthropic API key is configured.")

    if provider is None:
        provider = resolve_provider(settings)
    params = settings.get("params") or {}
    supports_tools = settings.get("supports_tools", True)
    user_content = _user_content(intent, context)

    if supports_tools:
        result = provider.generate(_DS_SYSTEM, user_content, tools=DS_TOOLS, params=params)
        if result.get("status") == "ok":
            proposals = _extract_tool_proposals(result)
            if proposals is not None:
                return _ok(result, proposals)
            # The model answered in prose instead of calling a tool — try to
            # read a JSON object out of it before degrading a whole round-trip.
            return _finalize(parse_degraded_text(result.get("text") or ""), result)
        if result.get("status") == "unconfigured":
            return _with_empty(result)
        # "error" — including gateways that reject `tools` — falls through to
        # the degraded JSON-strict path.

    degraded = provider.generate(_DS_SYSTEM, user_content + _DEGRADED_INSTRUCTION, tools=None, params=params)
    if degraded.get("status") != "ok":
        return _with_empty(degraded)
    return _finalize(parse_degraded_text(degraded.get("text") or ""), degraded)


def test_connection(settings: dict) -> dict:
    """One real minimal provider call for the admin connection test.

    Returns {"ok", "provider", "model", "latency_ms", "error"?}. Never echoes
    or logs the API key; errors are generic.
    """
    import time

    settings = settings if isinstance(settings, dict) else {}
    provider_name = (settings.get("provider") or DEFAULT_PROVIDER).strip()
    model = (settings.get("model") or "").strip()
    if not model:
        return {
            "ok": False,
            "provider": provider_name,
            "model": "",
            "latency_ms": 0,
            "error": "No AI model is configured.",
        }
    if provider_name == "anthropic" and not settings.get("api_key"):
        return {
            "ok": False,
            "provider": provider_name,
            "model": model,
            "latency_ms": 0,
            "error": "No Anthropic API key is configured.",
        }

    provider = resolve_provider(settings)
    start = time.monotonic()
    try:
        result = provider.test_connection()
    except Exception:
        result = {"ok": False, "error": "The connection test failed unexpectedly."}
    latency_ms = int((time.monotonic() - start) * 1000)
    return {
        "ok": bool(result.get("ok")),
        "provider": provider.provider_name,
        "model": model,
        "latency_ms": latency_ms,
        "error": result.get("error") or "",
    }


# Pytest must not collect this production helper when imported into a test module.
setattr(test_connection, "__test__", False)  # noqa: B010 - pytest collection marker


def _user_content(intent: str, context: dict) -> str:
    return f"Document context (JSON):\n{json.dumps(context or {}, default=str)}\n\nUser request: {intent}"


def _extract_tool_proposals(result: dict) -> list | None:
    """Normalize tool_calls into proposal dicts; None if no usable tool call."""
    calls = result.get("tool_calls") or []
    out = []
    for call in calls:
        if call.get("name") in _DS_TOOL_NAMES and isinstance(call.get("arguments"), dict):
            out.append({"action": call["name"], **call["arguments"]})
    return out if calls and out else (None if not calls else out)


def parse_degraded_text(text: str) -> dict:
    """Parse the JSON-strict fallback reply. Explicit 'unsupported' on failure."""
    if not isinstance(text, str):
        return {"status": "unsupported", "reason": "The model did not return JSON."}
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", stripped, re.DOTALL)
    candidate = fence.group(1) if fence else stripped
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end <= start:
        return {"status": "unsupported", "reason": "The model did not return a JSON object."}
    try:
        parsed = json.loads(candidate[start : end + 1])
    except ValueError:
        return {"status": "unsupported", "reason": "The model's reply is not valid JSON."}
    if isinstance(parsed, dict) and isinstance(parsed.get("proposals"), list):
        return {"status": "ok", "proposals": parsed["proposals"]}
    return {"status": "unsupported", "reason": "The model's JSON is not a proposal object."}


def _unconfigured(reason: str) -> dict:
    return {"status": "unconfigured", "reason": reason, "proposals": [], "warnings": []}


def _with_empty(result: dict) -> dict:
    return {
        "status": result.get("status") or "error",
        "reason": result.get("reason") or "",
        "proposals": [],
        "model": result.get("model") or "",
        "provider": result.get("provider") or "",
        "warnings": [],
    }


def _ok(result: dict, proposals: list) -> dict:
    return {
        "status": "ok",
        "proposals": proposals,
        "model": result.get("model") or "",
        "provider": result.get("provider") or "",
        "warnings": [],
    }


def _finalize(parsed: dict, result: dict) -> dict:
    return {
        "status": parsed["status"],
        "reason": parsed.get("reason", ""),
        "proposals": parsed.get("proposals", []),
        "model": result.get("model") or "",
        "provider": result.get("provider") or "",
        "warnings": [],
    }
