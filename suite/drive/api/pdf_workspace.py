"""Stable Frappe endpoint facade for the PDF page workspace."""

from suite.drive.extensions.pdf.workspace import (
    MAX_BYTES,
    MAX_PAGES,
    TTL,
    WORKSPACE_OPERATIONS,
    _cache_key,
    _digest,
    _read_sources,
    _validate_request,
    preview,
    save,
)

__all__ = ["preview", "save"]