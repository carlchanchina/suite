# Copyright (c) 2026, Suite contributors
# See license.txt

"""Tests for the read-only Document Studio workbench aggregate."""

import frappe
from frappe.tests import IntegrationTestCase
from unittest.mock import patch

from suite.document_studio.api import get_workbench


class TestWorkbench(IntegrationTestCase):
    def test_workbench_returns_all_sections(self):
        data = get_workbench()
        for key in (
            "templates",
            "mappings",
            "sheets",
            "generations",
            "recent_files",
            "favourite_files",
            "is_admin",
        ):
            self.assertIn(key, data)
            if key != "is_admin":
                self.assertIsInstance(data[key], list)

    def test_workbench_uses_get_list_for_studio_sections(self):
        """All DS sections come through get_list (DocType/if_owner permissions).

        A raw db.sql or get_all on these DocTypes would silently bypass the
        per-user permission model; this pins the call surface.
        """
        seen = []

        real_get_list = frappe.get_list

        def SpyGetList(*args, **kwargs):
            seen.append(args[0])
            return real_get_list(*args, **kwargs)

        with patch("suite.document_studio.api.frappe.get_list", side_effect=SpyGetList):
            get_workbench()

        for doctype in ("DS Template", "DS Data Mapping", "DS Univer Sheet", "DS Generation"):
            self.assertIn(doctype, seen)

    def test_drive_failure_degrades_to_empty_files(self):
        """A file-query failure must not break the workbench home."""
        def boom(*args, **kwargs):
            raise RuntimeError("drive unavailable")

        with patch("suite.drive.api.list.recents", side_effect=boom), patch(
            "suite.drive.api.list.favourites", side_effect=boom
        ):
            data = get_workbench()
        self.assertEqual(data["recent_files"], [])
        self.assertEqual(data["favourite_files"], [])
        # Studio sections still render.
        self.assertIsInstance(data["templates"], list)
        self.assertIsInstance(data["sheets"], list)

    def test_recent_file_rows_are_normalized(self):
        """Drive rows are projected to a minimal safe shape, never raw File docs."""
        from suite.document_studio.api import _safe_recent

        sample = [{
            "name": "F-001",
            "file_name": "report.docx",
            "title": "Report",
            "file_type": "Document",
            "is_folder": 0,
            "modified": "2026-11-22 10:00:00",
            "file_url": "/private/files/secret",
            "owner": "someone@example.com",
        }]
        with patch("suite.drive.api.list.recents", return_value=sample):
            rows = _safe_recent("recents")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "F-001")
        self.assertEqual(rows[0]["title"], "Report")
        self.assertNotIn("file_url", rows[0])
        self.assertNotIn("owner", rows[0])
