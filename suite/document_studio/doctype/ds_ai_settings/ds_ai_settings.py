# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

"""DS AI Settings — singleton configuration for Document Studio AI proposals.

Provider-agnostic: selects between the OpenAI-compatible Chat Completions
adapter and the (optional) native Anthropic adapter, and holds the credential
(Password field, encrypted at rest), base URL, model id, timeout and extra
model params. The key is never returned to the browser — endpoints expose
only a ``keyIsSet`` boolean — and is decrypted server-side only at the moment
of the provider call (see ``suite.document_studio.ai_client.load_settings``).
"""

import frappe
from frappe.model.document import Document


class DSAISettings(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        api_key: DF.Password | None
        base_url: DF.Data | None
        enabled: DF.Check
        model: DF.Data | None
        params: DF.JSON | None
        provider: DF.Literal["openai_compatible", "anthropic"]
        supports_tools: DF.Check
        timeout: DF.Int
    # end: auto-generated types

    pass
