# Copyright (c) 2026, Suite contributors
# See license.txt

"""Integration tests for the draft-generation pipeline.

These exercise real frappe documents (DS Template, DS Data Mapping, DS
Generation) plus the ERPNext allowlisted sources, so they need a bench
site with ERPNext installed and are skipped otherwise.
"""

import unittest

import pytest

frappe = pytest.importorskip("frappe", reason="frappe-dependent tests need the bench")
from frappe.tests import IntegrationTestCase

from suite.document_studio import generation


def _unique(prefix: str) -> str:
    return f"{prefix}-{frappe.generate_hash(8)}"


class TestQuotationGeneration(IntegrationTestCase):
    """prepare_generation / create_generation against a real Quotation source."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not frappe.db.exists("DocType", "Quotation"):
            raise unittest.SkipTest("ERPNext (Quotation) is not installed on this site")
        frappe.set_user("Administrator")

        cls.customer = cls._make_customer()
        cls.quotation = cls._make_quotation()

        cls.template = frappe.get_doc(
            {
                "doctype": "DS Template",
                "title": "DS Gen Test Template",
                "category": "Quotations",
                "content": (
                    "<p>Quote for {{customer_name}} dated {{transaction_date}}. Unmapped {{no_row}}.</p>"
                ),
            }
        ).insert()

        cls.mapping = frappe.get_doc(
            {
                "doctype": "DS Data Mapping",
                "title": "DS Gen Test Mapping",
                "template": cls.template.name,
                "data_source": "Quotation",
                "fields": [
                    {
                        "placeholder": "customer_name",
                        "source_field": "customer_name",
                        "format": "text",
                    },
                    {
                        "placeholder": "transaction_date",
                        "source_field": "transaction_date",
                        "format": "date",
                    },
                ],
            }
        ).insert()

        # A plain Suite User cannot read ERPNext Customer/Quotation records.
        cls.test_email = _unique("ds-gen-test-user@example.com")
        cls.user = frappe.get_doc(
            {
                "doctype": "User",
                "email": cls.test_email,
                "first_name": "DS Gen Test User",
            }
        ).insert()
        cls.user.add_roles("Suite User")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for doc in (cls.mapping, cls.template, cls.user, cls.quotation, cls.customer):
            frappe.delete_doc(doc.doctype, doc.name, force=True)
        super().tearDownClass()

    @classmethod
    def _make_customer(cls):
        existing = frappe.get_all("Customer", limit=1)
        if existing:
            return frappe.get_doc("Customer", existing[0].name)
        return frappe.get_doc(
            {
                "doctype": "Customer",
                "customer_name": _unique("DS Gen Test Customer"),
                "customer_type": "Individual",
            }
        ).insert()

    @classmethod
    def _make_quotation(cls):
        existing_items = frappe.get_all("Item", limit=1)
        if existing_items:
            item_code = existing_items[0].name
        else:
            item_code = (
                frappe.get_doc(
                    {
                        "doctype": "Item",
                        "item_code": _unique("DS-GEN-ITEM"),
                        "item_name": "DS Gen Test Item",
                        "item_group": "All Item Groups",
                    }
                )
                .insert()
                .name
            )
        company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
            "Company", {}, "name"
        )
        quotation = frappe.get_doc(
            {
                "doctype": "Quotation",
                "quotation_to": "Customer",
                "customer": cls.customer.name,
                "company": company,
                "items": [{"item_code": item_code, "qty": 1}],
            }
        ).insert()
        return quotation

    def test_prepare_generation_renders_preview_and_hash(self):
        result = generation.prepare_generation(
            self.template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
        )

        self.assertEqual(result["mapping"], self.mapping.name)
        self.assertIn(self.customer.customer_name, result["preview_html"])
        self.assertNotIn("{{customer_name}}", result["preview_html"])
        self.assertNotIn("{{transaction_date}}", result["preview_html"])
        self.assertRegex(result["preview_html"], r"\d{4}-\d{2}-\d{2}")
        self.assertEqual(result["unresolved"], ["no_row"])
        self.assertRegex(result["snapshot_hash"], r"^[0-9a-f]{64}$")
        self.assertEqual(result["template_modified"], str(self.template.modified))
        self.assertEqual(result["source_modified"], str(self.quotation.modified))

    def test_prepare_generation_is_deterministic(self):
        first = generation.prepare_generation(
            self.template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
        )
        second = generation.prepare_generation(
            self.template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
        )
        self.assertEqual(first["snapshot_hash"], second["snapshot_hash"])
        self.assertEqual(first["preview_html"], second["preview_html"])

    def test_prepare_generation_rejects_stale_expected_modified(self):
        with self.assertRaises(frappe.ValidationError):
            generation.prepare_generation(
                self.template.name, "Quotation", self.quotation.name, "2000-01-01 00:00:00.000000"
            )

    def test_prepare_generation_rejects_disallowed_source_doctype(self):
        with self.assertRaises(frappe.PermissionError):
            generation.prepare_generation(self.template.name, "Role", "Guest", str(self.quotation.modified))

    def test_prepare_generation_denied_without_source_permission(self):
        frappe.set_user(self.test_email)
        self.addCleanup(frappe.set_user, "Administrator")

        # The Suite User can read the template and mapping but not the record.
        with self.assertRaises(frappe.PermissionError):
            generation.prepare_generation(
                self.template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
            )

    def test_prepare_generation_rejects_inactive_template(self):
        template = frappe.get_doc(
            {
                "doctype": "DS Template",
                "title": _unique("DS Gen Inactive Template"),
                "content": "<p>{{customer_name}}</p>",
                "is_active": 0,
            }
        ).insert()
        self.addCleanup(frappe.delete_doc, "DS Template", template.name, force=True)

        with self.assertRaises(frappe.ValidationError):
            generation.prepare_generation(
                template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
            )

    def test_prepare_generation_requires_a_mapping(self):
        template = frappe.get_doc(
            {
                "doctype": "DS Template",
                "title": _unique("DS Gen Unmapped Template"),
                "content": "<p>{{customer_name}}</p>",
            }
        ).insert()
        self.addCleanup(frappe.delete_doc, "DS Template", template.name, force=True)

        with self.assertRaises(frappe.ValidationError):
            generation.prepare_generation(
                template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
            )

    def test_create_generation_stores_provenance_without_touching_source(self):
        before = frappe.db.get_value("Quotation", self.quotation.name, "modified")
        count_before = frappe.db.count("Quotation")

        created = generation.create_generation(
            self.template.name,
            "Quotation",
            self.quotation.name,
            str(self.quotation.modified),
            editor_type="writer",
        )
        self.addCleanup(frappe.delete_doc, "DS Generation", created["name"], force=True)

        generation_doc = frappe.get_doc("DS Generation", created["name"])
        self.assertEqual(generation_doc.template, self.template.name)
        self.assertEqual(generation_doc.mapping, self.mapping.name)
        self.assertEqual(generation_doc.source_doctype, "Quotation")
        self.assertEqual(generation_doc.source_name, self.quotation.name)
        self.assertEqual(generation_doc.source_modified, str(self.quotation.modified))
        self.assertEqual(generation_doc.editor_type, "writer")
        self.assertEqual(generation_doc.state, "draft")
        self.assertEqual(generation_doc.classification, "draft")
        self.assertEqual(
            generation_doc.snapshot_hash,
            generation.prepare_generation(
                self.template.name, "Quotation", self.quotation.name, str(self.quotation.modified)
            )["snapshot_hash"],
        )

        # Source stays read-only: no new quotation, no revision bump.
        self.assertEqual(frappe.db.count("Quotation"), count_before)
        self.assertEqual(frappe.db.get_value("Quotation", self.quotation.name, "modified"), before)

    def test_create_generation_rejects_unsupported_editor_type(self):
        with self.assertRaises(frappe.ValidationError):
            generation.create_generation(
                self.template.name,
                "Quotation",
                self.quotation.name,
                str(self.quotation.modified),
                editor_type="sheets",
            )

    def test_generation_write_is_owner_only_for_suite_user(self):
        created = generation.create_generation(
            self.template.name,
            "Quotation",
            self.quotation.name,
            str(self.quotation.modified),
        )
        self.addCleanup(frappe.delete_doc, "DS Generation", created["name"], force=True)

        frappe.set_user(self.test_email)
        self.addCleanup(frappe.set_user, "Administrator")

        other_users_copy = frappe.get_doc("DS Generation", created["name"])
        other_users_copy.state = "ready"
        with self.assertRaises(frappe.PermissionError):
            other_users_copy.save()
