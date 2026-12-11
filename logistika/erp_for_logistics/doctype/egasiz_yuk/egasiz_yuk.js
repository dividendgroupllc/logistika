// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Egasiz yuk (2026-12-09): har yuk qatorining rasmi faqat kameradan — "📷 Rasm olish" (galereya/fayl yo'q).

const EY_MAX_AGE = 10 * 60 * 1000; // galereyadagi eski rasm rad etiladi

frappe.ui.form.on("Egasiz Yuk", {
	refresh(frm) {
		frm.fields_dict.yuklar.grid.add_custom_button(__("📷 Rasm olish"), () => ey_take_photo(frm));
		// Sborniy zakaz (2026-12-11): "Egasi" qismini yozadigan xodim yukni sborniy Order Detail'ga biriktiradi —
		// qabul (Warehouse Intake) o'zi tasdiqlanadi, narx logistika kompaniyasiga qarz bo'ladi.
		const can = frm.perm && frm.perm[1] && frm.perm[1].write;
		if (can && !frm.is_new() && !frm.doc.warehouse_intake && (frm.doc.yuklar || []).length) {
			frm.add_custom_button(__("Order Detail'ga biriktirish"), () => ey_attach(frm)).addClass("btn-primary");
		}
	},
});

function ey_attach(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Sborniy zakaz Order Detail'iga biriktirish"),
		fields: [
			{
				fieldtype: "Link",
				fieldname: "order_detail",
				label: __("Order Detail"),
				options: "Order Detail",
				reqd: 1,
				get_query: () => ({ query: "logistika.erp_for_logistics.egasiz_yuk_biriktirish.sborniy_order_details" }),
				description: __("Yuki hali kelmagan sborniy zakazlar. Biriktirilsa — omborga qabul shu yuk bilan (shu sanada) tasdiqlanadi va narx logistika kompaniyasiga qarz bo'ladi."),
			},
		],
		primary_action_label: __("Biriktirish"),
		primary_action: (values) => {
			const run = frm.is_dirty() ? frm.save() : Promise.resolve();
			run.then(() =>
				frappe
					.call({
						method: "logistika.erp_for_logistics.egasiz_yuk_biriktirish.biriktirish",
						args: { egasiz_yuk: frm.doc.name, order_detail: values.order_detail },
						freeze: true,
					})
					.then((r) => {
						d.hide();
						frm.reload_doc();
						frappe.show_alert({ message: __("Biriktirildi: {0}", [(r.message || {}).warehouse_intake]), indicator: "green" });
					})
			);
		},
	});
	d.show();
}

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
