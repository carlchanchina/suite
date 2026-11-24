// Copyright (c) 2026, Suite contributors
// See license.txt

/**
 * "Generate document" on the business documents Document Studio can read.
 *
 * The generate page lives in the Studio single-page app, so the button only
 * opens it with the current record preselected — it does not render anything
 * itself. Keeping it a link (rather than an embedded dialog) means the button
 * needs no new API surface and cannot write to the record: every permission
 * check still happens server-side when the page calls preview/generate.
 */
const DS_SOURCES = ["Quotation", "Test Request"];

for (const doctype of DS_SOURCES) {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			if (frm.is_new() || !frm.doc.name) return;
			const url =
				"/studio/generate" +
				"?doctype=" + encodeURIComponent(frm.doctype) +
				"&name=" + encodeURIComponent(frm.doc.name);
			frm.add_custom_button(
				__("生成文档"),
				() => window.open(url, "_blank"),
				__("Document Studio")
			);
		},
	});
}
