// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

frappe.ui.form.on("Warehouse Intake", {
	onload(frm) {
		frm.fields_dict.fura.get_query = () => {
			return "logistika.erp_for_logistics.api.china_plates_on_road";
		};
		frm.set_query("order", "items", () => {
			return frm.doc.fura ? { filters: [["Order Detail Fura", "xitoy_mashina_nomeri", "=", frm.doc.fura]] } : {};
		});
		// Tushirish xarajati — faqat "Yuk tushirib olish xarajatlari" papkasidagi hisoblar.
		frm.set_query("harajat_turi", "tushirish_xarajatlari", () => ({
			query: "logistika.erp_for_logistics.xarajat_guruhlari.xarajat_hisoblari",
			filters: { guruh: "tushirish" },
		}));
	},
	// Ombor — Order Detail'dan (yuk belgilangan ombor); saqlashda server ham shuni qo'yadi.
	fura(frm) {
		if (!frm.doc.fura) return;
		frappe
			.call("logistika.erp_for_logistics.doctype.order_detail.order_detail.ombor_for_plate", { plate: frm.doc.fura })
			.then((r) => r.message && frm.set_value("ombor", r.message));
	},
	refresh(frm) {
		logistika.ombor_rasm.galereya(frm); // rasmlar bosilsa ochiladi (2026-12-10)
		logistika.ombor_pekin.panel(frm, "items"); // pekin listlar — xarajat yozuvchiga (2026-12-11)
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("📥 Pekin list'dan tortish"), () => pull_from_order_details(frm), __("Yuklar"));
		}
		logistika.ombor_xizmat.attach(frm, "tushirish_xarajatlari", "tushirish");
	},
});

function pull_from_order_details(frm) {
	if (!frm.doc.fura) {
		frappe.msgprint(__("Avval \"Fura\" tanlang."));
		return;
	}
	frappe.call({
		method: "logistika.erp_for_logistics.ombor_ledger.pull_for_warehouse_intake",
		args: { fura: frm.doc.fura },
		freeze: true,
		callback: (r) => {
			const rows = r.message || [];
			frm.clear_table("items");
			rows.forEach((data) => Object.assign(frm.add_child("items"), data));
			frm.refresh_field("items");
			update_totals(frm);
			frm.dirty();
			frappe.show_alert({ message: __("{0} qator qo'shildi", [rows.length]), indicator: "green" });
		},
	});
}

// Tushirilgan yuk jami (2026-12-02): har qator pekin list vazni/hajmi × fakt/reja (1 dan oshmaydi)
// — server (ombor_tarozi.validate_intake) bilan bir xil; saqlamasdan oldin ham ko'rinsin.
function update_totals(frm) {
	if (frm.doc.docstatus !== 0) return;
	let tonna = 0;
	let kub = 0;
	(frm.doc.items || []).forEach((r) => {
		if (!flt(r.quantity)) return;
		const frac = Math.min(flt(r.fakt_qty) / flt(r.quantity), 1);
		tonna += (flt(r.net_weight) / 1000) * frac;
		kub += flt(r.volume_cbm) * frac;
	});
	frm.set_value("jami_tonna", flt(tonna, 3));
	frm.set_value("jami_kub", flt(kub, 3));
	frm.set_value("jami_joy", flt((frm.doc.items || []).reduce((s, r) => s + flt(r.fakt_qty), 0), 3)); // 2026-12-12: jami joy (shtuk)
}

// Fakt soni pekin list'dan (reja) tortiladi; xodim faqat farqli qatorni o'zgartiradi.
frappe.ui.form.on("Warehouse Intake Item", {
	fakt_qty(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, "farq", flt(row.fakt_qty) - flt(row.quantity));
		update_totals(frm);
		// 2026-12-11: 0 joy qabul qilinmaydi (tasdiqlashda server ham to'xtatadi).
		if (flt(row.fakt_qty) <= 0)
			frappe.show_alert({ message: __("{0}-qator: fakt joy 0 bo'lmasin — kelgan sonini yozing yoki qatorni o'chiring", [row.idx]), indicator: "red" }, 7);
	},
	quantity(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, "farq", flt(row.fakt_qty) - flt(row.quantity));
		update_totals(frm);
	},
	items_remove(frm) {
		update_totals(frm);
	},
});

frappe.ui.form.on("Warehouse Intake", {
	onload(frm) {
		logistika_fill_employee(frm, "tushirgan_xodim");
	},
});

// Yangi hujjatda — kiritayotgan foydalanuvchining Employee'si (server ham to'ldiradi).
function logistika_fill_employee(frm, fieldname) {
	if (!frm.is_new() || frm.doc[fieldname]) return;
	frappe.db.get_value("Employee", { user_id: frappe.session.user, status: "Active" }, "name").then((r) => {
		if (r.message && r.message.name && !frm.doc[fieldname]) frm.set_value(fieldname, r.message.name);
	});
}
