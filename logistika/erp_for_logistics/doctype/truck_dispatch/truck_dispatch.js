// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

// KZ fura mijoz Order'iga umumiy qo'yiladi; pastda Order'ning barcha yuklari (yo'lda yoki
// omborda) faqat ko'rish uchun. Haydovchi → "Yangi yaratish": ism, mashina raqami, telefon —
// raqam va telefon pastdagi (o'qish uchun) maydonlarga o'zi tushadi.
// 2026-12-09: "KZ ortish rejasi" tanlansa — Order rejadagi birinchi mijozga o'zi qo'yiladi, Xitoy
// furalar rejadan olinadi; saqlanganda shu mashina rejadagi boshqa mijozlarga ham o'zi yoziladi.

const TD_DUPLICATE_LABEL = "Bu Order va KZ fura uchun Truck Dispatch";

frappe.ui.form.on("Truck Dispatch", {
	setup(frm) {
		frm.set_query("order", () => ({ filters: { docstatus: 1 } }));
		// 2026-12-11: reja mashinasiz tasdiqlanadi — hali Truck Dispatch'i yo'q (qoralama yoki tasdiqlangan) rejalar.
		frm.set_query("ortish_rejasi", () => ({ filters: [["docstatus", "<", 2], ["truck_dispatch", "is", "not set"]] }));
		// KZ fura — faqat KZ turlari (Xitoy turlari Order Detail'da tanlanadi).
		frm.set_query("truck_type", () => ({ filters: { davlat: "KZ" } }));
		frm.set_query("haydovchi_ismi", () => {
			const group = frm._kz_driver_group;
			return group ? { filters: { supplier_group: group } } : {};
		});
	},
	onload(frm) {
		frappe.db
			.get_single_value("Logistika Settings", "kz_haydovchi_supplier_group")
			.then((group) => (frm._kz_driver_group = group));
	},
	refresh(frm) {
		logistika.quick_create.attach(frm, "haydovchi_ismi", "kz_haydovchi");
		render_order_cargo(frm);
		render_reys(frm); // shu KZ fura reysining hamma yuki (2026-12-12)
		td_rasmlar(frm); // hujjat fayli ostida 10 tagacha rasm (2026-12-14)
		if (frm.doc.ortish_rejasi) {
			if (frm.is_new() && !frm.doc.order) frm.trigger("ortish_rejasi");
			frm.set_intro(__("Bu mashina {0} rejasiga biriktirilgan: Xitoy furalar rejadan olinadi, haydovchi va mashina rejadagi hamma mijozlarga o'zi yoziladi", [frappe.utils.escape_html(frm.doc.ortish_rejasi)]), "blue");
		} else if (frm.doc.order) {
			frm.add_custom_button(__("🚚 Xitoy furalarni biriktirish"), () => pick_china_trucks(frm));
		}
	},
	hujjat_rasmlari_remove(frm) {
		logistika.ombor_rasm.galereya(frm, "hujjat_rasmlari");
	},
	ortish_rejasi(frm) {
		if (!frm.doc.ortish_rejasi) return;
		frappe.db.get_value("KZ Ortish Rejasi", frm.doc.ortish_rejasi, "orderlar").then((r) => {
			const orders = ((r.message && r.message.orderlar) || "").split(",").map((o) => o.trim()).filter(Boolean);
			if (!orders.length) {
				frappe.msgprint(__("Rejada yuk yo'q — avval rejaga yuk qo'shing"));
				return;
			}
			if (!orders.includes(frm.doc.order)) frm.set_value("order", orders[0]);
		});
	},
	order(frm) {
		render_order_cargo(frm);
		check_duplicate(frm);
	},
	mashina_raqami(frm) {
		check_duplicate(frm);
	},
});

function check_duplicate(frm) {
	if (!frm.is_new() || !frm.doc.order || !frm.doc.mashina_raqami) return;
	logistika.duplicate_warning.check(frm, { order: frm.doc.order, mashina_raqami: frm.doc.mashina_raqami }, TD_DUPLICATE_LABEL);
}

