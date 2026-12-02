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
		logistika.pekin_import.render(frm, "pekin_import_html", "pekin_list");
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
	},
});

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
