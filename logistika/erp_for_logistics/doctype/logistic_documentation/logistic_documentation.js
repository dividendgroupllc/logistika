// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

// Logistic Documentation — bosqichli jarayon: Peregruz xodimi → mijoz (Pekin invoice) →
// ED/CMR xodimi (zavod qatorlarida, belgilanganlarga birdan) → tashqi broker ("Tayyor": tur + summa,
// tannarxga) → Yakunlandi. CO 2026-12-09 dan yuritilmaydi. Tugmalar faqat Logistika Settings'da shu
// qadamga tanlangan foydalanuvchiga (yoki System Manager'ga).

const LD = "logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation";
const LDQ = "logistika.erp_for_logistics.ld_qatorlar";
const LDX = "logistika.erp_for_logistics.ld_xabar";
const LD_DUPLICATE_LABEL = "Bu order+fura uchun Logistic Documentation";
const S = {
	qoralama: "Peregruz qilinyapti",
	invoice: "Mijozdan invoice va pekin list kutilyapti",
	tayyorlash: "ED va CMR qilinyapti",
	brokerda: "Tranzitniy oformleniya qilinyapti",
	yetishmaydi: "Hujjat yetishmaydi",
	yakun: "Yakunlandi",
};
// Peregruz danniy (换装信息) fayli: hujjat, rasm, jadval yoki arxiv (2026-12-10: .rar/.zip ham — zavodlar
// ko'pincha arxivda yuboradi; mijozga Telegram'da hujjat bo'lib boradi).
const PEREGRUZ_FAYL = [".pdf", ".jpg", ".jpeg", ".png", ".webp", ".doc", ".docx", ".xls", ".xlsx", ".rar", ".zip", ".7z"];
const TURLAR = [
	{ value: "Акт перегруза", label: "Akt peregruza (Акт перегруза)" },
	{ value: "Тир карнет", label: "TIR karnet (Тир карнет)" },
];

// Order'dagi "Hujjatlarni kim qiladi" (2026-12-03): ED, tranzit — biz qilamizmi.
function steps(frm) {
	return (frm.doc.__onload && frm.doc.__onload.ld_steps) || { ed: true, tranzit: true };
}

function is_admin() {
	return frappe.user.has_role("System Manager");
}

// Shu qadamning egasimi: "peregruz" | "ed_cmr" | "broker".
function is_step(frm, key) {
	if (is_admin()) return true;
	if (key === "broker") return frm.doc.broker === frappe.session.user;
	const users = (frm.doc.__onload && frm.doc.__onload.ld_users) || {};
	return [].concat(users[key] || []).includes(frappe.session.user);
}

function only_broker() {
	return (
		frappe.user.has_role("Tashqi broker") &&
		!["Tashqi logistika bo'limi", "System Manager"].some((r) => frappe.user.has_role(r))
	);
}

frappe.ui.form.on("Logistic Documentation", {
	setup(frm) {
		// Faqat KZ furaga ortilgan, hujjat bosqichidagi Order'lar (2026-11-29).
		frm.set_query("order", () => ({ query: "logistika.erp_for_logistics.api.orders_for_ld" }));
		// Dokument xarajati — faqat "Dokument xarajatlari" papkasidagi hisoblar.
		frm.set_query("harajat_turi", "xarajatlar", () => ({
			query: "logistika.erp_for_logistics.xarajat_guruhlari.xarajat_hisoblari",
			filters: { guruh: "dokument" },
		}));
	},
	onload(frm) {
		// 2026-12-03: yangi LD — qatorli (har pekin list / zavod invoice'i alohida qator).
		if (frm.is_new() && !frm.doc.qatorli) frm.doc.qatorli = 1;
	},
	refresh(frm) {
		logistika.ombor_rasm.ortish_paneli(frm); // ombordan ortish rasmlari (2026-12-10)
		logistika.td_hujjat.panel(frm); // KZ fura hujjatlari — Truck Dispatch'dan (2026-12-12)
		const s = frm.doc.status || S.qoralama;
		if (s === S.qoralama) logistika.truck_options.apply(frm, { kz: "kz_truck" });
		hide_for_broker(frm);
		lock_fields(frm);
		show_intro(frm);
		render_info(frm);
		render_rows(frm);
		check_duplicate_ld(frm);
		if (!frm.is_new()) add_buttons(frm);
		if (!frm.is_new()) chat_realtime(frm);
	},
	order(frm) {
		logistika.truck_options.apply(frm, { kz: "kz_truck" });
	},
	kz_truck(frm) {
		// KZ fura — Order'dan keyin tanlanadigan ikkinchi maydon: shu juftlik uchun LD bormi.
		check_duplicate_ld(frm);
	},
});

function add_buttons(frm) {
	const s = frm.doc.status;
	const primary = (label, fn) => frm.add_custom_button(label, fn).addClass("btn-primary");
	const docs_step = s === S.tayyorlash || s === S.yetishmaydi;

	const legacy = !frm.doc.qatorli;
	if (legacy && s === S.qoralama && is_step(frm, "peregruz")) {
		primary(__("Kliyentga jo'natish"), () => {
			if (!frm.doc.peregruz_hujjat) {
				frappe.msgprint(__("Avval Peregruz danniy hujjatini yuklang"));
				return;
			}
			run(frm, "send_to_client").then((r) => logistika.telegram_jobs.queued(r));
		});
	}
	if (legacy && s === S.qoralama && is_step(frm, "peregruz")) {
		frm.add_custom_button(frm.doc.peregruz_hujjat ? __("Peregruz PDF'ni tahrirlash") : __("Peregruz PDF yasash"), () => peregruz_pdf_dialog(frm));
	}
	if (legacy && (s === S.qoralama || s === S.invoice) && is_step(frm, "peregruz")) {
		frm.add_custom_button(__("Pekin invoice yuklash (mijoz o'rniga)"), () => upload_invoice(frm));
	}
	const st = steps(frm);
	// 2026-12-11 (prod LD-2026-00029): "CMR tayyor" — faqat invoice va CMR; keyin darhol tashqi brokerga.
	if (docs_step && is_step(frm, "ed_cmr") && !frm.doc.ed_cmr_tayyor) {
		frm.add_custom_button(__("CMR tayyor"), () => run(frm, "mark_ed_cmr_ready"));
	}
	// ED — eng oxirida (brokerda yoki yakunlangandan keyin ham), alohida "ED tayyor".
	if (ed_open(frm) && !frm.doc.ed_tayyor) {
		frm.add_custom_button(__("ED tayyor"), () => run(frm, "mark_ed_ready"));
	}
	const ready = frm.doc.ed_cmr_tayyor;
	if (s === S.tayyorlash && is_step(frm, "ed_cmr") && ready) {
		if (st.tranzit) primary(__("Tashqi brokerga jo'natish"), () => run(frm, "send_to_broker"));
		else primary(__("Yakunlash (tranzit mijozda)"), () => run(frm, "finish_without_broker"));
	}
	if (s === S.yetishmaydi && is_step(frm, "ed_cmr") && ready) {
		primary(__("Brokerga qayta jo'natish"), () => run(frm, "resend_to_broker"));
	}
	if (s === S.brokerda && is_step(frm, "broker")) {
		primary("✅ " + __("Tayyor"), () => broker_ready(frm));
		frm.add_custom_button(__("Hujjat yetishmaydi"), () => request_documents(frm));
	}
	const ol = frm.doc.__onload || {};
	if (s === S.yakun && frm.doc.tr_hujjat_turi && ol.ld_summa_meniki) {
		const label = "💵 " + (ol.ld_summa_yozilgan ? __("Tranzit summasini tuzatish") : __("Tranzit summasini yozish"));
		(ol.ld_summa_yozilgan ? frm.add_custom_button(label, () => transit_summa(frm)) : primary(label, () => transit_summa(frm)));
	}
	// Yozishma (2026-12-10): LD brokerga yuborilgandan keyin broker va bizning xodimlar orasida.
	if (frm.doc.broker) chat_button(frm);
}

