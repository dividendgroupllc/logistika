// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Yuk tannarxi (2026-12-09): har Order — bitta qator: CN fura, CN sug'urta, ombor tushirish, ombor ortish,
// hujjatlar, KZ fura, KZ sug'urta, boshqa — jami va 1 tonna narxi, USD'da. Qator bosilsa — har yuk
// (Order Detail) bo'yicha va qaysi hujjatdan qancha. Ma'lumot: logistika.erp_for_logistics.yuk_tannarxi.get_data

frappe.pages["yuk-tannarxi"].on_page_load = function (wrapper) {
	new YukTannarxi(wrapper);
};

const YT_ESC = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const YT_COLORS = { cn_fura: "blue", cn_sugurta: "cyan", tushirish: "green", ortish: "teal", hujjat: "purple", kz_fura: "orange", kz_sugurta: "yellow", boshqa: "gray" };

class YukTannarxi {
	constructor(wrapper) {
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Yuk tannarxi"), single_column: true });
		const field = (fieldname, label, fieldtype, options) =>
			this.page.add_field({ fieldname, label, fieldtype, options, change: () => this.load() });
		this.filters = {
			order: field("order", __("Order"), "Link", "Order"),
			kliyent: field("kliyent", __("Mijoz"), "Link", "Customer"),
			from_date: field("from_date", __("Dan (Order sanasi)"), "Date"),
			to_date: field("to_date", __("Gacha"), "Date"),
		};
		this.page.set_primary_action(__("Yangilash"), () => this.load(), "refresh");
		this.page.add_inner_button(__("Excel"), () => this.export());
		this.page.add_inner_button(__("Order foydasi"), () => frappe.set_route("order-foydasi"));
		this.q = "";
		this.$body = $(`<div class="yuk-tannarxi"></div>`).appendTo(this.page.main);
		this.$body.on("click", ".yt-row", (e) => {
			if ($(e.target).closest("a").length) return;
			$(e.currentTarget).toggleClass("open").next(".yt-detail").toggle();
		});
		this.$body.on("input", ".yt-q", (e) => {
			this.q = e.target.value.trim().toLowerCase();
			this.render_table();
		});
		this.load();
	}

	load() {
		const args = {};
		Object.entries(this.filters).forEach(([k, f]) => f.get_value() && (args[k] = f.get_value()));
		this.$body.html(`<div class="text-muted yt-empty">${__("Yuklanmoqda...")}</div>`);
		frappe.call({ method: "logistika.erp_for_logistics.yuk_tannarxi.get_data", args }).then((r) => {
			this.data = r.message || { orders: [], ustunlar: [], jami: {} };
			this.render();
		});
	}

	money(v, muted_zero = true) {
		if (!v && muted_zero) return `<span class="yt-zero">—</span>`;
		return `$${format_number(v || 0, null, 2)}`;
	}

	tonna(v) {
		return v ? `${format_number(v, null, 2)} t` : `<span class="yt-zero">—</span>`;
	}

