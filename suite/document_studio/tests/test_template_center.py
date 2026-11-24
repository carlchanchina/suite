# Copyright (c) 2026, Suite contributors
# See license.txt

import json

import frappe
from frappe.tests import IntegrationTestCase

from suite.document_studio.api import (
    extract_placeholders,
    get_block_options,
    get_source_fields,
    list_template_blocks,
    list_templates,
    preview_mapping,
    save_mapping,
    save_template,
)
from suite.document_studio.rendering import format_value, render_content


def _unique(prefix: str) -> str:
    return f"{prefix}-{frappe.generate_hash(8)}"


class TestRendering(IntegrationTestCase):
    def test_extract_placeholders_is_sorted_and_unique(self):
        result = extract_placeholders("{{ b }} x {{a}} y {{ b }} z {{ a }}")
        self.assertEqual(result, ["a", "b"])

    def test_extract_placeholders_empty_content(self):
        self.assertEqual(extract_placeholders(""), [])
        self.assertEqual(extract_placeholders(None), [])

    def test_render_fills_values_and_reports_unresolved(self):
        html, unresolved = render_content("Hi {{name}}, due {{due}}. Bye {{unknown}}.", {"name": "Ada"})
        self.assertEqual(html, "Hi Ada, due {{due}}. Bye {{unknown}}.")
        self.assertEqual(unresolved, ["due", "unknown"])

    def test_render_keeps_unknown_token_verbatim(self):
        html, unresolved = render_content("Hello {{  spaced }}", {})
        self.assertEqual(html, "Hello {{  spaced }}")
        self.assertEqual(unresolved, ["spaced"])

    def test_render_escapes_markup_in_values(self):
        html, unresolved = render_content("<p>{{v}}</p>", {"v": "<img src=x onerror=alert(1)>"})
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertEqual(unresolved, [])

    def test_render_escapes_quotes_in_values(self):
        html, _ = render_content('<p data-t="{{v}}">{{v}}</p>', {"v": 'onload="x"'})
        self.assertNotIn('data-t="onload="', html)

    def test_format_value(self):
        from datetime import datetime

        stamp = datetime(2026, 11, 15, 9, 30)
        self.assertEqual(format_value(stamp, "date"), "2026-11-15")
        self.assertEqual(format_value(stamp, "datetime"), "2026-11-15 09:30")
        self.assertEqual(format_value(12345, "number"), "12345")
        self.assertEqual(format_value("plain"), "plain")
        self.assertEqual(format_value(None), "")
        self.assertEqual(format_value(""), "")


