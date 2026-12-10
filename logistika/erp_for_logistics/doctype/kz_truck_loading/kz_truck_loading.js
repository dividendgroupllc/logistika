// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

frappe.ui.form.on("KZ Truck Loading", {
	onload(frm) {
		if (frm.is_new() && !frm.doc.masul_xodim) {
			// Ortishga mas'ul — kiritayotgan foydalanuvchining Employee'si (server ham to'ldiradi).
			frappe.db.get_value("Employee", { user_id: frappe.session.user, status: "Active" }, "name").then((r) => {
				if (r.message && r.message.name && !frm.doc.masul_xodim) frm.set_value("masul_xodim", r.message.name);
			});
		}
		frm.set_query("harajat_turi", "yuklash_xarajatlari", () => {
			return { query: "logistika.erp_for_logistics.ombor_xarajatlari.get_ombor_xarajati_accounts" };
		});
	},
	refresh(frm) {
		set_kz_truck_options(frm);
		logistika.ombor_rasm.galereya(frm); // rasmlar bosilsa ochiladi (2026-12-10)
		show_pekin_lists(frm);
		set_china_truck_options(frm);
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("📥 Yuklarni tortish"), () => pull_loads(frm), __("Yuklar"));
			frm.add_custom_button(__("✅ Hammasini ortish"), () => load_all(frm), __("Yuklar"));
		}
		logistika.ombor_xizmat.attach(frm, "yuklash_xarajatlari", "ortish");
		if (frm.doc.docstatus === 1 && !frm.doc.dosmotr_vaqti) {
			frm.add_custom_button(__("🛃 Dosmotrga tushdi"), () =>
				frappe.confirm(__("KZ fura bojxonada dosmotrga tushdimi?"), () =>
					frappe
						.call({ method: "logistika.erp_for_logistics.omborchi.mark_dosmotr", args: { name: frm.doc.name }, freeze: true })
						.then(() => frm.reload_doc())
				)
			);
		}
		if (frm.doc.ortish_rejasi) {
			frm.set_intro(__("Ofis rejasi bo'yicha: {0} — \"Reja\" ustunida ortilishi kerak bo'lgan miqdor", [frm.doc.ortish_rejasi]), "blue");
		}
		if (!frm.is_new() && frm.doc.kz_truck) {
			frm.add_custom_button(__("Yuklash sxemasi (3D)"), () => {
				frappe.route_options = { kz_truck_loading: frm.doc.name };
				frappe.set_route("load-optimizer");
			});
		}
	},
	kz_truck(frm) {
		// 2026-12-01: KZ fura — shu furaga qo'yilgan hamma mijozlar yuki bitta hujjatda.
		frm.set_value("manba_china_truck", "");
		set_china_truck_options(frm);
		if (frm.doc.kz_truck && !(frm.doc.yuklar || []).length) pull_loads(frm);
	},
	gps_device_id(frm) {
		if (frm.doc.docstatus === 1) frm.save("Update");
	},
});

// "Hammasini ortish": har bir qatorda fakt = ombordagi qoldiq (qatorlar (Order Detail,
// mahsulot, Xitoy fura) bo'yicha — har birining qoldig'i alohida, yig'indisi umumiy qoldiqdan
// oshmaydi). Keyin kerak bo'lsa qo'lda kamaytiriladi.
function load_all(frm) {
	const rows = frm.doc.yuklar || [];
	if (!rows.length) {
		frappe.msgprint(__("Avval \"Yuklarni tortish\" bilan yuklarni tortib oling."));
		return;
	}
	// Reja bo'lsa — reja miqdori (ombordagidan oshmaydi), bo'lmasa ombordagi hammasi.
	rows.forEach((row) =>
		frappe.model.set_value(row.doctype, row.name, "fakt_ortilgan", row.reja ? Math.min(flt(row.reja), flt(row.ombor_fakt)) : flt(row.ombor_fakt))
	);
	frm.dirty();
	frappe.show_alert({ message: __("Barcha yuklar to'liq ortildi deb belgilandi"), indicator: "green" });
}

