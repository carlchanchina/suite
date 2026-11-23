# Copyright (c) 2026, Suite contributors
# See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

BLOCK_TYPES = ("fixed", "fact", "quote", "ai", "review")


class DSTemplateBlock(Document):
    def validate(self) -> None:
        self.block_type = (self.block_type or "fixed").strip()
        if self.block_type not in BLOCK_TYPES:
            frappe.throw(_("Unknown block type {0}").format(self.block_type))

        self.key = (self.key or "").strip()
        if not self.key:
            frappe.throw(_("A block needs a key"))
        if any(ch.isspace() for ch in self.key):
            frappe.throw(_("Block key {0} must not contain spaces").format(self.key))

        # AI may only ever write into ai blocks, so those must be reviewable.
        if self.block_type == "ai":
            self.ai_editable = 1
            self.requires_review = 1
        else:
            self.ai_editable = 0

        if self.block_type == "fact" and not (self.source_field or "").strip():
            frappe.throw(_("Fact block {0} needs a source field").format(self.key))

        self.permlevel = int(self.permlevel or 0)
        self.max_chars = max(1, int(self.max_chars or 600))
