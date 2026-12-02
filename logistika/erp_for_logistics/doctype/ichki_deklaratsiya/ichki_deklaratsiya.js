// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

frappe.ui.form.on("Ichki Deklaratsiya", {
	setup(frm) {
		// Barcha furalariga pekin list kiritilgan Order Detail'lar chiqmaydi.
		frm.set_query("order_detail", () => ({ query: "logistika.erp_for_logistics.api.undeclared_order_details" }));
		// Zavod — Order Detail (bo'lmasa Order) zavodlaridan (2026-12-01).
		frm.set_query("xitoy_postavshik", () => ({
			query: "logistika.erp_for_logistics.zavodlar.zavod_query",
			// Shu furada pekin listi bor zavodlar chiqmaydi (o'z hujjatiniki qoladi).
			filters: { order_detail: frm.doc.order_detail, fura: frm.doc.xitoy_mashina_nomeri, current: frm.is_new() ? null : frm.doc.name },
		}));
	},
	refresh(frm) {
		render_import(frm);
		load_plates(frm);
		if (!frm.is_new()) {
			frm.add_custom_button(__("Xitoy eksport hujjati"), () =>
				frappe.db.get_value("Xitoy Eksport Hujjati", { ichki_deklaratsiya: frm.doc.name }, "name").then((r) =>
					r.message && r.message.name
						? frappe.set_route("Form", "Xitoy Eksport Hujjati", r.message.name)
						: frappe.new_doc("Xitoy Eksport Hujjati", { ichki_deklaratsiya: frm.doc.name, order: frm.doc.order })
				)
			);
		}
	},
	order_detail(frm) {
		load_plates(frm, true);
		render_import(frm);
	},
});

// Mix zakaz (2026-12-02): Loading List'da ko'p zavod — fayl bu formadan yuklanmaydi (hammasi bitta
// zavodga yozilib qolardi), Order Detail'dagi "📦 Pekin list yuklash" oynasidan.
function render_import(frm) {
	const plain = () => logistika.pekin_import.render(frm, "pekin_import_html", "pekin_list");
	if (!frm.doc.order_detail) return plain();
	frappe.db
		.get_value("Order Detail", frm.doc.order_detail, "order")
		.then((r) => (r.message && r.message.order ? frappe.db.get_value("Order", r.message.order, "mix_zakaz") : {}))
		.then((r) => {
			if (!(r.message && r.message.mix_zakaz)) return plain();
			const $w = frm.fields_dict.pekin_import_html.$wrapper;
			$w.html(
				`<div class="alert alert-warning" style="margin-bottom:8px">${__(
					"Mix zakaz: pekin list Order Detail'dagi \"📦 Pekin list yuklash\" tugmasi orqali yuklanadi — har qatorga zavod tanlanadi va tizim zavodlar bo'yicha alohida pekin listlarga bo'ladi."
				)} <a class="mix-od-link">${__("Order Detail'ni ochish")}</a></div>`
			);
			$w.find(".mix-od-link").on("click", () => frm.doc.order_detail && frappe.set_route("Form", "Order Detail", frm.doc.order_detail));
		});
}

// Fura — Order Detail'ning Furalar jadvalidagi raqamlardan biri.
function load_plates(frm, reset) {
	if (!frm.doc.order_detail) {
		frm.set_df_property("xitoy_mashina_nomeri", "options", [""]);
		return;
	}
	frappe
		.call("logistika.erp_for_logistics.api.order_detail_plates", {
			order_detail: frm.doc.order_detail,
			current: frm.is_new() ? null : frm.doc.name,
		})
		.then((r) => {
			const plates = r.message || [];
			frm.set_df_property("xitoy_mashina_nomeri", "options", [""].concat(plates));
			if (reset || (frm.doc.xitoy_mashina_nomeri && !plates.includes(frm.doc.xitoy_mashina_nomeri))) {
				frm.set_value("xitoy_mashina_nomeri", plates.length === 1 ? plates[0] : "");
			} else if (!frm.doc.xitoy_mashina_nomeri && plates.length === 1) {
				frm.set_value("xitoy_mashina_nomeri", plates[0]);
			}
		});
}
