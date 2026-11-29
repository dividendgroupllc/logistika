// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

// Logistic Documentation — bosqichli jarayon: Peregruz xodimi → mijoz (Pekin invoice) →
// ED/CMR va CO xodimlari → tashqi broker (tranzit hujjati) → Yakunlandi. Tugmalar faqat
// Logistika Settings'da shu qadamga tanlangan foydalanuvchiga (yoki System Manager'ga).

const LD = "logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation";
const LD_DUPLICATE_LABEL = "Bu order+fura uchun Logistic Documentation";
const S = {
	qoralama: "Qoralama",
	invoice: "Invoice kutilmoqda",
	tayyorlash: "Hujjatlar tayyorlanmoqda",
	brokerda: "Brokerda",
	yetishmaydi: "Hujjat yetishmaydi",
	yakun: "Yakunlandi",
};
const TURLAR = [
	{ value: "Акт перегруза", label: "Akt peregruza (Акт перегруза)" },
	{ value: "Тир карнет", label: "TIR karnet (Тир карнет)" },
];

function is_admin() {
	return frappe.user.has_role("System Manager");
}

// Shu qadamning egasimi: "peregruz" | "ed_cmr" | "co" | "broker".
function is_step(frm, key) {
	if (is_admin()) return true;
	if (key === "broker") return frm.doc.broker === frappe.session.user;
	const users = (frm.doc.__onload && frm.doc.__onload.ld_users) || {};
	return users[key] === frappe.session.user;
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
	refresh(frm) {
		const s = frm.doc.status || S.qoralama;
		if (s === S.qoralama) logistika.truck_options.apply(frm, { kz: "kz_truck" });
		hide_for_broker(frm);
		lock_fields(frm);
		show_intro(frm);
		render_info(frm);
		check_duplicate_ld(frm);
		if (!frm.is_new()) add_buttons(frm);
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

	if (s === S.qoralama && is_step(frm, "peregruz")) {
		primary(__("Kliyentga jo'natish"), () => {
			if (!frm.doc.peregruz_hujjat) {
				frappe.msgprint(__("Avval Peregruz danniy hujjatini yuklang"));
				return;
			}
			run(frm, "send_to_client").then((r) => logistika.telegram_jobs.queued(r));
		});
	}
	if (s === S.qoralama && is_step(frm, "peregruz")) {
		frm.add_custom_button(frm.doc.peregruz_hujjat ? __("Peregruz PDF'ni tahrirlash") : __("Peregruz PDF yasash"), () => peregruz_pdf_dialog(frm));
	}
	if ((s === S.qoralama || s === S.invoice) && is_step(frm, "peregruz")) {
		frm.add_custom_button(__("Pekin invoice yuklash (mijoz o'rniga)"), () => upload_invoice(frm));
	}
	if (docs_step && is_step(frm, "ed_cmr") && !frm.doc.ed_cmr_tayyor) {
		frm.add_custom_button(__("ED va CMR tayyor"), () => run(frm, "mark_ed_cmr_ready"));
	}
	// CO ixtiyoriy — brokerga jo'natilgandan keyin ham yuklanadi.
	if (co_open(s) && is_step(frm, "co") && !frm.doc.co_tayyor) {
		frm.add_custom_button(__("CO tayyor"), () => run(frm, "mark_co_ready"));
	}
	const ready = frm.doc.ed_cmr_tayyor;
	if (s === S.tayyorlash && is_step(frm, "ed_cmr") && ready) {
		primary(__("Tashqi brokerga jo'natish"), () => run(frm, "send_to_broker"));
	}
	if (s === S.yetishmaydi && is_step(frm, "ed_cmr") && ready) {
		primary(__("Brokerga qayta jo'natish"), () => run(frm, "resend_to_broker"));
	}
	if (s === S.brokerda && is_step(frm, "broker")) {
		primary(__("Tranzit hujjatini yuklash"), () => upload_transit(frm));
		frm.add_custom_button(__("Hujjat yetishmaydi"), () => request_documents(frm));
	}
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

function co_open(s) {
	return [S.tayyorlash, S.yetishmaydi, S.brokerda, S.yakun].includes(s);
}

function lock_fields(frm) {
	const s = frm.doc.status || S.qoralama;
	const docs_step = s === S.tayyorlash || s === S.yetishmaydi;
	frm.set_df_property("order", "read_only", s !== S.qoralama);
	frm.set_df_property("kz_truck", "read_only", s !== S.qoralama);
	frm.set_df_property("peregruz_hujjat", "read_only", !(s === S.qoralama && is_step(frm, "peregruz")));
	["ed", "cmr"].forEach((f) => frm.set_df_property(f, "read_only", !(docs_step && is_step(frm, "ed_cmr"))));
	frm.set_df_property("co", "read_only", !(co_open(s) && is_step(frm, "co")));
}

function show_intro(frm) {
	frm.set_intro("");
	const s = frm.doc.status;
	const last = (frm.doc.qaytarishlar || []).slice(-1)[0];
	if (s === S.invoice) {
		frm.set_intro(__("Peregruz danniy mijozga yuborildi — Pekin invoice kutilmoqda."), "blue");
	} else if (s === S.tayyorlash) {
		frm.set_intro(__("Pekin invoice bo'yicha ED va CMR'ni yuklang va \"tayyor\" deb belgilang (CO ixtiyoriy)."), "blue");
	} else if (s === S.yetishmaydi && last) {
		frm.set_intro(
			__("Tashqi broker qaytardi: <b>{0}</b>{1}. Hujjatni tuzatib, qayta jo'nating.", [
				frappe.utils.escape_html(last.sabab),
				last.izoh ? " — " + frappe.utils.escape_html(last.izoh) : "",
			]),
			"orange"
		);
	} else if (s === S.brokerda && is_step(frm, "broker")) {
		frm.set_intro(__("Hujjatlarni ko'rib chiqing, tranzit hujjatini yuklab turini tanlang."), "blue");
	} else if (s === S.yakun) {
		frm.set_intro(__("Tranzit rasmiylashtirildi: {0}", [frappe.utils.escape_html(frm.doc.tr_hujjat_turi || "")]), "green");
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
		const lists = info.pekin || [];
		$pekin.html(
			lists.length
				? lists.map((p) => pekin_table(p)).join("")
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
function peregruz_pdf_dialog(frm) {
	frappe.call(`${LD}.peregruz_rows`, { name: frm.doc.name }).then((r) => {
		const info = r.message || {};
		const d = new frappe.ui.Dialog({
			title: __("Peregruz danniy PDF"),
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
						{ fieldname: "part_name", fieldtype: "Data", label: __("Mahsulot nomi"), in_list_view: 1, columns: 3, reqd: 1 },
						{ fieldname: "soni", fieldtype: "Float", label: __("Soni"), in_list_view: 1, columns: 1 },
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
					soni: x.soni, vazn_kg: x.vazn_kg, kub: x.kub,
				}));
				const call = () =>
					frappe
						.call({ method: `${LD}.make_peregruz_pdf`, args: { name: frm.doc.name, rows: JSON.stringify(rows), izoh: v.izoh || null }, freeze: true })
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
function upload_transit(frm) {
	frappe.call(`${LD}.prepare_broker_upload`, { name: frm.doc.name }).then((r) => {
		new frappe.ui.FileUploader({
			doctype: "LD Yopiq Fayl",
			docname: r.message,
			fieldname: "fayl",
			allow_toggle_private: false,
			make_attachments_public: false,
			on_success: (file) => {
				const d = new frappe.ui.Dialog({
					title: __("Tranzit rasmiylashtiruvi"),
					fields: [{ fieldname: "turi", fieldtype: "Select", label: __("Hujjat turi"), options: TURLAR, reqd: 1 }],
					primary_action_label: __("Tayyor"),
					primary_action(v) {
						d.hide();
						run(frm, "broker_done", { fayl: file.file_url, turi: v.turi });
					},
				});
				d.show();
			},
		});
	});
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