	render() {
		const d = this.data;
		const t = d.jami || {};
		const kpi = (label, value, sub) =>
			`<div class="yt-kpi"><div class="yt-kpi-label">${YT_ESC(label)}</div><div class="yt-kpi-value">${value}</div>${sub ? `<div class="yt-kpi-sub">${sub}</div>` : ""}</div>`;
		const share = d.ustunlar
			.filter((u) => (t.xarajat || {})[u.key])
			.map((u) => {
				const v = t.xarajat[u.key];
				const pct = t.jami ? (v / t.jami) * 100 : 0;
				return { ...u, v, pct };
			});
		const bar = share.length
			? `<div class="yt-bar">${share
					.map((s) => `<span class="yt-seg" style="width:${Math.max(s.pct, 0)}%;background:var(--${YT_COLORS[s.key]}-400)" title="${YT_ESC(s.label)}: $${format_number(s.v, null, 2)} (${s.pct.toFixed(1)}%)"></span>`)
					.join("")}</div>
				<div class="yt-legend">${share
					.map((s) => `<span><i style="background:var(--${YT_COLORS[s.key]}-400)"></i>${YT_ESC(s.label)} <b>$${format_number(s.v, null, 0)}</b> <span class="text-muted">${s.pct.toFixed(1)}%</span></span>`)
					.join("")}</div>`
			: "";
		this.$body.html(`
			<div class="yt-kpis">
				${kpi(__("Orderlar"), t.orderlar || 0)}
				${kpi(__("Jami tannarx"), this.money(t.jami, false), "USD")}
				${kpi(__("Jami yuk"), this.tonna(t.tonna))}
				${kpi(__("O'rtacha 1 tonna"), t.tonna_narxi != null ? this.money(t.tonna_narxi, false) : "—", __("tannarx / tonna"))}
			</div>
			${bar ? `<div class="yt-card">${bar}</div>` : ""}
			<div class="yt-tools">
				<input type="search" class="form-control yt-q" placeholder="${__("Qidirish: Order, mijoz, fura")}" value="${YT_ESC(this.q)}">
				<div class="yt-hint">${__("Summalar USD'da (kompaniya valyutasidan yozuv sanasidagi kurs bilan). Fura omborga kelgach sug'urta va fura puli, yetib borgach KZ reys xarajati yoziladi. Qatorni bosing — har yuk va hujjatlar.")}</div>
			</div>
			<div class="yt-table-wrap"></div>`);
		this.render_table();
	}

	visible() {
		if (!this.q) return this.data.orders;
		return this.data.orders.filter((o) =>
			[o.order, o.kliyent, ...o.cn_furalar, ...o.kz_furalar].join(" ").toLowerCase().includes(this.q)
		);
	}

	render_table() {
		const d = this.data;
		const rows = this.visible();
		const $wrap = this.$body.find(".yt-table-wrap");
		if (!rows.length) {
			$wrap.html(`<div class="text-muted yt-empty">${__("Ma'lumot yo'q")}</div>`);
			return;
		}
		const sum = { xarajat: {}, jami: 0, tonna: 0 };
		rows.forEach((o) => {
			Object.entries(o.xarajat).forEach(([k, v]) => (sum.xarajat[k] = (sum.xarajat[k] || 0) + v));
			sum.jami += o.jami;
			sum.tonna += o.tonna;
		});
		const head = d.ustunlar.map((u) => `<th class="text-right"><span class="yt-dot" style="background:var(--${YT_COLORS[u.key]}-400)"></span>${YT_ESC(u.label)}</th>`).join("");
		const cols = d.ustunlar.length + 5;
		$wrap.html(`
			<table class="yt-table">
				<thead><tr>
					<th>${__("Order")}</th><th class="text-right">${__("Yuk")}</th>${head}
					<th class="text-right yt-total">${__("Jami")}</th><th class="text-right">${__("1 tonna")}</th><th></th>
				</tr></thead>
				<tbody>${rows.map((o) => this.row(o, cols)).join("")}</tbody>
				<tfoot><tr>
					<td><b>${__("Jami")}</b> <span class="text-muted">(${rows.length})</span></td>
					<td class="text-right">${this.tonna(sum.tonna)}</td>
					${d.ustunlar.map((u) => `<td class="text-right">${this.money(sum.xarajat[u.key])}</td>`).join("")}
					<td class="text-right yt-total">${this.money(sum.jami, false)}</td>
					<td class="text-right">${sum.tonna ? this.money(sum.jami / sum.tonna, false) : "—"}</td><td></td>
				</tr></tfoot>
			</table>`);
	}

	chips(plates, cls) {
		return plates.map((p) => `<span class="yt-chip ${cls}">${YT_ESC(p)}</span>`).join(" ");
	}

