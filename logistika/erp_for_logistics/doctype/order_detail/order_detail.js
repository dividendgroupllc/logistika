// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

const OD_METHOD = "logistika.erp_for_logistics.doctype.order_detail.order_detail";

frappe.ui.form.on("Order Detail", {
	setup(frm) {
		frm.set_query("order", () => ({ filters: { docstatus: 1 } }));
		// "Zavodlar" (Table MultiSelect, faqat o'qish) — pekin listlardan o'zi to'ladi. Unga
		// set_query("zavod", "zavodlar") yozilmaydi: MultiSelect'da grid yo'q, forma yiqiladi.
		frm.set_query("truck_type", "furalar", () => ({ filters: { davlat: "China" } }));
		// Settings'dagi guruh; yo'ldagi haydovchilar chiqmaydi (ular "Yo'ldagi furaga qo'shish"dan).
		frm.set_query("xitoy_haydovchi", "furalar", () => ({
			query: `${OD_METHOD}.driver_query`,
			filters: { order_detail: frm.doc.name },
		}));
	},

	refresh(frm) {
		set_tracking_plate_options(frm);
		frm.add_custom_button(__("Yo'ldagi furaga qo'shish"), () => add_open_truck(frm), __("Fura"));
		frm.add_custom_button(
			__("Yangi haydovchi"),
			() =>
				logistika.quick_create.open("haydovchi", "", (name) => {
					const row = frm.add_child("furalar");
					frappe.model.set_value(row.doctype, row.name, "xitoy_haydovchi", name);
					frm.refresh_field("furalar");
				}),
			__("Fura")
		);
		const saved_rows = (frm.doc.furalar || []).filter((r) => !r.__islocal);
		// Pekin list bitta oynada (2026-12-02): fura + zavod + fayl → Kimi o'qiydi → saqlanadi.
		if (!frm.is_new() && saved_rows.length) {
			frm.add_custom_button(__("📦 Pekin list yuklash"), () => open_pekin_dialog(frm, saved_rows));
		}
		render_pekin_lists(frm);
		apply_tracking_row_states(frm);
		setTimeout(() => apply_tracking_row_states(frm), 200);
		bind_tracking_row_clicks();
		const pending = saved_rows.filter((r) => !r.jonatish_xabari_yuborildi);
		if (!frm.is_new() && pending.length && frm.doc.status === "Внутринний фура") {
			frm.add_custom_button(__("🚚 Zavoddan chiqdi (mijozga xabar)"), () => choose_dispatch_rows(frm, pending));
		}
	},
});

frappe.ui.form.on("Order Detail Fura", {
	xitoy_mashina_nomeri(frm) {
		set_tracking_plate_options(frm);
	},
	furalar_remove(frm) {
		set_tracking_plate_options(frm);
	},
	// Haydovchi almashtirilganda yangi haydovchining telefoni olinadi; fura raqami esa faqat
	// bo'sh bo'lsa (raqamga Ichki Deklaratsiya / PI bog'langan bo'lishi mumkin).
	xitoy_haydovchi(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.xitoy_haydovchi) return;
		frappe.db.get_value("Supplier", row.xitoy_haydovchi, ["xitoy_telefon", "xitoy_mashina_nomeri"]).then(({ message }) => {
			if (!message) return;
			if (message.xitoy_telefon) frappe.model.set_value(cdt, cdn, "xitoy_fura_telefon", message.xitoy_telefon);
			if (message.xitoy_mashina_nomeri && !row.xitoy_mashina_nomeri) {
				frappe.model.set_value(cdt, cdn, "xitoy_mashina_nomeri", message.xitoy_mashina_nomeri);
			}
		});
	},
});

const PEKIN_METHOD = "logistika.erp_for_logistics.pekin_yuklash";

