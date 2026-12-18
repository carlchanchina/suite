"""Stable Frappe endpoint facade for the self-contained Stirling-PDF extension."""

from suite.drive.extensions.pdf.engine import Client, EngineError
from suite.drive.extensions.pdf.service import (
    DOCTYPE,
    MAX_INPUTS,
    _admin,
    _arguments,
    _config,
    _output_name,
    _save_outputs,
    _sources,
    _target,
    capabilities,
    execute_job,
    expire_stale_jobs,
    get_job,
    get_settings,
    save_settings,
    start_job,
    test_connection,
)

__all__ = [
    "Client",
    "DOCTYPE",
    "EngineError",
    "MAX_INPUTS",
    "capabilities",
    "execute_job",
    "expire_stale_jobs",
    "get_job",
    "get_settings",
    "save_settings",
    "start_job",
    "test_connection",
]