	row(o, cols) {
		const date = o.sana ? frappe.datetime.str_to_user(String(o.sana).slice(0, 10)) : "";
		return `
			<tr class="yt-row">
				<td class="yt-order">
					<a href="/app/order/${encodeURIComponent(o.order)}"><b>${YT_ESC(o.order)}</b></a>
					<div class="text-muted small">${YT_ESC(o.kliyent || "")}${date ? ` · ${YT_ESC(date)}` : ""}</div>
					<div>${this.chips(o.cn_furalar, "cn")} ${this.chips(o.kz_furalar, "kz")}</div>
				</td>
				<td class="text-right">${this.tonna(o.tonna)}</td>
				${this.data.ustunlar.map((u) => `<td class="text-right">${this.money(o.xarajat[u.key])}</td>`).join("")}
				<td class="text-right yt-total">${this.money(o.jami, false)}</td>
				<td class="text-right">${o.tonna_narxi != null ? this.money(o.tonna_narxi, false) : "—"}</td>
				<td class="yt-caret">›</td>
			</tr>
			<tr class="yt-detail" style="display:none"><td colspan="${cols}">${this.detail(o)}</td></tr>`;
	}

	detail(o) {
		const labels = Object.fromEntries(this.data.ustunlar.map((u) => [u.key, u.label]));
		const yuklar = o.yuklar
			.map(
				(y) => `<tr>
					<td><a href="/app/order-detail/${encodeURIComponent(y.order_detail)}">${YT_ESC(y.order_detail)}</a> ${this.chips(y.furalar, "cn")}</td>
					<td class="text-right">${this.tonna(y.tonna)}</td>
					${this.data.ustunlar.map((u) => `<td class="text-right">${this.money(y.xarajat[u.key])}</td>`).join("")}
					<td class="text-right"><b>${this.money(y.jami, false)}</b></td>
					<td class="text-right">${y.tonna_narxi != null ? this.money(y.tonna_narxi, false) : "—"}</td>
				</tr>`
			)
			.join("");
		const docs = o.hujjatlar
			.map((h) => {
				const link = h.doctype && h.name ? `<a href="${frappe.utils.get_form_link(h.doctype, h.name)}">${YT_ESC(h.name)}</a>` : YT_ESC(h.name || "");
				return `<div class="yt-doc"><span class="yt-dot" style="background:var(--${YT_COLORS[h.ustun]}-400)"></span>
					<span class="text-muted">${YT_ESC(labels[h.ustun] || h.ustun)}</span>
					<span>${YT_ESC(__(h.doctype || ""))} ${link}</span><b>${this.money(h.summa, false)}</b></div>`;
			})
			.join("");
		return `
			<div class="yt-sub-title">${__("Yuklar (Order Detail)")}</div>
			<table class="yt-sub">
				<thead><tr><th>${__("Yuk")}</th><th class="text-right">${__("Tonna")}</th>
					${this.data.ustunlar.map((u) => `<th class="text-right">${YT_ESC(u.label)}</th>`).join("")}
					<th class="text-right">${__("Jami")}</th><th class="text-right">${__("1 tonna")}</th></tr></thead>
				<tbody>${yuklar}</tbody>
			</table>
			<div class="yt-sub-title">${__("Hujjatlar — xarajat qayerdan keldi")}</div>
			<div class="yt-docs">${docs}</div>`;
	}

	export() {
		const d = this.data;
		if (!d) return;
		const data = [[__("Order"), __("Mijoz"), __("CN fura"), __("KZ fura"), __("Tonna"), ...d.ustunlar.map((u) => u.label), __("Jami (USD)"), __("1 tonna (USD)")]];
		this.visible().forEach((o) =>
			data.push([
				o.order, o.kliyent || "", o.cn_furalar.join(", "), o.kz_furalar.join(", "), o.tonna,
				...d.ustunlar.map((u) => o.xarajat[u.key] || 0), o.jami, o.tonna_narxi == null ? "" : o.tonna_narxi,
			])
		);
		frappe.tools.downloadify(data, null, "yuk_tannarxi");
	}
}