const HOLAT_COLORS = { Zavodda: "gray", "Yo'lda": "blue", Omborda: "orange", Yuklangan: "purple", Yetkazilgan: "green" };

function render_order_cargo(frm) {
	const $wrapper = frm.fields_dict.yuklar_html && frm.fields_dict.yuklar_html.$wrapper;
	if (!$wrapper) return;
	if (!frm.doc.order) {
		$wrapper.html(`<div class="text-muted">${__("Avval Order tanlang")}</div>`);
		return;
	}
	frappe
		.call("logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch.order_cargo", { order: frm.doc.order })
		.then((r) => {
			const rows = r.message || [];
			if (!rows.length) {
				$wrapper.html(`<div class="text-muted">${__("Bu Order'da hali yuk (Order Detail) yo'q")}</div>`);
				return;
			}
			const esc = frappe.utils.escape_html;
			const body = rows
				.map(
					(row) => `<tr>
						<td><a href="/app/order-detail/${encodeURIComponent(row.order_detail)}">${esc(row.order_detail)}</a></td>
						<td><span class="indicator-pill ${HOLAT_COLORS[row.holat] || "gray"}">${esc(__(row.holat))}</span></td>
						<td>${esc(row.furalar || "-")}</td>
						<td class="text-right">${format_number(row.tonna, null, 2)}</td>
						<td class="text-right">${format_number(row.kub, null, 2)}</td>
					</tr>`
				)
				.join("");
			$wrapper.html(`<table class="table table-bordered table-sm">
				<thead><tr><th>${__("Yuk")}</th><th>${__("Holati")}</th><th>${__("Xitoy fura")}</th>
				<th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th></tr></thead>
				<tbody>${body}</tbody></table>`);
		});
}

// 2026-11-30: KZ fura aniq Xitoy furalarga biriktiriladi — belgilash, sig'imga qarab avtomatik
// tanlash, jonli to'lish foizi. Boshqa KZ furaga biriktirilgan yoki allaqachon ortilgan fura
// belgilanmaydi (ko'rinadi, lekin o'chiq).
const TD = "logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch";

