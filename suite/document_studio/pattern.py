# Copyright (c) 2026, Suite contributors
# See license.txt

"""Shared token patterns for Document Studio templates.

Kept in its own module so the renderers that must stay importable without a
Frappe context (DOCX) do not pull in the database layer just for a regex.
"""

BLOCK_REF_PATTERN = r"\{\{\s*block:([A-Za-z0-9_.\-]+)\s*\}\}"
