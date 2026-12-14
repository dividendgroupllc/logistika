// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

frappe.ui.form.on("Logistika Settings", {
	setup(frm) {
		[
			"ichki_logistika_xarajat_guruhi",
			"tushirish_xarajat_guruhi",
			"yuklash_xarajat_guruhi",
			"dokument_xarajat_guruhi",
			"tashqi_xarajat_guruhi",
			"kutilmagan_xarajat_guruhi",
		].forEach((field) => {
			frm.set_query(field, () => ({ filters: { root_type: "Expense", is_group: 1 } }));
		});
		// JK Kassa (2026-12-14): xarajatlar guruhi — Expense guruh hisobi.
		frm.set_query("jk_kassa_xarajat_guruhi", () => ({ filters: { root_type: "Expense", is_group: 1 } }));
		frm.set_query("sugurta_xarajat_hisobi", () => ({
			filters: { root_type: "Expense", is_group: 0 },
		}));
		frm.set_query("sugurta_tolov_hisobi", () => ({
			filters: { account_type: ["in", ["Cash", "Bank"]], is_group: 0 },
		}));
		["mijoz_customer_group", "postavshik_customer_group", "haydovchi_supplier_group", "kz_haydovchi_supplier_group"].forEach((field) => {
			frm.set_query(field, () => ({ filters: { is_group: 0 } }));
		});
		const tannarx = {
			wip_ichki_hisobi: "Asset",
			wip_tushirish_hisobi: "Asset",
			wip_ortish_hisobi: "Asset",
			wip_dokument_hisobi: "Asset",
			wip_tashqi_hisobi: "Asset",
			wip_kutilmagan_hisobi: "Asset",
			fura_xarajat_hisobi: "Expense",
			kz_xarajat_hisobi: "Expense",
			daromad_hisobi: "Income",
		};
		Object.entries(tannarx).forEach(([field, root_type]) => {
			frm.set_query(field, () => ({ filters: { root_type, is_group: 0 } }));
		});
		// Xizmat hisoblari — o'z xarajat papkasidan (LD: Akt peregruz / TIR karnet, 2026-12-09).
		const xizmat = { ld_akt_peregruz_hisobi: "dokument", ld_tir_karnet_hisobi: "dokument", tushirish_harajat_turi: "tushirish", ortish_harajat_turi: "ortish" };
		Object.entries(xizmat).forEach(([field, guruh]) => {
			frm.set_query(field, () => ({ query: "logistika.erp_for_logistics.xarajat_guruhlari.xarajat_hisoblari", filters: { guruh } }));
		});
		// Ombor xizmatlari ro'yxati (2026-12-09): xizmat — qatordagi "Qayerda" papkasidan.
		frm.set_query("harajat_turi", "ombor_xizmatlari", (doc, cdt, cdn) => ({
			query: "logistika.erp_for_logistics.xarajat_guruhlari.xarajat_hisoblari",
			filters: { guruh: locals[cdt][cdn].qayerda === "Ortish" ? "ortish" : "tushirish" },
		}));
		["fura_xizmat_item", "logistika_xizmat_item"].forEach((field) => {
			frm.set_query(field, () => ({ filters: { is_stock_item: 0, disabled: 0 } }));
		});
	},
	refresh(frm) {
		// 2026-12-11: "Yuklar kuzatuvi"ni kim ko'radi — rollar shu yerdan qo'shiladi / olib tashlanadi.
		if (frappe.user.has_role("System Manager")) {
			frm.add_custom_button(__("Yuklar kuzatuvi: kim ko'radi"), () => yuklar_kuzatuvi_rollari());
		}
	},
});

function yuklar_kuzatuvi_rollari() {
	frappe.call({ method: "logistika.erp_for_logistics.sahifa_ruxsat.rollar" }).then((r) => {
		const data = r.message || { tanlangan: [], hammasi: [] };
		const d = new frappe.ui.Dialog({
			title: __("Yuklar kuzatuvi: kim ko'radi"),
			fields: [
				{ fieldtype: "HTML", options: `<div class="text-muted small">${__("Belgilangan rollardagi xodimlar sahifani ochadi. System Manager doim ko'radi.")}</div>` },
				{
					fieldname: "rollar",
					fieldtype: "MultiCheck",
					columns: 2,
					options: data.hammasi
						.filter((role) => role !== "System Manager")
						.map((role) => ({ label: __(role), value: role, checked: data.tanlangan.includes(role) })),
				},
			],
			primary_action_label: __("Saqlash"),
			primary_action(v) {
				frappe
					.call({ method: "logistika.erp_for_logistics.sahifa_ruxsat.saqlash", args: { rollar: v.rollar || [] }, freeze: true })
					.then(() => {
						d.hide();
						frappe.show_alert({ message: __("Saqlandi — xodimlar sahifani yangilasin"), indicator: "green" });
					});
			},
		});
		d.show();
	});
}
