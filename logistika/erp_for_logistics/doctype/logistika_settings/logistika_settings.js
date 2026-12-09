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
});
