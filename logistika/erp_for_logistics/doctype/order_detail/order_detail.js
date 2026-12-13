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
		// Sborniy zakaz (2026-12-11): qatorda logistika kompaniyasi — haydovchi bo'lmagan Supplier.
		frm.set_query("xitoy_haydovchi", "furalar", () =>
			frm.sborniy_zakaz
				? { query: `${OD_METHOD}.logistika_kompaniya_query` }
				: { query: `${OD_METHOD}.driver_query`, filters: { order_detail: frm.doc.name } }
		);
		// Konteyner Supplier'i — Settings'dagi guruhdan; fura kelganda unga qarz yoziladi.
		frm.set_query("konteyner_kontragenti", "furalar", () => ({ query: `${OD_METHOD}.konteyner_supplier_query` }));
	},

	order(frm) {
		sborniy_setup(frm);
	},

	refresh(frm) {
		sborniy_setup(frm);
		// Saqlangan o'zbekcha matnlar foydalanuvchi tilida (2026-12-06).
		const holat = frm.fields_dict.holat_xulosa;
		if (holat) holat.df.formatter = (value) => logistika.order_detail.holat_text(value);
		if (frm.doc.title) frm.page.set_title(logistika.order_detail.title_text(frm.doc.title));
		set_tracking_plate_options(frm);
		// Rol cheklovlari (2026-12-08, rol_cheklov.py): Ichki logistika (Peregruz danniy xodimi) — faqat
		// "Umumiy" va "Pekin list yuklash"; pekin list tugmasi Order Detail kirituvchida chiqmaydi.
		const rol = frappe.boot.logistika_rol || {};
		const saved_rows = (frm.doc.furalar || []).filter((r) => !r.__islocal);
		if (rol.pekin_yuklash && !frm.is_new() && saved_rows.length) {
			frm.add_custom_button(__("📦 Pekin list yuklash"), () => open_pekin_dialog(frm, saved_rows));
			// "Pekin listlar" sahifasidagi "+ Pekin list" (2026-12-10): oyna shu furaga ochiladi.
			const want = logistika.pekin_open;
			if (want && want.od === frm.doc.name) {
				logistika.pekin_open = null;
				const first = saved_rows.filter((r) => r.xitoy_mashina_nomeri === want.fura);
				open_pekin_dialog(frm, [...first, ...saved_rows.filter((r) => r.xitoy_mashina_nomeri !== want.fura)]);
			}
		}
		if (rol.od_faqat_umumiy) {
			["tab_furalar", "tab_pekin", "tab_kuzatuv", "tab_hujjatlar"].forEach((tab) => frm.set_df_property(tab, "hidden", 1));
			render_umumiy(frm);
			return;
		}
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
		// Pekin list bitta oynada (2026-12-02): fura + zavod + fayl → Kimi o'qiydi → saqlanadi (tugma yuqorida).
		render_pekin_lists(frm);
		render_umumiy(frm);
		const tracking_grid = frm.fields_dict.kunlik_kuzatuv && frm.fields_dict.kunlik_kuzatuv.grid;
		if (tracking_grid && !frm.is_new()) {
			tracking_grid.add_custom_button(__("📍 Bugungi kuzatuv (hamma fura)"), () => add_today_tracking(frm)).addClass("btn-primary");
		}
		apply_tracking_row_states(frm);
		setTimeout(() => apply_tracking_row_states(frm), 200);
		bind_tracking_row_clicks();
		const pending = saved_rows.filter((r) => !r.jonatish_xabari_yuborildi);
		if (!frm.is_new() && pending.length && frm.doc.status === "Внутринний фура" && !frm.sborniy_zakaz) {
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
		frappe.db.get_value("Supplier", row.xitoy_haydovchi, ["xitoy_telefon", "xitoy_mashina_nomeri", "supplier_name"]).then(({ message }) => {
			if (!message) return;
			if (message.xitoy_telefon) frappe.model.set_value(cdt, cdn, "xitoy_fura_telefon", message.xitoy_telefon);
			// 2026-12-03: raqam haydovchidan (nomi — raqam). Saqlanmagan qatorda haydovchi almashsa raqam ham.
			const plate = message.xitoy_mashina_nomeri || message.supplier_name;
			if (plate && (!row.xitoy_mashina_nomeri || row.__islocal)) {
				frappe.model.set_value(cdt, cdn, "xitoy_mashina_nomeri", plate);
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
// 2026-12-13: yangi fayl furadagi boshqa pekin listlarga QO'SHILADI (qoshish=1) — faqat shu zavod va
// raqamli pekin list bo'lsa almashadi; tepada yuklanganlar ro'yxati, "Saqlash va keyingi zavod".
// Saqlangan qatorlarning zavodini o'zgartirish — "✏️" tugmasi (butun fura jadvali, avvalgidek).
function open_mix_dialog(frm, rows, zavodlar) {
	const plates = rows.map((r) => r.xitoy_mashina_nomeri);
	const esc = frappe.utils.escape_html;
	let parsed = null;
	let file_url = "";
	let qoshish = 1;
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
				onchange: () => reset(),
			},
			{ fieldname: "yuklangan", fieldtype: "HTML" },
			{ fieldname: "fayl", fieldtype: "HTML" },
			{ fieldname: "ustun", fieldtype: "HTML" },
			{ fieldname: "saqlangan", fieldtype: "HTML" },
			{ fieldname: "guruhlar", fieldtype: "HTML" },
			{ fieldname: "jadval", fieldtype: "HTML" },
		],
		primary_action_label: __("Saqlash"),
		primary_action: () => submit(0, true),
		secondary_action_label: __("Saqlash va keyingi zavod"),
		secondary_action: () => submit(0, false),
	});
	const $table = dialog.fields_dict.jadval.$wrapper;
	const kg = (r) => flt(r.gross_weight) || flt(r.net_weight);
	const note = (html) => dialog.fields_dict.saqlangan.$wrapper.html(html || "");
	// Saqlangandan keyin zavodni o'zgartirish (2026-12-02): furaning saqlangan qatorlari zavodi bilan
	// chiqadi — o'zgartirib "Saqlash"; yangi fayl tashlansa jadval fayl bo'yicha almashadi.
	// Tanlangan furaga yuklangan pekin listlar — oddiy oynadagidek (2026-12-13).
	const show_uploaded = () =>
		frappe.call({ method: `${PEKIN_METHOD}.uploaded`, args: { order_detail: frm.doc.name } }).then((r) => {
			const fura = dialog.get_value("fura");
			const done = (r.message || []).filter((d) => d.fura === fura);
			const $w = dialog.fields_dict.yuklangan.$wrapper;
			$w.html(
				done.length
					? `<div class="text-muted small" style="margin-bottom:8px">${__("Yuklangan")}: ${done
							.map((d) => `✅ ${esc(d.zavod || "")}${d.pekin_raqami ? " — " + esc(d.pekin_raqami) : ""} (${d.qatorlar})`)
							.join(", ")} <button class="btn btn-xs btn-default mix-tahrir" style="margin-left:6px">✏️ ${__("Zavodni o'zgartirish")}</button></div>`
					: ""
			);
			$w.find(".mix-tahrir").on("click", () => load_saved());
		});
	const reset = () => {
		parsed = null;
		file_url = "";
		qoshish = 1;
		note("");
		$table.html("");
		$ustun.html("");
		$status.text("");
		render_groups();
		show_uploaded();
	};
	const load_saved = () =>
		frappe.call({ method: `${PEKIN_METHOD}.mix_rows`, args: { order_detail: frm.doc.name, fura: dialog.get_value("fura") } }).then((r) => {
			const saved = r.message || [];
			qoshish = 0;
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
			.map(
				(g) =>
					`<li>🏭 ${esc(g.zavod)}${badge(g.zavod)}${g.raqam ? " — " + esc(g.raqam) : ""}: ${__("{0} qator · {1} t · {2} m³", [g.n, flt(g.t, 3), flt(g.m, 3)])}</li>`
			)
			.join("");
		const fresh = [...new Set((parsed || []).filter((r) => r.zavod && info[r.zavod] && info[r.zavod].yangi).map((r) => r.zavod))];
		dialog.fields_dict.guruhlar.$wrapper.html(
			parsed
				? `<div style="margin-bottom:8px"><b>${__("{0} ta pekin list bo'ladi", [Object.keys(groups).length])}</b>` +
						(fresh.length ? ` · <span class="text-info">${__("{0} ta yangi zavod saqlanganda ochiladi va Order'ga qo'shiladi", [fresh.length])}</span>` : "") +
						(empty ? ` · <span class="text-danger">${__("{0} qatorga zavod tanlanmagan", [empty])}</span>` : "") +
						`<ul style="margin:4px 0 0 18px;padding:0">${list}</ul></div>`
				: ""
		);
	};
	// Zavod nomi → {zavod: karta, yangi: 1/0, xato} (server: match_zavodlar). 2026-12-02: zavod fayldagi
	// supplier nomidan o'zi qo'yiladi; yo'q zavod saqlanganda Customer bo'lib ochiladi.
	const info = {};
	zavodlar.forEach((z) => (info[z] = { zavod: z, yangi: 0 }));
	const badge = (z) => {
		const m = info[z];
		if (!m) return "";
		if (m.xato) return ` <span class="text-danger" title="${esc(m.xato)}">⚠</span>`;
		return m.yangi ? ` <span class="text-info" title="${esc(__("Yangi zavod — saqlanganda ochiladi"))}">🆕</span>` : "";
	};
	const match = (names) => {
		const todo = [...new Set(names.filter((n) => n && !info[n]))];
		if (!todo.length) return Promise.resolve();
		return frappe.call({ method: `${PEKIN_METHOD}.match_zavodlar`, args: { names: JSON.stringify(todo) } }).then((r) => Object.assign(info, r.message || {}));
	};
	const render_table = () => {
		const list_id = `mix-zavodlar-${dialog.$wrapper.attr("data-dialog-id") || "x"}`;
		const known = [...new Set(zavodlar.concat(Object.values(info).map((m) => m.zavod)))];
		const datalist = `<datalist id="${list_id}">${known.map((z) => `<option value="${esc(z)}">`).join("")}</datalist>`;
		const body = parsed
			.map(
				(r, i) => `<tr class="${r.zavod && !(info[r.zavod] || {}).xato ? "" : "bg-warning-subtle"}">
					<td>${i + 1}</td>
					<td>${esc(r.part_name)}</td>
					<td class="text-right${flt(r.total_boxes) > 0 ? "" : " text-danger"}">${flt(r.total_boxes, 2)}</td>
					<td><select class="form-control input-xs" data-i="${i}" data-q="1">${QADOQ_TURLARI.map(
						(q) => `<option value="${q}"${(r.qadoq_turi || "Karobka") === q ? " selected" : ""}>${__(q)}</option>`
					).join("")}</select></td>
					<td class="text-right">${r.quantity ? flt(r.quantity) : "—"}</td>
					<td class="text-right">${flt(kg(r), 3)}</td>
					<td class="text-right">${flt(r.volume_cbm, 3)}</td>
					<td>${esc(r.supplier || "")}</td>
					<td style="min-width:180px"><div style="display:flex;align-items:center;gap:4px"><input class="form-control input-xs" list="${list_id}" data-i="${i}" data-f="zavod" value="${esc(r.zavod || "")}">${badge(r.zavod)}</div></td>
					<td><input class="form-control input-xs" data-i="${i}" data-f="raqam" value="${esc(r.raqam || "")}" style="min-width:90px"></td>
				</tr>`
			)
			.join("");
		$table.html(`<div style="max-height:55vh;overflow:auto"><table class="table table-bordered table-sm small">
			<thead><tr><th>#</th><th>${__("Mahsulot")}</th><th>${__("Joy")}</th><th>${__("Qadoq turi")}</th><th>${__("Dona")}</th><th>${__("Brutto, kg")}</th><th>m³</th>
			<th>${__("Xitoy supplier (fayldan)")}</th><th>${__("Zavod")}</th><th>${__("Pekin list raqami")}</th></tr></thead>
			<tbody>${body}</tbody></table></div>${datalist}`);
		render_groups();
	};
	$table.on("change", "[data-q]", (e) => {
		parsed[cint(e.target.dataset.i)].qadoq_turi = e.target.value;
	});
	$table.on("change", "[data-f]", (e) => {
		const i = cint(e.target.dataset.i);
		const field = e.target.dataset.f;
		const value = (e.target.value || "").trim();
		const row = parsed[i];
		const old = row[field] || "";
		// Bir xil supplier'li qatorlarda ham (bo'sh yoki shu eski qiymatdagilari) o'zgaradi.
		if (row.supplier) parsed.forEach((r) => r.supplier === row.supplier && (r[field] || "") === old && (r[field] = value));
		row[field] = value;
		(field === "zavod" ? match([value]) : Promise.resolve()).then(render_table);
	});
	// Zavod ustuni (2026-12-02): fayl tashlangach foydalanuvchi zavod qaysi ustunda ekanini tanlaydi
	// (Excel — sarlavha va namunalar ro'yxatidan, PDF/rasm — sarlavhani yozadi); Kimi faqat shu
	// ustundan oladi. Oxirgi tanlov eslab qolinadi.
	const COL_KEY = "logistika_mix_zavod_ustuni";
	const remembered = () => {
		try {
			return localStorage.getItem(COL_KEY) || "";
		} catch (e) {
			return "";
		}
	};
	const remember = (title) => {
		try {
			if (title) localStorage.setItem(COL_KEY, title);
		} catch (e) {
			/* brauzer xotirasi yopiq */
		}
	};
	const $ustun = dialog.fields_dict.ustun.$wrapper;
	const ask_column = (file) =>
		new Promise((resolve) => {
			const ext = (file.name.split(".").pop() || "").toLowerCase();
			const show = (inner, pick) => {
				$ustun.html(
					`<div class="alert alert-secondary" style="margin-bottom:8px"><div style="font-weight:600;margin-bottom:6px">${__(
						"Zavod (Xitoy supplier) qaysi ustunda?"
					)}</div><div style="display:flex;gap:8px;align-items:center">${inner}<button class="btn btn-primary btn-sm mix-oqish">📖 ${__(
						"O'qish"
					)}</button></div></div>`
				);
				$ustun.find(".mix-oqish").on("click", () => {
					const col = pick();
					if (col) remember(col.title || `#${col.index}`); // sarlavhasiz ustun — tartib raqami bilan
					$ustun.html(
						col
							? `<div class="text-muted small" style="margin-bottom:6px">${__("Zavod ustuni")}: <b>${esc(
									col.title || __("{0}-ustun (sarlavhasiz)", [col.index + 1])
							  )}</b></div>`
							: ""
					);
					resolve(col);
				});
			};
			if (!["xlsx", "xls"].includes(ext)) {
				show(
					`<input class="form-control input-sm mix-ustun" style="max-width:360px" placeholder="${esc(
						__("Ustun sarlavhasi, masalan: Chinese supplier contact")
					)}" value="${esc(remembered().startsWith("#") ? "" : remembered())}">`,
					() => {
						const title = ($ustun.find(".mix-ustun").val() || "").trim();
						return title ? { title } : null;
					}
				);
				return;
			}
			const reader = new FileReader();
			reader.onload = (ev) =>
				frappe
					.call({
						method: "logistika.erp_for_logistics.pekin_list_import.excel_columns",
						args: { content: ev.target.result.split(",", 2)[1] || "", file_extension: ext },
						freeze: true,
					})
					.then((r) => {
						const cols = (r.message && r.message.columns) || [];
						const saved = remembered();
						const by_title = cols.find((c) => (c.title ? c.title === saved : `#${c.index}` === saved));
						const chosen = by_title ? by_title.index : r.message && r.message.guess;
						const options = [`<option value="">${esc(__("— ustun yo'q (Kimi o'zi topsin)"))}</option>`]
							.concat(
								cols.map(
									(c) =>
										`<option value="${c.index}" ${c.index === chosen ? "selected" : ""}>${esc(
											(c.title || __("{0}-ustun (sarlavhasiz)", [c.index + 1])) + (c.samples.length ? " — " + c.samples.join(", ") : "")
										)}</option>`
								)
							)
							.join("");
						show(`<select class="form-control input-sm mix-ustun" style="max-width:560px">${options}</select>`, () => {
							const v = $ustun.find(".mix-ustun").val();
							const c = cols.find((x) => String(x.index) === v);
							return c ? { index: c.index, title: c.title, samples: c.samples } : null;
						});
					});
			reader.readAsDataURL(file);
		});
	const $status = logistika.pekin_import.dropzone(dialog.fields_dict.fayl.$wrapper, (file) => {
		parsed = null;
		qoshish = 1; // fayl — furaning bir qismi: boshqa pekin listlar o'zgarmaydi
		$table.html("");
		render_groups();
		ask_column(file).then((supplier_column) => logistika.pekin_import.read_file(file, $status, (data, meta) => {
			// Pekin list raqami — fayldan (Kimi o'qigan), jadvalda o'zgartirsa bo'ladi.
			parsed = data.map((r) => Object.assign({}, r, { zavod: "", raqam: meta.raqam || "" }));
			file_url = meta.file_url || ""; // asl fayl — pekin listlarda saqlanadi (2026-12-12)
			note(
				`<div class="alert alert-info" style="margin-bottom:8px">${__(
					"Fayldagi qatorlar furadagi boshqa pekin listlarga qo'shiladi. Shu zavod va raqamli pekin list bor bo'lsa — faqat u almashtiriladi."
				)}</div>`
			);
			// Zavod — fayldagi supplier nomidan (bor karta bo'lsa o'sha nomi bilan).
			match(parsed.map((r) => r.supplier)).then(() => {
				parsed.forEach((r) => {
					const m = r.supplier && info[r.supplier];
					r.zavod = m ? m.zavod : "";
				});
				return match(parsed.map((r) => r.zavod));
			}).then(render_table);
		}, null, { supplier_column }));
	});
	const submit = (replace, close) => {
		const values = dialog.get_values();
		if (!values) return;
		if (!parsed || !parsed.length) return frappe.msgprint(__("Avval pekin list faylini yuklang (Kimi o'qib bo'lsin)."));
		const missing = parsed.findIndex((r) => !r.zavod);
		if (missing >= 0) return frappe.msgprint(__("{0}-qator ({1}): zavodni tanlang", [missing + 1, parsed[missing].part_name]));
		const bad = parsed.findIndex((r) => (info[r.zavod] || {}).xato);
		if (bad >= 0) return frappe.msgprint(__("{0}-qator: {1}", [bad + 1, info[parsed[bad].zavod].xato]));
		frappe
			.call({
				method: `${PEKIN_METHOD}.save_mix`,
				args: { order_detail: frm.doc.name, fura: values.fura, rows: JSON.stringify(parsed), replace, file_url: file_url, qoshish },
				freeze: true,
			})
			.then((r) => {
				const res = r.message || {};
				if (res.exists) {
					const list = res.exists.map((e) => `${esc(e.zavod)}${e.raqam ? " — " + esc(e.raqam) : ""} (${__("{0} qator", [e.qatorlar])})`).join("<br>");
					frappe.confirm(
						qoshish
							? __("Bu pekin list furada bor va yangi fayl bilan almashtiriladi (boshqalari o'zgarmaydi):<br>{0}<br>Davom etilsinmi?", [list])
							: __("Bu furadagi pekin listlar shu jadval bo'yicha qayta yoziladi:<br>{0}<br>Davom etilsinmi?", [list]),
						() => submit(1, close)
					);
					return;
				}
				frappe.show_alert({ message: __("{0} ta pekin list saqlandi", [(res.saved || []).length]), indicator: "green" });
				frm.reload_doc();
				if (close) dialog.hide();
				else reset();
			});
	};
	dialog.show();
	show_uploaded();
}

function open_single_dialog(frm, rows) {
	const plates = rows.map((r) => r.xitoy_mashina_nomeri);
	let parsed = null;
	let file_url = "";
	let auto_raqam = "";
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
				// 2026-12-05: ixtiyoriy, fayldan o'zi qo'yiladi (Kimi o'qiydi).
				fieldname: "raqam",
				fieldtype: "Data",
				label: __("Pekin list / invoice raqami"),
				description: __("Fayldan o'zi qo'yiladi — tekshiring. Faylda bo'lmasa bo'sh qoldirsa ham bo'ladi."),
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
		logistika.pekin_import.read_file(file, $status, (data, meta) => {
			parsed = data;
			file_url = meta.file_url || ""; // asl fayl — Ichki Deklaratsiyada saqlanadi (2026-12-12)
			// Fayldagi raqam — maydon bo'sh yoki avvalgi fayldan qo'yilgan bo'lsa (qo'lda yozilgani qoladi).
			const current = dialog.get_value("raqam") || "";
			if (meta.raqam && (!current || current === auto_raqam)) dialog.set_value("raqam", meta.raqam);
			auto_raqam = meta.raqam || "";
			const tonna = data.reduce((s, r) => s + (flt(r.gross_weight) || flt(r.net_weight)), 0) / 1000;
			const kub = data.reduce((s, r) => s + flt(r.volume_cbm), 0);
			show_result(
				`<div class="text-success" style="font-weight:600">${frappe.utils.escape_html(file.name)}: ` +
					__("{0} qator · {1} t · {2} m³", [data.length, flt(tonna, 3), flt(kub, 3)]) +
					"</div>" +
					joy_summary(data)
			);
		});
	});
	const reset = () => {
		parsed = null;
		dialog.set_value("zavod", "");
		dialog.set_value("raqam", "");
		auto_raqam = "";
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
					args: { order_detail: frm.doc.name, fura: values.fura, zavod: values.zavod, raqam: values.raqam, rows: JSON.stringify(parsed), replace, file_url: file_url },
					freeze: true,
				})
				.then((r) => {
					const res = r.message || {};
					if (res.exists) {
						frappe.confirm(
							values.raqam
								? __("{0} furasida {1} zavodining {2} raqamli pekin listi bor ({3} qator). Yangi fayl bilan almashtirilsinmi?", [
										values.fura,
										values.zavod,
										values.raqam,
										res.qatorlar,
								  ])
								: __("{0} furasida {1} zavodining raqamsiz pekin listi bor ({2} qator). Yangi fayl bilan almashtirilsinmi?", [
										values.fura,
										values.zavod,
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

// Joy (qadoq) — asosiy birlik (2026-12-05): faylda nechta karobka/pallet/qop; joysiz qatorlar —
// saqlashda xato bo'ladi, shuning uchun oldindan ko'rsatiladi.
const QADOQ_TURLARI = ["Karobka", "Pallet", "Qop", "Dona"];
function joy_summary(rows) {
	const by_type = {};
	rows.forEach((r) => {
		if (flt(r.total_boxes) > 0) by_type[r.qadoq_turi || "Karobka"] = (by_type[r.qadoq_turi || "Karobka"] || 0) + flt(r.total_boxes);
	});
	const parts = Object.entries(by_type).map(([q, n]) => `${flt(n, 2)} ${__(q)}`);
	const missing = rows.map((r, i) => (flt(r.total_boxes) > 0 ? null : i + 1)).filter(Boolean);
	return (
		`<div class="small">${__("Joy")}: ${parts.join(" · ") || "—"}</div>` +
		(missing.length ? `<div class="small text-danger">${__("Joy soni yo'q qatorlar: {0} — faylni tekshiring", [missing.join(", ")])}</div>` : "")
	);
}

// Furalar ostida: yuklangan pekin listlar (fura, zavod, qatorlar, tonna, kub) — bosilsa ochiladi.
// "Umumiy" va "Xarajatlar" tablari (2026-12-06, spec 4.2): bitta so'rov — kartalar, ogohlantirishlar,
// fura kartalari, har fura xarajati va sarlavha yonidagi belgi.
const HOLAT_RANG = { Reja: "gray", "Yo'lda": "orange", Omborda: "green", "KZ'ga ortildi": "blue", Bekor: "red" };

function render_umumiy(frm) {
	const targets = ["umumiy_html", "fura_kartalari_html", "xarajat_html"].map((f) => frm.fields_dict[f]).filter(Boolean);
	clear_umumiy_badges(frm);
	if (frm.is_new()) {
		targets.forEach((f) => f.$wrapper.html(""));
		return;
	}
	const name = frm.doc.name;
	frappe.call({ method: `${OD_METHOD}.umumiy_info`, args: { order_detail: name } }).then((r) => {
		const d = r.message;
		// Javob kechiksa: forma boshqa hujjatga o'tgan bo'lishi mumkin — eski ma'lumot chizilmaydi (review).
		if (!d || frm.is_new() || frm.doc.name !== name) return;
		frm.fields_dict.umumiy_html && frm.fields_dict.umumiy_html.$wrapper.html(umumiy_top_html(d));
		frm.fields_dict.fura_kartalari_html && frm.fields_dict.fura_kartalari_html.$wrapper.html(truck_cards_html(d));
		frm.fields_dict.xarajat_html && frm.fields_dict.xarajat_html.$wrapper.html(costs_html(d));
		set_umumiy_badges(frm, d);
		bind_umumiy_clicks(frm);
	});
}

function clear_umumiy_badges(frm) {
	frm.page.wrapper && frm.page.wrapper.find(".odu-badge").remove();
}

function set_umumiy_badges(frm, d) {
	clear_umumiy_badges(frm);
	if (!frm.page.indicator) return;
	const esc = frappe.utils.escape_html;
	const badges = [];
	if (d.indicator) badges.push(`<span class="indicator-pill ${d.indicator.color} odu-badge">${esc(d.indicator.text)}</span>`);
	const unassigned = (d.warnings || []).find((w) => w.key === "unassigned");
	if (unassigned) badges.push(`<span class="indicator-pill orange odu-badge">${esc(unassigned.text)}</span>`);
	frm.page.indicator.after(badges.join(""));
}

function umumiy_top_html(d) {
	const esc = frappe.utils.escape_html;
	const c = d.cards;
	const kz = c.kz_furalar || [];
	const card = (label, value, note) =>
		`<div class="odu-card"><span>${label}</span><b>${value}</b><small>${note}</small></div>`;
	const cards = [
		card(__("Furalar"), c.fura_soni, esc(c.holat_xulosa || "")),
		card(__("Tonna (fakt)"), `${flt(c.fakt_tonna, 2)} t`, `${__("Reja")}: ${flt(c.reja_tonna, 2)} t`),
		card(__("Pekin list"), `${c.pekin_yuklangan} / ${c.fura_soni}`, `${c.pekin_qator} ${__("qator")} · ${format_number(c.jami_joy, null, 0)} ${__("joy")}`),
		card(
			__("KZ fura"),
			kz.length ? esc(kz.map((t) => t.mashina_raqami || t.name).join(", ")) : "—",
			kz.length ? `Truck Dispatch ${kz.map((t) => `<a href="/app/truck-dispatch/${encodeURIComponent(t.name)}">${esc(t.name)}</a>`).join(", ")}` : __("Biriktirilmagan")
		),
	].join("");
	const warnings = (d.warnings || [])
		.map((w) => {
			let link = "";
			if (w.doctype && w.name) {
				link = `<a href="/app/${frappe.router.slug(w.doctype)}/${encodeURIComponent(w.name)}">${__("Ochish")}</a>`;
			} else if (w.action === "pekin") {
				link = `<a href="#" data-odu-action="pekin">${__("Pekin list yuklash")}</a>`;
			} else if (w.action === "furalar") {
				link = `<a href="#" data-odu-action="furalar">${__("Furalar")}</a>`;
			}
			return `<div class="odu-warn ${w.level}"><span><b>${esc(w.text)}.</b> ${esc((w.plates || []).join(", "))}</span>${link}</div>`;
		})
		.join("");
	return `<div class="odu"><div class="odu-cards">${cards}</div>${warnings}</div>`;
}

function truck_cards_html(d) {
	const esc = frappe.utils.escape_html;
	if (!(d.trucks || []).length) return `<div class="text-muted small">${__("Fura qo'shilmagan")}</div>`;
	const cards = d.trucks
		.map(
			(t) => `<div class="odu-truck" data-odu-row="${esc(t.name)}">
				<div class="odu-row"><b>${esc(t.plate || "")}</b><span class="indicator-pill ${HOLAT_RANG[t.holat] || "gray"}">${esc(__(t.holat || ""))}</span></div>
				<small>${esc(t.turi || "—")}</small>
				<div class="odu-progress"><i style="width:${cint(t.progress)}%"></i></div>
				<div class="odu-row"><small>${__("Chiqdi")} ${esc(t.chiqdi || "—")}</small><small>${__("Keldi")} ${esc(t.keldi || "—")}</small></div>
				<div class="odu-row"><span>${flt(t.tonna, 2)} t</span><span>${format_number(t.joy, null, 0)} ${__("joy")}</span></div>
			</div>`
		)
		.join("");
	return `<div class="odu"><div class="odu-trucks">${cards}</div></div>`;
}

function costs_html(d) {
	const esc = frappe.utils.escape_html;
	const money = (v) => (flt(v) ? format_currency(v, d.valyuta) : "—");
	const rows = (d.costs || [])
		.map(
			(c) => `<tr>
				<td><b>${esc(c.plate || "")}</b></td>
				<td class="text-right">${money(c.fura_haqi)}</td>
				<td class="text-right">${money(c.sugurta)}</td>
				<td class="text-right">${money(c.konteyner)}</td>
				<td class="text-right"><b>${money(c.jami)}</b></td>
				<td>${c.fura_pi ? `<a href="/app/purchase-invoice/${encodeURIComponent(c.fura_pi)}">${esc(c.fura_pi)}</a>` : "—"}</td>
				<td>${c.pi_holat ? esc(__(c.pi_holat)) : "—"}</td>
			</tr>`
		)
		.join("");
	return `<table class="table table-bordered table-sm small odu-costs">
		<thead><tr><th>${__("Fura")}</th><th class="text-right">${__("Fura haqi")}</th><th class="text-right">${__("Sug'urta")}</th>
			<th class="text-right">${__("Konteyner")}</th><th class="text-right">${__("Jami")}</th><th>Purchase Invoice</th><th>${__("To'lov")}</th></tr></thead>
		<tbody>${rows}</tbody>
		<tfoot><tr><th colspan="4">${__("Jami")}</th><th class="text-right">${money(d.costs_total)}</th><th colspan="2"></th></tr></tfoot>
	</table>`;
}

function open_fura_row(frm, name) {
	frm.scroll_to_field("furalar");
	const row = name && frm.fields_dict.furalar.grid.grid_rows_by_docname[name];
	row && row.show_form();
}

function bind_umumiy_clicks(frm) {
	const $root = frm.$wrapper;
	$root.off("click.odu");
	$root.on("click.odu", "[data-odu-row]", (e) => open_fura_row(frm, $(e.currentTarget).attr("data-odu-row")));
	$root.on("click.odu", "[data-odu-action]", (e) => {
		e.preventDefault();
		const action = $(e.currentTarget).attr("data-odu-action");
		if (action === "furalar") open_fura_row(frm, null);
		if (action === "pekin") {
			const saved_rows = (frm.doc.furalar || []).filter((r) => !r.__islocal);
			saved_rows.length && open_pekin_dialog(frm, saved_rows);
		}
	});
}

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
					<td class="text-right">${format_number(d.joy, null, 0)}</td>
					<td class="text-right">${format_number(d.dona, null, 0)}</td>
					<td class="text-right">${flt(d.jami_tonna, 3)}</td>
					<td class="text-right">${flt(d.jami_kub, 3)}</td>
					<td>${d.holat ? `<span class="indicator-pill ${HOLAT_RANG[d.holat] || "gray"}">${esc(__(d.holat))}</span>` : ""}</td>
				</tr>`
			)
			.join("");
		const sum = (f) => flt(docs.reduce((s, d) => s + flt(d[f]), 0), 3);
		field.$wrapper.html(`<table class="table table-bordered table-sm small" style="margin:0">
			<thead><tr><th>${__("Fura")}</th><th>${__("Zavod")}</th><th>${__("Raqam")}</th><th class="text-right">${__("Qatorlar")}</th>
				<th class="text-right">${__("Joy")}</th><th class="text-right">${__("Dona")}</th>
				<th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th><th>${__("Holat")}</th></tr></thead>
			<tbody>${body}</tbody>
			<tfoot><tr><th colspan="4">${__("Jami")}</th><th class="text-right">${format_number(sum("joy"), null, 0)}</th>
				<th class="text-right">${format_number(sum("dona"), null, 0)}</th><th class="text-right">${sum("jami_tonna")}</th>
				<th class="text-right">${sum("jami_kub")}</th><th></th></tr></tfoot>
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
				// 2026-12-03: mahsulot nomi — fura qatorida (birinchi ustun).
				{
					fieldname: "mahsulot_nomi",
					fieldtype: "Data",
					label: __("Mahsulot nomi"),
					reqd: 1,
					default: ((frm.doc.furalar || []).slice(-1)[0] || {}).mahsulot_nomi || "",
				},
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
					mahsulot_nomi: values.mahsulot_nomi,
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
// "Bugungi kuzatuv" (2026-12-06): yo'ldagi hamma fura uchun bugungi sana va hozirgi vaqt bilan qator —
// foydalanuvchi faqat "Qayerdaligi"ni yozadi va saqlaydi (bugun qatori bor fura qo'shilmaydi).
function add_today_tracking(frm) {
	const run = () =>
		frappe.call({ method: `${OD_METHOD}.bugungi_kuzatuv`, args: { order_detail: frm.doc.name } }).then((r) => {
			const rows = r.message || [];
			if (!rows.length) {
				frappe.show_alert({ message: __("Yo'ldagi hamma fura bugun kiritilgan (yoki yo'lda fura yo'q)"), indicator: "blue" }, 6);
				return;
			}
			set_tracking_plate_options(frm);
			rows.forEach((values) => frm.add_child("kunlik_kuzatuv", values));
			frm.refresh_field("kunlik_kuzatuv");
			apply_tracking_row_states(frm);
			frm.scroll_to_field("kunlik_kuzatuv");
			frappe.show_alert({ message: __("{0} ta fura qo'shildi — joyini yozib saqlang", [rows.length]), indicator: "green" }, 6);
		});
	if (frm.is_dirty()) frm.save().then(run);
	else run();
}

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

// Sborniy zakaz (2026-12-11): Order'da "Sborniy zakaz" belgisi bo'lsa — bitta qator: logistika kompaniyasi, olib kelish
// narxi va taxminiy kelish sanasi. Fura raqami / zavoddan chiqish kerak emas: yuk omborga "Egasiz yuk" bo'lib tushadi
// va unga shu Order Detail biriktiriladi.
function sborniy_setup(frm) {
	const known = frm.doc.__onload && "sborniy_zakaz" in frm.doc.__onload;
	const ready = known
		? Promise.resolve(frm.doc.__onload.sborniy_zakaz)
		: frm.doc.order
		? frappe.db.get_value("Order", frm.doc.order, "sborniy_zakaz").then((r) => (r.message || {}).sborniy_zakaz)
		: Promise.resolve(0);
	ready.then((value) => {
		frm.sborniy_zakaz = cint(value);
		const grid = frm.fields_dict.furalar && frm.fields_dict.furalar.grid;
		if (!grid) return;
		const sb = !!frm.sborniy_zakaz;
		grid.update_docfield_property("xitoy_haydovchi", "label", sb ? __("Logistika kompaniyasi") : __("Xitoy haydovchi (mashina raqami)"));
		grid.update_docfield_property("xitoy_fura_summasi", "label", sb ? __("Olib kelish narxi") : __("Fura olib kelish summasi"));
		grid.update_docfield_property("kelish_sanasi", "label", sb ? __("Taxminiy kelish sanasi") : __("Kelish sanasi (reja)"));
		["truck_type", "zavoddan_chiqish_sanasi", "xitoy_mashina_nomeri", "xitoy_fura_telefon"].forEach((f) => grid.update_docfield_property(f, "hidden", sb ? 1 : 0));
		grid.cannot_add_rows = sb && (frm.doc.furalar || []).length >= 1;
		grid.refresh();
		if (sb) {
			frm.dashboard.set_headline(
				__("Sborniy zakaz: faqat logistika kompaniyasi, narxi va taxminiy kelish sanasi. Yuk omborga \"Egasiz yuk\" bo'lib tushadi — o'shanda shu Order Detail biriktiriladi va narx kompaniyaga qarz bo'ladi."),
				"blue"
			);
		}
	});
}
