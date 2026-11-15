# Copyright (c) 2026, Suite contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from suite.document_studio.rendering import STANDARD_COLUMNS


class DSDataMapping(Document):
    def validate(self):
        meta = frappe.get_meta(self.data_source)
        for row in self.fields or []:
            if not (meta.get_field(row.source_field) or row.source_field in STANDARD_COLUMNS):
                frappe.throw(_("Field {0} does not exist on {1}").format(row.source_field, self.data_source))