function run(frm, method, args = {}) {
	const call = () =>
		frappe
			.call({ method: `${LD}.${method}`, args: { name: frm.doc.name, ...args }, freeze: true })
			.then((r) => {
				frm.reload_doc();
				return r;
			});
	return frm.is_dirty() ? frm.save().then(call) : call();
}

function lock_fields(frm) {
	const s = frm.doc.status || S.qoralama;
	const docs_step = s === S.tayyorlash || s === S.yetishmaydi;
	// 2026-12-12: bitta mijozning bir nechta Order'i bitta LD'da — asosiy Order o'zgarmaydi.
	const shared = (frm.doc.orderlar || "").includes(",");
	frm.set_df_property("order", "read_only", s !== S.qoralama || shared);
	frm.set_df_property("kz_truck", "read_only", s !== S.qoralama || shared);
	frm.set_df_property("peregruz_hujjat", "read_only", !(s === S.qoralama && is_step(frm, "peregruz")));
	frm.set_df_property("cmr", "read_only", !(docs_step && is_step(frm, "ed_cmr")));
	frm.set_df_property("ed", "read_only", !(ed_open(frm) && !frm.doc.ed_tayyor));
	// Zavod qatorlari jadvali — tizimniki (CO 2026-12-09 dan yuritilmaydi, eski fayllar faqat o'qiladi).
	const co_rows = frm.doc.co_zavodlar || [];
	if (frm.fields_dict.co_zavodlar && frm.fields_dict.co_zavodlar.grid) {
		frm.set_df_property("co_zavodlar", "cannot_add_rows", 1);
		frm.set_df_property("co_zavodlar", "cannot_delete_rows", 1);
	}
	// Qatorli LD: zavod qatorlari yuqoridagi jadvalda (ED va CMR ham qatorda, 2026-12-09).
	frm.toggle_display("co_zavodlar", co_rows.length > 0 && !frm.doc.qatorli);
	frm.toggle_display("cmr", !frm.doc.qatorli || !!frm.doc.cmr);
	frm.toggle_display("ed", (steps(frm).ed && !frm.doc.qatorli) || !!frm.doc.ed);
}

function show_intro(frm) {
	frm.set_intro("");
	const s = frm.doc.status;
	const last = (frm.doc.qaytarishlar || []).slice(-1)[0];
	if (s === S.invoice) {
		frm.set_intro(__("Peregruz danniy mijozga yuborildi — Pekin invoice kutilmoqda."), "blue");
	} else if (s === S.tayyorlash) {
		frm.set_intro(__("Invoice va CMR'ni yuklang, \"CMR tayyor\"ni bosing va tashqi brokerga jo'nating. ED — keyin, eng oxirida (alohida \"ED tayyor\")."), "blue");
	} else if (s === S.yetishmaydi && last) {
		frm.set_intro(
			__("Tashqi broker qaytardi: <b>{0}</b>{1}. Hujjatni tuzatib, qayta jo'nating.", [
				frappe.utils.escape_html(last.sabab),
				last.izoh ? " — " + frappe.utils.escape_html(last.izoh) : "",
			]),
			"orange"
		);
	} else if (s === S.brokerda && is_step(frm, "broker")) {
		frm.set_intro(
			frm.doc.__onload && frm.doc.__onload.ld_summa_alohida
				? __("Hujjatlarni ko'rib chiqing va \"Tayyor\"ni bosing: Akt peregruz yoki TIR karnetni tanlang.")
				: __("Hujjatlarni ko'rib chiqing va \"Tayyor\"ni bosing: Akt peregruz yoki TIR karnetni tanlab summani yozing."),
			"blue"
		);
	} else if (s === S.yakun) {
		frm.set_intro(__("Tranzit rasmiylashtirildi: {0}", [frappe.utils.escape_html(frm.doc.tr_hujjat_turi || "")]), "green");
		const ol = frm.doc.__onload || {};
		if (frm.doc.tr_hujjat_turi && ol.ld_summa_alohida && !ol.ld_summa_yozilgan && !only_broker()) {
			frm.set_intro(__("Tranzit summasi hali yozilmagan."), "orange");
		}
	}
	if (s !== S.tayyorlash && frm.doc.ed_cmr_tayyor && ed_open(frm) && !frm.doc.ed_tayyor) {
		frm.set_intro(__("ED hali tayyor emas — yuklab, \"ED tayyor\"ni bosing."), "orange");
	}
}

// Tashqi broker: yon paneldagi biriktirmalar va "fayl biriktirildi" yozuvlari ko'rinmaydi —
// kerakli fayllar maydonlardan ochiladi.
function hide_for_broker(frm) {
	if (!only_broker()) return;
	const info = frm.get_docinfo && frm.get_docinfo();
	if (info && (info.attachment_logs || []).length) {
		info.attachment_logs = [];
		frm.timeline && frm.timeline.refresh();
	}
	$(frm.wrapper).find(".form-attachments").hide();
}