// Pekin list oynasi: fura, zavod (istalgan zavod — Order'da bo'lmasa qo'shiladi), fayl. Kimi
// o'qigach "N qator · X t · Y m³" ko'rinadi; "Saqlash" — shu fura + zavod pekin listi o'zi
// yaratiladi. "Saqlash va keyingi zavod" — oyna yopilmaydi, keyingi zavod va fayl.
function open_pekin_dialog(frm, rows) {
	frappe.call({ method: `${PEKIN_METHOD}.mix_info`, args: { order_detail: frm.doc.name } }).then((r) => {
		const info = r.message || {};
		if (info.mix) open_mix_dialog(frm, rows, info.zavodlar || []);
		else open_single_dialog(frm, rows);
	});
}

// Mix zakaz (2026-12-02): bitta Loading List — Kimi o'qigach har qator yonida zavod (Order
// zavodlaridan) va pekin list raqami; bir xil Xitoy supplier'li qatorlarga zavod birdan qo'yiladi.
// Saqlanganda tizim (zavod, raqam) bo'yicha alohida pekin listlarga bo'ladi.
function open_mix_dialog(frm, rows, zavodlar) {
	const plates = rows.map((r) => r.xitoy_mashina_nomeri);
	const esc = frappe.utils.escape_html;
	let parsed = null;
	const dialog = new frappe.ui.Dialog({
		title: __("Pekin list yuklash — mix zakaz"),
		size: "extra-large",
		fields: [
			{
				fieldname: "fura",
				fieldtype: "Select",
				label: __("Fura"),
				reqd: 1,
				options: plates,
				default: plates[0],
				onchange: () => load_saved(),
			},
			{ fieldname: "fayl", fieldtype: "HTML" },
			{
				// Ro'yxatda yo'q zavod — tanlansa qatorlardagi ro'yxatga qo'shiladi (saqlanganda Order'ga ham).
				fieldname: "yangi_zavod",
				fieldtype: "Link",
				options: "Customer",
				label: __("Yangi zavod qo'shish"),
				description: __("Kerakli zavod qatorlardagi ro'yxatda bo'lmasa — shu yerda tanlang, keyin qatorlarda tanlaysiz"),
				get_query: () => ({ query: `${PEKIN_METHOD}.zavod_search`, filters: { order: frm.doc.order } }),
				onchange: () => {
					const z = dialog.get_value("yangi_zavod");
					if (!z) return;
					if (!zavodlar.includes(z)) zavodlar.push(z);
					dialog.set_value("yangi_zavod", "");
					if (parsed) render_table();
					frappe.show_alert({ message: __("{0} ro'yxatga qo'shildi — qatorlarda tanlang", [z]), indicator: "green" });
				},
			},
			{ fieldname: "saqlangan", fieldtype: "HTML" },
			{ fieldname: "guruhlar", fieldtype: "HTML" },
			{ fieldname: "jadval", fieldtype: "HTML" },
		],
		primary_action_label: __("Saqlash"),
		primary_action: () => submit(0),
	});
	const $table = dialog.fields_dict.jadval.$wrapper;
	const kg = (r) => flt(r.gross_weight) || flt(r.net_weight);
	const note = (html) => dialog.fields_dict.saqlangan.$wrapper.html(html || "");
	// Saqlangandan keyin zavodni o'zgartirish (2026-12-02): furaning saqlangan qatorlari zavodi bilan
	// chiqadi — o'zgartirib "Saqlash"; yangi fayl tashlansa jadval fayl bo'yicha almashadi.
	const load_saved = () =>
		frappe.call({ method: `${PEKIN_METHOD}.mix_rows`, args: { order_detail: frm.doc.name, fura: dialog.get_value("fura") } }).then((r) => {
			const saved = r.message || [];
			saved.forEach((row) => row.zavod && !zavodlar.includes(row.zavod) && zavodlar.push(row.zavod));
			parsed = saved.length ? saved : null;
			note(
				saved.length
					? `<div class="alert alert-info" style="margin-bottom:8px">${__(
							"Bu furaga saqlangan {0} qator. Zavodni yoki raqamni o'zgartirib \"Saqlash\" bosing — pekin listlar qayta bo'linadi. Yangi fayl tashlasangiz, jadval fayl bo'yicha almashadi.",
							[saved.length]
					  )}</div>`
					: ""
			);
			if (parsed) render_table();
			else {
				$table.html("");
				render_groups();
			}
		});
	const render_groups = () => {
		const groups = {};
		let empty = 0;
		(parsed || []).forEach((r) => {
			if (!r.zavod) return empty++;
			const key = `${r.zavod}\u0000${r.raqam || ""}`;
			const g = (groups[key] = groups[key] || { zavod: r.zavod, raqam: r.raqam || "", n: 0, t: 0, m: 0 });
			g.n++;
			g.t += kg(r) / 1000;
			g.m += flt(r.volume_cbm);
		});
		const list = Object.values(groups)
			.map((g) => `<li>🏭 ${esc(g.zavod)}${g.raqam ? " — " + esc(g.raqam) : ""}: ${__("{0} qator · {1} t · {2} m³", [g.n, flt(g.t, 3), flt(g.m, 3)])}</li>`)
			.join("");
		dialog.fields_dict.guruhlar.$wrapper.html(
			parsed
				? `<div style="margin-bottom:8px"><b>${__("{0} ta pekin list bo'ladi", [Object.keys(groups).length])}</b>` +
						(empty ? ` · <span class="text-danger">${__("{0} qatorga zavod tanlanmagan", [empty])}</span>` : "") +
						`<ul style="margin:4px 0 0 18px;padding:0">${list}</ul></div>`
				: ""
		);
	};
	const render_table = () => {
		const options = (selected) =>
			[`<option value=""></option>`].concat(zavodlar.map((z) => `<option value="${esc(z)}" ${z === selected ? "selected" : ""}>${esc(z)}</option>`)).join("");
		const body = parsed
			.map(
				(r, i) => `<tr class="${r.zavod ? "" : "bg-warning-subtle"}">
					<td>${i + 1}</td>
					<td>${esc(r.part_name)}</td>
					<td class="text-right">${flt(r.quantity)}</td>
					<td class="text-right">${flt(kg(r), 3)}</td>
					<td class="text-right">${flt(r.volume_cbm, 3)}</td>
					<td>${esc(r.supplier || "")}</td>
					<td><select class="form-control input-xs" data-i="${i}" data-f="zavod">${options(r.zavod)}</select></td>
					<td><input class="form-control input-xs" data-i="${i}" data-f="raqam" value="${esc(r.raqam || "")}" style="min-width:90px"></td>
				</tr>`
			)
			.join("");
		$table.html(`<div style="max-height:55vh;overflow:auto"><table class="table table-bordered table-sm small">
			<thead><tr><th>#</th><th>${__("Mahsulot")}</th><th>${__("Soni")}</th><th>${__("Brutto, kg")}</th><th>m³</th>
			<th>${__("Xitoy supplier (fayldan)")}</th><th>${__("Zavod")}</th><th>${__("Pekin list raqami")}</th></tr></thead>
			<tbody>${body}</tbody></table></div>`);
		render_groups();
	};
	$table.on("change", "[data-f]", (e) => {
		const i = cint(e.target.dataset.i);
		const field = e.target.dataset.f;
		const value = (e.target.value || "").trim();
		const row = parsed[i];
		row[field] = value;
		// Bir xil supplier'li, hali to'ldirilmagan qatorlarga ham qo'yiladi.
		if (row.supplier && value) parsed.forEach((r) => r.supplier === row.supplier && !r[field] && (r[field] = value));
		render_table();
	});
	const $status = logistika.pekin_import.dropzone(dialog.fields_dict.fayl.$wrapper, (file) => {
		parsed = null;
		$table.html("");
		render_groups();
		logistika.pekin_import.read_file(file, $status, (data) => {
			parsed = data.map((r) => Object.assign({}, r, { zavod: "", raqam: "" }));
			note("");
			render_table();
		});
	});
	const submit = (replace) => {
		const values = dialog.get_values();
		if (!values) return;
		if (!parsed || !parsed.length) return frappe.msgprint(__("Avval pekin list faylini yuklang (Kimi o'qib bo'lsin)."));
		const missing = parsed.findIndex((r) => !r.zavod);
		if (missing >= 0) return frappe.msgprint(__("{0}-qator ({1}): zavodni tanlang", [missing + 1, parsed[missing].part_name]));
		frappe
			.call({ method: `${PEKIN_METHOD}.save_mix`, args: { order_detail: frm.doc.name, fura: values.fura, rows: JSON.stringify(parsed), replace }, freeze: true })
			.then((r) => {
				const res = r.message || {};
				if (res.exists) {
					const list = res.exists.map((e) => `${esc(e.zavod)}${e.raqam ? " — " + esc(e.raqam) : ""} (${__("{0} qator", [e.qatorlar])})`).join("<br>");
					frappe.confirm(__("Bu furadagi pekin listlar shu jadval bo'yicha qayta yoziladi:<br>{0}<br>Davom etilsinmi?", [list]), () => submit(1));
					return;
				}
				frappe.show_alert({ message: __("{0} ta pekin list saqlandi", [(res.saved || []).length]), indicator: "green" });
				frm.reload_doc();
				dialog.hide();
			});
	};
	dialog.show();
	load_saved();
}