frappe.dom.set_style(`
.yuk-tannarxi { padding: 8px 0 32px; }
.yuk-tannarxi .yt-empty { padding: 32px; text-align: center; }
.yuk-tannarxi .yt-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 12px; }
.yuk-tannarxi .yt-kpi, .yuk-tannarxi .yt-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; padding: 14px 18px; }
.yuk-tannarxi .yt-kpi-label { color: var(--text-muted); font-size: 12px; }
.yuk-tannarxi .yt-kpi-value { font-size: 22px; font-weight: 600; margin-top: 4px; font-variant-numeric: tabular-nums; }
.yuk-tannarxi .yt-kpi-sub { color: var(--text-muted); font-size: 11px; }
.yuk-tannarxi .yt-card { margin-bottom: 12px; }
.yuk-tannarxi .yt-bar { display: flex; height: 12px; border-radius: 6px; overflow: hidden; background: var(--gray-100); }
.yuk-tannarxi .yt-seg { height: 100%; }
.yuk-tannarxi .yt-legend { display: flex; flex-wrap: wrap; gap: 6px 18px; margin-top: 10px; font-size: 12px; }
.yuk-tannarxi .yt-legend i, .yuk-tannarxi .yt-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }
.yuk-tannarxi .yt-tools { display: flex; gap: 16px; align-items: center; margin-bottom: 10px; }
.yuk-tannarxi .yt-q { max-width: 280px; }
.yuk-tannarxi .yt-hint { color: var(--text-muted); font-size: 12px; }
.yuk-tannarxi .yt-table-wrap { overflow-x: auto; background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; }
.yuk-tannarxi .yt-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px; font-variant-numeric: tabular-nums; }
.yuk-tannarxi .yt-table > thead th { position: sticky; top: 0; z-index: 1; background: var(--card-bg); font-size: 12px; color: var(--text-muted); font-weight: 500; padding: 10px 12px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
.yuk-tannarxi .yt-row td { padding: 10px 12px; border-bottom: 1px solid var(--border-color); vertical-align: top; cursor: pointer; white-space: nowrap; }
.yuk-tannarxi .yt-row td.yt-order { white-space: normal; min-width: 180px; }
.yuk-tannarxi .yt-row:hover td { background: var(--fg-hover-color); }
.yuk-tannarxi .yt-total { font-weight: 600; background: var(--subtle-accent); }
.yuk-tannarxi .yt-zero { color: var(--gray-400); }
.yuk-tannarxi .yt-caret { color: var(--text-muted); font-size: 18px; transition: transform .15s; width: 24px; }
.yuk-tannarxi .yt-row.open .yt-caret { transform: rotate(90deg); }
.yuk-tannarxi tfoot td { padding: 12px; font-weight: 600; border-top: 2px solid var(--border-color); background: var(--subtle-fg); white-space: nowrap; }
.yuk-tannarxi .yt-chip { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 11px; margin: 3px 0 0; white-space: nowrap; }
.yuk-tannarxi .yt-chip.cn { background: var(--blue-50); color: var(--blue-700); }
.yuk-tannarxi .yt-chip.kz { background: var(--orange-50); color: var(--orange-700); }
.yuk-tannarxi .yt-detail > td { background: var(--subtle-fg); padding: 14px 18px; border-bottom: 1px solid var(--border-color); }
.yuk-tannarxi .yt-sub-title { font-size: 12px; color: var(--text-muted); font-weight: 600; margin: 4px 0 6px; text-transform: uppercase; letter-spacing: .03em; }
.yuk-tannarxi .yt-sub { width: 100%; background: var(--card-bg); border-radius: 8px; margin-bottom: 14px; font-size: 12px; }
.yuk-tannarxi .yt-sub th, .yuk-tannarxi .yt-sub td { padding: 6px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
.yuk-tannarxi .yt-sub th { color: var(--text-muted); font-weight: 500; }
.yuk-tannarxi .yt-docs { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 6px; }
.yuk-tannarxi .yt-doc { display: flex; gap: 10px; align-items: center; background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 8px; padding: 6px 10px; font-size: 12px; }
.yuk-tannarxi .yt-doc b { margin-left: auto; }
@media (max-width: 768px) { .yuk-tannarxi .yt-kpis { grid-template-columns: repeat(2, 1fr); } .yuk-tannarxi .yt-tools { flex-direction: column; align-items: stretch; } }
`);