// Pekin list va haydovchi — server LD huquqi bo'yicha beradi (broker Order'ni o'qimaydi).
function render_info(frm) {
	const $pekin = frm.fields_dict.tr_docs_preview_html && frm.fields_dict.tr_docs_preview_html.$wrapper;
	const $driver = frm.fields_dict.tr_driver_preview_html && frm.fields_dict.tr_driver_preview_html.$wrapper;
	if (!$pekin || !$driver) return;
	if (frm.is_new()) {
		$pekin.html(`<div class="text-muted">${__("Saqlangandan keyin ko'rinadi")}</div>`);
		$driver.html("");
		return;
	}
	frappe.call(`${LD}.form_info`, { name: frm.doc.name }).then((r) => {
		const info = r.message || {};
		const groups = info.zavodlar || [];
		$pekin.html(
			groups.length
				? zavod_summary(groups) + groups.map((g) => zavod_block(g)).join("")
				: `<div class="text-muted">${__("Pekin list — Order Detail'larda pekin list kiritilmagan")}</div>`
		);
		const d = info.driver;
		const line = (label, value) => `<div><span class="text-muted">${label}:</span> ${esc(value || "—")}</div>`;
		$driver.html(
			d
				? `<div>🚚 <b>${esc(d.mashina_raqami || frm.doc.kz_truck)}</b></div>
					${line(__("Haydovchi"), d.haydovchi_nomi || d.haydovchi_ismi)}
					${line(__("Telefon"), d.haydovchi_telefon)}
					${line(__("Kim orqali (vositachi)"), d.vositachi)}`
				: `<div class="text-muted">🚚 ${__("Haydovchi")}: ${__("Truck Dispatch hujjati topilmadi")}</div>`
		);
	});
}

function esc(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

// Zavod bo'yicha (2026-12-02): shu KZ furadagi hamma zavod — jami, keyin har zavod bloki.
function zavod_summary(groups) {
	const sum = (f) => groups.reduce((a, g) => a + (g[f] || 0), 0);
	return `<div class="mb-3"><b>${__("{0} ta zavod", [groups.length])}</b> · ${format_number(sum("jami_tonna"), null, 3)} t · ${format_number(
		sum("jami_kub"),
		null,
		3
	)} m³</div>`;
}

function zavod_block(g) {
	const link = (doctype, name) =>
		only_broker() ? esc(name) : `<a href="/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}" target="_blank">${esc(name)}</a>`;
	const xeh_line = (list) =>
		(list || []).length
			? list
					.map((x) => `${link("Xitoy Eksport Hujjati", x.name)} — ${esc(__(x.status || ""))}${x.kim_tolaydi ? ` (${esc(__(x.kim_tolaydi))} ${__("to'laydi")})` : ""}`)
					.join("; ")
			: `<span class="text-muted">${__("hali yo'q")}</span>`;
	const lists = g.pekin_listlar || [];
	// Zavod ostida — har pekin list (raqami, o'z eksport hujjati va jadvali).
	const blocks = lists
		.map(
			(p) => `<div class="ml-3 mb-2">
				<div class="small">📄 <b>${esc(p.pekin_raqami || __("raqamsiz"))}</b> · ${esc(p.plate || "")} · ${format_number(p.jami_tonna || 0, null, 3)} t · ${format_number(
					p.jami_kub || 0,
					null,
					3
				)} m³ · ${__("Xitoy eksport hujjati")}: ${xeh_line(p.xeh)}</div>
				${pekin_table({ order_detail: p.order_detail, plate: p.plate, rows: p.rows || [] })}
			</div>`
		)
		.join("");
	return `<div class="mb-1">🏭 <b>${esc(g.zavod || __("Zavod ko'rsatilmagan"))}</b> · ${__("{0} ta pekin list", [lists.length])} · ${format_number(
		g.jami_tonna || 0,
		null,
		3
	)} t · ${format_number(g.jami_kub || 0, null, 3)} m³</div>${blocks}`;
}

// Pekin list — har Xitoy fura bo'yicha jadval (broker ham ko'radi, Order Detail havolasisiz).
function pekin_table(p) {
	const num = (v) => esc(format_number(v || 0, null, 2));
	const title = only_broker()
		? esc(p.order_detail)
		: `<a href="/app/order-detail/${encodeURIComponent(p.order_detail)}" target="_blank">${esc(p.order_detail)}</a>`;
	const total = (f) => p.rows.reduce((a, r) => a + (r[f] || 0), 0);
	return `<div class="mb-3">
		<div class="mb-1">📦 ${title}${p.plate ? ` · ${esc(p.plate)}` : ""}</div>
		<table class="table table-sm table-bordered mb-0" style="font-size: var(--text-sm)">
			<thead><tr><th>${__("Mahsulot nomi")}</th><th class="text-right">${__("Soni")}</th><th class="text-right">${__("Karobka soni")}</th>
				<th class="text-right">${__("Net vazn")}</th><th class="text-right">${__("Brutto vazn")}</th><th class="text-right">m³</th></tr></thead>
			<tbody>${p.rows
				.map(
					(r) => `<tr><td>${esc(r.part_name)}</td><td class="text-right">${num(r.quantity)}</td><td class="text-right">${num(r.total_boxes)}</td>
					<td class="text-right">${num(r.net_weight)}</td><td class="text-right">${num(r.gross_weight)}</td><td class="text-right">${num(r.volume_cbm)}</td></tr>`
				)
				.join("")}
				<tr class="font-weight-bold"><td>${__("Jami")}</td><td class="text-right">${num(total("quantity"))}</td><td class="text-right">${num(total("total_boxes"))}</td>
				<td class="text-right">${num(total("net_weight"))}</td><td class="text-right">${num(total("gross_weight"))}</td><td class="text-right">${num(total("volume_cbm"))}</td></tr>
			</tbody>
		</table>
	</div>`;
}

// "Перегруз данный" PDF: qatorlar ortishdan (yoki oldingi tahrirdan) olinadi, xodim tahrirlaydi,
// server PDF yasab LD'ga biriktiradi (qayta yasalsa eskisi almashadi).
function peregruz_pdf_dialog(frm, row) {
	// row — qatorli LD'ning zavod qatori (shu pekin list yuki); bo'lmasa — butun LD (eski).
	const get = row ? `${LDQ}.row_peregruz_rows` : `${LD}.peregruz_rows`;
	const make = row ? `${LDQ}.make_row_peregruz_pdf` : `${LD}.make_peregruz_pdf`;
	const extra = row ? { row: row.name } : {};
	frappe.call(get, { name: frm.doc.name, ...extra }).then((r) => {
		const info = r.message || {};
		const d = new frappe.ui.Dialog({
			title: row ? __("Peregruz danniy PDF — {0}", [row.zavod || ""]) : __("Peregruz danniy PDF"),
			size: "extra-large",
			fields: [
				{
					fieldtype: "HTML",
					options: `<div class="text-muted small mb-2">${
						info.saved
							? __("Oldingi tahrirlangan ma'lumot. Qatorlarni o'zgartirib PDF'ni qayta yasang.")
							: info.rows && info.rows.length
							? __("Qatorlar shu KZ furaga ortilgan yuklardan olindi. Kerak bo'lsa tahrirlang.")
							: __("Shu KZ furaga ortilgan yuk topilmadi — qatorlarni qo'lda kiriting.")
					}</div>`,
				},
				{
					fieldname: "rows",
					fieldtype: "Table",
					label: __("Yuklar"),
					in_place_edit: true,
					data: info.rows || [],
					fields: [
						{ fieldname: "order_detail", fieldtype: "Data", label: __("Order Detail"), in_list_view: 1, columns: 2 },
						{ fieldname: "china_truck", fieldtype: "Data", label: __("Xitoy fura"), in_list_view: 1, columns: 1 },
						{ fieldname: "part_name", fieldtype: "Data", label: __("Mahsulot nomi"), in_list_view: 1, columns: 2, reqd: 1 },
						{ fieldname: "joy", fieldtype: "Float", label: __("Joy"), in_list_view: 1, columns: 1 },
						{ fieldname: "soni", fieldtype: "Float", label: __("Dona"), in_list_view: 1, columns: 1 },
						{ fieldname: "vazn_kg", fieldtype: "Float", label: __("Vazn, kg"), in_list_view: 1, columns: 1 },
						{ fieldname: "kub", fieldtype: "Float", label: __("Kub, m³"), in_list_view: 1, columns: 1 },
					],
				},
				{ fieldname: "izoh", fieldtype: "Small Text", label: __("Izoh (PDF ostida)"), default: info.izoh || "" },
			],
			primary_action_label: __("PDF yasash"),
			primary_action(v) {
				const rows = (v.rows || []).map((x) => ({
					order_detail: x.order_detail, china_truck: x.china_truck, part_name: x.part_name,
					joy: x.joy, soni: x.soni, vazn_kg: x.vazn_kg, kub: x.kub,
				}));
				const call = () =>
					frappe
						.call({ method: make, args: { name: frm.doc.name, ...extra, rows: JSON.stringify(rows), izoh: v.izoh || null }, freeze: true })
						.then((res) => {
							d.hide();
							frm.reload_doc();
							frappe.show_alert({ message: __("Peregruz PDF tayyor"), indicator: "green" });
							if (res.message && res.message.file_url) window.open(res.message.file_url, "_blank");
						});
				frm.is_dirty() ? frm.save().then(call) : call();
			},
		});
		d.show();
	});
}

function upload_invoice(frm) {
	new frappe.ui.FileUploader({
		doctype: frm.doctype,
		docname: frm.doc.name,
		allow_toggle_private: false,
		make_attachments_public: false,
		on_success: (file) => run(frm, "upload_invoice", { fayl: file.file_url }),
	});
}

// Broker fayli yopiq saqlovga yuklanadi ("Tayyor"gacha boshqalar ko'rmaydi), keyin turi tanlanadi.
// 2026-12-09: broker fayl yuklamaydi — tur va summa; summa tannarxga (broker kontragentiga qarz).
// 2026-12-10: Settings'da "Tranzit summasini yozuvchi" tanlangan bo'lsa — broker faqat turini tanlaydi.
function broker_ready(frm) {
	const valyuta = (frm.doc.__onload && frm.doc.__onload.ld_valyuta) || frm.doc.valyuta || "";
	const alohida = !!(frm.doc.__onload && frm.doc.__onload.ld_summa_alohida);
	const fields = [{ fieldname: "turi", fieldtype: "Select", label: __("Hujjat turi"), options: TURLAR, reqd: 1 }];
	if (!alohida) fields.push({ fieldname: "summa", fieldtype: "Float", label: __("Summa ({0})", [valyuta]), reqd: 1 });
	const d = new frappe.ui.Dialog({
		title: __("Tranzit rasmiylashtiruvi"),
		fields,
		primary_action_label: __("Tayyor"),
		primary_action(v) {
			if (alohida) {
				d.hide();
				run(frm, "broker_done", { turi: v.turi });
				return;
			}
			if (!(flt(v.summa) > 0)) {
				frappe.msgprint(__("Summani kiriting"));
				return;
			}
			d.hide();
			run(frm, "broker_done", { turi: v.turi, summa: v.summa });
		},
	});
	d.show();
}

function request_documents(frm) {
	frappe.call(`${LD}.return_reasons`).then((r) => {
		const reasons = r.message || [];
		if (!reasons.length) {
			frappe.msgprint(__("Logistika Settings'da \"Tashqi broker qaytarish sabablari\" ro'yxati bo'sh."));
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Hujjat yetishmaydi"),
			fields: [
				{ fieldname: "sabab", fieldtype: "Select", label: __("Sabab"), options: reasons, reqd: 1 },
				{ fieldname: "izoh", fieldtype: "Small Text", label: __("Izoh") },
			],
			primary_action_label: __("Qaytarish"),
			primary_action(v) {
				d.hide();
				run(frm, "request_documents", { sabab: v.sabab, izoh: v.izoh || null });
			},
		});
		d.show();
	});
}

