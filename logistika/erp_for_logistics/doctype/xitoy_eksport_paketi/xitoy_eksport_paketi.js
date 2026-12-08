// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Xitoy Eksport Paketi (2026-12-03): Order + KZ fura — har zavod (pekin list) eksport hujjati bitta
// qator. Tugmalar o'sha qatorning Xitoy Eksport Hujjati endpointlarini chaqiradi (holat va rol
// tekshiruvi XEH'da); belgilangan qatorlarga ommaviy: litsenziya, brokerga, kim to'laydi.

const XEP = "logistika.erp_for_logistics.xeh_paket";
const XEHM = "logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati.xitoy_eksport_hujjati";
const XROLES = { log: "Ichki logistika bo'limi", broker: "Broker" };
const ST = { q: "Qoralama", b: "Brokerda", k: "Qo'shimcha hujjat kerak", t: "To'lovchi tanlanmoqda", y: "Yakunlandi" };

function xhas(role) {
	return frappe.user.has_role(role) || frappe.user.has_role("System Manager");
}

function xesc(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

frappe.ui.form.on("Xitoy Eksport Paketi", {
	refresh(frm) {
		frm.disable_save();
		if (!frm.is_new()) render_board(frm);
	},
});

function render_board(frm) {
	const $w = frm.fields_dict.board_html.$wrapper;
	frappe.call(`${XEP}.board`, { name: frm.doc.name }).then((r) => {
		const rows = r.message || [];
		$w.html(board_html(frm, rows));
		$w.off("click.xep").on("click.xep", "[data-act]", (e) => {
			e.preventDefault();
			const $b = $(e.currentTarget);
			const act = $b.attr("data-act");
			const picked = $w.find("input.xep-pick:checked").map((i, el) => el.value).get();
			const row = rows.find((x) => x.xeh === $b.attr("data-xeh"));
			board_action(frm, act, row, picked);
		});
		$w.off("change.xep").on("change.xep", "input.xep-all", (e) => $w.find("input.xep-pick").prop("checked", e.currentTarget.checked));
	});
}

function board_html(frm, rows) {
	if (!rows.length) return `<div class="text-muted">${__("Hali eksport hujjati yo'q")}</div>`;
	const count = (s) => rows.filter((x) => x.status === s).length;
	const log = xhas(XROLES.log);
	const broker = xhas(XROLES.broker);
	const btn = (act, label, x, cls = "btn-default") =>
		`<button class="btn btn-xs ${cls} mr-1 mb-1" data-act="${act}" data-xeh="${xesc(x ? x.xeh : "")}">${label}</button>`;
	let head = `<div class="mb-2"><b>${__("{0} ta zavod", [rows.length])}</b> · ${__("yakunlandi")}: ${count(ST.y)} · ${__("brokerda")}: ${count(ST.b)}
		· ${__("qo'shimcha hujjat")}: ${count(ST.k)} · ${__("to'lov")}: ${count(ST.t)} · ${__("qoralama")}: ${count(ST.q)}</div>`;
	if (log) {
		head += `<div class="mb-2">${__("Belgilanganlarga")}: ${btn("bulk_license", "📎 " + __("Litsenziya"))}${btn("bulk_send", __("Brokerga yuborish"), null, "btn-primary")}${btn(
			"bulk_payer",
			__("Kim to'laydi?")
		)}</div>`;
	}
	const body = rows
		.map((x, i) => {
			const acts = [];
			if (x.status === ST.q && log) acts.push(btn("license", "📎 " + __("Litsenziya"), x), btn("send", __("Brokerga"), x, "btn-primary"));
			if (x.status === ST.b && broker) acts.push(btn("upload", __("Eksport hujjatini yuklash"), x, "btn-primary"), btn("request", __("Qo'shimcha hujjat so'rash"), x));
			if (x.status === ST.k && log) acts.push(btn("extra", "📎 " + __("Qo'shimcha hujjat"), x), btn("resend", __("Qayta yuborish"), x, "btn-primary"));
			if (x.status === ST.t && log) acts.push(btn("payer", __("Kim to'laydi?"), x, "btn-primary"));
			const cls = { [ST.y]: "table-success", [ST.k]: "table-warning", [ST.b]: "table-info", [ST.t]: "table-info" }[x.status] || "";
			const reason = x.status === ST.k && x.qaytarish ? `<div class="small">${xesc(x.qaytarish.sabab)}${x.qaytarish.izoh ? " — " + xesc(x.qaytarish.izoh) : ""}</div>` : "";
			const natija = x.natija ? `<a href="${xesc(x.natija)}" target="_blank">📄 ${__("Eksport hujjati")}</a>` : "—";
			const payer = x.kim_tolaydi ? `${xesc(__(x.kim_tolaydi))}${x.tolovchi ? " — " + xesc(x.tolovchi) : ""}` : "—";
			return `<tr class="${cls}">
				<td><input type="checkbox" class="xep-pick" value="${xesc(x.xeh)}"></td><td>${i + 1}</td>
				<td><b>${xesc(x.zavod || "—")}</b></td>
				<td><a href="/app/ichki-deklaratsiya/${encodeURIComponent(x.ichki_deklaratsiya || "")}" target="_blank">${xesc(x.pekin_raqami || x.ichki_deklaratsiya || "")}</a>
					<div class="small"><a href="/app/xitoy-eksport-hujjati/${encodeURIComponent(x.xeh)}" target="_blank">${xesc(x.xeh)}</a></div></td>
				<td>${files(x.hujjatlar)}</td>
				<td>${xesc(__(x.status))}${reason}</td>
				<td>${natija}</td><td>${payer}</td><td>${acts.join("")}</td></tr>`;
		})
		.join("");
	return `${head}<div class="table-responsive"><table class="table table-sm table-bordered" style="font-size: var(--text-sm)">
		<thead><tr><th><input type="checkbox" class="xep-all"></th><th>№</th><th>${__("Zavod")}</th><th>${__("Pekin list")}</th><th>${__("Yuklangan hujjatlar")}</th>
		<th>${__("Holat")}</th><th>${__("Ichki eksport hujjati")}</th><th>${__("Kim to'laydi")}</th><th></th></tr></thead><tbody>${body}</tbody></table></div>`;
}

// Litsenziya va qo'shimcha hujjat fayllari — bosilsa yuklab olinadi (broker ham ko'radi).
function files(list) {
	if (!(list || []).length) return `<span class="text-muted">—</span>`;
	return list
		.map((f) => `<div class="small"><span class="text-muted">${xesc(__(f.tur))}:</span> <a href="${xesc(f.url)}" target="_blank">📎 ${xesc(f.nomi)}</a></div>`)
		.join("");
}

function board_action(frm, act, row, picked) {
	const done = () => frm.reload_doc();
	const xcall = (method, args) => frappe.call({ method, args, freeze: true }).then(done);
	const upload_to_paket = (cb) =>
		new frappe.ui.FileUploader({
			doctype: frm.doctype,
			docname: frm.doc.name,
			allow_toggle_private: false,
			make_attachments_public: false,
			on_success: (file) => cb(file.file_url),
		});
	const bulk = (action, extra = {}) => {
		if (!picked.length) {
			frappe.msgprint(__("Avval qatorlarni belgilang"));
			return;
		}
		return frappe
			.call({ method: `${XEP}.bulk`, args: { name: frm.doc.name, action, xehs: JSON.stringify(picked), ...extra }, freeze: true })
			.then((r) => {
				const res = r.message || { ok: [], xato: [] };
				if (res.xato.length) {
					frappe.msgprint({
						title: __("Bajarildi: {0}, xato: {1}", [res.ok.length, res.xato.length]),
						message: res.xato.map((e) => `<div><b>${xesc(e.xeh)}</b>: ${xesc(e.sabab)}</div>`).join(""),
						indicator: "orange",
					});
				} else frappe.show_alert({ message: __("Bajarildi: {0}", [res.ok.length]), indicator: "green" });
				done();
			});
	};
	if (act === "license") return upload_to_paket((fayl) => xcall(`${XEP}.add_license`, { xeh: row.xeh, fayl }));
	if (act === "extra") return upload_to_paket((fayl) => xcall(`${XEP}.add_extra`, { xeh: row.xeh, fayl }));
	if (act === "send") return xcall(`${XEHM}.send_to_broker`, { name: row.xeh });
	if (act === "resend") return xcall(`${XEHM}.resend_to_broker`, { name: row.xeh });
	if (act === "payer") return ask_payer(frm, [row], (kim) => xcall(`${XEHM}.set_payer`, { name: row.xeh, kim_tolaydi: kim }));
	if (act === "request") return ask_reason((v) => xcall(`${XEHM}.request_documents`, { name: row.xeh, sabab: v.sabab, izoh: v.izoh || null }));
	if (act === "upload") {
		return frappe.call(`${XEHM}.prepare_export_upload`, { name: row.xeh }).then((r) => {
			new frappe.ui.FileUploader({
				doctype: "Xitoy Eksport Yopiq Fayl",
				docname: r.message,
				fieldname: "fayl",
				allow_toggle_private: false,
				make_attachments_public: false,
				on_success: (file) => xcall(`${XEHM}.upload_export_document`, { name: row.xeh, fayl: file.file_url }),
			});
		});
	}
	if (act === "bulk_license") return picked.length ? upload_to_paket((fayl) => bulk("license", { fayl })) : bulk("license");
	if (act === "bulk_send") return bulk("send");
	if (act === "bulk_payer") return picked.length ? ask_payer(frm, null, (kim) => bulk("payer", { kim_tolaydi: kim })) : bulk("payer");
}

function ask_payer(frm, rows, cb) {
	const zavod = rows && rows.length === 1 && rows[0].zavod ? " — " + rows[0].zavod : "";
	const options = [
		{ value: "Zavod", label: `${__("Zavod")}${zavod}` },
		{ value: "Mijoz", label: `${__("Mijoz")}${frm.doc.kliyent ? " — " + frm.doc.kliyent : ""}` },
	];
	frappe.prompt({ fieldname: "kim", fieldtype: "Select", label: __("Kim to'laydi"), options, reqd: 1 }, (v) => cb(v.kim), __("Kim to'laydi?"), __("Tanlash"));
}

function ask_reason(cb) {
	frappe.call(`${XEHM}.return_reasons`).then((r) => {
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
				cb(v);
			},
		});
		d.show();
	});
}