function open_single_dialog(frm, rows) {
	const plates = rows.map((r) => r.xitoy_mashina_nomeri);
	let parsed = null;
	const dialog = new frappe.ui.Dialog({
		title: __("Pekin list yuklash"),
		fields: [
			{
				fieldname: "fura",
				fieldtype: "Select",
				label: __("Fura"),
				reqd: 1,
				options: plates,
				default: plates[0],
				onchange: () => show_uploaded(),
			},
			{ fieldname: "yuklangan", fieldtype: "HTML" },
			{
				fieldname: "zavod",
				fieldtype: "Link",
				options: "Customer",
				label: __("Zavod"),
				reqd: 1,
				get_query: () => ({ query: `${PEKIN_METHOD}.zavod_search`, filters: { order: frm.doc.order } }),
			},
			{
				// Bitta zavodning bir nechta pekin listi bo'lishi mumkin — har biri o'z raqami bilan.
				fieldname: "raqam",
				fieldtype: "Data",
				label: __("Pekin list / invoice raqami"),
				reqd: 1,
			},
			{ fieldname: "fayl", fieldtype: "HTML" },
			{ fieldname: "natija", fieldtype: "HTML" },
		],
		primary_action_label: __("Saqlash"),
		primary_action: () => submit(true),
		secondary_action_label: __("Saqlash va keyingi zavod"),
		secondary_action: () => submit(false),
	});
	const show_result = (html) => dialog.fields_dict.natija.$wrapper.html(html || "");
	// Tanlangan furaga yuklangan zavodlar (ular tanlovda chiqmaydi).
	const show_uploaded = () =>
		frappe.call({ method: `${PEKIN_METHOD}.uploaded`, args: { order_detail: frm.doc.name } }).then((r) => {
			const fura = dialog.get_value("fura");
			const done = (r.message || []).filter((d) => d.fura === fura);
			dialog.fields_dict.yuklangan.$wrapper.html(
				done.length
					? `<div class="text-muted small" style="margin-bottom:8px">${__("Yuklangan")}: ${done
							.map((d) => `✅ ${frappe.utils.escape_html(d.zavod || "")}${d.pekin_raqami ? " — " + frappe.utils.escape_html(d.pekin_raqami) : ""} (${d.qatorlar})`)
							.join(", ")}</div>`
					: ""
			);
		});
	const $status = logistika.pekin_import.dropzone(dialog.fields_dict.fayl.$wrapper, (file) => {
		parsed = null;
		show_result("");
		logistika.pekin_import.read_file(file, $status, (data) => {
			parsed = data;
			const tonna = data.reduce((s, r) => s + (flt(r.gross_weight) || flt(r.net_weight)), 0) / 1000;
			const kub = data.reduce((s, r) => s + flt(r.volume_cbm), 0);
			show_result(
				`<div class="text-success" style="font-weight:600">${frappe.utils.escape_html(file.name)}: ` +
					__("{0} qator · {1} t · {2} m³", [data.length, flt(tonna, 3), flt(kub, 3)]) +
					"</div>"
			);
		});
	});
	const reset = () => {
		parsed = null;
		dialog.set_value("zavod", "");
		dialog.set_value("raqam", "");
		show_result("");
		$status.text("");
	};
	const submit = (close) => {
		const values = dialog.get_values();
		if (!values) return;
		if (!parsed || !parsed.length) {
			frappe.msgprint(__("Avval pekin list faylini yuklang (Kimi o'qib bo'lsin)."));
			return;
		}
		const save = (replace) =>
			frappe
				.call({
					method: `${PEKIN_METHOD}.save`,
					args: { order_detail: frm.doc.name, fura: values.fura, zavod: values.zavod, raqam: values.raqam, rows: JSON.stringify(parsed), replace },
					freeze: true,
				})
				.then((r) => {
					const res = r.message || {};
					if (res.exists) {
						frappe.confirm(
							__("{0} furasida {1} zavodining {2} raqamli pekin listi bor ({3} qator). Yangi fayl bilan almashtirilsinmi?", [
								values.fura,
								values.zavod,
								values.raqam,
								res.qatorlar,
							]),
							() => save(1)
						);
						return;
					}
					frappe.show_alert({
						message: __("Pekin list saqlandi: {0} — {1} qator, {2} t, {3} m³", [res.name, res.qatorlar, res.jami_tonna, res.jami_kub]),
						indicator: "green",
					});
					frm.reload_doc();
					if (close) dialog.hide();
					else {
						reset();
						show_uploaded();
					}
				});
		save(0);
	};
	dialog.show();
	show_uploaded();
}

