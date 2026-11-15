# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from suite.document_studio.rendering import extract_placeholders


class DSTemplate(Document):
    def validate(self):
        self.placeholders = frappe.as_json(extract_placeholders(self.content))