// Yangi (saqlanmagan) hujjatda Order + KZ fura ikkalasi tanlangan bo'lsa, xuddi shu juftlik
// uchun boshqa Logistic Documentation allaqachon mavjudligini ogohlantiradi.
function check_duplicate_ld(frm) {
	if (!frm.is_new()) return;
	if (!frm.doc.order || !frm.doc.kz_truck) return;
	logistika.duplicate_warning.check(frm, { order: frm.doc.order, kz_truck: frm.doc.kz_truck }, LD_DUPLICATE_LABEL);
}


// ---------------------------------------------------------------- qatorli LD (2026-12-03) ----
// Har pekin list (zavod invoice'i) — bitta qator: peregruz (PDF/fayl) → mijozga jo'natish →
// mijoz invoice'i → ED va CMR (2026-12-09: belgilangan qatorlarga birdan, Xitoy eksport paketi kabi).
// Peregruz jo'natilgan, invoice, CMR va (biz qilsak) ED bor — yashil.

const OPEN = [S.qoralama, S.invoice, S.tayyorlash, S.yetishmaydi];

function render_rows(frm) {
	const field = frm.fields_dict.qatorlar_html;
	if (!field || !frm.doc.qatorli) return;
	const $w = field.$wrapper;
	if (frm.is_new()) {
		$w.html(`<div class="text-muted">${__("Saqlangandan keyin ko'rinadi")}</div>`);
		return;
	}
	frappe.call(`${LDQ}.form_rows`, { name: frm.doc.name }).then((r) => {
		const rows = r.message || [];
		frm._ld_rows = rows;
		$w.html(rows_html(frm, rows));
		$w.off("click.ldq").on("click.ldq", "[data-act]", (e) => {
			e.preventDefault();
			const $b = $(e.currentTarget);
			if ($b.attr("data-act") === "toggle_chiqgan") {
				frm.ld_chiqgan_ochiq = !frm.ld_chiqgan_ochiq;
				$w.html(rows_html(frm, rows));
				return;
			}
			const row = rows.find((x) => x.name === $b.attr("data-row")) || {};
			const picked = $w.find(".ld-pick:checked").map((_, el) => el.dataset.row).get();
			row_action(frm, $b.attr("data-act"), row, $b.attr("data-field"), picked);
		});
		$w.off("change.ldq").on("change.ldq", ".ld-pick-all", (e) => $w.find(".ld-pick").prop("checked", e.currentTarget.checked));
	});
}

