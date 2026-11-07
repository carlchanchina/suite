"""Independent contract tests for Drive → native-document conversion rules.

These deliberately do not need a Frappe site: the rules are pure functions so
permission/visibility regressions are caught against independent expectations.
"""

import json
import unittest

from suite.drive.api.office_conversion_rules import (
    ConversionRuleError,
    clean_warnings,
    persisted_pair,
    validate_conversion_pair,
)

USER = "carl@example.com"


def source(**overrides):
    doc = {
        "name": "src-123",
        "owner": USER,
        "folder": "folder-1",
        "is_private": 1,
        "status": "Active",
        "content_doctype": None,
        "file_name": "report.docx",
    }
    doc.update(overrides)
    return doc


def output(**overrides):
    doc = {
        "name": "out-456",
        "owner": USER,
        "folder": "folder-1",
        "is_private": 1,
        "status": "Active",
        "content_doctype": "Writer Document",
        "file_name": "report",
    }
    doc.update(overrides)
    return doc


def allow(*_names):
    return True


class TestConversionPairRules(unittest.TestCase):
    def test_accepts_a_valid_upload_to_native_pair(self):
        validate_conversion_pair(source(), output(), USER, allow)

    def test_rejects_guest(self):
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(), "Guest", allow)

    def test_rejects_when_either_file_is_not_readable(self):
        def deny_source(name):
            return name != "src-123"

        def deny_output(name):
            return name != "out-456"

        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(), USER, deny_source)
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(), USER, deny_output)

    def test_rejects_a_native_document_as_source(self):
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(content_doctype="Writer Document"), output(), USER, allow)

    def test_rejects_an_output_that_is_not_a_native_document(self):
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(content_doctype=None), USER, allow)

    def test_rejects_output_in_a_different_folder(self):
        # A new folder can inherit a different Drive Permission set: converting
        # must never widen who can see the content.
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(folder="folder-2"), USER, allow)

    def test_rejects_output_owned_by_someone_else(self):
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(owner="other@example.com"), USER, allow)

    def test_rejects_a_public_output(self):
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(is_private=0), USER, allow)

    def test_rejects_trashed_files(self):
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(status="Trashed"), output(), USER, allow)
        with self.assertRaises(ConversionRuleError):
            validate_conversion_pair(source(), output(status="Trashed"), USER, allow)


class TestPersistedPair(unittest.TestCase):
    def test_stores_resolved_file_names_not_caller_supplied_ids(self):
        # create_sheet returns a Sheet id, not a File name. Writing that id into
        # the output_file Link field raises LinkValidationError on insert.
        src_name, out_name = persisted_pair(
            "src-123", "sheet-id-9", source(), output(name="file-789")
        )
        self.assertEqual(src_name, "src-123")
        self.assertEqual(out_name, "file-789")
        self.assertNotEqual(out_name, "sheet-id-9")

    def test_rejects_rows_that_could_not_be_resolved(self):
        with self.assertRaises(ConversionRuleError):
            persisted_pair("src-123", "sheet-id-9", source(), None)
        with self.assertRaises(ConversionRuleError):
            persisted_pair("src-123", "sheet-id-9", source(), {"folder": "folder-1"})


class TestWarningSanitising(unittest.TestCase):
    def test_keeps_only_whitelisted_fields(self):
        raw = [{"kind": "unsupported_formula", "sheet": "S1", "cell": "A1", "evil": "drop me"}]
        cleaned = json.loads(clean_warnings(raw))
        self.assertEqual(cleaned[0]["kind"], "unsupported_formula")
        self.assertNotIn("evil", cleaned[0])

    def test_accepts_a_json_string_and_caps_the_payload(self):
        raw = json.dumps([{"kind": "style_dropped", "detail": "x" * 500} for _ in range(50)])
        cleaned = json.loads(clean_warnings(raw, limit=5))
        self.assertEqual(len(cleaned), 5)
        self.assertLessEqual(len(cleaned[0]["detail"]), 200)

    def test_invalid_input_is_an_empty_list_not_an_exception(self):
        self.assertEqual(clean_warnings("not json"), "[]")
        self.assertEqual(clean_warnings(None), "[]")
        self.assertEqual(clean_warnings({"kind": "x"}), "[]")


if __name__ == "__main__":
    unittest.main()