// KZ furaga (Truck Dispatch'da) qo'yilgan hamma mijozlarning omborda qoldig'i bor yuklari
// (reja bo'lsa — faqat reja yuklari). Qayta bosilsa jadval yangilanadi.
function pull_loads(frm) {
	if (!frm.doc.kz_truck) {
		frappe.msgprint(__("Avval KZ furani tanlang."));
		return;
	}
	frappe.call({
		method: "logistika.erp_for_logistics.ombor_ledger.pull_for_kz_loading",
		args: {
			kz_truck: frm.doc.kz_truck,
			kz_truck_loading: frm.is_new() ? null : frm.doc.name,
			china_truck: frm.doc.manba_china_truck || null,
		},
		freeze: true,
		freeze_message: __("Tortilmoqda..."),
		callback: (r) => {
			const items = r.message || [];
			if (!items.length) {
				frappe.msgprint(
					frm.doc.manba_china_truck
						? __("\"{0}\" Xitoy furasidan omborda yuk qolmagan.", [frm.doc.manba_china_truck])
						: __("Bu KZ furaga qo'yilgan mijozlarning omborda yuki yo'q.")
				);
				return;
			}
			// Ombor — yuk turgan (Order Detail'da belgilangan) ombor. Order yuki bir nechta omborda
			// bo'lsa — Xitoy furani tanlash kerak (bitta KZ yuklash — bitta ombor).
			const omborlar = [...new Set(items.map((item) => item.ombor))];
			if (omborlar.length > 1) {
				frappe.msgprint(
					__("Yuklar bir nechta omborda: {0}. Avval \"Xitoy fura\" ni tanlang.", [omborlar.join(", ")])
				);
				return;
			}
			frm.set_value("ombor", omborlar[0]);
			frm.clear_table("yuklar");
			items
				.filter((item) => item.ombor === frm.doc.ombor)
				.forEach((item) => {
					const row = frm.add_child("yuklar");
					Object.assign(row, {
						china_truck: item.china_truck,
						order: item.order,
						ichki_deklaratsiya: item.ichki_deklaratsiya,
						part_name: item.part_name,
						quantity: item.quantity,
						ombor_fakt: item.ombor_fakt,
						reja: item.reja || 0,
						fakt_ortilgan: 0,
						volume_cbm: item.volume_cbm,
						net_weight: item.net_weight,
					});
				});
			frm.refresh_field("yuklar");
			frm.dirty();
			frappe.show_alert({ message: __("{0} ta yuk qatori tortildi", [frm.doc.yuklar.length]), indicator: "green" });
		},
	});
}

frappe.ui.form.on("KZ Truck Loading", {
	setup(frm) {
		frm.set_query("tolov_hisobi", () => ({
			filters: { account_type: ["in", ["Cash", "Bank"]], is_group: 0 },
		}));
	},
});


// KZ fura — Truck Dispatch'da qo'yilgan, hali ortilmaganlari (yonida mijozlari).
function set_kz_truck_options(frm) {
	if (frm.doc.docstatus !== 0) return;
	frappe
		.call("logistika.erp_for_logistics.api.open_kz_trucks", { current: frm.is_new() ? null : frm.doc.name })
		.then((r) => {
			const options = [{ value: "", label: "" }].concat(
				(r.message || []).map((t) => ({ value: t.kz_truck, label: `${t.kz_truck} — ${t.orders.map((o) => o.client || o.order).join(", ")}` }))
			);
			if (frm.doc.kz_truck && !options.some((o) => o.value === frm.doc.kz_truck)) options.push({ value: frm.doc.kz_truck, label: frm.doc.kz_truck });
			frm.set_df_property("kz_truck", "options", options);
		});
}

// "Xitoy fura (ixtiyoriy)": KZ furaga qo'yilgan mijozlarning omborda yuki qolgan Xitoy furalari — tanlansa,
// "Yuklarni tortish" faqat shu furadan kelgan yuklarni oladi.
function set_china_truck_options(frm) {
	if (!frm.doc.kz_truck || frm.doc.docstatus !== 0) {
		frm.set_df_property("manba_china_truck", "options", ["", frm.doc.manba_china_truck || ""].filter((v, i) => i === 0 || v));
		return;
	}
	frappe
		.call({
			method: "logistika.erp_for_logistics.ombor_ledger.china_trucks_with_stock",
			args: { kz_truck: frm.doc.kz_truck, kz_truck_loading: frm.is_new() ? null : frm.doc.name },
		})
		.then((r) => {
			const plates = r.message || [];
			if (frm.doc.manba_china_truck && !plates.includes(frm.doc.manba_china_truck)) plates.push(frm.doc.manba_china_truck);
			frm.set_df_property("manba_china_truck", "options", [""].concat(plates));
		});
}

