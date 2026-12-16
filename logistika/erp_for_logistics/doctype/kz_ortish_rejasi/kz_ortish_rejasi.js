// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// KZ Ortish Rejasi (2026-12-09) — avval reja, keyin mashina:
//   1) "➕ Yuk qo'shish": hamma mijozlarning ombordagi va yo'ldagi (Xitoy furadagi) yuklari bitta
//      ro'yxatda — belgilanganlari rejaga qo'shiladi, jami tonna/kub darhol ko'rinadi;
//   2) "🚛 Mashina biriktirish": Truck Dispatch ochiladi (shu reja tanlangan) — haydovchi/mashina
//      kiritiladi, u rejadagi hamma mijozlarga o'zi qo'yiladi, rejaga KZ fura va to'lish foizi yoziladi;
//   3) "Tasdiqlash" — omborchi ortishda faqat shu reja yuklarini oladi.
// Har qatorda ortiladigan miqdorni kamaytirish mumkin; tonna, kub va to'lish qayta hisoblanadi.

const KOR = "logistika.erp_for_logistics.kz_reja";

frappe.ui.form.on("KZ Ortish Rejasi", {
	refresh(frm) {
		set_departure_options(frm);
		show_steps(frm);
		warn_no_destination(frm);
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button("➕ " + __("Yuk qo'shish"), () => add_cargo(frm)).addClass("btn-primary");
		}
		// 2026-12-11: rejani tuzgan xodim tasdiqlaydi; mashinani keyin Tashqi logistika biriktiradi.
		if (frm.doc.docstatus === 1 && !frm.doc.truck_dispatch && frappe.model.can_create("Truck Dispatch")) {
			frm.add_custom_button("🚛 " + __("Truck Dispatch yaratish"), () => attach_truck(frm)).addClass("btn-primary");
		}
		if (frm.doc.truck_dispatch) {
			frm.add_custom_button("🚛 " + __("Truck Dispatch"), () => frappe.set_route("Form", "Truck Dispatch", frm.doc.truck_dispatch));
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

// 2026-12-11 (prod KOR-2026-00010): Order'da shahar / yetkazish sanasi yozilmagan bo'lsa — "Qayerga" va
// "Yetkazish sanasi" bo'sh qoladi; sababi va qaysi Order'ni to'ldirish kerakligi ko'rinsin.
function warn_no_destination(frm) {
	const missing = (frm.doc.__onload || {}).yetkazish_yoq || [];
	if (!missing.length) return;
	const what = { shahar: __("shahar"), sana: __("yetkazish sanasi") };
	const list = missing
		.map((m) => `<a href="/app/order/${encodeURIComponent(m.order)}">${frappe.utils.escape_html(m.order)}</a> — ${m.yoq.map((k) => what[k]).join(", ")}`)
		.join("; ");
	frm.dashboard.add_comment(
		"⚠️ " + __("Order'da yozilmagan: {0}. Order'ni ochib to'ldiring (\"Update\") — reja o'zi yangilanadi.", [list]),
		"yellow",
		true
	);
}

// Qaysi qadamdamiz — formaning tepasida.
function show_steps(frm) {
	const d = frm.doc;
	const has_rows = (d.yuklar || []).length > 0;
	const step = (done, now, text) => `<span style="margin-right:14px;${now ? "font-weight:600" : done ? "" : "opacity:.55"}">${done ? "✅" : now ? "👉" : "◻️"} ${text}</span>`;
	const tons = has_rows ? ` (${format_number(d.jami_tonna, null, 2)} t · ${format_number(d.jami_kub, null, 2)} m³)` : "";
	const truck = d.kz_truck ? ` (${frappe.utils.escape_html(d.kz_truck)}, ${format_number(d.toldirish_foiz, null, 1)}%)` : "";
	const html = [
		step(has_rows, !has_rows, __("1. Yuk qo'shish") + tons),
		step(d.docstatus === 1, has_rows && d.docstatus === 0, __("2. Tasdiqlash")),
		step(!!d.kz_truck, d.docstatus === 1 && !d.kz_truck, __("3. Truck Dispatch (mashina)") + truck),
		step(d.holat === "Ortildi", d.docstatus === 1 && !!d.kz_truck && d.holat !== "Ortildi", __("4. Omborchi ortadi")),
	].join("");
	frm.set_intro(html, "blue");
}

function recompute(frm) {
	const rows = frm.doc.yuklar || [];
	const tonna = rows.reduce((s, r) => s + flt(r.tonna), 0);
	const kub = rows.reduce((s, r) => s + flt(r.kub), 0);
	frm.set_value("jami_tonna", flt(tonna, 3));
	frm.set_value("jami_kub", flt(kub, 3));
	frm.set_value("jami_joy", flt(rows.reduce((s, r) => s + flt(r.reja_miqdor), 0), 3)); // 2026-12-12: jami joy (shtuk)
	frm.set_value("toldirish_foiz", frm.doc.kz_tonna ? flt((tonna / frm.doc.kz_tonna) * 100, 1) : 0);
	frm.set_value("toldirish_kub_foiz", frm.doc.kz_kub ? flt((kub / frm.doc.kz_kub) * 100, 1) : 0);
}

function set_departure_options(frm) {
	frappe.call(`${KOR}.departure_points`).then((r) => {
		frm._points = r.message || [];
		const names = frm._points.map((p) => p.nomi);
		if (frm.doc.chiqish_joyi && !names.includes(frm.doc.chiqish_joyi)) names.push(frm.doc.chiqish_joyi);
		frm.set_df_property("chiqish_joyi", "options", [""].concat(names));
		// 2026-12-16 (guruh): Settings'da joylar bo'lsa — majburiy (server tasdiqda ham tekshiradi).
		frm.toggle_reqd("chiqish_joyi", frm._points.length > 0 && frm.doc.docstatus === 0);
	});
}

function attach_truck(frm) {
	const open = () => frappe.new_doc("Truck Dispatch", { ortish_rejasi: frm.doc.name });
	frm.is_dirty() || frm.is_new() ? frm.save().then(open) : open();
}

// "Yuk qo'shish": hamma mijozlarning ombordagi va yo'ldagi yuklari; belgilanganlari rejaga.
function add_cargo(frm) {
	const esc = frappe.utils.escape_html;
	const key = (od, plate) => `${od}||${plate}`;
	const in_plan = new Set((frm.doc.yuklar || []).map((r) => key(r.order, r.china_truck)));
	frappe.call(`${KOR}.available_cargo`, { current: frm.is_new() ? null : frm.doc.name }).then((r) => {
		const groups = (r.message || []).filter((g) => !in_plan.has(key(g.od, g.plate)));
		if (!groups.length) {
			frappe.msgprint(__("Ortiladigan yuk topilmadi"));
			return;
		}
		const where = (g) =>
			g.manba === "Ombor"
				? `<span class="indicator-pill orange">🏬 ${__("Omborda")}</span>`
				: `<span class="indicator-pill blue">🚚 ${__("Yo'lda")}</span>${g.kelish ? `<div class="small text-muted">${__("kelishi")}: ${frappe.datetime.str_to_user(g.kelish)}</div>` : ""}`;
		// Yuk qachon mijozga yetkazilishi kerak (Order, 2026-12-11) — o'tib ketgan bo'lsa qizil.
		const when = (g) => {
			if (!g.sana) return "";
			const late = frappe.datetime.get_diff(g.sana, frappe.datetime.get_today()) < 0;
			return `<div class="${late ? "text-danger" : "text-muted"}">📅 ${frappe.datetime.str_to_user(g.sana)}</div>`;
		};
		const rows = groups
			.map(
				(g, i) => `<tr class="kor-row" data-i="${i}" data-search="${esc(`${g.kliyent || ""} ${g.order} ${g.plate} ${g.ombor || ""} ${g.manzil || ""} ${g.sana ? frappe.datetime.str_to_user(g.sana) : ""}`.toLowerCase())}">
					<td><input type="checkbox" class="kor-pick" data-i="${i}"></td>
					<td><b>${esc(g.kliyent || g.order)}</b><div class="small text-muted">${esc(g.order)}</div></td>
					<td>${esc(g.plate)}</td>
					<td>${where(g)}</td>
					<td>${g.ombor ? esc(g.ombor) : `<span class="text-muted">—</span>`}</td>
					<td class="small">${g.manzil ? `<b>${esc(g.manzil)}</b>` : `<span class="text-muted">—</span>`}${when(g)}</td>
					<td class="text-right">${format_number(g.joy, null, 0)}</td>
					<td class="text-right">${format_number(g.tonna, null, 2)}</td>
					<td class="text-right">${format_number(g.kub, null, 2)}</td>
					<td class="small">${g.rejalar.length ? `⚠️ ${g.rejalar.map(esc).join(", ")}` : ""}</td>
				</tr>`
			)
			.join("");
		const d = new frappe.ui.Dialog({
			title: __("Rejaga yuk qo'shish"),
			size: "extra-large",
			fields: [
				{ fieldname: "qidiruv", fieldtype: "Data", label: __("Qidirish (mijoz, Order, Xitoy fura, ombor, manzil)") },
				{
					fieldname: "jadval",
					fieldtype: "HTML",
					options: `<div style="max-height:55vh;overflow:auto"><table class="table table-sm table-bordered table-hover" style="font-size:var(--text-sm)">
						<thead><tr><th><input type="checkbox" class="kor-all"></th><th>${__("Mijoz")}</th><th>${__("Xitoy fura")}</th><th>${__("Qayerda")}</th>
						<th>${__("Ombor")}</th><th>${__("Qayerga va qachon")}</th>
						<th class="text-right">${__("Joy")}</th><th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th><th>${__("Boshqa rejada")}</th></tr></thead>
						<tbody>${rows}</tbody></table></div>
						<div class="kor-total" style="margin-top:8px;font-size:var(--text-md)"></div>`,
				},
			],
			primary_action_label: __("Rejaga qo'shish"),
			primary_action() {
				const picked = d.$wrapper.find(".kor-pick:checked").map((_, el) => groups[+el.dataset.i]).get();
				if (!picked.length) {
					frappe.msgprint(__("Kamida bitta yukni belgilang"));
					return;
				}
				drop_empty_rows(frm);
				picked.forEach((g) => g.rows.forEach((row) => frm.add_child("yuklar", row)));
				frm.refresh_field("yuklar");
				recompute(frm);
				d.hide();
				frm.save();
			},
		});
		const $w = d.$wrapper;
		const total = () => {
			const picked = $w.find(".kor-pick:checked").map((_, el) => groups[+el.dataset.i]).get();
			const t = picked.reduce((s, g) => s + flt(g.tonna), 0) + flt(frm.doc.jami_tonna);
			const k = picked.reduce((s, g) => s + flt(g.kub), 0) + flt(frm.doc.jami_kub);
			const cap = frm.doc.kz_tonna ? ` · ${__("mashina")}: ${format_number((t / frm.doc.kz_tonna) * 100, null, 1)}%` : "";
			$w.find(".kor-total").html(`${__("Rejada jami bo'ladi")}: <b>${format_number(t, null, 2)} t · ${format_number(k, null, 2)} m³</b>${cap}`);
		};
		$w.on("change", ".kor-pick", total);
		$w.on("change", ".kor-all", (e) => {
			$w.find(".kor-row:visible .kor-pick").prop("checked", e.currentTarget.checked);
			total();
		});
		$w.on("click", ".kor-row td:not(:first-child)", (e) => {
			const $cb = $(e.currentTarget).closest("tr").find(".kor-pick");
			$cb.prop("checked", !$cb.prop("checked"));
			total();
		});
		d.fields_dict.qidiruv.$input.on("input", (e) => {
			const q = (e.currentTarget.value || "").toLowerCase().trim();
			$w.find(".kor-row").each((_, tr) => $(tr).toggle(!q || tr.dataset.search.includes(q)));
		});
		total();
		d.show();
	});
}

// 2026-12-12: yangi rejada Frappe majburiy jadvalga bitta bo'sh qator qo'yadi — yuk qo'shilganda u tepada qolmasin.
function drop_empty_rows(frm) {
	const empty = (frm.doc.yuklar || []).filter((r) => !r.order && !r.part_name && !flt(r.reja_miqdor));
	if (!empty.length) return;
	empty.forEach((r) => frappe.model.clear_doc(r.doctype, r.name));
	frm.doc.yuklar = (frm.doc.yuklar || []).filter((r) => !empty.includes(r));
	frm.doc.yuklar.forEach((r, i) => (r.idx = i + 1));
}