// Furalar ostida: yuklangan pekin listlar (fura, zavod, qatorlar, tonna, kub) — bosilsa ochiladi.
function render_pekin_lists(frm) {
	const field = frm.fields_dict.pekin_listlar_html;
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html("");
		return;
	}
	frappe.call({ method: `${PEKIN_METHOD}.uploaded`, args: { order_detail: frm.doc.name } }).then((r) => {
		const docs = r.message || [];
		if (!docs.length) {
			field.$wrapper.html(`<div class="text-muted small">${__("Pekin list hali yuklanmagan — \"📦 Pekin list yuklash\" tugmasi.")}</div>`);
			return;
		}
		const esc = frappe.utils.escape_html;
		const body = docs
			.map(
				(d) => `<tr>
					<td><a href="/app/ichki-deklaratsiya/${encodeURIComponent(d.name)}">${esc(d.fura || "")}</a></td>
					<td>${esc(d.zavod || "")}</td>
					<td>${esc(d.pekin_raqami || "—")}</td>
					<td class="text-right">${d.qatorlar}</td>
					<td class="text-right">${flt(d.jami_tonna, 3)}</td>
					<td class="text-right">${flt(d.jami_kub, 3)}</td>
				</tr>`
			)
			.join("");
		const sum = (f) => flt(docs.reduce((s, d) => s + flt(d[f]), 0), 3);
		field.$wrapper.html(`<table class="table table-bordered table-sm small" style="margin:0">
			<thead><tr><th>${__("Fura")}</th><th>${__("Zavod")}</th><th>${__("Raqam")}</th><th class="text-right">${__("Qatorlar")}</th>
				<th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th></tr></thead>
			<tbody>${body}</tbody>
			<tfoot><tr><th colspan="4">${__("Jami")}</th><th class="text-right">${sum("jami_tonna")}</th><th class="text-right">${sum("jami_kub")}</th></tr></tfoot>
		</table>`);
	});
}

