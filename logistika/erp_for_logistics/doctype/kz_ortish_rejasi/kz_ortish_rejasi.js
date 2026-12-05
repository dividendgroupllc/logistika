// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// KZ Ortish Rejasi: KZ fura (Truck Dispatch'da qo'yilgan, hali ortilmagan) → "Yuklarni tortish" —
// shu furaga qo'yilgan HAMMA mijozlarning (2026-12-01) biriktirilgan Xitoy furalaridagi yuki
// (ombor qoldig'i yoki pekin list) → har qatorda ortiladigan miqdor; tonna, kub va fura to'lishi
// darhol qayta hisoblanadi.

const KOR = "logistika.erp_for_logistics.kz_reja";

frappe.ui.form.on("KZ Ortish Rejasi", {
	refresh(frm) {
		set_kz_options(frm);
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Yuklarni tortish"), () => pull_rows(frm));
		}
		// 2026-12-05: 3D sxema rejada — fura ichida har joy qayerda, nima sig'madi.
		if (!frm.is_new()) {
			frm.add_custom_button(__("3D sxema"), () => {
				const open = () => {
					frappe.route_options = { kz_ortish_rejasi: frm.doc.name };
					frappe.set_route("load-optimizer");
				};
				frm.is_dirty() ? frm.save().then(open) : open();
			});
		}
		frm.set_intro(
			frm.doc.holat === "Reja" ? __("Reja tasdiqlangan — omborchi KZ Truck Loading'da shu KZ furani tanlasa, faqat shu yuklar chiqadi") : "",
			"blue"
		);
	},
	kz_truck(frm) {
		if (!frm.doc.kz_truck) return;
		frappe.db.get_value("Truck Dispatch", { mashina_raqami: frm.doc.kz_truck }, ["tonna", "kub"]).then((r) => {
			const cap = r.message || {};
			frm.set_value("kz_tonna", cap.tonna || 0);
			frm.set_value("kz_kub", cap.kub || 0);
			if (!(frm.doc.yuklar || []).length) pull_rows(frm);
			else recompute(frm);
		});
	},
});

frappe.ui.form.on("KZ Ortish Rejasi Item", {
	reja_miqdor(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const share = row.mavjud ? (row.reja_miqdor || 0) / row.mavjud : 0;
		frappe.model.set_value(cdt, cdn, "tonna", flt((row.mavjud_tonna || 0) * share, 3));
		frappe.model.set_value(cdt, cdn, "kub", flt((row.mavjud_kub || 0) * share, 3));
		recompute(frm);
	},
	yuklar_remove(frm) {
		recompute(frm);
	},
});

function recompute(frm) {
	const rows = frm.doc.yuklar || [];
	const tonna = rows.reduce((s, r) => s + flt(r.tonna), 0);
	const kub = rows.reduce((s, r) => s + flt(r.kub), 0);
	frm.set_value("jami_tonna", flt(tonna, 3));
	frm.set_value("jami_kub", flt(kub, 3));
	frm.set_value("toldirish_foiz", frm.doc.kz_tonna ? flt((tonna / frm.doc.kz_tonna) * 100, 1) : 0);
	frm.set_value("toldirish_kub_foiz", frm.doc.kz_kub ? flt((kub / frm.doc.kz_kub) * 100, 1) : 0);
}

function set_kz_options(frm) {
	frappe.call("logistika.erp_for_logistics.api.open_kz_trucks").then((r) => {
		const trucks = (r.message || []).map((t) => t.kz_truck);
		if (frm.doc.kz_truck && !trucks.includes(frm.doc.kz_truck)) trucks.push(frm.doc.kz_truck);
		frm.set_df_property("kz_truck", "options", [""].concat(trucks));
	});
}

function pull_rows(frm) {
	if (!frm.doc.kz_truck) return frappe.msgprint(__("Avval KZ furani tanlang"));
	frappe.call(`${KOR}.plan_rows`, { kz_truck: frm.doc.kz_truck }).then((r) => {
		const rows = r.message || [];
		frm.clear_table("yuklar");
		rows.forEach((row) => frm.add_child("yuklar", row));
		frm.refresh_field("yuklar");
		recompute(frm);
		if (!rows.length) frappe.msgprint(__("Bu KZ fura uchun ortiladigan yuk topilmadi"));
	});
}
