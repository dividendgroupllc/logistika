// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Omborchi — telefon uchun (2026-11-29): yuk tushirish (Xitoy fura) va KZ furaga ortish
// qadam-baqadam: tarozi vazni, har bosqich rasmlari, fakt sonlar, tasdiqlash. Har qadam
// darhol qoralama hujjatga yoziladi (logistika.erp_for_logistics.omborchi).

const OMB = "logistika.erp_for_logistics.omborchi";
const OMB_WI = "Warehouse Intake";
const OMB_KZL = "KZ Truck Loading";

// 2026-12-13: tushirish / ortishda ko'p rasm — "Yuk rasmi", bir yo'la 30 tagacha (galereyadan ham), majburiy emas.
const OMB_YUK = "Yuk rasmi";
const OMB_YUK_MAX = 30;
const OMB_GALLERY_MAX_AGE = 24 * 60 * 60 * 1000; // bugungi ish — 24 soat ichida olingan rasm

// hujjat → qadamlar: {title, weight?: maydon, photo?: bosqich (yoki bosqichlar ro'yxati), gallery?: bosqich, rows?: true, confirm?: true}
const OMB_STEPS = {
	// Xitoy fura: kirishda (yuk bilan) tarozi → tushirish → chiqishda (bo'sh) tarozi; farqi — yuk.
	[OMB_WI]: [
		{ title: __("Kirish: tarozi va rasm"), weight: "kirish_vazni", weight_label: __("Kirish vazni (t)"), photo: "Kirish" },
		// 2026-12-12: tushirishda — shu fura yuki nechta paddonda turibdi.
		{ title: __("Tushirish: fakt sonlar va rasmlar"), rows: true, photo: "Tushirilgan", gallery: OMB_YUK, count: "paddon_soni", count_label: __("Paddon soni") },
		{ title: __("Chiqish: tarozi va rasm"), weight: "chiqish_vazni", weight_label: __("Chiqish vazni (t)"), photo: "Chiqish tarozi", net: true },
		{ title: __("Tasdiqlash"), confirm: true },
	],
	[OMB_KZL]: [
		// 2026-12-12: kirishda 2 ta rasm — 1 ta old (车头), 1 ta orqa (车尾).
		// 2026-12-14: haydovchi hujjatlari (pasport, skat) rasmi — Truck Dispatch'ga (10 tagacha).
		{ title: __("Bo'sh fura: tarozi va rasm"), weight: "bosh_vazn", weight_label: __("Bo'sh fura vazni (t)"), photo: ["Fura oldi", "Fura orqasi"], td_docs: true },
		{ title: __("Ortish jarayoni"), photo: "Ortish", gallery: OMB_YUK, rows: true },
		{ title: __("Chiqish: tarozi va rasm"), weight: "chiqish_vazn", weight_label: __("Chiqish vazni (t)"), photo: "Chiqish tarozi", net: true,
			text: "gps_device_id", text_label: __("Traccar ID (haydovchi telefonidagi)") },
		{ title: __("Tasdiqlash"), confirm: true },
	],
};

frappe.pages["omborchi-telefon"].on_page_load = function (wrapper) {
	wrapper.omb = new logistika.ui.OmborchiPage(wrapper);
};

// /app/omborchi-telefon/<doctype>/<name> — shu hujjat (formadagi "📱 Telefon rejimi"dan); aks holda bosh ekran.
frappe.pages["omborchi-telefon"].on_page_show = function (wrapper) {
	if (!wrapper.omb) return;
	const [, doctype, name] = frappe.get_route();
	if (doctype && name && OMB_STEPS[doctype]) {
		if (!wrapper.omb.doc || wrapper.omb.doc.name !== name) wrapper.omb.open(doctype, name);
	} else {
		wrapper.omb.home();
	}
};

frappe.provide("logistika.ui");