// "Zavoddan chiqdi": bitta, bir nechta yoki hamma fura — nakladnoysiz fura uchun xabar faqat
// matn bo'lib ketadi (nakladnoy keyin yuklansa kabinetda ko'rinadi).
// Yuborish fonda; natija bildirishnoma bo'lib keladi va forma yangilanadi.
function choose_dispatch_rows(frm, rows) {
	// Har bir fura: belgilash + chiqqan sana (standart — bugun; esdan chiqsa kechagi sana).
	const fields = [];
	rows.forEach((r, i) => {
		if (i) fields.push({ fieldtype: "Section Break" });
		fields.push(
			{
				fieldname: `row_${r.idx}`,
				fieldtype: "Check",
				label:
					`${r.xitoy_mashina_nomeri} — ${flt(r.taxminiy_tonna)} t / ${flt(r.taxminiy_kub)} m³` +
					(r.nakladnoy ? "" : ` (${__("nakladnoysiz — faqat xabar")})`),
				default: rows.length === 1 ? 1 : 0,
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: `sana_${r.idx}`,
				fieldtype: "Date",
				label: __("Chiqqan sana"),
				default: r.fakt_chiqish_sanasi || frappe.datetime.get_today(),
				depends_on: `eval:doc.row_${r.idx}`,
			}
		);
	});
	const dialog = new frappe.ui.Dialog({
		title: __("Qaysi furalar zavoddan chiqdi?"),
		fields,
		primary_action_label: __("Mijozga yuborish"),
		primary_action(values) {
			const chosen = rows.filter((r) => values[`row_${r.idx}`]);
			const names = chosen.map((r) => r.name);
			const dates = {};
			chosen.forEach((r) => (dates[r.name] = values[`sana_${r.idx}`] || frappe.datetime.get_today()));
			if (!names.length) {
				frappe.msgprint(__("Kamida bitta fura tanlang."));
				return;
			}
			dialog.hide();
			const run = () =>
				frappe
					.call({ method: `${OD_METHOD}.send_dispatched`, args: { order_detail: frm.doc.name, row_names: names, dates } })
					.then((r) => logistika.telegram_jobs.queued(r));
			if (frm.is_dirty()) frm.save().then(run);
			else run();
		},
		secondary_action_label: rows.length > 1 ? __("Hammasi") : null,
		secondary_action: rows.length > 1 ? () => rows.forEach((r) => dialog.set_value(`row_${r.idx}`, 1)) : null,
	});
	dialog.show();
}

