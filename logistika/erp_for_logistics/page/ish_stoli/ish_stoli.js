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
			e.stopPropagation(); // katak ichidagi havola — qatorning o'zi ochilmaydi (2026-12-12)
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
		// Filtrlar va yuklar paneli (2026-12-12).
		this.$body.on("input change", ".bsh-q, .bsh-f", (e) => apply_filters($(e.currentTarget).closest(".bsh-table")));
		this.$body.on("click", "tr.bsh-grp", (e) => {
			if ($(e.target).closest("a, input, button").length) return;
			const $tr = $(e.currentTarget).toggleClass("open");
			$tr.next(".bsh-grp-items").prop("hidden", !$tr.hasClass("open"));
			$tr.find(".bsh-caret").text($tr.hasClass("open") ? "▼" : "▶");
		});
		this.$body.on("change", ".bsh-pick, .bsh-pick-all", (e) => {
			const $sec = $(e.currentTarget).closest(".bsh-cargo");
			if ($(e.currentTarget).hasClass("bsh-pick-all"))
				$sec.find("tr.bsh-grp:not([hidden]) .bsh-pick").prop("checked", e.currentTarget.checked);
			this.update_pick($sec);
		});
		this.$body.on("click", ".bsh-make-plan", (e) => {
			e.preventDefault();
			const pairs = this.picked($(e.currentTarget).closest(".bsh-cargo")).map((g) => [g.od, g.plate]);
			if (!pairs.length) return;
			frappe
				.call({ method: "logistika.erp_for_logistics.kz_reja.create_plan", args: { pairs }, freeze: true })
				.then((r) => r.message && frappe.set_route("Form", "KZ Ortish Rejasi", r.message));
		});
		// Katakdagi harakat tugmalari (2026-12-12: yo'ldagi furalar — GPS yangilash, joylashuvni qo'lda yozish).
		this.$body.on("click", "[data-action]", (e) => {
			e.preventDefault();
			e.stopPropagation();
			const run = this.actions[e.currentTarget.dataset.action];
			if (run) run(JSON.parse(e.currentTarget.dataset.args || "{}"));
		});
		// 2026-12-16: bitta KZ fura — bitta qator; tugma furadagi har mijozning transiti uchun (kz_transit_names).
		const each = (args, call) =>
			(args.kz_transit_names || [args.kz_transit_name]).reduce(
				(prev, kz_transit_name) => prev.then((results) => call(kz_transit_name).then((r) => results.concat([r]))),
				Promise.resolve([])
			);
		this.actions = {
			gps: (args) =>
				each(args, (kz_transit_name) =>
					frappe.call({
						method: "logistika.erp_for_logistics.kz_gps_tracking.refresh_gps_for_kz_transit",
						args: { kz_transit_name },
						freeze: true,
						freeze_message: __("GPS so'ralmoqda…"),
					})
				)
					.then((results) => results.find((r) => r && r.message) || results[0] || {})
					.then((r) => {
						frappe.show_alert(
							r.message
								? { message: __("GPS joylashuvi yangilandi"), indicator: "green" }
								: { message: __("GPS offline — joylashuv olinmadi. Haydovchidan bilib qo'lda yozing."), indicator: "orange" },
							8
						);
						this.load();
					}),
			joy: (args) =>
				frappe.prompt(
					[
						{ fieldname: "joylashuv", fieldtype: "Data", label: __("Joylashuv"), reqd: 1 },
						{ fieldname: "send", fieldtype: "Check", label: __("Mijozga yuborish") },
					],
					(v) =>
						each(args, (kz_transit_name) =>
							frappe.call({ method: "logistika.erp_for_logistics.kz_gps_tracking.write_location", args: { kz_transit_name, ...v }, freeze: true })
						).then(() => {
								frappe.show_alert({ message: __("Joylashuv yozildi"), indicator: "green" });
								this.load();
							}),
					__("Joylashuvni yozish"),
					__("Saqlash")
				),
		};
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
			${lists_html(s.lists)}`);
		this.cargo = {};
		s.lists.filter((l) => l.kind === "cargo").forEach((l) => l.groups.forEach((g) => (this.cargo[`${g.od}||${g.plate}`] = g)));
	}

	picked($sec) {
		return $sec.find(".bsh-pick:checked").map((_i, el) => this.cargo[$(el).closest("tr").attr("data-key")]).get().filter(Boolean);
	}

	update_pick($sec) {
		const picked = this.picked($sec);
		const t = picked.reduce((a, g) => a + flt(g.tonna), 0);
		const k = picked.reduce((a, g) => a + flt(g.kub), 0);
		$sec.find(".bsh-picked").html(picked.length ? __("Tanlandi: {0} ta · {1} t · {2} m³", [picked.length, fmt(t), fmt(k)]) : __("Rejaga qo'shish uchun yuklarni belgilang"));
		$sec.find(".bsh-make-plan").prop("disabled", !picked.length);
	}
};

// Ro'yxatlar: "half" ro'yxatlar keng ekranda yonma-yon (2026-12-12: eksport hujjatlari va LD).
function lists_html(lists) {
	let out = "";
	for (let i = 0; i < lists.length; i++) {
		const l = lists[i];
		if (l.half && lists[i + 1] && lists[i + 1].half) {
			out += `<div class="bsh-pair">${list_html(l)}${list_html(lists[i + 1])}</div>`;
			i++;
		} else out += list_html(l);
	}
	return out;
}

function list_html(l) {
	if (l.kind === "cargo") return cargo_html(l);
	const filters = l.filters || [];
	const head = `<h3>${esc(l.title)} <small class="bsh-count">(${l.rows.length})</small></h3>${l.hint ? `<div class="bsh-hint">${esc(l.hint)}</div>` : ""}`;
	const body = l.rows.length
		? `${filters.length ? filters_html(filters.map((i) => l.columns[i]), l.rows.map((row) => filters.map((i) => ctext(row.cells[i])))) : ""}
			<table><thead><tr>${l.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${l.rows
				.map(
					(row) =>
						`<tr class="${esc(row.tone)}" ${r(row.route)} ${filter_attrs(row.cells.map(ctext), filters.map((i) => ctext(row.cells[i])))}>${row.cells
							.map((c, i) => cell(l, c, i))
							.join("")}</tr>`
				)
				.join("")}</tbody></table>`
		: `<div class="bsh-empty ${l.key ? "bsh-done" : ""}">${l.key ? "✓ " : ""}${esc(l.empty)}</div>`;
	return `<section class="bsh-card bsh-table" ${l.key ? `data-list="${esc(l.key)}"` : ""}>${head}${body}</section>`;
}

// Filtr paneli: qidiruv + har filtr ustuni uchun tanlov (qiymatlari ro'yxatdan).
function filters_html(labels, values) {
	const selects = labels
		.map((label, i) => {
			const options = [...new Set(values.map((v) => v[i]).filter(Boolean))].sort();
			return `<select class="form-control input-xs bsh-f" data-i="${i}" aria-label="${esc(label)}"><option value="">${esc(label)}: ${__("hammasi")}</option>${options
				.map((o) => `<option value="${esc(o)}">${esc(o)}</option>`)
				.join("")}</select>`;
		})
		.join("");
	return `<div class="bsh-filters"><input type="search" class="form-control input-xs bsh-q" placeholder="${__("Qidirish")}" aria-label="${__("Qidirish")}">${selects}</div>`;
}

function filter_attrs(texts, values) {
	return `data-search="${esc(texts.join(" ").toLowerCase())}" data-fv="${esc(JSON.stringify(values))}"`;
}

function apply_filters($sec) {
	const q = ($sec.find(".bsh-q").val() || "").toLowerCase().trim();
	const sel = $sec.find(".bsh-f").map((_i, el) => el.value).get();
	let shown = 0;
	$sec.find("tbody tr[data-fv]").each((_i, tr) => {
		const fv = JSON.parse(tr.dataset.fv || "[]");
		const ok = (!q || tr.dataset.search.includes(q)) && sel.every((v, i) => !v || fv[i] === v);
		tr.hidden = !ok;
		if (ok) shown++;
		const $items = $(tr).next(".bsh-grp-items");
		if ($items.length) $items.prop("hidden", !ok || !$(tr).hasClass("open"));
	});
	$sec.find(".bsh-count").first().text(`(${shown})`);
}

// Ombordagi va yo'ldagi yuklar (2026-12-12) — KZ ortish rejasi "Yuk qo'shish" oynasidagidek; qator ochilsa
// ichidagi mahsulotlar va pekin list; Order Detail, omborga tushirish (WH) va mavjud rejalar havolasi.
function cargo_html(l) {
	const j = l.jami;
	const total = (place, icon, label) =>
		`<span class="bsh-cargo-tot">${icon} <b>${esc(label)}</b>: ${__("{0} fura", [j[place].soni])} · ${fmt(j[place].joy, 0)} ${__("joy")} · ${fmt(j[place].tonna)} t · ${fmt(j[place].kub)} m³</span>`;
	const place_label = (g) => (g.manba === "ombor" ? __("Omborda") : __("Yo'lda"));
	const place = (g) =>
		g.manba === "ombor"
			? `<span class="bsh-pill orange">🏬 ${__("Omborda")}</span>`
			: `<span class="bsh-pill">🚚 ${__("Yo'lda")}</span>${g.kelish ? `<small>${__("kelishi")}: ${date(g.kelish)}</small>` : ""}`;
	const when = (g) => {
		if (!g.sana) return "";
		const late = frappe.datetime.get_diff(g.sana, frappe.datetime.get_today()) < 0;
		return `<small class="${late ? "bsh-red" : ""}">📅 ${date(g.sana)}</small>`;
	};
	const link = (route, text) => `<a href="#" ${r(route)}>${esc(text)}</a>`;
	const docs = (g) =>
		[link(["Form", "Order Detail", g.od], g.od), g.wh ? link(["Form", "Warehouse Intake", g.wh], `WH ${g.wh}`) : ""].filter(Boolean).join("<br>");
	const items = (g) => `<table class="bsh-items"><thead><tr><th>${__("Mahsulot")}</th><th class="num">${__("Joy")}</th><th class="num">${__("Tonna")}</th><th class="num">${__("Kub")}</th><th>${__("Pekin list")}</th></tr></thead><tbody>${g.items
		.map(
			(i) => `<tr><td>${esc(i.nomi)}</td><td class="num">${fmt(i.joy, 0)}</td><td class="num">${fmt(i.tonna)}</td><td class="num">${fmt(i.kub)}</td>
				<td>${i.pekin ? link(["Form", "Ichki Deklaratsiya", i.pekin], i.pekin) : "—"}</td></tr>`
		)
		.join("")}</tbody></table>`;
	const can_plan = frappe.model.can_create("KZ Ortish Rejasi");
	const rows = l.groups
		.map((g) => {
			const fv = [place_label(g), g.ombor || "", g.kliyent || ""];
			const texts = [g.plate, g.kliyent, g.order, g.od, g.ombor, g.manzil, g.wh, ...g.rejalar, ...g.items.map((i) => i.nomi)];
			return `<tr class="bsh-grp" data-key="${esc(`${g.od}||${g.plate}`)}" ${filter_attrs(texts.map((t) => t || ""), fv)}>
				${can_plan ? `<td><input type="checkbox" class="bsh-pick" aria-label="${esc(g.plate)}"></td>` : ""}
				<td><span class="bsh-caret">▶</span> <b>${esc(g.plate)}</b></td>
				<td>${esc(g.kliyent || "")}<small>${esc(g.order)}</small></td>
				<td>${place(g)}</td>
				<td>${g.ombor ? esc(g.ombor) : "—"}</td>
				<td>${g.manzil ? esc(g.manzil) : "—"}${when(g)}</td>
				<td class="num">${fmt(g.joy, 0)}</td><td class="num">${fmt(g.tonna)}</td><td class="num">${fmt(g.kub)}</td>
				<td>${g.rejalar.length ? g.rejalar.map((n) => link(["Form", "KZ Ortish Rejasi", n], n)).join("<br>") : "—"}</td>
				<td>${docs(g)}</td>
			</tr>
			<tr class="bsh-grp-items" hidden>${can_plan ? "<td></td>" : ""}<td colspan="10">${items(g)}</td></tr>`;
		})
		.join("");
	const filters = filters_html([__("Qayerda"), __("Ombor"), __("Mijoz")], l.groups.map((g) => [place_label(g), g.ombor || "", g.kliyent || ""]));
	return `<section class="bsh-card bsh-table bsh-cargo" data-list="${esc(l.key)}">
		<h3>${esc(l.title)} <small class="bsh-count">(${l.groups.length})</small></h3>
		<div class="bsh-hint">${esc(l.hint)}</div>
		<div class="bsh-cargo-tots">${total("ombor", "🏬", __("Omborda"))}${total("yolda", "🚚", __("Yo'lda"))}</div>
		${
			l.groups.length
				? `${filters}
			${can_plan ? `<div class="bsh-cargo-bar"><span class="bsh-picked">${__("Rejaga qo'shish uchun yuklarni belgilang")}</span><button class="btn btn-primary btn-xs bsh-make-plan" disabled>📋 ${__("Reja tuzish")}</button></div>` : ""}
			<table><thead><tr>${can_plan ? `<th><input type="checkbox" class="bsh-pick-all" aria-label="${__("Hammasini belgilash")}"></th>` : ""}
				<th>${__("Xitoy fura")}</th><th>${__("Mijoz")}</th><th>${__("Qayerda")}</th><th>${__("Ombor")}</th><th>${__("Qayerga va qachon")}</th>
				<th class="num">${__("Joy")}</th><th class="num">${__("Tonna")}</th><th class="num">${__("Kub")}</th><th>${__("Reja")}</th><th>${__("Hujjatlar")}</th>
			</tr></thead><tbody>${rows}</tbody></table>`
				: `<div class="bsh-empty bsh-done">✓ ${__("Ortiladigan yuk yo'q")}</div>`
		}</section>`;
}

function ctext(c) {
	if (c === null || c === undefined) return "";
	if (Array.isArray(c)) return c.map(ctext).join(", ");
	if (typeof c === "object") return String(c.t || "");
	return String(c);
}

function fmt(v, decimals = 2) {
	return esc(format_number(v || 0, null, decimals));
}

function date(v) {
	return v ? esc(frappe.datetime.str_to_user(String(v).slice(0, 10))) : "";
}

// Jadval katagi: telefonda (tor ekran) qator kartochka bo'ladi — sarlavha data-label'dan (boshqaruv.css);
// telefon ustuni (l.tel) — bosilsa qo'ng'iroq (2026-12-06, omborchi telefondan ishlaydi).
function cell(l, c, i) {
	const label = `data-label="${esc(l.columns[i])}"`;
	// Katak ichida havola (2026-12-12): {t, route} yoki ularning ro'yxati.
	if (c && typeof c === "object") {
		const links = (Array.isArray(c) ? c : [c]).filter((x) => x && x.t);
		const one = (x) =>
			x.action
				? `<button class="btn btn-xs btn-default bsh-act" data-action="${esc(x.action)}" data-args='${esc(JSON.stringify(x.args || {}))}'>${esc(x.t)}</button>`
				: x.route
				? `<a href="#" ${r(x.route)}>${esc(x.t)}</a>`
				: esc(x.t);
		const sep = links.some((x) => x.action) ? " " : "<br>";
		return `<td ${label}>${links.map(one).join(sep)}</td>`;
	}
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