// ED/CMR qatorini o'zgartirsa bo'ladimi (belgilash, almashtirish, o'chirish).
// "Tayyor"dan keyin to'lgan fayl o'zgarmaydi (bo'sh joy to'ldiriladi); broker qaytarsa — ochiq.
function ed_cmr_locked(frm) {
	return !!frm.doc.ed_cmr_tayyor && frm.doc.status !== S.yetishmaydi;
}

// ED (2026-12-11) — "CMR tayyor"dan keyin ham, brokerda va yakunlangandan keyin ham, "ED tayyor"gacha ochiq.
const ED_OPEN = [S.tayyorlash, S.yetishmaydi, S.brokerda, S.yakun];

function ed_open(frm) {
	return steps(frm).ed && is_step(frm, "ed_cmr") && ED_OPEN.includes(frm.doc.status);
}

function ed_cmr_editable(frm, x, field) {
	if (x.chiqgan || !x.invoice || !is_step(frm, "ed_cmr")) return false;
	if (field === "ed") return (OPEN.includes(frm.doc.status) || ed_open(frm)) && !frm.doc.ed_tayyor;
	if (field === "cmr") return OPEN.includes(frm.doc.status) && (!ed_cmr_locked(frm) || !x.cmr);
	return (x.ed_kerak && ed_cmr_editable(frm, x, "ed")) || ed_cmr_editable(frm, x, "cmr");
}

// 2026-12-11: qatorni belgilash — peregruz, mijoz invoice'i, ED, CMR belgilanganlarga birdan (Xitoy eksport
// paketi kabi; ikki-uch zavodga bitta fayl). Qoidalar — bitta qatorga yuklashdagidek (server ham tekshiradi).
// Mijoz invoice'ini peregruz xodimi ham, CMR qiladigan (ED/CMR) xodim ham yuklaydi (2026-12-11).
function can_invoice(frm) {
	return is_step(frm, "peregruz") || is_step(frm, "ed_cmr");
}

function row_pickable(frm, x, field) {
	const live = OPEN.includes(frm.doc.status) && !x.chiqgan;
	if (field === "peregruz") return live && is_step(frm, "peregruz") && !x.peregruz_sent;
	if (field === "invoice") return live && can_invoice(frm) && !!x.peregruz && (!x.invoice || !ed_cmr_locked(frm));
	if (field) return ed_cmr_editable(frm, x, field);
	return row_pickable(frm, x, "peregruz") || row_pickable(frm, x, "invoice") || ed_cmr_editable(frm, x);
}

