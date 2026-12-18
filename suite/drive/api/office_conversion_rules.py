"""Stable facade for the pure Office conversion rules module."""

from suite.drive.extensions.office.conversion_rules import (
    KINDS,
    MAX_ERROR_LENGTH,
    MAX_FIELD_LENGTH,
    STATUSES,
    WARNING_FIELDS,
    ConversionRuleError,
    clean_warnings,
    persisted_pair,
    validate_conversion_pair,
)

__all__ = [
    "KINDS",
    "MAX_ERROR_LENGTH",
    "MAX_FIELD_LENGTH",
    "STATUSES",
    "WARNING_FIELDS",
    "ConversionRuleError",
    "clean_warnings",
    "persisted_pair",
    "validate_conversion_pair",
]