function pick_china_trucks(frm) {
	const current = frm.is_new() ? null : frm.doc.name;
	frappe.call(`${TD}.china_trucks`, { order: frm.doc.order, current }).then((r) => {
		const trucks = r.message || [];
		if (!trucks.length) return frappe.msgprint(__("Bu Order'da Xitoy fura yo'q"));
		const chosen = new Set((frm.doc.xitoy_furalar || []).map((row) => row.china_truck));
		const esc = frappe.utils.escape_html;
		const d = new frappe.ui.Dialog({
			title: __("Xitoy furalar — {0}", [frm.doc.mashina_raqami || __("KZ fura")]),
			size: "large",
			fields: [{ fieldtype: "HTML", fieldname: "body" }],
			primary_action_label: __("Biriktirish"),
			primary_action() {
				frm.clear_table("xitoy_furalar");
				trucks.filter((t) => chosen.has(t.plate)).forEach((t) => frm.add_child("xitoy_furalar", { china_truck: t.plate, tonna: t.tonna, kub: t.kub }));
				frm.refresh_field("xitoy_furalar");
				frm.dirty();
				d.hide();
			},
		});
		d.add_custom_action(__("⚡ Sig'adiganlarini tanlash"), () => {
			if (!frm.doc.tonna) return frappe.msgprint(__("Avval KZ fura turini tanlang (tonnaji kerak)"));
			frappe.call(`${TD}.suggest_china_trucks`, { order: frm.doc.order, tonna: frm.doc.tonna, kub: frm.doc.kub || 0, current, kz_truck: frm.doc.mashina_raqami || null }).then((s) => {
				chosen.clear();
				(s.message || []).forEach((p) => chosen.add(p));
				draw();
			});
		});
		const pct = (v, cap) => (cap ? Math.round((v / cap) * 1000) / 10 : 0);
		function draw() {
			const t = trucks.filter((x) => chosen.has(x.plate));
			// Shu KZ furadagi boshqa mijozlar yuki ham hisobga (2026-12-01).
			const other_t = flt(frm.doc.boshqa_mijozlar_tonna), other_k = flt(frm.doc.boshqa_mijozlar_kub);
			const tonna = t.reduce((a, x) => a + x.tonna, 0) + other_t;
			const kub = t.reduce((a, x) => a + x.kub, 0) + other_k;
			const p = pct(tonna, frm.doc.tonna);
			const rows = trucks
				.map((x) => {
					// 2026-12-03: boshqa KZ furaga biriktirilgan fura ham tanlanadi (bo'lib ortish); faqat to'liq
					// ortilgani yopiq. Qisman ortilganda — omborda qolgan tonna/kub.
					const blocked = x.ortilgan;
					const notes = [];
					if (x.ortilgan) notes.push(__("ortilgan"));
					if (x.qisman) notes.push(__("qisman ortilgan — qolgani"));
					if (x.band.length) notes.push(__("bo'lib ortiladi: {0}", [x.band.join(", ")]));
					const note = notes.join("; ");
					return `<tr class="${blocked ? "text-muted" : ""}">
						<td><input type="checkbox" data-plate="${esc(x.plate)}" ${chosen.has(x.plate) ? "checked" : ""} ${blocked && !chosen.has(x.plate) ? "disabled" : ""}></td>
						<td><b>${esc(x.plate)}</b><div class="small text-muted">${esc(x.order_details.join(", "))}</div></td>
						<td class="text-right">${format_number(x.tonna, null, 2)}</td>
						<td class="text-right">${format_number(x.kub, null, 2)}</td>
						<td class="small">${esc(note)}</td></tr>`;
				})
				.join("");
			d.fields_dict.body.$wrapper.html(`
				<div class="mb-2">${__("Sig'im")}: <b>${format_number(frm.doc.tonna || 0, null, 2)} t · ${format_number(frm.doc.kub || 0, null, 2)} m³</b> —
					${__("tanlangan")}: <b>${format_number(tonna, null, 2)} t · ${format_number(kub, null, 2)} m³</b>
					${other_t ? `<span class="text-muted">(${__("boshqa mijozlar")}: ${format_number(other_t, null, 2)} t)</span>` : ""}
					(<b class="${p > 100 ? "text-danger" : ""}">${p}%</b>${frm.doc.kub ? `, ${__("kub")} ${pct(kub, frm.doc.kub)}%` : ""})</div>
				<div class="progress mb-3" style="height:8px"><div class="progress-bar ${p > 100 ? "bg-danger" : ""}" style="width:${Math.min(p, 100)}%"></div></div>
				<table class="table table-bordered table-sm"><thead><tr><th></th><th>${__("Xitoy fura")}</th>
				<th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`);
			d.fields_dict.body.$wrapper.find("input[data-plate]").on("change", (e) => {
				const plate = e.target.dataset.plate;
				e.target.checked ? chosen.add(plate) : chosen.delete(plate);
				draw();
			});
		}
		draw();
		d.show();
	});
}

