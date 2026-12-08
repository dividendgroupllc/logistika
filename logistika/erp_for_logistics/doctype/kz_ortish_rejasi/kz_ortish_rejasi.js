// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// KZ Ortish Rejasi: KZ fura (Truck Dispatch'da qo'yilgan, hali ortilmagan) → "Yuklarni tortish" —
// shu furaga qo'yilgan HAMMA mijozlarning (2026-12-01) biriktirilgan Xitoy furalaridagi yuki
// (ombor qoldig'i yoki pekin list) → har qatorda ortiladigan miqdor; tonna, kub va fura to'lishi
// darhol qayta hisoblanadi.
// 2026-12-09: avval reja — Order'larni tanlab yo'ldagi (pekin list) va ombordagi yuklar jamlanadi, jami
// tonna/kub chiqadi; keyin shunga qarab Truck Dispatch (KZ fura) biriktiriladi. Yuk chiqish joyi — Settings.

const KOR = "logistika.erp_for_logistics.kz_reja";

frappe.ui.form.on("KZ Ortish Rejasi", {
	setup(frm) {
		frm.set_query("truck_dispatch", () => ({ filters: { mashina_raqami: ["is", "set"] } }));
	},
	refresh(frm) {
		set_departure_options(frm);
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
	truck_dispatch(frm) {
		if (!frm.doc.truck_dispatch) return;
		frappe.db.get_value("Truck Dispatch", frm.doc.truck_dispatch, ["mashina_raqami", "tonna", "kub"]).then((r) => {
			const td = r.message || {};
			frm.set_value("kz_truck", td.mashina_raqami || "");
			frm.set_value("kz_tonna", td.tonna || 0);
			frm.set_value("kz_kub", td.kub || 0);
			if (!(frm.doc.yuklar || []).length) pull_rows(frm);
			else recompute(frm);
		});
	},
	chiqish_joyi(frm) {
		const point = (frm._points || []).find((p) => p.nomi === frm.doc.chiqish_joyi);
		frm.set_value("chiqish_joyi_xitoycha", point ? point.nomi_xitoycha : "");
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

function set_departure_options(frm) {
	frappe.call(`${KOR}.departure_points`).then((r) => {
		frm._points = r.message || [];
		const names = frm._points.map((p) => p.nomi);
		if (frm.doc.chiqish_joyi && !names.includes(frm.doc.chiqish_joyi)) names.push(frm.doc.chiqish_joyi);
		frm.set_df_property("chiqish_joyi", "options", [""].concat(names));
	});
}

function pull_rows(frm) {
	if (frm.doc.kz_truck) return load_rows(frm, { kz_truck: frm.doc.kz_truck });
	// KZ fura hali yo'q — Order'larni tanlab, ularning hamma yuki jamlanadi.
	const d = new frappe.ui.Dialog({
		title: __("Qaysi Order'lar yukini jamlaymiz?"),
		fields: [
			{
				fieldname: "orders",
				fieldtype: "MultiSelectList",
				label: __("Order"),
				reqd: 1,
				get_data: (txt) => frappe.db.get_link_options("Order", txt, { docstatus: 1 }),
			},
		],
		primary_action_label: __("Jamlash"),
		primary_action(v) {
			d.hide();
			load_rows(frm, { orders: JSON.stringify(v.orders || []) });
		},
	});
	d.show();
}

function load_rows(frm, args) {
	frappe.call(`${KOR}.plan_rows`, args).then((r) => {
		const rows = r.message || [];
		frm.clear_table("yuklar");
		rows.forEach((row) => frm.add_child("yuklar", row));
		frm.refresh_field("yuklar");
		recompute(frm);
		if (!rows.length) frappe.msgprint(__("Ortiladigan yuk topilmadi"));
	});
}
