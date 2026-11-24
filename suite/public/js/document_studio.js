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
 *
 * The second half shows what was generated last. It reads the attachment and
 * the generation row rather than a field on the record: `Test Request` cannot
 * run `updatedb` on a site that installs Reli as-is, so a schema-backed
 * write-back would not be portable and would fail silently where it cannot
 * run. Nothing here writes to the record either.
 */
const DS_SOURCES = ["Quotation", "Test Request"];

function show_latest_output(frm) {
	frappe.call({
		method: "suite.document_studio.api.latest_output",
		args: { source_doctype: frm.doctype, source_name: frm.doc.name },
		callback: ({ message }) => {
			if (!message || !message.title) return;
			const target = message.file_url || message.drive_route;
			const label = frappe.utils.escape_html(message.file_name || message.title);
			const link = target
				? `<a href="${frappe.utils.escape_html(target)}" target="_blank" rel="noopener">${label}</a>`
				: label;
			const when = message.when ? frappe.datetime.str_to_user(message.when) : "";
			const html =
				`<div class="text-muted small">${__("Latest generated document")}: ${link}` +
				(when ? ` &middot; ${frappe.utils.escape_html(when)}` : "") +
				"</div>";
			// refresh() runs on every save; replace rather than stack sections.
			if (frm.__ds_latest_section) {
				frm.__ds_latest_section.remove();
			}
			frm.__ds_latest_section = frm.dashboard.add_section(html, __("Document Studio"));
		},
	});
}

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
			show_latest_output(frm);
		},
	});
}
