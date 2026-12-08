// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Xitoy Eksport Hujjati: holat va rolga qarab tugmalar — ichki logistika → broker →
// (qo'shimcha hujjat) → ichki logistika kim to'lashini tanlaydi (Zavod / Mijoz) → hujjat ochiladi.

const XEH = "logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati.xitoy_eksport_hujjati";
const ROLES = { log: "Ichki logistika bo'limi", broker: "Broker", bux: "Buxgalter yordamchisi" };

function has(role) {
	return frappe.user.has_role(role) || frappe.user.has_role("System Manager");
}

// Rolga ko'rinmaydigan bo'limlar — maydon ruxsat darajasi bilan (server qiymatni bermaydi):
// 2 — to'lov (brokerga yo'q), 3 — furalar, litsenziya, qo'shimcha hujjatlar (buxgalterga yo'q).
// Forma tarixidagi o'zgarish qatorlari, "fayl biriktirildi" yozuvlari va yon paneldagi
// biriktirmalar ham yashiriladi — kerakli fayllar maydon/jadvallardan ochiladi.
function hide_restricted(frm) {
	const restricted = frm.meta.fields.filter(
		(df) => df.permlevel && !frappe.perm.has_perm(frm.doctype, df.permlevel, "read")
	);
	if (!restricted.length) return;
	restricted.forEach((df) => {
		const meta_df = frappe.meta.get_docfield(frm.doctype, df.fieldname);
		if (meta_df) meta_df.hidden = 1;
	});
	// 1-daraja (broker fayli ushlagichi) bu yerga fayl biriktirmaydi — faqat 2/3 uchun.
	if (!restricted.some((df) => df.permlevel >= 2)) return;
	const info = frm.get_docinfo && frm.get_docinfo();
	if (info && (info.attachment_logs || []).length) {
		info.attachment_logs = [];
		frm.timeline && frm.timeline.refresh();
	}
	$(frm.wrapper).find(".form-attachments").hide();
}

frappe.ui.form.on("Xitoy Eksport Hujjati", {
	setup(frm) {
		frm.set_query("order", () => ({ filters: { docstatus: 1 } }));
		frm.set_query("ichki_deklaratsiya", () => (frm.doc.order ? { filters: { order: frm.doc.order } } : {}));
	},
	refresh(frm) {
		hide_restricted(frm);
		set_truck_options(frm);
		lock_fields(frm);
		show_intro(frm);
		if (frm.is_new()) return;
		// 2026-12-03: Order + KZ fura paketi (hamma zavodlar bitta jadvalda).
		frappe.call("logistika.erp_for_logistics.xeh_paket.paket_of", { xeh: frm.doc.name }).then((r) =>
			(r.message || []).forEach((p) => frm.add_custom_button(__("📦 Paket: {0}", [p]), () => frappe.set_route("Form", "Xitoy Eksport Paketi", p)))
		);
		const s = frm.doc.status;
		if (s === "Qoralama" && has(ROLES.log)) {
			frm.add_custom_button(__("Brokerga yuborish"), () => run(frm, "send_to_broker")).addClass("btn-primary");
			frm.add_custom_button(__("Biz qilmaymiz"), () =>
				frappe.prompt({ fieldname: "izoh", fieldtype: "Small Text", label: __("Nega biz qilmaymiz?"), reqd: 1 }, (v) => run(frm, "skip", { izoh: v.izoh }), __("Biz qilmaymiz"), __("Belgilash"))
			);
		}
		if (s === "Biz qilmaymiz" && has(ROLES.log)) {
			frm.add_custom_button(__("Qaytarish"), () => run(frm, "unskip"));
		}
		// 2026-12-09: broker ED'ni yuklaydi (almashtira oladi), keyin "ED tayyor".
		if (s === "Brokerda" && has(ROLES.broker)) {
			frm.add_custom_button(frm.doc.eksport_hujjat ? __("ED almashtirish") : __("ED yuklash"), () => upload_export(frm)).addClass(frm.doc.eksport_hujjat ? "" : "btn-primary");
			if (frm.doc.eksport_hujjat) {
				frm.add_custom_button("✅ " + __("ED tayyor"), () => frappe.confirm(__("ED tayyor — ichki logistikaga yuborilsinmi?"), () => run(frm, "ed_ready"))).addClass("btn-success");
			}
			frm.add_custom_button(__("Qo'shimcha hujjat so'rash"), () => request_documents(frm));
		}
		if (s === "To'lovchi tanlanmoqda" && has(ROLES.broker)) {
			frm.add_custom_button(__("ED almashtirish"), () => upload_export(frm));
		}
		if (s === "Qo'shimcha hujjat kerak" && has(ROLES.log)) {
			frm.add_custom_button(__("Brokerga qayta yuborish"), () => run(frm, "resend_to_broker")).addClass("btn-primary");
		}
		if (s === "To'lovchi tanlanmoqda" && has(ROLES.log)) {
			frm.add_custom_button(__("Kim to'laydi?"), () => choose_payer(frm)).addClass("btn-primary");
		}
	},
	order(frm) {
		set_truck_options(frm);
	},
	ichki_deklaratsiya(frm) {
		set_truck_options(frm);
	},
});