// Shu furaga ortilgan yuklarning pekin listlari (2026-12-10) — "Yuklar" ustida; faqat ombor xarajatini
// ko'radiganlarga (permlevel 1; prod'da wanhuy), omborchiga emas. Bosilsa — qatorlar oynada.
function show_pekin_lists(frm) {
	const $yuklar = frm.fields_dict.yuklar && frm.fields_dict.yuklar.$wrapper;
	if (!$yuklar) return;
	$yuklar.prev(".ortish-pekin").remove();
	if (frm.is_new() || !frappe.perm.has_perm(frm.doctype, 1, "read")) return;
	frappe.call({ method: "logistika.erp_for_logistics.doctype.kz_truck_loading.kz_truck_loading.pekin_listlar", args: { name: frm.doc.name } }).then((r) => {
		const lists = r.message || [];
		const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
		$yuklar.prev(".ortish-pekin").remove();
		const items = lists.length
			? lists
					.map(
						(p, i) => `<a class="ortish-pekin-item" data-i="${i}">
							📦 <b>${esc(p.zavod || __("Pekin list"))}</b>${p.raqam ? " · " + esc(p.raqam) : ""}
							<span class="text-muted">· ${esc(p.fura)} · ${esc(p.order_detail)} · ${__("{0} qator", [p.qatorlar.length])} · ${format_number(p.tonna, null, 3)} t · ${format_number(p.kub, null, 3)} m³</span>
						</a>`
					)
					.join("")
			: `<span class="text-muted">${__("Bu yuklarga pekin list yuklanmagan")}</span>`;
		const $box = $(`<div class="ortish-pekin"><div class="ortish-pekin-title">${__("Pekin listlar")}</div>${items}</div>`).insertBefore($yuklar);
		$box.on("click", ".ortish-pekin-item", (e) => open_pekin_list(lists[cint($(e.currentTarget).attr("data-i"))]));
	});
}

function open_pekin_list(p) {
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const num = (v, d) => (v ? format_number(v, null, d) : "");
	const rows = p.qatorlar
		.map(
			(q, i) => `<tr><td>${i + 1}</td><td>${esc(q.part_name)}</td><td class="text-right">${num(q.quantity, 0)}</td>
				<td class="text-right">${num(q.total_boxes, 0)}</td><td>${esc(q.qadoq_turi || "")}</td>
				<td class="text-right">${num(q.net_weight, 2)}</td><td class="text-right">${num(q.gross_weight, 2)}</td><td class="text-right">${num(q.volume_cbm, 3)}</td></tr>`
		)
		.join("");
	const d = new frappe.ui.Dialog({
		title: `${__("Pekin list")}: ${p.zavod || ""} ${p.raqam || ""}`,
		size: "extra-large",
		fields: [{ fieldtype: "HTML", fieldname: "jadval" }],
	});
	d.fields_dict.jadval.$wrapper.html(`
		<div class="text-muted small" style="margin-bottom: 8px;">
			${esc(p.fura)} · ${esc(p.order_detail)} · ${format_number(p.tonna, null, 3)} t · ${format_number(p.kub, null, 3)} m³
			${p.ochish ? ` · <a href="/app/ichki-deklaratsiya/${encodeURIComponent(p.name)}" target="_blank">${__("Hujjatni ochish")}</a>` : ""}
		</div>
		<div style="max-height: calc(100vh - 260px); overflow: auto;">
			<table class="table table-bordered table-sm small" style="min-width: 720px; margin: 0;">
				<thead><tr><th>#</th><th>${__("Mahsulot")}</th><th class="text-right">${__("Soni")}</th><th class="text-right">${__("Karobka")}</th>
					<th>${__("Qadoq turi")}</th><th class="text-right">${__("Netto (kg)")}</th><th class="text-right">${__("Brutto (kg)")}</th><th class="text-right">${__("Kub")}</th></tr></thead>
				<tbody>${rows}</tbody>
			</table>
		</div>`);
	d.show();
}

frappe.dom.set_style(`
.ortish-pekin { border: 1px solid var(--border-color); border-radius: 8px; padding: 8px 12px; margin-bottom: 12px; background: var(--subtle-fg); }
.ortish-pekin-title { font-weight: 600; margin-bottom: 4px; }
.ortish-pekin-item { display: block; padding: 4px 0; cursor: pointer; text-decoration: none; }
.ortish-pekin-item:hover b { text-decoration: underline; }
`);
