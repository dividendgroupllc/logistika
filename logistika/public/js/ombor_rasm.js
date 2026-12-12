// Ombor rasmlari (2026-12-10): Warehouse Intake / KZ Truck Loading formasida "Rasmlar" jadvali ustida
// kichik rasmlar — bosilsa katta oynada ochiladi (oldingi / keyingi, yangi oynada ochish).

frappe.provide("logistika.ombor_rasm");

logistika.ombor_rasm._esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));

logistika.ombor_rasm.galereya = function (frm, fieldname = "rasmlar") {
	const field = frm.fields_dict[fieldname];
	if (!field) return;
	const rows = (frm.doc[fieldname] || []).filter((r) => r.rasm);
	field.$wrapper.prev(".ombor-rasm-galereya").remove();
	if (!rows.length) return;
	logistika.ombor_rasm._galereya(rows).insertBefore(field.$wrapper);
};

// Kichik rasmlar qatori (bosilsa katta oyna) — jQuery element.
logistika.ombor_rasm._galereya = function (rows) {
	const esc = logistika.ombor_rasm._esc;
	const thumbs = rows
		.map(
			(r, i) => `<a class="ombor-rasm" data-i="${i}" title="${esc(__(r.bosqich || ""))}">
				<img src="${esc(r.rasm)}" loading="lazy" alt="">
				<span>${esc(__(r.bosqich || ""))}</span>
			</a>`
		)
		.join("");
	const $g = $(`<div class="ombor-rasm-galereya">${thumbs}</div>`);
	$g.on("click", ".ombor-rasm", (e) => {
		e.preventDefault();
		logistika.ombor_rasm.ochish(rows, cint($(e.currentTarget).attr("data-i")));
	});
	return $g;
};

// Xitoy Eksport Paketi / LD (2026-12-10): shu order + KZ furaning ombordan ortish rasmlari forma tepasida.
logistika.ombor_rasm.ortish_paneli = function (frm) {
	if (frm.is_new() || !frm.doc.order || !frm.doc.kz_truck) return;
	frappe
		.call({ method: "logistika.erp_for_logistics.ombor_rasm.ortish_rasmlari", args: { doctype: frm.doctype, name: frm.doc.name } })
		.then((r) => {
			const groups = r.message || [];
			frm.dashboard.parent.find(".ortish-rasmlar").remove();
			if (!groups.length) return;
			const esc = logistika.ombor_rasm._esc;
			const $body = $("<div></div>");
			groups.forEach((g) => {
				const title = g.ochish
					? `<a href="/app/kz-truck-loading/${encodeURIComponent(g.kz_truck_loading)}">${esc(g.kz_truck_loading)}</a>`
					: esc(g.kz_truck_loading);
				$body.append(`<div class="text-muted small" style="margin-bottom: 4px;">${title} · ${esc(frappe.datetime.str_to_user(g.sana))}</div>`);
				// 2026-12-12: ombordagi ortish og'irligi (tarozi) — eksport brokeri (报关部) uchun.
				const t = (v) => `${format_number(v || 0, null, 3)} t`;
				if (g.tarozi_yuk_vazni || g.jami_tonna)
					$body.append(`<div style="margin-bottom: 6px;">${__("Ombor tarozisi bo'yicha yuk")}: <b>${t(g.tarozi_yuk_vazni)}</b>
						<span class="text-muted small">(${__("Bo'sh fura vazni")}: ${t(g.bosh_vazn)} · ${__("Chiqish vazni")}: ${t(g.chiqish_vazn)} · ${__("Hisobda")}: ${t(g.jami_tonna)})</span></div>`);
				if (g.rasmlar.length) $body.append(logistika.ombor_rasm._galereya(g.rasmlar));
			});
			$(frm.dashboard.add_section("", __("Ombordan ortish: og'irlik va rasmlar"), "custom ortish-rasmlar")).append($body);
			frm.dashboard.show();
		})
		.catch(() => {});
};

logistika.ombor_rasm.ochish = function (rows, start) {
	const esc = logistika.ombor_rasm._esc;
	let i = start || 0;
	const d = new frappe.ui.Dialog({ title: __("Rasm"), size: "extra-large", fields: [{ fieldtype: "HTML", fieldname: "rasm" }] });
	const show = () => {
		const r = rows[i];
		d.set_title(`${__(r.bosqich || "")} (${i + 1}/${rows.length})`);
		d.fields_dict.rasm.$wrapper.html(`
			<div class="ombor-rasm-katta">
				<button class="btn btn-default btn-sm orq" ${i === 0 ? "disabled" : ""}>‹</button>
				<img src="${esc(r.rasm)}" alt="">
				<button class="btn btn-default btn-sm old" ${i === rows.length - 1 ? "disabled" : ""}>›</button>
			</div>
			<div class="text-muted small" style="margin-top: 8px;">
				${r.vaqt ? esc(frappe.datetime.str_to_user(r.vaqt)) + " · " : ""}
				<a href="${esc(r.rasm)}" target="_blank" rel="noopener">${__("Yangi oynada ochish")}</a>
			</div>`);
	};
	d.fields_dict.rasm.$wrapper.on("click", ".orq", () => i > 0 && (i--, show()));
	d.fields_dict.rasm.$wrapper.on("click", ".old", () => i < rows.length - 1 && (i++, show()));
	d.$wrapper.on("keydown", (e) => {
		if (e.key === "ArrowLeft" && i > 0) (i--, show());
		if (e.key === "ArrowRight" && i < rows.length - 1) (i++, show());
	});
	show();
	d.show();
};

