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
				$body.append(logistika.ombor_rasm._galereya(g.rasmlar));
			});
			$(frm.dashboard.add_section("", __("Ombordan ortish rasmlari"), "custom ortish-rasmlar")).append($body);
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