logistika.ui.OmborchiPage = class OmborchiPage {
	constructor(wrapper) {
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Ombor"), single_column: true });
		this.$body = $('<div class="omb"></div>').appendTo(this.page.main);
		this.doc = null;
		this.step = 0;
		this.bind();
	}

	call(method, args) {
		return frappe.call({ method: `${OMB}.${method}`, args, freeze: true }).then((r) => r.message);
	}

	bind() {
		const on = (sel, fn) => this.$body.on("click", sel, (e) => (e.preventDefault(), fn($(e.currentTarget), e)));
		on("[data-home]", () => this.home());
		on("[data-refresh]", () => this.home());
		// "Omborchi" oynasi (kompyuter uchun) — /app/omborchi workspace'i; tanlov eslab qolinadi.
		on("[data-desktop]", () => (logistika.omborchi.set_mode("kompyuter"), frappe.set_route("omborchi")));
		this.$body.on("change", ".omb-ombor", (e) => (localStorage.setItem("omb_ombor", e.target.value || ""), this.home()));
		// Ro'yxatlar (tekshirish uchun) — tanlangan ombor bilan.
		on("[data-list]", ($b) => {
			const ombor = this.$body.find(".omb-ombor").val() || (localStorage.getItem("omb_ombor") || "");
			frappe.route_options = ombor ? { ombor } : null;
			frappe.set_route("List", $b.attr("data-list"));
		});
		on("[data-new]", ($b) => {
			const kind = $b.data("new");
			if (kind === "intake") this.pick_truck();
			else if (kind === "factory") this.pick_factory();
			else this.pick_kz();
		});
		on("[data-factory]", ($b) => this.factory_truck(String($b.data("factory"))));
		on("[data-open]", ($b) => this.open($b.data("doctype"), $b.data("open")));
		on("[data-fura]", ($b) => this.call("start_intake", { fura: String($b.data("fura")) }).then((n) => this.open(OMB_WI, n)));
		on("[data-kz]", ($b) => this.call("start_loading", { kz_truck: String($b.data("kz")) }).then((n) => this.open(OMB_KZL, n)));
		on("[data-step]", ($b) => this.go(+$b.data("step")));
		on("[data-next]", () => this.save_step().then(() => this.go(this.step + 1)));
		on("[data-prev]", () => this.save_step().then(() => this.go(this.step - 1)));
		on("[data-all]", () => (this.$body.find(".omb-qty").each((_, el) => (el.value = el.dataset.fill || el.dataset.max)), this.update_tonnage()));
		on("[data-submit]", () => this.submit());
		this.$body.on("input", ".omb-qty", () => this.update_tonnage());
		on("[data-shot]", ($b) => {
			this.shot = $b.attr("data-shot") || null; // qaysi bosqich rasmi (bir qadamda bir nechta bo'lsa)
			this.$body.find(".omb-camera").trigger("click");
		});
		this.$body.on("change", ".omb-camera", (e) => this.upload(e.target.files));
		on("[data-gallery]", () => this.$body.find(".omb-gallery").trigger("click"));
		this.$body.on("change", ".omb-gallery", (e) => this.upload_many(e.target.files));
		on("[data-td-gallery]", () => this.$body.find(".omb-td-gallery").trigger("click"));
		this.$body.on("change", ".omb-td-gallery", (e) => this.upload_td(e.target.files));
	}

	// ---------- bosh ekran ----------
	home() {
		this.doc = null;
		if (frappe.get_route().length > 1) return frappe.set_route("omborchi-telefon"); // on_page_show qayta chaqiradi
		this.call("home").then((data) => {
			// 2026-12-14: telefon bosh sahifasi — kelayotgan furalar, KZ ortish, bugun qilinganlar.
			const card = (attrs, title, sub, badge) =>
				`<button class="omb-card" ${attrs}><b>${title}${badge ? ` <span class="omb-badge">${badge}</span>` : ""}</b>${sub ? `<small>${sub}</small>` : ""}</button>`;
			const date = (d) => (d ? esc(frappe.datetime.str_to_user(d)) : "");
			// Ombor filtri (2026-12-14): fura / KZ fura qaysi omborga kiradi — tanlov telefonda eslab qolinadi.
			const omborlar = data.omborlar || [];
			let ombor = localStorage.getItem("omb_ombor") || "";
			if (ombor && !omborlar.includes(ombor)) ombor = "";
			if (!ombor && omborlar.length === 1) ombor = omborlar[0];
			const mine = (r) => !ombor || (r.omborlar || []).includes(ombor);
			const arriving_rows = (data.arriving || []).filter(mine);
			const kz_rows = (data.kz || []).filter(mine);
			const arriving = arriving_rows
				.map((r) => card(`data-fura="${esc(r.fura)}"`, `🚚 ${esc(r.fura)}`,
					[esc(r.kliyent), date(r.sana), ombor ? "" : esc((r.omborlar || []).join(", "))].filter(Boolean).join(" · "), r.draft ? __("davom ettirish") : ""))
				.join("");
			const kz = kz_rows
				.map((t) => card(`data-kz="${esc(t.kz_truck)}"`, `🚛 ${esc(t.kz_truck)}`,
					[esc(t.client || t.order || ""), ombor ? "" : esc((t.omborlar || []).join(", "))].filter(Boolean).join(" · ")))
				.join("");
			const filter = omborlar.length > 1
				? `<select class="form-control omb-ombor"><option value="">${__("Barcha omborlar")}</option>${omborlar
					.map((o) => `<option value="${esc(o)}" ${o === ombor ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
				: "";
			const lists = `
				<button class="btn btn-default omb-list" data-list="Warehouse Intake">📋 ${__("Warehouse Intake")}</button>
				<button class="btn btn-default omb-list" data-list="KZ Truck Loading">📋 ${__("KZ Truck Loading")}</button>
				<button class="btn btn-default omb-list" data-list="Egasiz Yuk">📋 ${__("Egasiz Yuk")}</button>`;
			const drafts = (data.drafts || [])
				.map((d) => card(`data-doctype="${esc(d.doctype)}" data-open="${esc(d.name)}"`, `${d.doctype === OMB_WI ? "📥" : "🚛"} ${esc(d.title || d.name)}`, `${esc(d.name)} · ${date(d.sana)}`))
				.join("");
			const today = data.today || {};
			this.$body.html(`
				<div class="omb-top">
					<div><b>${__("Salom, {0}", [esc(data.user || "")])}</b><small>${esc(moment().format("dddd, DD.MM.YYYY"))}</small></div>
					<button class="btn btn-default btn-sm" data-refresh title="${__("Yangilash")}">🔄</button>
				</div>
				${filter}
				<h4 class="omb-h">📥 ${__("Kelayotgan furalar")} (${arriving_rows.length})</h4>
				${arriving || `<div class="omb-empty">${__("Yo'ldagi fura yo'q")}</div>`}
				<h4 class="omb-h">🚛 ${__("KZ furaga ortish")} (${kz_rows.length})</h4>
				${kz || `<div class="omb-empty">${__("Ortishga tayyor KZ fura yo'q")}</div>`}
				${drafts ? `<h4 class="omb-h">${__("Davom etayotganlar")}</h4>${drafts}` : ""}
				<div class="omb-today">${__("Bugun: tushirildi {0} · ortildi {1}", [cint(today.intake), cint(today.loading)])}</div>
				<button class="omb-btn omb-btn-sm" data-new="factory">🏭 ${__("Zavod olib kelgan yuk")}<small>${__("Order Detail'siz")}</small></button>
				<div class="omb-lists">${lists}</div>
				<button class="omb-link" data-desktop>🖥 ${__("Kompyuter oynasi")}</button>`);
		});
	}

	pick_truck() {
		this.call("home").then((data) => {
			const trucks = data.trucks || [];
			this.$body.html(`
				${this.back()}<h4 class="omb-h">${__("Qaysi fura keldi?")}</h4>
				${trucks.length ? trucks.map((t) => `<button class="omb-card" data-fura="${esc(t)}"><b>🚚 ${esc(t)}</b></button>`).join("") : `<div class="omb-empty">${__("Yo'ldagi fura yo'q")}</div>`}`);
		});
	}

	// Zavod omborgacha o'zi yetkazadi (2026-12-09): Order → fura raqami → qabul (rasmlar bilan).
	pick_factory() {
		this.call("factory_orders").then((rows) => {
			this.$body.html(`
				${this.back()}<h4 class="omb-h">${__("Qaysi Order yuki keldi?")}</h4>
				${(rows || []).length
					? rows.map((r) => `<button class="omb-card" data-factory="${esc(r.order)}"><b>🏭 ${esc(r.kliyent || r.order)}</b><small>${esc(r.order)}${r.mahsulot ? " · " + esc(r.mahsulot) : ""}</small></button>`).join("")
					: `<div class="omb-empty">${__("\"Zavod omborgacha o'zi yetkazadi\" belgili Order yo'q")}</div>`}`);
		});
	}

	factory_truck(order) {
		this.call("omborlar").then((omborlar) => {
			const d = new frappe.ui.Dialog({
				title: __("Fura raqami"),
				fields: [
					{ fieldname: "fura", fieldtype: "Data", label: __("Qaysi fura keldi (raqami)"), reqd: 1 },
					{ fieldname: "ombor", fieldtype: "Select", label: __("Ombor"), options: omborlar || [], default: (omborlar || [])[0] },
				],
				primary_action_label: __("Qabul qilish"),
				primary_action: (v) => {
					d.hide();
					this.call("start_factory_intake", { order, fura: v.fura, ombor: v.ombor }).then((n) => this.open(OMB_WI, n));
				},
			});
			d.show();
		});
	}

	pick_kz() {
		this.call("kz_options").then((rows) => {
			this.$body.html(`
				${this.back()}<h4 class="omb-h">${__("Qaysi KZ fura?")}</h4>
				${(rows || []).length
					? rows.map((r) => `<button class="omb-card" data-order="${esc(r.order)}" data-kz="${esc(r.kz_truck)}"><b>🚛 ${esc(r.kz_truck)}</b><small>${esc(r.order)} · ${esc(r.client || "")}</small></button>`).join("")
					: `<div class="omb-empty">${__("Ortishga tayyor KZ fura yo'q (Truck Dispatch'da qo'yilmagan yoki omborda yuk yo'q)")}</div>`}`);
		});
	}

	back() {
		return `<button class="omb-link" data-home>← ${__("Bosh sahifa")}</button>`;
	}

	// ---------- hujjat qadamlari ----------
	open(doctype, name) {
		this.call("get_doc", { doctype, name }).then((doc) => {
			this.doc = doc;
			this.go(this.first_open_step());
		});
	}

	first_open_step() {
		const steps = OMB_STEPS[this.doc.doctype];
		const i = steps.findIndex((s) => (s.weight && !this.doc[s.weight]) || omb_bosqichlar(s).some((b) => !this.photos(b).length));
		return i < 0 ? steps.length - 1 : i;
	}

	photos(bosqich) {
		return (this.doc.rasmlar || []).filter((r) => r.bosqich === bosqich);
	}

	go(i) {
		const steps = OMB_STEPS[this.doc.doctype];
		this.step = Math.max(0, Math.min(i, steps.length - 1));
		const s = steps[this.step];
		const d = this.doc;
		const title = d.doctype === OMB_WI ? `📥 ${esc(d.fura)}` : `🚛 ${esc(d.kz_truck)} · ${esc(d.orderlar || d.order || "")}`;
		const dots = steps.map((x, j) => `<button class="omb-dot ${j === this.step ? "on" : ""}" data-step="${j}" aria-label="${esc(x.title)}">${j + 1}</button>`).join("");
		this.$body.html(`
			${this.back()}
			<div class="omb-title">${title}<small>${esc(d.name)} · ${esc(d.ombor || "")}</small></div>
			<div class="omb-dots">${dots}</div>
			<h4 class="omb-h">${this.step + 1}. ${esc(s.title)}</h4>
			${s.weight ? this.weight_html(s) : ""}
			${s.text ? this.text_html(s) : ""}
			${s.count ? this.count_html(s) : ""}
			${s.net ? this.net_html() : ""}
			${omb_bosqichlar(s).map((b) => this.photo_html(b, omb_bosqichlar(s).length > 1)).join("")}
			${s.gallery ? this.gallery_html(s.gallery) : ""}
			${s.td_docs ? this.td_html() : ""}
			${s.rows ? this.rows_html() : ""}
			${s.confirm ? this.confirm_html() : ""}
			<div class="omb-nav">
				${this.step > 0 ? `<button class="btn btn-default btn-lg" data-prev>← ${__("Orqaga")}</button>` : "<span></span>"}
				${s.confirm ? "" : `<button class="btn btn-primary btn-lg" data-next>${__("Keyingi")} →</button>`}
			</div>
			<input type="file" class="omb-camera" accept="image/*" capture="environment" hidden>
			<input type="file" class="omb-gallery" accept="image/*" multiple hidden>
			<input type="file" class="omb-td-gallery" accept="image/*" multiple hidden>`);
	}

	weight_html(s) {
		return `<label class="omb-label">${esc(s.weight_label)}
			<input class="form-control omb-weight" type="number" inputmode="decimal" step="0.001" min="0" data-field="${s.weight}" value="${this.doc[s.weight] || ""}" placeholder="0.000">
		</label>`;
	}

	count_html(s) {
		return `<label class="omb-label">${esc(s.count_label)}
			<input class="form-control omb-weight" type="number" inputmode="numeric" step="1" min="0" data-field="${s.count}" value="${this.doc[s.count] || ""}" placeholder="0">
		</label>`;
	}

	text_html(s) {
		return `<label class="omb-label">${esc(s.text_label)}
			<input class="form-control omb-weight" type="text" autocomplete="off" data-field="${s.text}" value="${esc(this.doc[s.text] || "")}">
		</label>`;
	}

	// Har qatorda ortilgan tonna va jami — fakt kiritilishi bilan (2026-12-01).
	update_tonnage() {
		let total = 0;
		this.$body.find(".omb-qty").each((_, el) => {
			const t = flt(el.value) * flt(el.dataset.unit);
			total += t;
			this.$body.find(`.omb-t[data-row="${el.dataset.row}"]`).text(`${format_number(t, null, 3)} t`);
		});
		this.$body.find(".omb-total b").text(`${format_number(total, null, 3)} t`);
	}

	net_html() {
		const d = this.doc;
		if (!d.tarozi_yuk_vazni) return "";
		const diff = Math.round(d.tarozi_farq || 0);
		return `<div class="omb-net ${Math.abs(diff) > 10 ? "bad" : ""}">${__("Tarozi bo'yicha yuk")}: <b>${format_number(d.tarozi_yuk_vazni, null, 3)} t</b>
			${d.hisob_tonna ? `<small>${__("Hisobda")}: ${format_number(d.hisob_tonna, null, 3)} t · ${__("farq")} ${diff > 0 ? "+" : ""}${diff}%${
				d.tarozi_farq_tonna ? ` (${d.tarozi_farq_tonna > 0 ? "+" : ""}${format_number(d.tarozi_farq_tonna, null, 3)} t)` : ""
			}</small>` : ""}</div>`;
	}

	td_html() {
		const d = this.doc;
		const label = `<div class="omb-label">${esc(__("Haydovchi hujjatlari (pasport, skat)"))}`;
		if (!d.td) return `${label}</div><div class="text-muted small">${esc(__("Bu KZ fura uchun Truck Dispatch topilmadi"))}</div>`;
		const list = d.td_rasmlar || [];
		return `${label} (${list.length}/${d.td_max})</div><div class="omb-photos">
			${list.map((u) => `<a href="${esc(u)}" target="_blank"><img src="${esc(u)}" alt="${esc(__("Hujjat"))}" loading="lazy"></a>`).join("")}
			${list.length < d.td_max ? `<button class="omb-shot" data-td-gallery>🪪<small>${__("Hujjat rasmini yuklash")}</small></button>` : ""}
		</div>`;
	}

	gallery_html(bosqich) {
		const list = this.photos(bosqich);
		return `<div class="omb-label">${esc(__("Yuk rasmlari"))} (${list.length}/${OMB_YUK_MAX})</div><div class="omb-photos">
			${list.map((p) => `<a href="${esc(p.rasm)}" target="_blank"><img src="${esc(p.rasm)}" alt="${esc(bosqich)}" loading="lazy"></a>`).join("")}
			${list.length < OMB_YUK_MAX ? `<button class="omb-shot" data-gallery>🖼️<small>${__("Rasmlarni tanlash")}</small></button>` : ""}
		</div>`;
	}

	photo_html(bosqich, titled) {
		const list = this.photos(bosqich);
		return `${titled ? `<div class="omb-label">${esc(__(bosqich))}</div>` : ""}<div class="omb-photos">
			${list.map((p) => `<a href="${esc(p.rasm)}" target="_blank"><img src="${esc(p.rasm)}" alt="${esc(bosqich)}" loading="lazy"></a>`).join("")}
			<button class="omb-shot" data-shot="${esc(bosqich)}">📷<small>${__("Rasm olish")}</small></button>
		</div><div class="omb-hint">${__("{0} ta rasm", [list.length])}</div>`;
	}

	rows_html() {
		const rows = this.doc.rows || [];
		if (!rows.length) return `<div class="omb-empty">${__("Yuk qatorlari yo'q")}</div>`;
		const all = this.doc.doctype === OMB_KZL ? `<button class="btn btn-default btn-sm omb-all" data-all>✅ ${__("Hammasini ortish")}</button>` : "";
		return `${all}<div class="omb-rows">${rows
			.map(
				(r) => `<label class="omb-row"><span>${esc(r.part_name)}<small>${esc(r.order)}${r.china_truck ? " · " + esc(r.china_truck) : ""} · ${
					r.reja ? `<b>${__("ortish rejasi")}: ${format_number(r.reja, null, 2)} ${__("joy")}</b> · ${__("omborda")}: ${format_number(r.quantity, null, 2)} ${__("joy")}` : `${__("reja")}: ${format_number(r.quantity, null, 2)} ${__("joy")}`
				}</small></span>
				<span class="omb-cell"><input class="form-control omb-qty" type="number" inputmode="decimal" min="0" step="any" data-row="${esc(r.name)}" data-unit="${r.birlik_tonna || 0}" data-max="${r.quantity}" data-fill="${r.reja ? Math.min(r.reja, r.quantity) : ""}" value="${r.fakt}">
				${r.birlik_tonna ? `<small class="omb-t" data-row="${esc(r.name)}">${format_number(flt(r.fakt) * r.birlik_tonna, null, 3)} t</small>` : ""}</span></label>`
			)
			.join("")}</div>
			${this.doc.doctype === OMB_KZL ? `<div class="omb-total">${__("Ortilgan jami")}: <b>${format_number(rows.reduce((t, r) => t + flt(r.fakt) * flt(r.birlik_tonna), 0), null, 3)} t</b></div>` : ""}`;
	}

	confirm_html() {
		const d = this.doc;
		const counts = OMB_STEPS[d.doctype].flatMap(omb_bosqichlar).map((b) => `${esc(__(b))}: ${this.photos(b).length}`);
		const weights = OMB_STEPS[d.doctype].filter((s) => s.weight).map((s) => `${esc(s.weight_label)}: ${d[s.weight] || "—"}`);
		return `<div class="omb-summary">${weights.concat(counts).map((x) => `<div>${x}</div>`).join("")}${this.net_html()}</div>
			<button class="btn btn-success btn-lg omb-submit" data-submit>✔ ${__("Tasdiqlash")}</button>`;
	}

	save_step() {
		const fields = {};
		this.$body.find(".omb-weight").each((_, el) => (fields[el.dataset.field] = el.value));
		const rows = {};
		this.$body.find(".omb-qty").each((_, el) => (rows[el.dataset.row] = el.value));
		if (!Object.keys(fields).length && !Object.keys(rows).length) return Promise.resolve();
		return this.call("save_values", { doctype: this.doc.doctype, name: this.doc.name, values: JSON.stringify({ fields, rows }) }).then((doc) => (this.doc = doc));
	}

	submit() {
		frappe.confirm(__("Hujjatni tasdiqlaysizmi? Keyin o'zgartirib bo'lmaydi."), () =>
			this.call("submit", { doctype: this.doc.doctype, name: this.doc.name }).then(() => {
				frappe.show_alert({ message: __("Tasdiqlandi"), indicator: "green" });
				this.home();
			})
		);
	}

	// ---------- rasm ----------
	upload(files) {
		const own = omb_bosqichlar(OMB_STEPS[this.doc.doctype][this.step]);
		const bosqich = own.includes(this.shot) ? this.shot : own[0];
		if (!files || !files.length || !bosqich) return;
		// 2026-12-09: faqat kamera — hozir olingan rasm. Galereyadan tanlangan eski fayl rad etiladi.
		const fresh = Array.from(files).filter((f) => !f.lastModified || Date.now() - f.lastModified < OMB_PHOTO_MAX_AGE);
		if (fresh.length < files.length) frappe.msgprint(__("Faqat kamera bilan hozir olingan rasm qabul qilinadi"));
		files = fresh;
		if (!files.length) return;
		frappe.dom.freeze(__("Rasm yuklanmoqda..."));
		const tasks = Array.from(files).map((f) =>
			Promise.all([omb_shrink(f), omb_position()]).then(([blob, pos]) =>
				omb_upload(blob, this.doc.doctype, this.doc.name).then((url) =>
					this.call("add_photo", { doctype: this.doc.doctype, name: this.doc.name, bosqich, file_url: url, lat: pos && pos.lat, lng: pos && pos.lng })
				)
			)
		);
		this.save_step()
			.then(() => Promise.all(tasks))
			.then((docs) => {
				this.doc = docs[docs.length - 1] || this.doc;
				this.go(this.step);
			})
			.catch(() => frappe.msgprint(__("Rasm yuklanmadi — qayta urinib ko'ring")))
			.finally(() => frappe.dom.unfreeze());
	}
};

const OMB_PHOTO_MAX_AGE = 10 * 60 * 1000; // 10 daqiqa

// "Yuk rasmi" (2026-12-13): bir nechta rasm — 3 tadan parallel yuklanadi, keyin hujjatga bitta so'rov bilan.
logistika.ui.OmborchiPage.prototype.upload_many = function (files) {
	const left = OMB_YUK_MAX - this.photos(OMB_YUK).length;
	let list = Array.from(files || []);
	this.$body.find(".omb-gallery").val("");
	if (!list.length) return;
	const fresh = list.filter((f) => !f.lastModified || Date.now() - f.lastModified < OMB_GALLERY_MAX_AGE);
	if (fresh.length < list.length) frappe.msgprint(__("Faqat oxirgi 24 soatda olingan rasm qabul qilinadi"));
	list = fresh;
	if (list.length > left) {
		frappe.msgprint(__("Yuk rasmi {0} tagacha — birinchi {1} tasi yuklanadi", [OMB_YUK_MAX, left]));
		list = list.slice(0, Math.max(0, left));
	}
	if (!list.length) return;
	const done = [];
	this.save_step()
		.then(() => omb_upload_queue(list, this.doc.doctype, this.doc.name, done))
		.then(() =>
			frappe.call({
				method: "logistika.erp_for_logistics.omborchi.add_photos",
				args: { doctype: this.doc.doctype, name: this.doc.name, bosqich: OMB_YUK, files: done },
			})
		)
		.then((r) => {
			this.doc = r.message || this.doc;
			this.go(this.step);
		})
		.catch(() => frappe.msgprint(__("Rasm yuklanmadi — qayta urinib ko'ring")))
		.finally(() => frappe.dom.unfreeze());
};

// Rasmlar 3 tadan parallel yuklanadi; done — [{url, lat, lng}] (freeze xabarida n/jami).
function omb_upload_queue(list, doctype, name, done) {
	const total = list.length;
	frappe.dom.freeze(__("Rasm yuklanmoqda...") + ` 0/${total}`);
	const queue = list.slice();
	const worker = () => {
		const f = queue.shift();
		if (!f) return Promise.resolve();
		return Promise.all([omb_shrink(f), omb_position()])
			.then(([blob, pos]) => omb_upload(blob, doctype, name).then((url) => done.push({ url, lat: pos && pos.lat, lng: pos && pos.lng })))
			.then(() => $(".freeze-message").text(`${__("Rasm yuklanmoqda...")} ${done.length}/${total}`))
			.then(worker);
	};
	return Promise.all([worker(), worker(), worker()]);
}

// Haydovchi hujjatlari (2026-12-14): pasport / skat rasmi — vaqt chegarasi yo'q (avval olingan bo'lishi mumkin).
logistika.ui.OmborchiPage.prototype.upload_td = function (files) {
	const d = this.doc;
	let list = Array.from(files || []);
	this.$body.find(".omb-td-gallery").val("");
	if (!list.length || !d.td) return;
	const left = d.td_max - (d.td_rasmlar || []).length;
	if (list.length > left) {
		frappe.msgprint(__("Hujjat rasmlari {0} tagacha — birinchi {1} tasi yuklanadi", [d.td_max, left]));
		list = list.slice(0, Math.max(0, left));
	}
	if (!list.length) return;
	const done = [];
	this.save_step()
		.then(() => omb_upload_queue(list, d.doctype, d.name, done))
		.then(() =>
			frappe.call({
				method: "logistika.erp_for_logistics.omborchi.add_td_photos",
				args: { name: d.name, files: done.map((f) => ({ url: f.url })) },
			})
		)
		.then((r) => {
			this.doc = r.message || this.doc;
			this.go(this.step);
		})
		.catch(() => frappe.msgprint(__("Rasm yuklanmadi — qayta urinib ko'ring")))
		.finally(() => frappe.dom.unfreeze());
};

// Qadamning rasm bosqichlari: photo — bitta bosqich yoki ro'yxat (2026-12-12).
function omb_bosqichlar(s) {
	return s.photo ? [].concat(s.photo) : [];
}

function esc(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

// Telefon rasmi 3–8 MB — 1600px JPEG'ga kichraytiriladi.
function omb_shrink(file, max = 1600) {
	return new Promise((resolve) => {
		const img = new Image();
		img.onload = () => {
			const k = Math.min(1, max / Math.max(img.width, img.height));
			const canvas = document.createElement("canvas");
			canvas.width = Math.round(img.width * k);
			canvas.height = Math.round(img.height * k);
			canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
			canvas.toBlob((b) => resolve(b || file), "image/jpeg", 0.85);
			URL.revokeObjectURL(img.src);
		};
		img.onerror = () => resolve(file);
		img.src = URL.createObjectURL(file);
	});
}

function omb_position() {
	return new Promise((resolve) => {
		if (!navigator.geolocation) return resolve(null);
		navigator.geolocation.getCurrentPosition(
			(p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
			() => resolve(null),
			{ enableHighAccuracy: true, timeout: 5000, maximumAge: 60000 }
		);
	});
}

function omb_upload(blob, doctype, name) {
	const form = new FormData();
	form.append("file", blob, `ombor-${Date.now()}.jpg`);
	form.append("is_private", 1);
	form.append("doctype", doctype);
	form.append("docname", name);
	return fetch("/api/method/upload_file", { method: "POST", body: form, headers: { "X-Frappe-CSRF-Token": frappe.csrf_token } })
		.then((r) => (r.ok ? r.json() : Promise.reject(r)))
		.then((r) => r.message.file_url);
}