function run(frm, method, args = {}) {
	const call = () =>
		frappe
			.call({ method: `${XEH}.${method}`, args: { name: frm.doc.name, ...args }, freeze: true })
			.then(() => frm.reload_doc());
	return frm.is_dirty() ? frm.save().then(call) : call();
}

// Furalar — shu Order yuki ortilgan, boshqa eksport hujjatida bo'lmagan KZ furalar.
function set_truck_options(frm) {
	if (!frm.doc.order || !frappe.perm.has_perm(frm.doctype, 3, "write")) return;
	frappe
		.call(`${XEH}.order_trucks`, { order: frm.doc.order, current: frm.is_new() ? null : frm.doc.name, ichki_deklaratsiya: frm.doc.ichki_deklaratsiya || null })
		.then((r) => {
			const plates = r.message || [];
			(frm.doc.furalar || []).forEach((row) => row.fura && !plates.includes(row.fura) && plates.push(row.fura));
			frm.fields_dict.furalar.grid.update_docfield_property("fura", "options", [""].concat(plates));
		});
}

function lock_fields(frm) {
	const s = frm.doc.status || "Qoralama";
	frm.set_df_property("furalar", "read_only", s !== "Qoralama");
	frm.set_df_property("litsenziyalar", "read_only", s !== "Qoralama");
	// Qo'shimcha hujjat — faqat broker qaytarganda (bo'lim ham shundagina ko'rinadi).
	frm.set_df_property("qoshimcha_hujjatlar", "read_only", s !== "Qo'shimcha hujjat kerak");
	frm.toggle_display("eksport_hujjat_natija", s === "Yakunlandi");
}

function show_intro(frm) {
	frm.set_intro("");
	const s = frm.doc.status;
	const last = (frm.doc.qaytarishlar || []).slice(-1)[0];
	if (s === "Qo'shimcha hujjat kerak" && last) {
		frm.set_intro(__("Broker qo'shimcha hujjat so'radi: <b>{0}</b>{1}. Hujjatni \"Qo'shimcha hujjatlar\"ga yuklab, qayta yuboring.", [
			frappe.utils.escape_html(last.sabab),
			last.izoh ? " — " + frappe.utils.escape_html(last.izoh) : "",
		]), "orange");
	} else if (s === "To'lovchi tanlanmoqda" && has(ROLES.log)) {
		frm.set_intro(__("Ichki eksport hujjati tayyor. \"Kim to'laydi?\" — zavod, mijoz yoki ikkalasi va summani yozing: broker xizmati o'shalarga sotiladi va hujjat darhol ochiladi."), "blue");
	} else if (s === "To'lovchi tanlanmoqda" && has(ROLES.broker)) {
		// 2026-12-08: broker uchun — uning qismi tugagan, endi navbat ichki logistikada.
		frm.set_intro(__("Sizning qismingiz tugadi — ichki logistika to'lovchini (Zavod yoki Mijoz) tanlashi kutilmoqda."), "green");
	} else if (s === "Brokerda" && has(ROLES.broker) && frm.doc.eksport_hujjat) {
		frm.set_intro(__("ED yuklandi. Tekshirib, \"ED tayyor\"ni bosing — shundan keyin ichki logistika kim to'lashini tanlaydi."), "blue");
	} else if (s === "Biz qilmaymiz") {
		frm.set_intro(__("Bu zavod hujjatini biz qilmaymiz: {0}", [frappe.utils.escape_html(frm.doc.qilinmaydi_izoh || "")]), "green");
	} else if (s === "Yakunlandi") {
		frm.set_intro(__("Ichki eksport hujjati quyida — yuklab olish mumkin."), "green");
	}
}