function truck_label(t) {
	const parts = [];
	if (t.bosh_tonna !== null && t.bosh_tonna !== undefined) parts.push(`${t.bosh_tonna} t`);
	if (t.bosh_kub !== null && t.bosh_kub !== undefined) parts.push(`${t.bosh_kub} m³`);
	const yuk = (t.mahsulotlar || []).length ? ` — ${t.mahsulotlar.join(", ")}` : "";
	return `${t.fura}${yuk} — ${t.haydovchi || "?"} — ${__("bo'sh")}: ${parts.join(", ") || "?"}`;
}

// Yo'ldagi (omborga hali kelmagan), bo'sh joyi qolgan furani tanlab jadvalga qo'shadi —
// haydovchi, telefon, raqam, Truck Type, ichki logistika kompaniyasi, fura summasi va sug'urta
// (butun fura uchun — tannarxga pekin list ulushi bo'yicha bo'linadi) shu furadan.
function add_open_truck(frm) {
	if (!frm.doc.mahsulot_nomi) {
		frappe.msgprint(__("Avval \"Mahsulot nomi\"ni kiriting, keyin furani tanlang."));
		frm.scroll_to_field("mahsulot_nomi");
		return;
	}
	frappe.call(`${OD_METHOD}.get_open_trucks`, { exclude: frm.is_new() ? null : frm.doc.name }).then((r) => {
		const used = new Set((frm.doc.furalar || []).map((row) => row.xitoy_mashina_nomeri));
		const trucks = (r.message || []).filter((t) => !used.has(t.fura));
		if (!trucks.length) {
			frappe.show_alert({ message: __("Bo'sh joyi qolgan yo'ldagi fura yo'q"), indicator: "orange" });
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Yo'ldagi furaga qo'shish"),
			fields: [
				{
					fieldname: "fura",
					fieldtype: "Select",
					label: __("Yo'ldagi fura"),
					reqd: 1,
					options: trucks.map((t) => ({ value: t.fura, label: truck_label(t) })),
					description: __(
						"Fura summasi va sug'urta shu furadan olinadi (butun fura uchun) — tannarxga har mijozning pekin list ulushi bo'yicha bo'linadi."
					),
				},
			],
			primary_action_label: __("Qo'shish"),
			primary_action(values) {
				const truck = trucks.find((t) => t.fura === values.fura);
				dialog.hide();
				if (!truck) return;
				const row = frm.add_child("furalar", {
					xitoy_haydovchi: truck.haydovchi || "",
					xitoy_fura_telefon: truck.telefon || "",
					xitoy_mashina_nomeri: truck.fura,
					zavoddan_chiqish_sanasi: truck.zavoddan_chiqish_sanasi || "",
					kelish_sanasi: truck.kelish_sanasi || "",
					ichki_logistika_kompaniyasi: truck.ichki_logistika_kompaniyasi || "",
					xitoy_fura_summasi: truck.xitoy_fura_summasi || 0,
					sugurta: truck.sugurta || 0,
					container: truck.container || 0,
					container_raqami: truck.container_raqami || "",
					container_zavodi: truck.container_zavodi || "",
					konteyner_summasi: truck.konteyner_summasi || 0,
					reys: truck.reys || "",
				});
				if (truck.valyuta && frm.doc.valyuta && truck.valyuta !== frm.doc.valyuta) {
					frappe.msgprint(
						__("Bu furadagi boshqa yuklar {0} valyutasida — valyutani bir xil qiling.", [truck.valyuta])
					);
				}
				// set_value — Truck Type'ning tonna/kubi (fetch) darhol ko'rinsin.
				frappe.model.set_value(row.doctype, row.name, "truck_type", truck.truck_type);
				frm.refresh_field("furalar");
			},
		});
		dialog.show();
	});
}