// Bitta KZ fura reysi — hamma yuk (2026-12-12): bir KZ furada bir nechta Order (bir mijozning ikki zakazi ham) bo'lsa,
// Truck Dispatch har Order uchun alohida — shu yerda reysning hamma Order'i, Xitoy furasi va yuki, boshqa Truck Dispatch'lar.
function render_reys(frm) {
	frm.dashboard.parent.find(".td-reys").remove();
	if (frm.is_new() || !frm.doc.mashina_raqami) return;
	frappe.call({ method: "logistika.erp_for_logistics.kz_reja.reys", args: { td_name: frm.doc.name } }).then((r) => {
		const d = r.message || {};
		const rows = d.yuklar || [];
		frm.dashboard.parent.find(".td-reys").remove();
		if (!rows.length) return;
		const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
		const link = (dt, name) => (name ? `<a href="/app/${frappe.router.slug(dt)}/${encodeURIComponent(name)}">${esc(name)}</a>` : "—");
		const n = (v, p = 3) => format_number(v || 0, null, p);
		const orders = [...new Set(rows.map((x) => x.order))];
		const body = `<table class="table table-bordered table-sm" style="margin: 0;">
			<thead><tr><th>${__("Order")}</th><th>${__("Xitoy fura")}</th><th class="text-right">${__("Joy")}</th>
				<th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th><th>${__("Truck Dispatch")}</th></tr></thead>
			<tbody>${rows
				.map(
					(x) => `<tr${x.td === frm.doc.name ? ' style="font-weight: 600;"' : ""}><td>${link("Order", x.order)}</td><td>${esc(x.china_truck)}</td>
					<td class="text-right">${x.joy ? n(x.joy, 0) : "—"}</td><td class="text-right">${n(x.tonna)}</td><td class="text-right">${n(x.kub)}</td>
					<td>${x.td === frm.doc.name ? `${esc(x.td)} (${__("shu hujjat")})` : link("Truck Dispatch", x.td)}</td></tr>`
				)
				.join("")}</tbody>
			<tfoot><tr><th colspan="3">${__("Jami")} · ${__("{0} ta Order, {1} ta Xitoy fura", [orders.length, rows.length])}</th>
				<th class="text-right">${n(d.jami_tonna)}</th><th class="text-right">${n(d.jami_kub)}</th>
				<th>${d.toldirish != null ? `${__("To'lishi")}: ${n(d.toldirish, 1)}%` : ""}${d.toldirish_kub != null ? ` · ${n(d.toldirish_kub, 1)}% ${__("kub")}` : ""}</th></tr></tfoot>
		</table>`;
		const title = d.reja ? __("Shu KZ fura reysi — hamma yuk (reja {0})", [d.reja]) : __("Shu KZ fura reysi — hamma yuk");
		frm.dashboard.add_section(body, title, "td-reys");
		frm.dashboard.show();
	});
}

// Hujjat rasmlari (2026-12-14): hujjat fayli ostida 10 tagacha rasm — "Rasmlarni tanlash" bilan bir yo'la bir nechtasi
// (yopiq fayl, shu Truck Dispatch'ga biriktiriladi; yangi hujjat avval saqlanadi). Tepada kichik rasmlar.
const TD_MAX_RASM = 10;

function td_rasmlar(frm) {
	const field = frm.fields_dict.hujjat_rasmlari;
	if (!field) return;
	logistika.ombor_rasm.galereya(frm, "hujjat_rasmlari");
	if (frm.doc.docstatus === 2 || !frappe.model.can_write(frm.doctype)) return;
	field.grid.add_custom_button(__("🖼️ Rasmlarni tanlash"), () => {
		const open = () => {
			const free = TD_MAX_RASM - (frm.doc.hujjat_rasmlari || []).length;
			if (free <= 0) return frappe.msgprint(__("Hujjat rasmlari {0} tadan ko'p bo'lmasin", [TD_MAX_RASM]));
			new frappe.ui.FileUploader({
				doctype: frm.doctype,
				docname: frm.doc.name,
				folder: "Home/Attachments",
				allow_multiple: true,
				make_attachments_public: false,
				restrictions: { allowed_file_types: ["image/*"], max_number_of_files: free },
				on_success(file) {
					if ((frm.doc.hujjat_rasmlari || []).length >= TD_MAX_RASM) return;
					frm.add_child("hujjat_rasmlari", { rasm: file.file_url });
					frm.refresh_field("hujjat_rasmlari");
					logistika.ombor_rasm.galereya(frm, "hujjat_rasmlari");
					frm.dirty();
				},
			});
		};
		frm.is_new() || frm.is_dirty() ? frm.save().then(open) : open();
	});
}
