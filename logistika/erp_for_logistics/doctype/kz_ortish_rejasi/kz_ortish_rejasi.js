// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// KZ Ortish Rejasi: Order → KZ fura (Truck Dispatch'dagi) → "Yuklarni tortish" (biriktirilgan
// Xitoy furalarining ombordagi qoldig'i yoki pekin list'i) → har qatorda ortiladigan miqdor.

const KOR = "logistika.erp_for_logistics.kz_reja";

frappe.ui.form.on("KZ Ortish Rejasi", {
	setup(frm) {
		frm.set_query("order", () => ({ filters: { docstatus: 1 } }));
	},
	refresh(frm) {
		set_kz_options(frm);
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Yuklarni tortish"), () => pull_rows(frm));
		}
		frm.set_intro(
			frm.doc.holat === "Reja" ? __("Reja tasdiqlangan — omborchi KZ Truck Loading'da shu KZ furani tanlasa, faqat shu yuklar chiqadi") : "",
			"blue"
		);
	},
	order(frm) {
		frm.set_value("kz_truck", "");
		set_kz_options(frm);
	},
	kz_truck(frm) {
		if (frm.doc.kz_truck && !(frm.doc.yuklar || []).length) pull_rows(frm);
	},
});

frappe.ui.form.on("KZ Ortish Rejasi Item", {
	reja_miqdor(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const share = row.mavjud ? (row.reja_miqdor || 0) / row.mavjud : 0;
		frappe.model.set_value(cdt, cdn, "tonna", flt((row.mavjud_tonna || 0) * share, 3));
		frappe.model.set_value(cdt, cdn, "kub", flt((row.mavjud_kub || 0) * share, 3));
	},
});

function set_kz_options(frm) {
	if (!frm.doc.order) return frm.set_df_property("kz_truck", "options", [""]);
	frappe.call(`${KOR}.kz_trucks`, { order: frm.doc.order }).then((r) => {
		const trucks = r.message || [];
		if (frm.doc.kz_truck && !trucks.includes(frm.doc.kz_truck)) trucks.push(frm.doc.kz_truck);
		frm.set_df_property("kz_truck", "options", [""].concat(trucks));
	});
}

function pull_rows(frm) {
	if (!frm.doc.order || !frm.doc.kz_truck) return frappe.msgprint(__("Avval Order va KZ furani tanlang"));
	frappe.call(`${KOR}.plan_rows`, { order: frm.doc.order, kz_truck: frm.doc.kz_truck }).then((r) => {
		const rows = r.message || [];
		frm.clear_table("yuklar");
		rows.forEach((row) => frm.add_child("yuklar", row));
		frm.refresh_field("yuklar");
		if (!rows.length) frappe.msgprint(__("Bu KZ fura uchun ortiladigan yuk topilmadi"));
	});
}