// "Kunlik kuzatuv" jadvalidagi har bir qatorning "Send" tugmasi. Frappe child-table
// Button maydoni uchun fieldname hodisasi grid'da ishonchli ishlamaydi — shuning uchun
// click document darajasida ushlanadi va faqat joriy (cur_frm) Order Detail uchun ishlaydi
// (KZ Transit ham "send_row" nomli tugmadan foydalanadi).
function apply_tracking_row_states(frm) {
	const grid = frm.fields_dict.kunlik_kuzatuv && frm.fields_dict.kunlik_kuzatuv.grid;
	if (!grid) return;
	(grid.grid_rows || []).forEach((grid_row) => {
		const row = grid_row.doc;
		const $btn = $(grid_row.row).find('[data-fieldname="send_row"] button');
		if (!row || !$btn.length) return;
		if (row.yuborilgan) {
			$btn.text(__("📤 Yuborildi")).prop("disabled", true);
		} else {
			$btn.prop("disabled", !row.qayerdaligi).css("opacity", row.qayerdaligi ? 1 : 0.35);
		}
	});
}

function bind_tracking_row_clicks() {
	$(document)
		.off("click.od_tracking_send")
		.on("click.od_tracking_send", '[data-fieldname="send_row"] button', function (e) {
			if (!cur_frm || cur_frm.doctype !== "Order Detail") return;
			e.preventDefault();
			e.stopPropagation();
			if ($(this).prop("disabled")) return;
			const row_name = $(this).closest("[data-name]").attr("data-name");
			if (!row_name) return;
			const frm = cur_frm;
			const send = () =>
				frappe
					.call({
						method: "logistika.erp_for_logistics.gps_tracking.send_row",
						args: { order_detail: frm.doc.name, row_name },
					})
					.then((r) => logistika.telegram_jobs.queued(r));
			if (frm.is_dirty()) frm.save().then(send);
			else send();
		});
}


// Kunlik kuzatuvdagi "Fura" — shu Order Detail furalaridan tanlanadi (bitta bo'lsa server o'zi qo'yadi).
function set_tracking_plate_options(frm) {
	const grid = frm.fields_dict.kunlik_kuzatuv && frm.fields_dict.kunlik_kuzatuv.grid;
	if (!grid) return;
	const plates = (frm.doc.furalar || []).map((r) => r.xitoy_mashina_nomeri).filter(Boolean);
	grid.update_docfield_property("fura", "options", [""].concat(plates));
}
