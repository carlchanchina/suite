"""Stable Frappe endpoint facade for Drive PDF tools."""

from suite.drive.extensions.pdf.service import (
    capabilities,
    get_job,
    get_settings,
    save_settings,
    start_job,
    test_connection,
)

__all__ = [
    "capabilities",
    "get_job",
    "get_settings",
    "save_settings",
    "start_job",
    "test_connection",
]
