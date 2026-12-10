// Ombor xizmatlari xarajati (2026-11-30): submit qilingan Warehouse Intake / KZ Truck Loading'ga
// xarajatni Xitoy ichki logistikasi kiritadi (omborchi bu maydonlarni ko'rmaydi). Xarajat
// kontragentga (Supplier) qarz bo'lib, Order tannarxiga o'tadi. Har xizmat qatorida o'z kontragenti
// (2026-12-07); 2026-12-10 dan hujjatdagi umumiy kontragent yo'q — qatorga Settings'dagi xizmat
// kontragenti o'zi qo'yiladi.

frappe.provide("logistika.ombor_xizmat");

logistika.ombor_xizmat.attach = function (frm, table, guruh) {
	if (frm.doc.docstatus !== 1 || !frappe.perm.has_perm(frm.doctype, 1, "write")) return;
	frm.add_custom_button(__("💵 Xarajatlarni kiritish"), () =>
		frappe.call("logistika.erp_for_logistics.ombor_xizmat.cost_defaults", { doctype: frm.doctype }).then((r) => open_dialog(r.message || {}))
	);

	// 2026-12-09: Settings'dagi xizmatlar ro'yxati (xizmat -> kontragent) — bo'sh hujjatda har xizmat qatori
	// o'zi chiqadi, summani kirituvchi yozadi (summasi yo'q qatorlar saqlanmaydi); kontragent ro'yxatdan.
	function open_dialog(defaults) {
		const xizmatlar = defaults.xizmatlar || [];
		const rows = (frm.doc[table] || []).map((r) => ({ harajat_turi: r.harajat_turi, summa: r.summa, kontragent: r.kontragent, izoh: r.izoh }));
		if (!rows.length) xizmatlar.forEach((x) => rows.push({ harajat_turi: x.harajat_turi, kontragent: x.kontragent }));
		const d = new frappe.ui.Dialog({
			title: __("Xarajatlar — {0}", [frm.doc.name]),
			size: "large",
			fields: [
				{ fieldname: "valyuta", fieldtype: "Link", options: "Currency", label: __("Xarajatlar valyutasi"), default: frm.doc.valyuta },
				{ fieldname: "sb", fieldtype: "Section Break" },
				{
					fieldname: "xarajatlar",
					fieldtype: "Table",
					label: __("Xarajatlar"),
					in_place_edit: true,
					data: rows,
					fields: [
						{
							fieldname: "harajat_turi",
							fieldtype: "Link",
							options: "Account",
							label: __("Harajat turi"),
							in_list_view: 1,
							get_query: () => ({ query: "logistika.erp_for_logistics.xarajat_guruhlari.xarajat_hisoblari", filters: { guruh: guruh } }),
						},
						{ fieldname: "summa", fieldtype: "Float", label: __("Summa"), in_list_view: 1 },
						{ fieldname: "kontragent", fieldtype: "Link", options: "Supplier", label: __("Kontragent"), in_list_view: 1, description: __("Bo'sh bo'lsa — Settings'dagi shu xizmat kontragenti") },
						{ fieldname: "izoh", fieldtype: "Data", label: __("Izoh"), in_list_view: 1 },
					],
				},
			],
			primary_action_label: __("Saqlash"),
			primary_action(values) {
				frappe
					.call({
						method: "logistika.erp_for_logistics.ombor_xizmat.save_costs",
						args: {
							doctype: frm.doctype,
							name: frm.doc.name,
							valyuta: values.valyuta,
							xarajatlar: JSON.stringify(values.xarajatlar || []),
						},
						freeze: true,
					})
					.then(() => {
						d.hide();
						frm.reload_doc();
						frappe.show_alert({ message: __("Xarajatlar saqlandi va tannarxga yozildi"), indicator: "green" });
					});
			},
		});
		d.show();
	}
};

// Formadagi xarajat jadvali (2026-12-10): xizmat (harajat turi) tanlanishi bilan Settings'dagi shu xizmat
// kontragenti qatorga darhol qo'yiladi (saqlashda server ham qo'yadi — bu faqat ko'rinishi uchun).
logistika.ombor_xizmat._xizmatlar = {};
frappe.ui.form.on("Ombor Xarajati Item", {
	harajat_turi(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.harajat_turi || row.kontragent || !frappe.perm.has_perm(frm.doctype, 1, "write")) return;
		const cache = logistika.ombor_xizmat._xizmatlar;
		const load = cache[frm.doctype]
			? Promise.resolve(cache[frm.doctype])
			: frappe.xcall("logistika.erp_for_logistics.ombor_xizmat.cost_defaults", { doctype: frm.doctype }).then((r) => (cache[frm.doctype] = r || {}));
		load.then((defaults) => {
			const hit = (defaults.xizmatlar || []).find((x) => x.harajat_turi === row.harajat_turi && x.kontragent);
			if (hit && !row.kontragent) frappe.model.set_value(cdt, cdn, "kontragent", hit.kontragent);
		});
	},
});
