// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Xitoy Eksport Paketi (2026-12-03): Order + KZ fura — har zavod (pekin list) eksport hujjati bitta
// qator. Tugmalar o'sha qatorning Xitoy Eksport Hujjati endpointlarini chaqiradi (holat va rol
// tekshiruvi XEH'da); belgilangan qatorlarga ommaviy: hujjat, brokerga, biz qilmaymiz, kim to'laydi.
// 2026-12-09: paket hujjatlari (turi bilan; bitta fayl — bir nechta zavodga; zip — har fayl alohida;
// almashtirish / olib tashlash), "Biz qilmaymiz" (izoh, yashil qator), broker ED + "ED tayyor",
// to'lov — zavod va/yoki mijoz, summa qo'lda.

const XEP = "logistika.erp_for_logistics.xeh_paket";
const XEHM = "logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati.xitoy_eksport_hujjati";
const XABAR = "logistika.erp_for_logistics.xeh_xabar";
const XROLES = { log: "Ichki logistika bo'limi", broker: "Broker" };
const ST = { q: "Qoralama", b: "Brokerda", k: "Qo'shimcha hujjat kerak", t: "To'lovchi tanlanmoqda", y: "Yakunlandi", s: "Biz qilmaymiz" };

function xhas(role) {
	return frappe.user.has_role(role) || frappe.user.has_role("System Manager");
}

