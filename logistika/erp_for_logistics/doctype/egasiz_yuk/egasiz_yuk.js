// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Egasiz yuk (2026-12-09): har yuk qatorining rasmi faqat kameradan — "📷 Rasm olish" (galereya/fayl yo'q).

const EY_MAX_AGE = 10 * 60 * 1000; // galereyadagi eski rasm rad etiladi

frappe.ui.form.on("Egasiz Yuk", {
	refresh(frm) {
		frm.fields_dict.yuklar.grid.add_custom_button(__("📷 Rasm olish"), () => ey_take_photo(frm));
	},
});

function ey_take_photo(frm) {
	const rows = frm.fields_dict.yuklar.grid.get_selected_children();
	const row = rows[0] || (frm.doc.yuklar || []).find((r) => !r.rasm);
	if (!row) {
		frappe.msgprint(__("Avval yuk qatorini qo'shing (mahsulot, soni, tonna)"));
		return;
	}
	const ready = frm.is_dirty() || frm.is_new() ? frm.save() : Promise.resolve();
	ready.then(() => {
		const target = (frm.doc.yuklar || []).find((r) => r.idx === row.idx);
		const $input = $(`<input type="file" accept="image/*" capture="environment" hidden>`).appendTo("body");
		$input.on("change", (e) => {
			const file = e.target.files && e.target.files[0];
			$input.remove();
			if (!file) return;
			if (file.lastModified && Date.now() - file.lastModified > EY_MAX_AGE) {
				frappe.msgprint(__("Faqat kamera bilan hozir olingan rasm qabul qilinadi"));
				return;
			}
			const form = new FormData();
			form.append("file", file, `egasiz-${Date.now()}.jpg`);
			form.append("is_private", 1);
			form.append("doctype", frm.doctype);
			form.append("docname", frm.doc.name);
			frappe.dom.freeze(__("Rasm yuklanmoqda..."));
			fetch("/api/method/upload_file", { method: "POST", body: form, headers: { "X-Frappe-CSRF-Token": frappe.csrf_token } })
				.then((r) => (r.ok ? r.json() : Promise.reject(r)))
				.then((r) => frappe.model.set_value(target.doctype, target.name, "rasm", r.message.file_url))
				.then(() => frm.save())
				.catch(() => frappe.msgprint(__("Rasm yuklanmadi — qayta urinib ko'ring")))
				.finally(() => frappe.dom.unfreeze());
		});
		$input.trigger("click");
	});
}
