# Copyright (c) 2026, Suite contributors
# See license.txt

"""Integration coverage for DS Univer Sheet storage and the univer_api.

These tests need an installed Suite test site (they touch Frappe documents
and permissions); run them from the bench with::

    bench --site <test-site> run-tests --module suite.document_studio.tests.test_univer_api

They are NOT run locally in CI without a site.
"""

import json

import pytest

frappe = pytest.importorskip("frappe", reason="Frappe integration tests require the remote bench")

from suite.document_studio.univer_api import (
    get_univer_snapshot,
    list_univer_sheets,
    save_univer_snapshot,
)

# A quotation-like snapshot; the shape mirrors what the studio editor mounts.
WORKBOOK = {
    "id": "studio-quotation-test",
    "name": "Quotation",
    "sheetOrder": ["quotation"],
    "sheets": {
        "quotation": {
            "id": "quotation",
            "name": "Quotation",
            "cellData": {
                "0": {"0": {"v": "Customer"}},
                "8": {"3": {"f": "=SUM(D5:D8)"}},
            },
        }
    },
}


def _unique(prefix: str) -> str:
    return f"{prefix}-{frappe.generate_hash(8)}"


class TestUniverApi(frappe.tests.IntegrationTestCase):
    """Round-trip and owner-only permission coverage for the Univer API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")

        # A plain Suite User who does not own the snapshots we create below.
        cls.test_email = _unique("univer-test-user@example.com")
        cls.user = frappe.get_doc(
            {
                "doctype": "User",
                "email": cls.test_email,
                "first_name": "Univer Test User",
            }
        ).insert()
        cls.user.add_roles("Suite User")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        frappe.delete_doc("User", cls.user.name, force=True)
        super().tearDownClass()

    def test_save_get_round_trip_decodes_snapshot(self):
        created = save_univer_snapshot(
            title=_unique("Quotation"),
            data=json.dumps(WORKBOOK),
        )
        self.addCleanup(frappe.delete_doc, "DS Univer Sheet", created["name"], force=True)

        result = get_univer_snapshot(created["name"])
        self.assertEqual(result["title"], created["title"])
        self.assertEqual(json.loads(result["data"]), WORKBOOK)

    def test_save_wraps_snapshot_in_gzip_envelope(self):
        created = save_univer_snapshot(
            title=_unique("Quotation"),
            data=json.dumps(WORKBOOK),
        )
        self.addCleanup(frappe.delete_doc, "DS Univer Sheet", created["name"], force=True)

        stored = frappe.db.get_value("DS Univer Sheet", created["name"], "snapshot")
        envelope = json.loads(stored)
        self.assertEqual(envelope.get("_z"), "gzip")
        self.assertIn("data", envelope)
        # The stored value must not be the plain JSON string.
        self.assertNotEqual(stored, json.dumps(WORKBOOK))

    def test_save_updates_existing_title_and_data(self):
        created = save_univer_snapshot(title=_unique("Quotation"), data=json.dumps(WORKBOOK))
        self.addCleanup(frappe.delete_doc, "DS Univer Sheet", created["name"], force=True)

        updated = dict(WORKBOOK)
        updated["name"] = "Quotation v2"
        save_univer_snapshot(created["name"], "Renamed", json.dumps(updated))

        result = get_univer_snapshot(created["name"])
        self.assertEqual(result["title"], "Renamed")
        self.assertEqual(json.loads(result["data"])["name"], "Quotation v2")

    def test_list_includes_created_sheet(self):
        created = save_univer_snapshot(title=_unique("Listed Quotation"), data=json.dumps(WORKBOOK))
        self.addCleanup(frappe.delete_doc, "DS Univer Sheet", created["name"], force=True)

        names = [row["name"] for row in list_univer_sheets()]
        self.assertIn(created["name"], names)
        row = next(r for r in list_univer_sheets() if r["name"] == created["name"])
        self.assertEqual(row["title"], created["title"])

    def test_save_rejects_missing_title_and_data(self):
        with self.assertRaises(frappe.ValidationError):
            save_univer_snapshot(title="", data=json.dumps(WORKBOOK))
        with self.assertRaises(frappe.ValidationError):
            save_univer_snapshot(title=_unique("Quotation"), data="")

    def test_non_owner_cannot_read_or_write(self):
        # Owner is Administrator (setUpClass user); the plain Suite User
        # shares no ownership of the snapshot.
        created = save_univer_snapshot(title=_unique("Private Quotation"), data=json.dumps(WORKBOOK))
        self.addCleanup(frappe.delete_doc, "DS Univer Sheet", created["name"], force=True)

        frappe.set_user(self.test_email)
        self.addCleanup(frappe.set_user, "Administrator")

        with self.assertRaises(frappe.PermissionError):
            get_univer_snapshot(created["name"])

        with self.assertRaises(frappe.PermissionError):
            save_univer_snapshot(created["name"], "Hijacked", json.dumps(WORKBOOK))

        # The non-owner's list must not expose the snapshot either.
        names = [row["name"] for row in list_univer_sheets()]
        self.assertNotIn(created["name"], names)

    def test_owner_can_write_own_snapshot(self):
        frappe.set_user(self.test_email)
        self.addCleanup(frappe.set_user, "Administrator")

        created = save_univer_snapshot(title=_unique("My Quotation"), data=json.dumps(WORKBOOK))
        self.addCleanup(frappe.delete_doc, "DS Univer Sheet", created["name"], force=True)

        # Owner can read back and update their own snapshot.
        result = get_univer_snapshot(created["name"])
        self.assertEqual(json.loads(result["data"]), WORKBOOK)
        save_univer_snapshot(created["name"], "My Quotation v2", json.dumps(WORKBOOK))
        self.assertEqual(get_univer_snapshot(created["name"])["title"], "My Quotation v2")
