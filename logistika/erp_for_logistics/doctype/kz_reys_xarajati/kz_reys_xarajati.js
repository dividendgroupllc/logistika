// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// KZ reys puli (2026-12-06): haydovchi bilan kelishilgan summa, sug'urta (har reysda qo'lda, 2026-12-07) va
// "Sotuv" — KZ Transit'dan shu yerga ko'chgan.

frappe.ui.form.on("KZ Reys Xarajati", {
	setup(frm) {
		frm.set_query("tolov_hisobi", () => ({
			filters: { account_type: ["in", ["Cash", "Bank"]], is_group: 0 },
		}));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.fakt_yetib_borgan && !frm.doc.sales_invoice && !frm.is_dirty()) {
			frm.add_custom_button(__("Sotuv"), () => open_sale_dialog(frm), __("Create"));
		}
		if (!flt(frm.doc.sugurta_summa) && !frm.doc.fakt_yetib_borgan) {
			frm.set_intro(__("Bu reysning sug'urta summasini kiriting (sug'urta bo'lmasa — 0 qoldiring)"), "blue");
		}
		if (!flt(frm.doc.haydovchi_summasi)) {
			frm.set_intro(__("Haydovchi bilan kelishilgan summani kiriting — saqlanishi bilan qarz bo'lib yoziladi"), "orange");
			setTimeout(() => frm.get_field("haydovchi_summasi") && frm.get_field("haydovchi_summasi").$input && frm.get_field("haydovchi_summasi").$input.focus(), 300);
		}
	},
});

function open_sale_dialog(frm) {
	const method = "logistika.erp_for_logistics.doctype.kz_reys_xarajati.kz_reys_xarajati.";
	frappe.call({ method: method + "sotuv_malumoti", args: { name: frm.doc.name }, freeze: true }).then((r) => {
		const info = r.message || {};
		const unit = info.olchov === "Kub" ? "m³" : __("t");
		const rows = (info.rows || [])
			.map((row) => `<tr><td>${frappe.utils.escape_html(row.order_detail)}</td><td class="text-right">${format_number(info.olchov === "Kub" ? row.kub : row.tonna, null, 3)} ${unit}</td></tr>`)
			.join("");
		const d = new frappe.ui.Dialog({
			title: __("Sotuv") + ": " + frappe.utils.escape_html(info.mijoz || frm.doc.order),
			fields: [
				{
					fieldtype: "HTML",
					options: `<table class="table table-bordered table-sm" style="margin-bottom:8px">${rows}</table>${sale_costs_html(info)}`,
				},
				{ fieldname: "sana", fieldtype: "Date", label: __("Sana"), default: frappe.datetime.get_today(), reqd: 1 },
				{
					fieldname: "summa",
					fieldtype: "Currency",
					label: __("Sotuv summasi") + ` (${info.valyuta})`,
					options: "valyuta",
					reqd: 1,
					onchange: () => show_sale_profit(d, info),
				},
				{ fieldname: "valyuta", fieldtype: "Link", options: "Currency", default: info.valyuta, hidden: 1 },
				{ fieldname: "foyda_html", fieldtype: "HTML" },
			],
			primary_action_label: __("Tasdiqlash"),
			primary_action(values) {
				if (!(values.summa > 0)) {
					frappe.msgprint(__("Sotuv summasini kiriting"));
					return;
				}
				d.get_primary_btn().prop("disabled", true);
				frappe
					.call({ method: method + "sotuv_yaratish", args: { name: frm.doc.name, summa: values.summa, sana: values.sana }, freeze: true })
					.then((res) => {
						d.hide();
						frappe.show_alert({ message: __("Sales Invoice yaratildi: {0}", [res.message]), indicator: "green" });
						frm.reload_doc();
					})
					.always(() => d.get_primary_btn().prop("disabled", false));
			},
		});
		d.show();
		show_sale_profit(d, info);
	});
}

// Sotuv oynasi (2026-12-06): tannarx guruhlar bo'yicha, mijoz to'laydigan eksport hujjati va
// kiritilgan summadan qolayotgan foyda.
function sale_costs_html(info) {
	const money = (v) => format_currency(v || 0, info.kompaniya_valyutasi);
	const lines = (info.xarajatlar || [])
		.map((x) => `<tr><td>${frappe.utils.escape_html(x.label)}</td><td class="text-right">${money(x.summa)}</td></tr>`)
		.join("");
	const exports = (info.eksport_hujjati || [])
		.map(
			(x) => `<tr><td>${__("Xitoy eksport hujjati (mijoz to'laydi)")}: ${frappe.utils.escape_html(x.name)}</td>
				<td class="text-right">${format_currency(x.summa, x.valyuta)}</td></tr>`
		)
		.join("");
	return `<div class="text-muted small" style="margin-bottom:4px">${__("Tannarx (aktivdan xarajatga o'tadi)")}</div>
		<table class="table table-sm" style="margin-bottom:8px">
			${lines || `<tr><td colspan="2" class="text-muted">${__("Xarajat yozilmagan")}</td></tr>`}
			<tr style="font-weight:600"><td>${__("Jami tannarx")}</td><td class="text-right">${money(info.tannarx)}</td></tr>
			${exports}
		</table>`;
}

function show_sale_profit(d, info) {
	const field = d.get_field("foyda_html");
	if (!field) return;
	const summa = flt(d.get_value("summa"));
	if (!summa) {
		field.$wrapper.html("");
		return;
	}
	if (!info.kurs) {
		field.$wrapper.html(
			`<div class="text-warning">${__("{0} → {1} kursi topilmadi — foyda hisoblanmadi", [info.kompaniya_valyutasi, info.valyuta])}</div>`
		);
		return;
	}
	const money = (v) => format_currency(v, info.valyuta);
	const profit = summa - flt(info.tannarx) * flt(info.kurs);
	const color = (v) => (v >= 0 ? "var(--green-600)" : "var(--red-600)");
	let html = `<div style="font-size:15px;font-weight:600;color:${color(profit)}">${__("Qolayotgan foyda")}: ${money(profit)}</div>`;
	const extra = (info.eksport_hujjati || []).reduce((sum, x) => sum + flt(x.summa_sotuv), 0);
	if (extra) {
		const total = profit + extra;
		html += `<div style="color:${color(total)}">${__("Eksport hujjati bilan")}: ${money(total)}</div>`;
	}
	field.$wrapper.html(html);
}