class TestTemplateCenter(IntegrationTestCase):
    """Integration coverage for DS Template / DS Data Mapping and the API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")

        # A source doctype a plain Suite User cannot read.
        cls.role = frappe.get_doc(
            {
                "doctype": "Role",
                "role_name": _unique("DS Test Role"),
            }
        ).insert()

        cls.test_email = _unique("ds-test-user@example.com")
        cls.user = frappe.get_doc(
            {
                "doctype": "User",
                "email": cls.test_email,
                "first_name": "DS Test User",
            }
        ).insert()
        cls.user.add_roles("Suite User")

        cls.template = frappe.get_doc(
            {
                "doctype": "DS Template",
                "title": "DS Test Template",
                "category": "Contracts",
                "content": (
                    "<p>Hello {{role_name}} ({{description}}) on {{created_on}}."
                    " Spare {{unmapped}} and {{missing_value}}.</p>"
                ),
            }
        ).insert()

        cls.mapping = frappe.get_doc(
            {
                "doctype": "DS Data Mapping",
                "title": "DS Test Mapping",
                "template": cls.template.name,
                "data_source": "Role",
                "fields": [
                    {
                        "placeholder": "role_name",
                        "source_field": "role_name",
                        "format": "text",
                    },
                    {
                        "placeholder": "description",
                        "source_field": "home_page",
                        "format": "text",
                        "default_value": "no description",
                    },
                    {
                        "placeholder": "created_on",
                        "source_field": "creation",
                        "format": "date",
                    },
                    {
                        "placeholder": "missing_value",
                        "source_field": "restrict_to_domain",
                    },
                ],
            }
        ).insert()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for doc in (cls.mapping, cls.template, cls.user, cls.role):
            frappe.delete_doc(doc.doctype, doc.name, force=True)
        super().tearDownClass()

    def test_template_validate_extracts_placeholders(self):
        placeholders = json.loads(self.template.placeholders)
        self.assertEqual(
            placeholders,
            ["created_on", "description", "missing_value", "role_name", "unmapped"],
        )

    def test_preview_fills_values_and_defaults(self):
        result = preview_mapping(self.mapping.name, self.role.name)

        self.assertIn(self.role.role_name, result["html"])
        self.assertIn("no description", result["html"])
        self.assertRegex(result["html"], r"2026-\d{2}-\d{2}")
        self.assertNotIn("{{role_name}}", result["html"])
        # `missing_value` has a mapping row but an empty source field and no
        # default, so it renders as nothing: a declared field must not print its
        # own token on a document that goes to a customer. `unmapped` has no
        # mapping row at all, so it stays visible and is reported — that is a
        # template defect, not an empty value.
        self.assertNotIn("missing_value", result["html"])
        self.assertEqual(sorted(result["unresolved"]), ["unmapped"])
        self.assertTrue(result["title"].startswith("DS Test Template"))

    def test_preview_denied_for_user_without_source_permission(self):
        frappe.set_user(self.test_email)
        self.addCleanup(frappe.set_user, "Administrator")

        # The Suite User can read the mapping but not the Role record.
        with self.assertRaises(frappe.PermissionError):
            preview_mapping(self.mapping.name, self.role.name)

    def test_get_source_fields_denied_without_doctype_permission(self):
        frappe.set_user(self.test_email)
        self.addCleanup(frappe.set_user, "Administrator")

        with self.assertRaises(frappe.PermissionError):
            get_source_fields("Role")

    def test_mapping_rejects_unknown_source_field(self):
        doc = frappe.get_doc(
            {
                "doctype": "DS Data Mapping",
                "title": _unique("Bad Mapping"),
                "template": self.template.name,
                "data_source": "Role",
                "fields": [{"placeholder": "x", "source_field": "not_a_field"}],
            }
        )
        with self.assertRaises(frappe.ValidationError):
            doc.insert()

    def test_save_template_creates_and_updates(self):
        created = save_template(
            title=_unique("Saved Template"),
            content="<p>{{token_a}} {{token_a}} {{token_b}}</p>",
        )
        self.addCleanup(frappe.delete_doc, "DS Template", created["name"], force=True)

        doc = frappe.get_doc("DS Template", created["name"])
        self.assertEqual(json.loads(doc.placeholders), ["token_a", "token_b"])

        save_template(created["name"], category="Updated")
        self.assertEqual(frappe.db.get_value("DS Template", created["name"], "category"), "Updated")

    def test_save_mapping_round_trip(self):
        created = save_mapping(
            title=_unique("Saved Mapping"),
            template=self.template.name,
            data_source="Role",
            fields=[
                {"placeholder": "role_name", "source_field": "role_name", "format": "date"},
                {"placeholder": "extra", "source_field": "home_page", "default_value": "d"},
            ],
        )
        self.addCleanup(frappe.delete_doc, "DS Data Mapping", created["name"], force=True)

        result = preview_mapping(created["name"], self.role.name)
        # format=date renders the plain role_name text as-is; the template's
        # other tokens have no rows in this round-trip mapping, so they are
        # reported and kept verbatim.
        self.assertNotIn("{{role_name}}", result["html"])
        self.assertIn("d", result["html"])
        self.assertEqual(
            result["unresolved"],
            ["created_on", "description", "missing_value", "unmapped"],
        )


class TestTemplateBlocks(IntegrationTestCase):
    """The block editor's save path.

    Blocks used to be creatable only through the Desk, which is why the template
    center could show a base document's tokens but never put a block behind
    them. These cases pin the save contract the editor relies on.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")

    def _template(self, content="<p>{{block:customer}}</p>") -> str:
        created = save_template(title=_unique("Blocks Template"), content=content)
        self.addCleanup(frappe.delete_doc, "DS Template", created["name"], force=True)
        return created["name"]

    def _fact(self, key="customer", **overrides) -> dict:
        row = {
            "key": key,
            "block_type": "fact",
            "label": key,
            "source_doctype": "Quotation",
            "source_field": "customer_name",
        }
        row.update(overrides)
        return row

    def test_save_stores_blocks_and_reports_mode(self):
        name = self._template(content="<p>{{block:customer}}{{block:title}}</p>")
        result = save_template(
            name,
            blocks=json.dumps([self._fact("customer"), {"key": "title", "block_type": "fixed", "content": "报价单"}]),
        )
        self.assertEqual(result["block_count"], 2)
        self.assertEqual(result["mode"], "A")
        self.assertEqual(result["warnings"], [])

        rows = list_template_blocks(name)
        self.assertEqual([row["key"] for row in rows], ["customer", "title"])
        self.assertEqual(rows[0]["source_field"], "customer_name")

    def test_saving_without_blocks_leaves_them_alone(self):
        name = self._template()
        save_template(name, blocks=json.dumps([self._fact()]))
        save_template(name, category="Renamed only")
        self.assertEqual(len(list_template_blocks(name)), 1)

    def test_empty_block_list_clears_them(self):
        name = self._template()
        save_template(name, blocks=json.dumps([self._fact()]))
        save_template(name, blocks="[]")
        self.assertEqual(list_template_blocks(name), [])

    def test_mode_follows_the_block_mix(self):
        name = self._template()
        quoted = save_template(name, blocks=json.dumps([{"key": "ref", "block_type": "quote", "source_doctype": "Quotation", "source_field": "name"}]))
        self.assertEqual(quoted["mode"], "B")
        drafted = save_template(name, blocks=json.dumps([{"key": "scope", "block_type": "ai", "ai_editable": 1}]))
        self.assertEqual(drafted["mode"], "C")

    def test_rejects_a_key_the_renderer_cannot_find(self):
        name = self._template()
        with self.assertRaises(frappe.ValidationError):
            save_template(name, blocks=json.dumps([{"key": "has space"}]))

    def test_rejects_duplicate_keys(self):
        name = self._template()
        with self.assertRaises(frappe.ValidationError):
            save_template(name, blocks=json.dumps([{"key": "a"}, {"key": "A"}]))

    def test_rejects_fact_block_without_source(self):
        name = self._template()
        with self.assertRaises(frappe.ValidationError):
            save_template(name, blocks=json.dumps([{"key": "k", "block_type": "fact"}]))

    def test_rejects_source_outside_allowlist(self):
        name = self._template()
        with self.assertRaises(frappe.PermissionError):
            save_template(
                name,
                blocks=json.dumps(
                    [{"key": "k", "block_type": "fact", "source_doctype": "User", "source_field": "email"}]
                ),
            )

    def test_nothing_is_stored_when_validation_fails(self):
        name = self._template()
        save_template(name, blocks=json.dumps([self._fact()]))
        with self.assertRaises(frappe.ValidationError):
            save_template(name, blocks=json.dumps([{"key": "bad key"}]))
        self.assertEqual([row["key"] for row in list_template_blocks(name)], ["customer"])

    def test_warns_about_body_references_without_blocks(self):
        name = self._template(content="<p>{{block:customer}} {{block:ghost}}</p>")
        result = save_template(name, blocks=json.dumps([self._fact()]))
        self.assertEqual(result["block_count"], 1)
        self.assertTrue(any("ghost" in warning for warning in result["warnings"]))

    def test_list_templates_exposes_mode_and_block_count(self):
        name = self._template()
        save_template(name, blocks=json.dumps([self._fact()]))
        listed = {row["name"]: row for row in list_templates()}
        self.assertIn(name, listed)
        self.assertEqual(listed[name]["mode"], "A")
        self.assertEqual(listed[name]["block_count"], 1)

    def test_block_options_only_offer_readable_sources(self):
        options = get_block_options()
        self.assertIn("fixed", options["block_types"])
        self.assertIn("text", options["formats"])
        doctypes = [source["doctype"] for source in options["sources"]]
        self.assertIn("Quotation", doctypes)
        quotation = next(source for source in options["sources"] if source["doctype"] == "Quotation")
        self.assertTrue(quotation["available"])
        self.assertTrue(any(field["fieldname"] == "party_name" for field in quotation["fields"]))
        customer = next(source for source in options["sources"] if source["doctype"] == "Customer")
        self.assertTrue(any(field["fieldname"] == "customer_name" for field in customer["fields"]))
        child = quotation["children"][0]
        self.assertEqual(child["parent_field"], "items")

    def test_child_tables_are_offered_under_their_parent_only(self):
        """A block can only read child rows through the record that owns them.

        Child tables used to be described through the standalone source
        allowlist, which rejected every child DocType except Quotation Item and
        left the editor unable to bind `items.*` on any other source.
        """
        options = get_block_options()
        doctypes = [source["doctype"] for source in options["sources"]]
        self.assertNotIn("Quotation Item", doctypes)
        self.assertNotIn("Test Request Item", doctypes)

        quotation = next(source for source in options["sources"] if source["doctype"] == "Quotation")
        child = next(c for c in quotation["children"] if c["doctype"] == "Quotation Item")
        self.assertTrue(child["available"])
        self.assertEqual(child["parent_field"], "items")

        if frappe.db.exists("DocType", "Test Request"):
            commission = next(
                source for source in options["sources"] if source["doctype"] == "Test Request"
            )
            self.assertTrue(commission["available"])
            item = next(
                c for c in commission["children"] if c["doctype"] == "Test Request Item"
            )
            self.assertTrue(item["available"])
            self.assertEqual(item["parent_field"], "items")
            self.assertTrue(any(f["fieldname"] == "test_project" for f in item["fields"]))

    def test_base_document_template_aligns_with_given_tokens(self):
        """Mode D has no body: the tokens from the DOCX are what blocks match."""
        attachment = frappe.get_doc(
            {
                "doctype": "File",
                "file_name": "ds-blocks-base.docx",
                "is_private": 1,
                "content": b"placeholder",
            }
        ).insert()
        self.addCleanup(frappe.delete_doc, "File", attachment.name, force=True)

        name = save_template(title=_unique("Base Blocks"), base_document=attachment.name)
        self.addCleanup(frappe.delete_doc, "DS Template", name["name"], force=True)

        result = save_template(
            name["name"],
            blocks=json.dumps([{"key": "customer"}]),
            document_tokens=json.dumps(["customer", "ghost"]),
        )
        self.assertEqual(result["mode"], "D")
        self.assertTrue(any("ghost" in warning for warning in result["warnings"]))
        self.assertFalse(any("template body" in warning for warning in result["warnings"]))