function rows_html(frm, rows) {
	if (!rows.length) return `<div class="text-muted">${__("Shu KZ furaga ortilgan pekin list topilmadi")}</div>`;
	const s = frm.doc.status;
	const open = OPEN.includes(s);
	const btn = (act, label, row, field, cls = "btn-default") =>
		`<button class="btn btn-xs ${cls} mr-1 mb-1" data-act="${act}" data-row="${esc(row.name)}" data-field="${field || ""}">${label}</button>`;
	const file = (url, label) => (url ? `<a href="${esc(url)}" target="_blank">📄 ${label}</a>` : "");
	const active = rows.filter((x) => !x.chiqgan);
	const done = active.filter((x) => x.yashil).length;
	const to_send = active.filter((x) => x.peregruz && !x.peregruz_sent).length;
	const show_ed = !only_broker() && rows.some((x) => x.ed_kerak || x.ed);
	// 2026-12-15: shu KZ furaga ortilmagan (fayli borligi uchun saqlangan) qatorlar — yashirin, tugma bilan ochiladi.
	const hidden = rows.filter((x) => x.chiqgan);
	const shown = frm.ld_chiqgan_ochiq ? rows : active;
	const pickable = shown.filter((x) => row_pickable(frm, x));
	let head = `<div class="mb-2"><b>${__("{0} ta zavod qatori", [active.length])}</b> · ${__("tayyor")}: ${done}/${active.length}`;
	const unsent = active.filter((x) => !x.peregruz_sent).length;
	if (open && is_step(frm, "peregruz") && unsent > 1) {
		// Bir nechta pekin list bitta furada — bitta umumiy peregruz (2026-12-03).
		head += ` <button class="btn btn-xs btn-default ml-2" data-act="upload_all" data-row="">📎 ${__("Bitta peregruz — hammasiga")}</button>`;
	}
	// Bitta invoice — hammasiga (bir furada bir nechta pekin list).
	const need_inv = active.filter((x) => x.peregruz && (!x.invoice || !ed_cmr_locked(frm))).length;
	if (open && can_invoice(frm) && need_inv > 1) {
		head += ` <button class="btn btn-xs btn-default ml-2" data-act="file_all" data-field="invoice" data-row="">📎 ${__("Bitta invoice — hammasiga")}</button>`;
	}
	const wechat = !!(frm.doc.__onload || {}).ld_telegram_yoq;
	if (to_send && open && is_step(frm, "peregruz") && !wechat) {
		head += ` <button class="btn btn-xs btn-primary ml-2" data-act="send_all" data-row="">${__("Hammasini jo'natish ({0})", [to_send])}</button>`;
	}
	// 2026-12-11: Telegram'siz mijoz — hammasi birdan "WeChat'da yuborildi" (har qatorni alohida bosmasdan).
	if (to_send && open && is_step(frm, "peregruz") && wechat) {
		head += ` <button class="btn btn-xs btn-primary ml-2" data-act="wechat_all" data-row="">✓ ${__("Hammasi WeChat'da yuborildi ({0})", [to_send])}</button>`;
	}
	// 2026-12-11: hamma qatorda invoice va CMR — shu yerda ham "CMR tayyor", keyin brokerga (ED kutilmaydi).
	const st = steps(frm);
	const all_docs = active.length && active.every((x) => x.invoice && x.cmr);
	if ((s === S.tayyorlash || s === S.yetishmaydi) && is_step(frm, "ed_cmr") && !frm.doc.ed_cmr_tayyor && all_docs) {
		head += ` <button class="btn btn-xs btn-primary ml-2" data-act="ed_cmr_ready" data-row="">✓ ${__("CMR tayyor")}</button>`;
	}
	// 2026-12-11: hali "tayyor" deyolmaydi — nima yetishmasligi shu yerda (prod LD-2026-00029: ED yuklanmagan edi).
	if ((s === S.tayyorlash || s === S.yetishmaydi) && is_step(frm, "ed_cmr") && !frm.doc.ed_cmr_tayyor && active.length && !all_docs) {
		const lack = [
			["Invoice", (x) => !x.invoice],
			["CMR", (x) => !x.cmr],
		]
			.map(([label, test]) => [label, active.filter(test).length])
			.filter(([, n]) => n)
			.map(([label, n]) => __("{0} — {1} ta zavod", [label, n]))
			.join("; ");
		head += ` <span class="text-warning small ml-2">⚠ ${__("Tayyor deyish uchun yetishmaydi")}: ${frappe.utils.escape_html(lack)}</span>`;
	}
	if (s === S.tayyorlash && is_step(frm, "ed_cmr") && frm.doc.ed_cmr_tayyor && st.tranzit) {
		head += ` <button class="btn btn-xs btn-primary ml-2" data-act="to_broker" data-row="">${__("Tashqi brokerga jo'natish")}</button>`;
	}
	// ED — oxirida: hammasi yuklansa "ED tayyor", bo'lmasa (CMR tayyor bo'lgach) nechta zavodda yo'qligi.
	if (ed_open(frm) && !frm.doc.ed_tayyor && active.length) {
		const ed_lack = active.filter((x) => x.ed_kerak && !x.ed && !frm.doc.ed).length;
		if (!ed_lack) head += ` <button class="btn btn-xs btn-success ml-2" data-act="ed_ready" data-row="">✓ ${__("ED tayyor")}</button>`;
		else if (frm.doc.ed_cmr_tayyor) head += ` <span class="text-muted small ml-2">${__("ED oxirida — {0} ta zavodda hali yo'q", [ed_lack])}</span>`;
	}
	head += "</div>";
	// Belgilangan zavodlarga birdan: peregruz / invoice (2026-12-11), ED / CMR (2026-12-09).
	if (pickable.length) {
		const pick_btn = (field, label) =>
			`<button class="btn btn-xs btn-primary ml-1" data-act="pick_upload" data-field="${field}" data-row="">📎 ${label}</button>`;
		head += `<div class="mb-2">${__("Belgilanganlarga")}:
			${rows.some((x) => row_pickable(frm, x, "peregruz")) ? pick_btn("peregruz", __("Peregruz yuklash")) : ""}
			${rows.some((x) => row_pickable(frm, x, "invoice")) ? pick_btn("invoice", __("Invoice yuklash")) : ""}
			${show_ed && rows.some((x) => x.ed_kerak && ed_cmr_editable(frm, x, "ed")) ? pick_btn("ed", __("ED yuklash")) : ""}
			${rows.some((x) => ed_cmr_editable(frm, x, "cmr")) ? pick_btn("cmr", __("CMR yuklash")) : ""}
			${wechat && open && is_step(frm, "peregruz") && rows.some((x) => !x.chiqgan && x.peregruz && !x.peregruz_sent)
				? `<button class="btn btn-xs btn-primary ml-1" data-act="pick_wechat" data-row="">✓ ${__("WeChat'da yuborildi")}</button>`
				: ""}</div>`;
	}
	const doc_cell = (x, field, label) => {
		let c = file(x[field], label);
		if (ed_cmr_editable(frm, x, field)) {
			c += ` ${btn("upload", x[field] ? __("Almashtirish") : "📎", x, field)}`;
			if (x[field]) c += btn("clear", "✕", x, field);
		}
		return c || "—";
	};
	const body = shown
		.map((x) => {
			const cells = [];
			// Peregruz
			let p = file(x.peregruz, __("Peregruz"));
			if (x.peregruz_sent) p += ` <span class="text-success">✓ ${__("jo'natildi")}</span>`;
			else if (open && !x.chiqgan && is_step(frm, "peregruz")) {
				// 2026-12-03: peregruz — xodim yuklagan hujjat (rasm bo'lsa PDF'ga aylanadi), "Jo'natish" uni yuboradi.
				// 2026-12-11: mijoz Telegram'ga ulanmagan — xodim WeChat'da tashlaydi va shu yerda belgilaydi.
				p += `<div>${btn("upload", "📎 " + __("Yuklash"), x, "peregruz")}${
					x.peregruz && !wechat ? btn("send", __("Jo'natish"), x, "", "btn-primary") : ""
				}${x.peregruz && wechat ? btn("wechat", "✓ " + __("WeChat'da yuborildi"), x, "", "btn-primary") : ""}</div>`;
			}
			cells.push(p || "—");
			// Mijoz invoice'i
			let inv = file(x.invoice, __("Invoice"));
			// Mijozda Telegram bo'lmasa ham xodim yuklaydi — peregruz bo'lsa (2026-12-03).
			if (open && !x.chiqgan && x.peregruz && can_invoice(frm) && (!x.invoice || !ed_cmr_locked(frm))) {
				inv += ` ${btn("upload", x.invoice ? __("Almashtirish") : "📎", x, "invoice")}`;
			} else if (!x.invoice && x.peregruz_sent) inv = `<span class="text-muted">${__("mijozdan kutilmoqda")}</span>`;
			cells.push(inv || "—");
			if (show_ed) cells.push(x.ed_kerak || x.ed ? doc_cell(x, "ed", "ED") : `<span class="text-muted">${__("mijozda")}</span>`);
			cells.push(doc_cell(x, "cmr", "CMR"));
			const cls = x.chiqgan ? "text-muted" : x.yashil ? "table-success" : "";
			const decl = x.ichki_deklaratsiya
				? only_broker()
					? esc(x.pekin_raqami || x.ichki_deklaratsiya)
					: `<a href="/app/ichki-deklaratsiya/${encodeURIComponent(x.ichki_deklaratsiya)}" target="_blank">${esc(x.pekin_raqami || x.ichki_deklaratsiya)}</a>`
				: "—";
			const pick = pickable.length ? `<td>${row_pickable(frm, x) ? `<input type="checkbox" class="ld-pick" data-row="${esc(x.name)}">` : ""}</td>` : "";
			return `<tr class="${cls}">${pick}<td>${x.idx}</td><td><b>${esc(x.zavod || "—")}</b>${x.chiqgan ? `<div class="small">${__("ortilmagan")}</div>` : ""}</td>
				<td>${decl}</td>${cells.map((c) => `<td>${c}</td>`).join("")}<td>${x.chiqgan ? "" : x.yashil ? "✅" : "⏳"}</td></tr>`;
		})
		.join("");
	const pick_head = pickable.length ? `<th><input type="checkbox" class="ld-pick-all" title="${__("Hammasini belgilash")}"></th>` : "";
	return `${head}<div class="table-responsive"><table class="table table-sm table-bordered" style="font-size: var(--text-sm)">
		<thead><tr>${pick_head}<th>№</th><th>${__("Zavod")}</th><th>${__("Pekin list")}</th><th>${__("Peregruz")}</th><th>${__("Mijoz invoice")}</th>
		${show_ed ? "<th>ED</th>" : ""}<th>CMR</th><th></th></tr></thead><tbody>${body}</tbody></table></div>${
		hidden.length
			? `<button class="btn btn-xs btn-default" data-act="toggle_chiqgan" data-row="">${
					frm.ld_chiqgan_ochiq ? __("Ortilmagan qatorlarni yashirish") : __("Ortilmagan qatorlar ({0}) — ko'rsatish", [hidden.length])
			  }</button>`
			: ""
	}`;
}