// Broker fayli yopiq saqlovga yuklanadi (ichki logistika uni to'lov tasdiqlangunga qadar
// ko'ra olmaydi) — faqat private.
function upload_export(frm) {
	frappe.call(`${XEH}.prepare_export_upload`, { name: frm.doc.name }).then((r) => {
		new frappe.ui.FileUploader({
			doctype: "Xitoy Eksport Yopiq Fayl",
			docname: r.message,
			fieldname: "fayl",
			allow_toggle_private: false,
			make_attachments_public: false,
			on_success: (file) => run(frm, "upload_export_document", { fayl: file.file_url }),
		});
	});
}

function request_documents(frm) {
	frappe.call(`${XEH}.return_reasons`).then((r) => {
		const reasons = r.message || [];
		if (!reasons.length) {
			frappe.msgprint(__("Logistika Settings'da \"Broker qaytarish sabablari\" ro'yxati bo'sh."));
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Qo'shimcha hujjat so'rash"),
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

// 2026-12-09: zavod, mijoz yoki ikkalasi — summani ichki logistika yozadi (Settings'dan emas).
function choose_payer(frm) {
	const options = [
		{ value: "Zavod", label: `${__("Zavod")}${frm.doc.xitoy_postavshik ? " — " + frm.doc.xitoy_postavshik : ""}` },
		{ value: "Mijoz", label: `${__("Mijoz")}${frm.doc.kliyent ? " — " + frm.doc.kliyent : ""}` },
		{ value: "Ikkalasi", label: __("Zavod va mijoz") },
	];
	const d = new frappe.ui.Dialog({
		title: __("Kim to'laydi?"),
		fields: [
			{ fieldname: "kim_tolaydi", fieldtype: "Select", label: __("Kim to'laydi"), options, reqd: 1 },
			{ fieldname: "zavod_summa", fieldtype: "Float", label: __("Zavod to'laydi (summa)"), depends_on: "eval:['Zavod','Ikkalasi'].includes(doc.kim_tolaydi)" },
			{ fieldname: "mijoz_summa", fieldtype: "Float", label: __("Mijoz to'laydi (summa)"), depends_on: "eval:['Mijoz','Ikkalasi'].includes(doc.kim_tolaydi)" },
			{ fieldname: "valyuta", fieldtype: "Link", options: "Currency", label: __("Valyuta"), description: __("Bo'sh bo'lsa — Logistika Settings'dagi broker xizmati valyutasi") },
		],
		primary_action_label: __("Tanlash"),
		primary_action(v) {
			const args = { kim_tolaydi: v.kim_tolaydi, valyuta: v.valyuta || null };
			if (["Zavod", "Ikkalasi"].includes(v.kim_tolaydi)) args.zavod_summa = v.zavod_summa || 0;
			if (["Mijoz", "Ikkalasi"].includes(v.kim_tolaydi)) args.mijoz_summa = v.mijoz_summa || 0;
			if (!(args.zavod_summa > 0 || args.mijoz_summa > 0)) {
				frappe.msgprint(__("To'lov summasini kiriting"));
				return;
			}
			d.hide();
			run(frm, "set_payer", args);
		},
	});
	d.show();
}
