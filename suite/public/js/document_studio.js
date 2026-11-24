// Copyright (c) 2026, Suite contributors
// See license.txt

/**
 * "Generate document" on the business documents Document Studio can read.
 *
 * Fixed PDF output reuses the server's Print Format without leaving the form.
 * Studio remains an explicit entry for templates and advanced output.
 *
 * The second half shows what was generated last. It reads the attachment and
 * the generation row rather than a field on the record: `Test Request` cannot
 * run `updatedb` on a site that installs Reli as-is, so a schema-backed
 * write-back would not be portable and would fail silently where it cannot
 * run. Nothing here writes to the record either.
 */
const DS_SOURCES = ["Quotation", "Test Request"];

async function show_print_output(frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the record before generating a document."));
		return;
	}
	const args = { doctype: frm.doctype, name: frm.doc.name };
	const { message } = await frappe.call({
		method: "suite.document_studio.api.preview_print_html",
		args,
		freeze: true,
	});
	if (!message || frm.doc.name !== args.name || frm.is_dirty()) return;

	const dialog = new frappe.ui.Dialog({
		title: __("PDF Preview"),
		size: "large",
		fields: [{ fieldname: "preview", fieldtype: "HTML" }],
		primary_action_label: __("Generate PDF"),
		async primary_action() {
			if (frm.doc.name !== args.name || frm.is_dirty()) {
				dialog.hide();
				frappe.msgprint(__("Save the record and reopen the preview."));
				return;
			}
			const button = dialog.get_primary_btn().prop("disabled", true);
			try {
				const { message: output } = await frappe.call({
					method: "suite.document_studio.api.generate_print_output",
					args: { ...args, print_format: message.print_format || "Standard" },
					freeze: true,
				});
				if (!output?.drive_route) return;
				dialog.hide();
				const result = new frappe.ui.Dialog({
					title: __("PDF saved to Drive"),
					fields: [{ fieldname: "result", fieldtype: "HTML" }],
				});
				const link = document.createElement("a");
				link.href = output.drive_route;
				link.target = "_blank";
				link.rel = "noopener";
				link.textContent = __("Open in Drive to download");
				result.fields_dict.result.$wrapper.append(link);
				result.show();
				show_latest_output(frm);
			} finally {
				button.prop("disabled", false);
			}
		},
	});
	const preview = document.createElement("iframe");
	preview.title = __("PDF Preview");
	preview.setAttribute("sandbox", "");
	preview.width = "100%";
	preview.height = "480";
	preview.srcdoc = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">' + message.html;
	dialog.fields_dict.preview.$wrapper.append(preview);
	dialog.show();
}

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
			frm.add_custom_button(__("生成 PDF"), () => show_print_output(frm));
			frm.add_custom_button(
				__("高级文档生成"),
				() => window.open(url, "_blank"),
				__("Document Studio")
			);
			show_latest_output(frm);
		},
	});
}