// Rasm qo'shilsa / o'chirilsa — galereya yangilanadi.
frappe.ui.form.on("Ombor Rasm", {
	rasm(frm) {
		logistika.ombor_rasm.galereya(frm);
	},
	rasmlar_remove(frm) {
		logistika.ombor_rasm.galereya(frm);
	},
});

frappe.dom.set_style(`
.ombor-rasm-galereya { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
.ombor-rasm-galereya .ombor-rasm { width: 132px; cursor: zoom-in; text-decoration: none; }
.ombor-rasm-galereya img { width: 132px; height: 100px; object-fit: cover; border-radius: 8px; border: 1px solid var(--border-color); display: block; }
.ombor-rasm-galereya span { display: block; font-size: 12px; color: var(--text-muted); margin-top: 3px; text-align: center; }
.ombor-rasm-galereya .ombor-rasm:hover img { border-color: var(--primary); }
.ombor-rasm-katta { display: flex; align-items: center; gap: 8px; }
.ombor-rasm-katta img { flex: 1; min-width: 0; max-height: calc(100vh - 220px); object-fit: contain; border-radius: 8px; background: var(--subtle-fg); }
`);

// Ombor hujjatidagi yuklarning pekin listlari (2026-12-10 KZ ortish, 2026-12-11 tushirish) — yuklar jadvali
// ustida; faqat ombor xarajatini ko'radiganlarga (permlevel 1; prod'da wanhuy), omborchiga emas.
// Bosilsa — qatorlar oynada.
frappe.provide("logistika.ombor_pekin");

logistika.ombor_pekin.panel = function (frm, fieldname) {
	const $yuklar = frm.fields_dict[fieldname] && frm.fields_dict[fieldname].$wrapper;
	if (!$yuklar) return;
	$yuklar.prev(".ortish-pekin").remove();
	if (frm.is_new() || !frappe.perm.has_perm(frm.doctype, 1, "read")) return;
	frappe.call({ method: "logistika.erp_for_logistics.ombor_pekin.pekin_listlar", args: { doctype: frm.doctype, name: frm.doc.name } }).then((r) => {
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
		$box.on("click", ".ortish-pekin-item", (e) => logistika.ombor_pekin.ochish(lists[cint($(e.currentTarget).attr("data-i"))]));
	});
};

logistika.ombor_pekin.ochish = function (p) {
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
};

frappe.dom.set_style(`
.ortish-pekin { border: 1px solid var(--border-color); border-radius: 8px; padding: 8px 12px; margin-bottom: 12px; background: var(--subtle-fg); }
.ortish-pekin-title { font-weight: 600; margin-bottom: 4px; }
.ortish-pekin-item { display: block; padding: 4px 0; cursor: pointer; text-decoration: none; }
.ortish-pekin-item:hover b { text-decoration: underline; }
`);

// Truck Dispatch hujjatlari (2026-12-12): LD va Xitoy Eksport Paketi formasida shu order + KZ furaning haydovchi va
// mashina hujjatlari (bitta fayl; eski hujjatlarda — alohida fayllar) havolasi.
frappe.provide("logistika.td_hujjat");

logistika.td_hujjat.panel = function (frm) {
	if (frm.is_new() || !frm.doc.order || !frm.doc.kz_truck) return;
	frappe
		.call({ method: "logistika.erp_for_logistics.td_hujjat.hujjatlar", args: { doctype: frm.doctype, name: frm.doc.name } })
		.then((r) => {
			const res = r.message || {};
			frm.dashboard.parent.find(".td-hujjatlar").remove();
			if (!res.truck_dispatch) return;
			const esc = logistika.ombor_rasm._esc;
			const td = res.ochish
				? `<a href="/app/truck-dispatch/${encodeURIComponent(res.truck_dispatch)}">${esc(res.truck_dispatch)}</a>`
				: esc(res.truck_dispatch);
			const files = (res.fayllar || []).length
				? res.fayllar.map((f) => `<a href="${esc(f.url)}" target="_blank" rel="noopener">📎 ${esc(f.label)}</a>`).join(" &nbsp; ")
				: `<span class="text-muted">${__("Hujjat hali yuklanmagan")}</span>`;
			$(frm.dashboard.add_section(`<div>${td} · ${files}</div>`, __("KZ fura hujjatlari"), "custom td-hujjatlar"));
			frm.dashboard.show();
		})
		.catch(() => {});
};