function row_action(frm, act, row, field, picked = []) {
	const call = (method, args = {}) =>
		frappe.call({ method: `${LDQ}.${method}`, args: { name: frm.doc.name, ...args }, freeze: true }).then((r) => {
			frm.reload_doc();
			return r;
		});
	const go = () => {
		if (act === "send_all") return call("send_all").then((r) => logistika.telegram_jobs.queued(r));
		if (act === "ed_cmr_ready") return run(frm, "mark_ed_cmr_ready");
		if (act === "ed_ready") return run(frm, "mark_ed_ready");
		if (act === "to_broker") return run(frm, "send_to_broker");
		if (act === "file_all") {
			return new frappe.ui.FileUploader({
				doctype: frm.doctype,
				docname: frm.doc.name,
				allow_toggle_private: false,
				make_attachments_public: false,
				on_success: (file) => call("attach_file_all", { field, fayl: file.file_url }),
			});
		}
		if (act === "upload_all") {
			return new frappe.ui.FileUploader({
				doctype: frm.doctype,
				docname: frm.doc.name,
				allow_toggle_private: false,
				make_attachments_public: false,
				restrictions: { allowed_file_types: PEREGRUZ_FAYL },
				on_success: (file) => call("attach_peregruz_all", { fayl: file.file_url }),
			});
		}
		if (act === "pick_upload") {
			if (!picked.length) {
				frappe.msgprint(__("Avval zavod qatorlarini belgilang"));
				return;
			}
			return new frappe.ui.FileUploader({
				doctype: frm.doctype,
				docname: frm.doc.name,
				allow_toggle_private: false,
				make_attachments_public: false,
				restrictions: field === "peregruz" ? { allowed_file_types: PEREGRUZ_FAYL } : {},
				on_success: (file) =>
					call("attach_selected", { field, fayl: file.file_url, rows: picked }).then((r) =>
						frappe.show_alert({ message: __("{0} ta zavodga yuklandi", [(r.message || {}).rows || 0]), indicator: "green" })
					),
			});
		}
		if (act === "clear") {
			return frappe.confirm(__("{0} faylini olib tashlaysizmi?", [field.toUpperCase()]), () => call("clear_row_file", { row: row.name, field }));
		}
		if (act === "send") return call("send_row", { row: row.name }).then((r) => logistika.telegram_jobs.queued(r));
		if (act === "wechat_all" || act === "pick_wechat") {
			if (act === "pick_wechat" && !picked.length) {
				frappe.msgprint(__("Avval zavod qatorlarini belgilang"));
				return;
			}
			const args = act === "pick_wechat" ? { rows: picked } : {};
			return frappe.confirm(__("Mijozda Telegram yo'q. Peregruzni WeChat'da yubordingizmi? Qator keyingi bosqichga o'tadi."), () =>
				call("mark_rows_sent", args).then((r) =>
					frappe.show_alert({ message: __("{0} ta zavod — WeChat'da yuborildi", [(r.message || {}).rows || 0]), indicator: "green" })
				)
			);
		}
		if (act === "wechat") {
			return frappe.confirm(__("Mijozda Telegram yo'q. Peregruzni WeChat'da yubordingizmi? Qator keyingi bosqichga o'tadi."), () =>
				call("mark_row_sent", { row: row.name })
			);
		}
		if (act === "pdf") return peregruz_pdf_dialog(frm, row);
		if (act === "upload") {
			new frappe.ui.FileUploader({
				doctype: frm.doctype,
				docname: frm.doc.name,
				allow_toggle_private: false,
				make_attachments_public: false,
				restrictions: field === "peregruz" ? { allowed_file_types: PEREGRUZ_FAYL } : {},
				on_success: (file) => call("attach_row_file", { row: row.name, field, fayl: file.file_url }),
			});
		}
	};
	frm.is_dirty() ? frm.save().then(go) : go();
}

// ---------------------------------------------------------------- Tranzit summasi (2026-12-10) ---
function transit_summa(frm) {
	const valyuta = (frm.doc.__onload && frm.doc.__onload.ld_valyuta) || frm.doc.valyuta || "";
	const d = new frappe.ui.Dialog({
		title: __("Tranzit summasi"),
		fields: [
			{ fieldname: "turi", fieldtype: "Data", label: __("Hujjat turi"), read_only: 1, default: frm.doc.tr_hujjat_turi },
			{ fieldname: "summa", fieldtype: "Float", label: __("Summa ({0})", [valyuta]), reqd: 1 },
		],
		primary_action_label: __("Saqlash"),
		primary_action(v) {
			if (!(flt(v.summa) > 0)) {
				frappe.msgprint(__("Summani kiriting"));
				return;
			}
			d.hide();
			run(frm, "set_transit_summa", { summa: v.summa });
		},
	});
	d.show();
}

