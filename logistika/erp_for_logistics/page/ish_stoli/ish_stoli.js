// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// "Mening ishim" — har bir foydalanuvchi o'z roli bo'limini ko'radi (bir nechta rol bo'lsa —
// tablar). Bo'limlar serverda tuziladi (logistika.erp_for_logistics.ish_stoli.ish_stoli),
// bu yerda bitta umumiy shablon bilan chiziladi. Uslublar: public/css/boshqaruv.css.

frappe.pages["ish-stoli"].on_page_load = function (wrapper) {
	wrapper.ish = new logistika.ui.IshStoliPage(wrapper);
};

frappe.pages["ish-stoli"].on_page_show = function (wrapper) {
	wrapper.ish && wrapper.ish.load();
};

frappe.provide("logistika.ui");

logistika.ui.IshStoliPage = class IshStoliPage {
	constructor(wrapper) {
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Mening ishim"), single_column: true });
		this.page.set_secondary_action(__("Yangilash"), () => this.load(), "refresh");
		this.$body = $('<div class="bsh"></div>').appendTo(this.page.main);
		this.current = null;
		this.$body.on("click", "[data-route]", (e) => {
			if (e.target.closest("a.bsh-tel")) return; // telefon raqami — qo'ng'iroq, qator ochilmaydi
			e.preventDefault();
			const route = JSON.parse(e.currentTarget.dataset.route);
			// ["new_doc", doctype, qiymatlar] — yangi hujjat tayyor qiymatlar bilan (masalan Kassa to'lovi).
			if (route[0] === "new_doc") open_new(route[1], route[2] || {});
			else frappe.set_route(...route);
		});
		// Ko'rsatkich bosilsa — o'sha ro'yxatga o'tiladi va qisqa yoritiladi (2026-12-08).
		this.$body.on("click", "[data-target]", (e) => {
			e.preventDefault();
			const $list = this.$body.find(`[data-list="${e.currentTarget.dataset.target}"]`);
			if (!$list.length) return;
			$list[0].scrollIntoView({ behavior: "smooth", block: "start" });
			$list.addClass("bsh-flash");
			setTimeout(() => $list.removeClass("bsh-flash"), 1200);
		});
		this.$body.on("click", "[data-section]", (e) => {
			e.preventDefault();
			this.current = e.currentTarget.dataset.section;
			this.render();
		});
	}

	load() {
		this.$body.html(`<div class="bsh-empty">${__("Yuklanmoqda…")}</div>`);
		frappe.call("logistika.erp_for_logistics.ish_stoli.ish_stoli").then((r) => {
			this.sections = r.message.sections || [];
			if (!this.sections.find((s) => s.key === this.current)) {
				// 2026-12-04: birinchi bo'lim — rahbarda "Rahbar" (kun holati), qadam egasida "mening qadamim".
				this.current = (this.sections[0] || {}).key;
			}
			this.render();
		});
	}

	render() {
		if (!this.sections.length) {
			this.$body.html(`<div class="bsh-empty">${__("Sizning rolingiz uchun ish bo'limi yo'q. Administratorga murojaat qiling.")}</div>`);
			return;
		}
		const s = this.sections.find((x) => x.key === this.current) || this.sections[0];
		const tabs =
			this.sections.length > 1
				? `<nav class="bsh-tabs">${this.sections
						.map((x) => `<a href="#" class="${x.key === s.key ? "on" : ""}" data-section="${esc(x.key)}">${esc(x.title)}</a>`)
						.join("")}</nav>`
				: "";
		this.$body.html(`${tabs}
			<div class="bsh-row bsh-head">
				<div><h2>${esc(s.title)}</h2><span class="bsh-sub">${esc(s.subtitle)}</span></div>
				<div class="bsh-actions">${s.actions.map((a) => `<a href="#" class="btn btn-default btn-sm" ${r(a.route)}>${esc(a.label)}</a>`).join("")}</div>
			</div>
			<section class="bsh-kpis auto">${s.kpis
				.map((k) => {
					const link = k.route ? r(k.route) : k.target ? `data-target="${esc(k.target)}"` : "";
					const tag = link ? "a" : "div";
					return `<${tag} ${link ? `href="#" ${link}` : ""} class="bsh-card bsh-kpi ${esc(k.tone)}"><span>${esc(k.label)}</span><b>${esc(k.value)}</b></${tag}>`;
				})
				.join("")}</section>
			${s.lists
				.map(
					(l) => `<section class="bsh-card bsh-table" ${l.key ? `data-list="${esc(l.key)}"` : ""}><h3>${esc(l.title)} <small>(${l.rows.length})</small></h3>
					${l.hint ? `<div class="bsh-hint">${esc(l.hint)}</div>` : ""}
					${
						l.rows.length
							? `<table><thead><tr>${l.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${l.rows
									.map((row) => `<tr class="${esc(row.tone)}" ${r(row.route)}>${row.cells.map((c, i) => cell(l, c, i)).join("")}</tr>`)
									.join("")}</tbody></table>`
							: `<div class="bsh-empty ${l.key ? "bsh-done" : ""}">${l.key ? "✓ " : ""}${esc(l.empty)}</div>`
					}</section>`
				)
				.join("")}`);
	}
};

// Jadval katagi: telefonda (tor ekran) qator kartochka bo'ladi — sarlavha data-label'dan (boshqaruv.css);
// telefon ustuni (l.tel) — bosilsa qo'ng'iroq (2026-12-06, omborchi telefondan ishlaydi).
function cell(l, c, i) {
	const label = `data-label="${esc(l.columns[i])}"`;
	if (i === 0) return `<td ${label}><b>${esc(c)}</b></td>`;
	if ((l.tel || []).includes(i) && c) {
		const number = String(c).replace(/[^0-9+]/g, "");
		return `<td ${label}><a class="bsh-tel" href="tel:${esc(number)}">📞 ${esc(c)}</a></td>`;
	}
	return `<td ${label}>${esc(c)}</td>`;
}

function esc(value) {
	return frappe.utils.escape_html(value === null || value === undefined ? "" : String(value));
}

function r(route) {
	return route ? `data-route='${esc(JSON.stringify(route))}'` : "";
}

// Yangi hujjat tayyor qiymatlar bilan. Qiymatlar forma ochilgach birin-ketin qo'yiladi: Kassa'da
// "tur" / "kontragent turi" o'zgarsa kontragent tozalanadi — shuning uchun tartib bilan (2026-12-04).
async function open_new(doctype, values) {
	await frappe.new_doc(doctype);
	const ready = () => cur_frm && cur_frm.doctype === doctype && cur_frm.is_new();
	for (let i = 0; i < 40 && !ready(); i++) await new Promise((r) => setTimeout(r, 150));
	if (!ready()) return;
	await new Promise((r) => setTimeout(r, 300)); // forma standartlari (kompaniya va h.k.) o'rnatilsin
	for (const [field, value] of Object.entries(values)) {
		await cur_frm.set_value(field, value);
	}
}
