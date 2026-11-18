# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class DSUniverSheet(Document):
    def validate(self):
        # The snapshot field stores the gzip+base64 envelope produced by
        # suite.document_studio.univer_api; it must never be a blank payload.
        if self.snapshot and not self.snapshot.strip():
            frappe.throw("Snapshot cannot be empty whitespace")