function xesc(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

frappe.ui.form.on("Xitoy Eksport Paketi", {
	refresh(frm) {
		logistika.ombor_rasm.ortish_paneli(frm); // ombordan ortish rasmlari (2026-12-10)
		logistika.td_hujjat.panel(frm); // KZ fura hujjatlari — Truck Dispatch'dan (2026-12-12)
		frm.disable_save();
		if (frm.is_new()) return;
		// Holat (2026-12-12): zavodlar holatidan eng shoshilinchi — sarlavhada.
		if (frm.doc.holat) frm.page.set_indicator(__(frm.doc.holat), XEP_HOLAT_RANG[frm.doc.holat] || "gray");
		render_board(frm);
		// Boshqa tomon yozsa (2026-12-08): ochiq yozishma va qatordagi sanoq yangilanadi.
		frappe.realtime.off("xeh_xabar");
		frappe.realtime.on("xeh_xabar", (d) => {
			if (!cur_frm || cur_frm.doctype !== frm.doctype || cur_frm.doc.name !== frm.doc.name) return;
			const $open = $(".xep-chat");
			if ($open.length && $open.attr("data-xeh") === d.xeh) $open.trigger("xep-reload");
			render_board(frm);
		});
	},
});

const XEP_HOLAT_RANG = {
	"Qo'shimcha hujjat kerak": "red",
	Qoralama: "orange",
	"To'lovchi tanlanmoqda": "orange",
	Brokerda: "blue",
	Yakunlandi: "green",
	"Biz qilmaymiz": "gray",
};

function render_board(frm) {
	const $w = frm.fields_dict.board_html.$wrapper;
	Promise.all([frappe.call(`${XEP}.board`, { name: frm.doc.name }), frappe.call(`${XEP}.package_documents`, { name: frm.doc.name })]).then(([r, d]) => {
		const rows = r.message || [];
		$w.html(docs_html(d.message || []) + board_html(frm, rows));
		$w.off("click.xep").on("click.xep", "[data-act]", (e) => {
			e.preventDefault();
			const $b = $(e.currentTarget);
			const act = $b.attr("data-act");
			const picked = $w.find("input.xep-pick:checked").map((i, el) => el.value).get();
			const row = rows.find((x) => x.xeh === $b.attr("data-xeh"));
			if (act === "chat") return open_chat(frm, row);
			if (act.startsWith("doc_")) return doc_action(frm, act, $b.attr("data-url"));
			board_action(frm, act, row, picked, rows);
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
		· ${__("qo'shimcha hujjat")}: ${count(ST.k)} · ${__("to'lov")}: ${count(ST.t)} · ${__("qoralama")}: ${count(ST.q)}
		· ${__("biz qilmaymiz")}: ${count(ST.s)}</div>`;
	if (log) {
		head += `<div class="mb-2">${__("Belgilanganlarga")}: ${btn("bulk_docs", "📎 " + __("Hujjat yuklash"))}${btn("bulk_send", __("Brokerga yuborish"), null, "btn-primary")}${btn(
			"bulk_skip",
			__("Biz qilmaymiz")
		)}${btn("bulk_payer", __("Kim to'laydi?"))}</div>`;
	}
	// 2026-12-09: bitta ED bir nechta zavodga — broker belgilangan qatorlarga birdan yuklaydi.
	if (broker) {
		head += `<div class="mb-2">${__("Belgilanganlarga")}: ${btn("bulk_ed", "📄 " + __("ED yuklash"), null, "btn-primary")}${btn("bulk_ed_ready", "✅ " + __("ED tayyor"))}</div>`;
	}
	const body = rows
		.map((x, i) => {
			const acts = [];
			if (x.status === ST.q && log) acts.push(btn("docs", "📎 " + __("Hujjat"), x), btn("send", __("Brokerga"), x, "btn-primary"), btn("skip", __("Biz qilmaymiz"), x));
			if (x.status === ST.s && log) acts.push(btn("unskip", __("Qaytarish"), x));
			if (x.status === ST.b && broker) {
				acts.push(btn("upload", x.ed ? __("ED almashtirish") : __("ED yuklash"), x, x.ed ? "btn-default" : "btn-primary"));
				if (x.ed) acts.push(btn("ed_ready", "✅ " + __("ED tayyor"), x, "btn-success"));
				acts.push(btn("request", __("Qo'shimcha hujjat so'rash"), x));
			}
			if (x.status === ST.t && broker) acts.push(btn("upload", __("ED almashtirish"), x));
			if (x.status === ST.k && log) acts.push(btn("docs", "📎 " + __("Hujjat"), x), btn("resend", __("Qayta yuborish"), x, "btn-primary"));
			if (x.status === ST.t && log) acts.push(btn("payer", __("Kim to'laydi?"), x, "btn-primary"));
			const cls = { [ST.y]: "table-success", [ST.s]: "xep-skip", [ST.k]: "table-warning", [ST.b]: "table-info", [ST.t]: "table-info" }[x.status] || "";
			const reason =
				x.status === ST.k && x.qaytarish
					? `<div class="small">${xesc(x.qaytarish.sabab)}${x.qaytarish.izoh ? " — " + xesc(x.qaytarish.izoh) : ""}</div>`
					: x.status === ST.s && x.qilinmaydi_izoh
					? `<div class="small">${xesc(x.qilinmaydi_izoh)}</div>`
					: "";
			const natija = x.natija
				? `<a href="${xesc(x.natija)}" target="_blank">📄 ${__("Eksport hujjati")}</a>`
				: x.ed
				? `<a href="${xesc(x.ed)}" target="_blank">📄 ED</a>`
				: "—";
			const payer = x.kim_tolaydi ? `${xesc(__(x.kim_tolaydi))}${x.tolovchi ? " — " + xesc(x.tolovchi) : ""}` : "—";
			return `<tr class="${cls}">
				<td><input type="checkbox" class="xep-pick" value="${xesc(x.xeh)}"></td><td>${i + 1}</td>
				<td><b>${xesc(x.zavod || "—")}</b></td>
				<td><a href="/app/ichki-deklaratsiya/${encodeURIComponent(x.ichki_deklaratsiya || "")}" target="_blank">${xesc(x.pekin_raqami || x.ichki_deklaratsiya || "")}</a>
					<div class="small"><a href="/app/xitoy-eksport-hujjati/${encodeURIComponent(x.xeh)}" target="_blank">${xesc(x.xeh)}</a></div></td>
				<td>${files(x.hujjatlar)}</td>
				<td>${xesc(__(x.status))}${reason}</td>
				<td>${natija}</td><td>${payer}</td><td>${chat_cell(x)}</td><td>${acts.join("")}</td></tr>`;
		})
		.join("");
	return `${head}<div class="table-responsive"><table class="table table-sm table-bordered" style="font-size: var(--text-sm)">
		<thead><tr><th><input type="checkbox" class="xep-all"></th><th>№</th><th>${__("Zavod")}</th><th>${__("Pekin list")}</th><th>${__("Yuklangan hujjatlar")}</th>
		<th>${__("Holat")}</th><th>${__("Ichki eksport hujjati")}</th><th>${__("Kim to'laydi")}</th><th>💬 ${__("Yozishma")}</th><th></th></tr></thead><tbody>${body}</tbody></table></div>`;
}

// Yozishma (2026-12-08, WeChat o'rniga): broker va ichki logistika har zavod qatori bo'yicha izoh va fayl.
function can_chat() {
	return xhas(XROLES.log) || xhas(XROLES.broker);
}

function chat_cell(x) {
	const c = x.xabar || { jami: 0, yangi: 0 };
	const fresh = c.yangi ? ` <span class="badge badge-danger">${__("{0} yangi", [c.yangi])}</span>` : "";
	if (!can_chat()) return c.jami ? `💬 ${c.jami}` : `<span class="text-muted">—</span>`;
	return `<button class="btn btn-xs ${c.yangi ? "btn-warning" : "btn-default"}" data-act="chat" data-xeh="${xesc(x.xeh)}">💬 ${c.jami}${fresh}</button>`;
}

function open_chat(frm, row) {
	$(".xep-chat").remove();
	const $p = $(`<div class="xep-chat" data-xeh="${xesc(row.xeh)}">
		<div class="xep-chat-head">
			<div><b>${xesc(row.zavod || row.xeh)}</b><div class="small text-muted">${xesc(row.xeh)} · ${xesc(__(row.status))}</div></div>
			<button class="btn btn-xs btn-default xep-chat-close" title="${__("Yopish")}">✕</button>
		</div>
		<div class="xep-chat-body"></div>
		<div class="xep-chat-foot">
			<div class="xep-chat-file small"></div>
			<textarea class="form-control" rows="2" placeholder="${__("Izoh yozing...")}"></textarea>
			<div class="xep-chat-btns">
				<button class="btn btn-xs btn-default xep-chat-attach">📎 ${__("Fayl")}</button>
				<button class="btn btn-xs btn-primary xep-chat-send">${__("Yuborish")}</button>
			</div>
		</div>
	</div>`).appendTo("body");
	let fayl = null;
	const $body = $p.find(".xep-chat-body");
	const show_file = (name) =>
		$p.find(".xep-chat-file").html(name ? `📎 ${xesc(name)} <a href="#" class="xep-chat-unfile">✕</a>` : "");
	const load = () =>
		frappe.call(`${XABAR}.messages`, { xeh: row.xeh }).then((r) => {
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
		const $btn = $p.find(".xep-chat-send").prop("disabled", true);
		frappe
			.call({ method: `${XABAR}.send`, args: { xeh: row.xeh, matn, fayl } })
			.then(() => {
				$p.find("textarea").val("");
				fayl = null;
				show_file(null);
				load();
				render_board(frm);
			})
			.always(() => $btn.prop("disabled", false));
	};
	$p.on("xep-reload", load);
	$p.on("click", ".xep-chat-close", () => {
		$p.remove();
		render_board(frm);
	});
	$p.on("click", ".xep-chat-send", send);
	$p.on("keydown", "textarea", (e) => {
		if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
	});
	$p.on("click", ".xep-chat-unfile", (e) => {
		e.preventDefault();
		fayl = null;
		show_file(null);
	});
	$p.on("click", ".xep-chat-attach", () => {
		new frappe.ui.FileUploader({
			doctype: "Xitoy Eksport Hujjati",
			docname: row.xeh,
			allow_toggle_private: false,
			make_attachments_public: false,
			on_success: (file) => {
				fayl = file.file_url;
				show_file(file.file_name);
			},
		});
	});
	frappe.router.once("change", () => $p.remove());
	load().then(() => render_board(frm));
}

function chat_message(m) {
	const text = m.matn ? `<div class="xep-msg-text">${xesc(m.matn).replace(/\n/g, "<br>")}</div>` : "";
	const file = m.fayl ? `<a href="${xesc(m.fayl)}" target="_blank">📎 ${xesc(m.fayl_nomi)}</a>` : "";
	return `<div class="xep-msg ${m.meniki ? "me" : ""}">
		<div class="xep-msg-meta">${xesc(m.kim_nomi)} · ${xesc(__(m.tomon))} · ${frappe.datetime.comment_when(m.vaqt)}</div>
		${text}${file}</div>`;
}

frappe.dom.set_style(`
.xep-chat { position: fixed; top: 0; right: 0; bottom: 0; width: 420px; max-width: 100vw; z-index: 1030; display: flex; flex-direction: column;
	background: var(--card-bg); border-left: 1px solid var(--border-color); box-shadow: -8px 0 24px rgba(0,0,0,.08); }
.xep-chat-head { display: flex; justify-content: space-between; align-items: flex-start; padding: 14px 16px; border-bottom: 1px solid var(--border-color); }
.xep-chat-body { flex: 1; overflow-y: auto; padding: 12px 16px; background: var(--subtle-fg); }
.xep-chat-foot { padding: 10px 16px 14px; border-top: 1px solid var(--border-color); }
.xep-chat-file:not(:empty) { margin-bottom: 6px; }
.xep-chat-btns { display: flex; justify-content: space-between; margin-top: 8px; }
.xep-msg { max-width: 85%; margin-bottom: 10px; padding: 8px 10px; border-radius: 10px; background: var(--card-bg); border: 1px solid var(--border-color); font-size: 13px; }
.xep-msg.me { margin-left: auto; background: var(--bg-blue); border-color: var(--blue-200); }
.xep-msg-meta { font-size: 11px; color: var(--text-muted); margin-bottom: 3px; }
.xep-msg-text { white-space: normal; word-break: break-word; }
tr.xep-skip > td { background: var(--green-100, #dcfce7); }
`);

// Paket hujjatlari (2026-12-09): fayl — turi — qaysi zavodlarda; ichki logistika almashtiradi / olib tashlaydi.
function docs_html(docs) {
	if (!docs.length) return "";
	const log = xhas(XROLES.log);
	const body = docs
		.map((d) => {
			const acts = log
				? `<button class="btn btn-xs btn-default mr-1" data-act="doc_replace" data-url="${xesc(d.url)}">${__("Almashtirish")}</button><button class="btn btn-xs btn-default" data-act="doc_remove" data-url="${xesc(d.url)}" title="${__("Olib tashlash")}">✕</button>`
				: "";
			return `<tr><td>${xesc(__(d.turi))}</td><td><a href="${xesc(d.url)}" target="_blank">📎 ${xesc(d.nomi)}</a></td><td class="small">${d.zavodlar.map(xesc).join(", ")}</td><td>${acts}</td></tr>`;
		})
		.join("");
	return `<div class="mb-3"><b>${__("Paket hujjatlari")}</b> (${docs.length})<div class="table-responsive"><table class="table table-sm table-bordered mb-0" style="font-size: var(--text-sm)">
		<thead><tr><th>${__("Hujjat turi")}</th><th>${__("Fayl")}</th><th>${__("Zavodlar")}</th><th></th></tr></thead><tbody>${body}</tbody></table></div></div>`;
}

function upload_to(frm, cb) {
	new frappe.ui.FileUploader({
		doctype: frm.doctype,
		docname: frm.doc.name,
		allow_toggle_private: false,
		make_attachments_public: false,
		on_success: (file) => cb(file.file_url),
	});
}

function show_result(res, done) {
	res = res || { ok: [], xato: [] };
	if (res.xato.length) {
		frappe.msgprint({
			title: __("Bajarildi: {0}, xato: {1}", [res.ok.length, res.xato.length]),
			message: res.xato.map((e) => `<div><b>${xesc(e.xeh)}</b>: ${xesc(e.sabab)}</div>`).join(""),
			indicator: "orange",
		});
	} else frappe.show_alert({ message: __("Bajarildi: {0}", [res.ok.length]), indicator: "green" });
	done();
}

function doc_action(frm, act, url) {
	const done = () => frm.reload_doc();
	if (act === "doc_replace") {
		return upload_to(frm, (new_url) =>
			frappe.call({ method: `${XEP}.replace_document`, args: { name: frm.doc.name, old_url: url, new_url }, freeze: true }).then((r) => {
				const res = r.message || {};
				if ((res.skipped || []).length) frappe.msgprint(__("To'lov bosqichidagi qatorlarda almashtirilmadi: {0}", [res.skipped.join(", ")]));
				done();
			})
		);
	}
	if (act === "doc_remove") {
		return frappe.confirm(__("Hujjat hamma zavod qatorlaridan olib tashlansinmi?"), () =>
			frappe.call({ method: `${XEP}.remove_document`, args: { name: frm.doc.name, url }, freeze: true }).then((r) => show_result(r.message, done))
		);
	}
}

// Hujjat yuklash: turi va qaysi zavodlarga (qoralama yoki qo'shimcha hujjat so'ralgan qatorlar).
function ask_docs(frm, rows, preselected) {
	const targets = rows.filter((x) => [ST.q, ST.k].includes(x.status));
	if (!targets.length) {
		frappe.msgprint(__("Hujjat qo'shiladigan qator yo'q (qoralama yoki qo'shimcha hujjat so'ralgan qatorlar)"));
		return;
	}
	frappe.call(`${XEP}.doc_types`).then((r) => {
		const d = new frappe.ui.Dialog({
			title: __("Hujjat yuklash"),
			fields: [
				{ fieldname: "turi", fieldtype: "Select", label: __("Hujjat turi"), options: r.message || [], reqd: 1 },
				{
					fieldname: "qatorlar",
					fieldtype: "MultiCheck",
					label: __("Qaysi zavodlarga"),
					columns: 2,
					options: targets.map((x) => ({
						label: `${x.zavod || x.xeh} (${x.pekin_raqami || x.xeh})`,
						value: x.xeh,
						checked: preselected.length ? preselected.includes(x.xeh) : 1,
					})),
				},
				{ fieldtype: "HTML", options: `<div class="small text-muted">${__("Zip yuklasangiz — ichidagi har fayl alohida hujjat bo'ladi")}</div>` },
			],
			primary_action_label: __("Fayl tanlash"),
			primary_action(v) {
				const xehs = d.fields_dict.qatorlar.get_checked_options();
				if (!xehs.length) {
					frappe.msgprint(__("Kamida bitta zavodni belgilang"));
					return;
				}
				d.hide();
				upload_to(frm, (fayl) =>
					frappe
						.call({ method: `${XEP}.add_documents`, args: { name: frm.doc.name, fayl, turi: v.turi, xehs: JSON.stringify(xehs) }, freeze: true })
						.then((res) => show_result(res.message, () => frm.reload_doc()))
				);
			},
		});
		d.show();
	});
}

function ask_skip(cb) {
	frappe.prompt(
		{ fieldname: "izoh", fieldtype: "Small Text", label: __("Nega biz qilmaymiz?"), reqd: 1 },
		(v) => cb(v.izoh),
		__("Biz qilmaymiz"),
		__("Belgilash")
	);
}

// Litsenziya va qo'shimcha hujjat fayllari — bosilsa yuklab olinadi (broker ham ko'radi).
function files(list) {
	if (!(list || []).length) return `<span class="text-muted">—</span>`;
	return list
		.map((f) => `<div class="small"><span class="text-muted">${xesc(__(f.tur))}:</span> <a href="${xesc(f.url)}" target="_blank">📎 ${xesc(f.nomi)}</a></div>`)
		.join("");
}

function board_action(frm, act, row, picked, rows) {
	const done = () => frm.reload_doc();
	const xcall = (method, args) => frappe.call({ method, args, freeze: true }).then(done);
	const bulk = (action, extra = {}) => {
		if (!picked.length) {
			frappe.msgprint(__("Avval qatorlarni belgilang"));
			return;
		}
		return frappe
			.call({ method: `${XEP}.bulk`, args: { name: frm.doc.name, action, xehs: JSON.stringify(picked), ...extra }, freeze: true })
			.then((r) => show_result(r.message, done));
	};
	if (act === "docs") return ask_docs(frm, [row], [row.xeh]);
	if (act === "send") return xcall(`${XEHM}.send_to_broker`, { name: row.xeh });
	if (act === "skip") return ask_skip((izoh) => xcall(`${XEHM}.skip`, { name: row.xeh, izoh }));
	if (act === "unskip") return xcall(`${XEHM}.unskip`, { name: row.xeh });
	if (act === "resend") return xcall(`${XEHM}.resend_to_broker`, { name: row.xeh });
	if (act === "ed_ready") return frappe.confirm(__("ED tayyor — ichki logistikaga yuborilsinmi?"), () => xcall(`${XEHM}.ed_ready`, { name: row.xeh }));
	if (act === "payer") return ask_payer(frm, [row], (v) => xcall(`${XEHM}.set_payer`, { name: row.xeh, ...v }));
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
	if (act === "bulk_docs") return ask_docs(frm, rows, picked);
	if (act === "bulk_ed") return bulk_ed(frm, rows, picked, done);
	if (act === "bulk_ed_ready")
		return picked.length ? frappe.confirm(__("Belgilangan zavodlar ED'si tayyor — ichki logistikaga yuborilsinmi?"), () => bulk("ed_ready")) : bulk("ed_ready");
	if (act === "bulk_send") return bulk("send");
	if (act === "bulk_skip") return picked.length ? ask_skip((izoh) => bulk("skip", { izoh })) : bulk("skip");
	if (act === "bulk_payer") return picked.length ? ask_payer(frm, null, (v) => bulk("payer", v)) : bulk("payer");
}

// Bitta ED fayli belgilangan zavodlarga: fayl birinchi qatorning yopiq saqloviga yuklanadi (paketga
// emas — paket ichki logistikaga ochiq), qolganlariga server nusxasini biriktiradi.
function bulk_ed(frm, rows, picked, done) {
	if (!picked.length) {
		frappe.msgprint(__("Avval qatorlarni belgilang"));
		return;
	}
	const first = rows.find((x) => picked.includes(x.xeh) && [ST.b, ST.t].includes(x.status));
	if (!first) {
		frappe.msgprint(__("Belgilangan qatorlar brokerda emas"));
		return;
	}
	frappe.call(`${XEHM}.prepare_export_upload`, { name: first.xeh }).then((r) => {
		new frappe.ui.FileUploader({
			doctype: "Xitoy Eksport Yopiq Fayl",
			docname: r.message,
			fieldname: "fayl",
			allow_toggle_private: false,
			make_attachments_public: false,
			on_success: (file) =>
				frappe
					.call({ method: `${XEP}.upload_ed`, args: { name: frm.doc.name, fayl: file.file_url, xehs: JSON.stringify(picked) }, freeze: true })
					.then((res) => show_result(res.message, done)),
		});
	});
}

// Kim to'laydi (2026-12-09): zavod, mijoz yoki ikkalasi — summani ichki logistika yozadi (Settings'dan emas).
function ask_payer(frm, rows, cb) {
	const zavod = rows && rows.length === 1 && rows[0].zavod ? " — " + rows[0].zavod : "";
	const options = [
		{ value: "Zavod", label: `${__("Zavod")}${zavod}` },
		{ value: "Mijoz", label: `${__("Mijoz")}${frm.doc.kliyent ? " — " + frm.doc.kliyent : ""}` },
		{ value: "Ikkalasi", label: __("Zavod va mijoz") },
	];
	const d = new frappe.ui.Dialog({
		title: rows ? __("Kim to'laydi?") : __("Kim to'laydi? (har belgilangan qatorga)"),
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
			cb(args);
		},
	});
	d.show();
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