// ---------------------------------------------------------------- Yozishma (2026-12-10) ---------
// Xitoy eksport hujjatidagi kabi: broker ↔ bizning xodimlar, izoh va fayl. Fayl LD'ga yopiq yuklanadi
// (ld_xabar.upload — tashqi brokerda LD'ga yozish huquqi yo'q).
function xe(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

function chat_button(frm) {
	frappe.xcall(`${LDX}.unread_count`, { name: frm.doc.name }).then((n) => {
		if (!cur_frm || cur_frm.doc.name !== frm.doc.name) return;
		frm.remove_custom_button(frm.__ldx_label || "");
		frm.__ldx_label = "💬 " + __("Yozishma") + (n ? ` (${n})` : "");
		const $b = frm.add_custom_button(frm.__ldx_label, () => open_chat(frm));
		if (n) $b.removeClass("btn-default").addClass("btn-danger"); // o'qilmagan — qizil (2026-12-11)
	});
}

function chat_realtime(frm) {
	frappe.realtime.off("ld_xabar");
	frappe.realtime.on("ld_xabar", (d) => {
		if (!cur_frm || cur_frm.doctype !== frm.doctype || cur_frm.doc.name !== d.ld) return;
		const $open = $(".ldx-chat");
		if ($open.length && $open.attr("data-ld") === d.ld) $open.trigger("ldx-reload");
		else chat_button(cur_frm);
	});
}

function upload_chat_file(frm, file) {
	const fd = new FormData();
	fd.append("file", file, file.name);
	fd.append("name", frm.doc.name);
	return fetch(`/api/method/${LDX}.upload`, {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
		body: fd,
	}).then((r) =>
		r.json().then((j) => {
			if (!r.ok) {
				frappe.request.cleanup({}, j);
				throw new Error("upload");
			}
			return j.message.file_url;
		})
	);
}

function open_chat(frm) {
	$(".ldx-chat").remove();
	const title = [frm.doc.orderlar || frm.doc.order, frm.doc.kz_truck].filter(Boolean).join(" · ");
	const $p = $(`<div class="ldx-chat" data-ld="${xe(frm.doc.name)}">
		<div class="ldx-chat-head">
			<div><b>💬 ${__("Yozishma")}</b><div class="small text-muted">${xe(frm.doc.name)}${title ? " · " + xe(title) : ""}</div></div>
			<button class="btn btn-xs btn-default ldx-chat-close" title="${__("Yopish")}">✕</button>
		</div>
		<div class="ldx-chat-body"></div>
		<div class="ldx-chat-foot">
			<div class="ldx-chat-file small"></div>
			<textarea class="form-control" rows="2" placeholder="${__("Izoh yozing...")}"></textarea>
			<div class="ldx-chat-btns">
				<button class="btn btn-xs btn-default ldx-chat-attach">📎 ${__("Fayl")}</button>
				<input type="file" class="ldx-chat-input" style="display:none">
				<button class="btn btn-xs btn-primary ldx-chat-send">${__("Yuborish")}</button>
			</div>
		</div>
	</div>`).appendTo("body");
	let fayl = null;
	const $body = $p.find(".ldx-chat-body");
	const show_file = (name) => $p.find(".ldx-chat-file").html(name ? `📎 ${xe(name)} <a href="#" class="ldx-chat-unfile">✕</a>` : "");
	const load = () =>
		frappe.call(`${LDX}.messages`, { name: frm.doc.name }).then((r) => {
			const list = r.message || [];
			$body.html(
				list.length
					? list.map(chat_message).join("")
					: `<div class="text-muted text-center small" style="padding:24px">${__("Hali xabar yo'q — birinchi bo'lib yozing")}</div>`
			);
			$body.scrollTop($body[0].scrollHeight);
		});
	const send = () => {
		const matn = $p.find("textarea").val().trim();
		if (!matn && !fayl) return;
		const $btn = $p.find(".ldx-chat-send").prop("disabled", true);
		frappe
			.call({ method: `${LDX}.send`, args: { name: frm.doc.name, matn, fayl } })
			.then(() => {
				$p.find("textarea").val("");
				fayl = null;
				show_file(null);
				load();
			})
			.always(() => $btn.prop("disabled", false));
	};
	$p.on("ldx-reload", load);
	$p.on("click", ".ldx-chat-close", () => {
		$p.remove();
		chat_button(frm);
	});
	$p.on("click", ".ldx-chat-send", send);
	$p.on("keydown", "textarea", (e) => {
		if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
	});
	$p.on("click", ".ldx-chat-unfile", (e) => {
		e.preventDefault();
		fayl = null;
		show_file(null);
	});
	$p.on("click", ".ldx-chat-attach", () => $p.find(".ldx-chat-input").trigger("click"));
	$p.on("change", ".ldx-chat-input", (e) => {
		const file = e.target.files && e.target.files[0];
		e.target.value = "";
		if (!file) return;
		const $btn = $p.find(".ldx-chat-attach").prop("disabled", true);
		upload_chat_file(frm, file)
			.then((url) => {
				fayl = url;
				show_file(file.name);
			})
			.catch((err) => {
				if (!err || err.message !== "upload") frappe.msgprint(__("Faylni yuklab bo'lmadi"));
			})
			.finally(() => $btn.prop("disabled", false));
	});
	frappe.router.once("change", () => $p.remove());
	load().then(() => chat_button(frm));
}

function chat_message(m) {
	const text = m.matn ? `<div class="ldx-msg-text">${xe(m.matn).replace(/\n/g, "<br>")}</div>` : "";
	const file = m.fayl ? `<a href="${xe(m.fayl)}" target="_blank">📎 ${xe(m.fayl_nomi)}</a>` : "";
	return `<div class="ldx-msg ${m.meniki ? "me" : ""}">
		<div class="ldx-msg-meta">${xe(m.kim_nomi)} · ${xe(__(m.tomon))} · ${frappe.datetime.comment_when(m.vaqt)}</div>
		${text}${file}</div>`;
}

frappe.dom.set_style(`
.ldx-chat { position: fixed; top: 0; right: 0; bottom: 0; width: 420px; max-width: 100vw; z-index: 1030; display: flex; flex-direction: column;
	background: var(--card-bg); border-left: 1px solid var(--border-color); box-shadow: -8px 0 24px rgba(0,0,0,.08); }
.ldx-chat-head { display: flex; justify-content: space-between; align-items: flex-start; padding: 14px 16px; border-bottom: 1px solid var(--border-color); }
.ldx-chat-body { flex: 1; overflow-y: auto; padding: 12px 16px; background: var(--subtle-fg); }
.ldx-chat-foot { padding: 10px 16px 14px; border-top: 1px solid var(--border-color); }
.ldx-chat-file:not(:empty) { margin-bottom: 6px; }
.ldx-chat-btns { display: flex; justify-content: space-between; margin-top: 8px; }
.ldx-msg { max-width: 85%; margin-bottom: 10px; padding: 8px 10px; border-radius: 10px; background: var(--card-bg); border: 1px solid var(--border-color); font-size: 13px; }
.ldx-msg.me { margin-left: auto; background: var(--bg-blue); border-color: var(--blue-200); }
.ldx-msg-meta { font-size: 11px; color: var(--text-muted); margin-bottom: 3px; }
.ldx-msg-text { white-space: normal; word-break: break-word; }
`);
