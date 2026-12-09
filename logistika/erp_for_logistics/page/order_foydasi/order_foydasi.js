// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Order foydasi (2026-12-08): har Order — bitta qator: CN furalar, KZ furalar, xarajat, sotuv, foyda.
// Qator bosilsa — xarajat turlari va hujjatlar (qaysi hujjatdan qancha). Ma'lumot:
// logistika.erp_for_logistics.order_foydasi.get_data (Order Tannarxi hisoboti bilan bir xil hisob).

frappe.pages["order-foydasi"].on_page_load = function (wrapper) {
	new OrderFoydasi(wrapper);
};

const OF_ESC = (v) => frappe.utils.escape_html(v == null ? "" : String(v));

class OrderFoydasi {
	constructor(wrapper) {
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Order foydasi"), single_column: true });
		this.filters = {
			order: this.page.add_field({ fieldname: "order", label: __("Order"), fieldtype: "Link", options: "Order", change: () => this.load() }),
			kliyent: this.page.add_field({ fieldname: "kliyent", label: __("Kliyent"), fieldtype: "Link", options: "Customer", change: () => this.load() }),
			holat: this.page.add_field({
				fieldname: "holat",
				label: __("Holat"),
				fieldtype: "Select",
				options: [
					{ value: "", label: __("Hammasi") },
					{ value: "sotilgan", label: __("Sotilgan") },
					{ value: "qisman", label: __("Qisman sotilgan") },
					{ value: "sotilmagan", label: __("Hali sotilmagan") },
				],
				change: () => this.load(),
			}),
		};
		this.page.set_secondary_action(__("Batafsil hisobot"), () => frappe.set_route("query-report", "Order Tannarxi"));
		this.page.add_inner_button(__("Yuk tannarxi (turlar bo'yicha, USD)"), () => frappe.set_route("yuk-tannarxi"));
		this.page.set_primary_action(__("Yangilash"), () => this.load(), "refresh");
		this.$body = $(`<div class="order-foydasi"></div>`).appendTo(this.page.main);
		this.$body.on("click", ".of-row", (e) => {
			if ($(e.target).closest("a").length) return;
			const $row = $(e.currentTarget);
			$row.toggleClass("open").next(".of-detail").toggle();
		});
		this.load();
	}

	load() {
		const args = {};
		Object.entries(this.filters).forEach(([k, f]) => f.get_value() && (args[k] = f.get_value()));
		this.$body.html(`<div class="text-muted" style="padding:24px">${__("Yuklanmoqda...")}</div>`);
		frappe.call({ method: "logistika.erp_for_logistics.order_foydasi.get_data", args }).then((r) => this.render(r.message || {}));
	}

	money(v) {
		return format_currency(v || 0, this.currency);
	}

	render(d) {
		this.currency = d.valyuta;
		this.labels = Object.fromEntries((d.guruhlar || []).map((g) => [g.key, g.label]));
		const t = d.jami || {};
		const tone = t.foyda < 0 ? "red" : "green";
		const kpi = (label, value, color) =>
			`<div class="of-kpi"><div class="of-kpi-label">${OF_ESC(label)}</div><div class="of-kpi-value" ${color ? `style="color:var(--${color}-600)"` : ""}>${value}</div></div>`;
		const head = `
			<div class="of-kpis">
				${kpi(__("Orderlar"), t.orderlar || 0)}
				${kpi(__("Xarajat"), this.money(t.jami))}
				${kpi(__("Sotuv"), this.money(t.sotuv))}
				${kpi(__("Foyda"), this.money(t.foyda), tone)}
			</div>
			<div class="of-hint">${__("Xarajat — Order bo'yicha jami tannarx. Foyda = sotuv − sotilgan yuk tannarxi; KZ reys \"Sotuv\"i qilingandan keyin chiqadi (broker xizmati sotuvi yolg'iz o'zi hisobga kirmaydi). Summalar {0}da. Qatorni bosing — tafsilot ochiladi.", [OF_ESC(this.currency)])}</div>`;
		if (!(d.orders || []).length) {
			this.$body.html(head + `<div class="text-muted" style="padding:24px">${__("Ma'lumot yo'q")}</div>`);
			return;
		}
		const rows = d.orders.map((o) => this.row(o)).join("");
		this.$body.html(`${head}
			<table class="of-table">
				<thead><tr>
					<th>${__("Order")}</th><th>${__("CN fura")}</th><th>${__("KZ fura")}</th>
					<th class="text-right">${__("Xarajat")}</th><th class="text-right">${__("Sotuv")}</th><th class="text-right">${__("Foyda")}</th><th></th>
				</tr></thead>
				<tbody>${rows}</tbody>
			</table>`);
	}

	chips(plates, cls) {
		if (!plates.length) return `<span class="text-muted">—</span>`;
		return plates.map((p) => `<span class="of-chip ${cls}">${OF_ESC(p)}</span>`).join(" ");
	}

	row(o) {
		const partly = o.holat === "qisman" ? `<div><span class="of-badge">${__("Qisman sotilgan")}</span></div>` : "";
		const profit =
			o.holat !== "sotilmagan"
				? `<b style="color:var(--${o.foyda < 0 ? "red" : "green"}-600)">${this.money(o.foyda)}</b>${o.foyda_foiz != null ? `<div class="text-muted small">${OF_ESC(o.foyda_foiz)}%</div>` : ""}${partly}`
				: `<span class="of-badge">${__("Hali sotilmagan")}</span>`;
		return `
			<tr class="of-row">
				<td><a href="/app/order/${encodeURIComponent(o.order)}"><b>${OF_ESC(o.order)}</b></a><div class="text-muted small">${OF_ESC(o.kliyent)}</div></td>
				<td>${this.chips(o.cn_furalar, "cn")}</td>
				<td>${this.chips(o.kz_furalar, "kz")}</td>
				<td class="text-right">${this.money(o.jami)}</td>
				<td class="text-right">${o.sotuv ? this.money(o.sotuv) : `<span class="text-muted">—</span>`}</td>
				<td class="text-right">${profit}</td>
				<td class="of-caret">›</td>
			</tr>
			<tr class="of-detail" style="display:none"><td colspan="7">${this.detail(o)}</td></tr>`;
	}

	detail(o) {
		const parts = Object.entries(o.xarajat)
			.map(([k, v]) => `<div class="of-part"><span>${OF_ESC(this.labels[k] || k)}</span><b>${this.money(v)}</b></div>`)
			.join("");
		const stock = Math.abs(o.aktivda) > 0.005 ? `<div class="of-part muted"><span>${__("Hali sotilmagan yuk tannarxi (aktivda)")}</span><b>${this.money(o.aktivda)}</b></div>` : "";
		const docs = o.hujjatlar
			.map((h) => {
				const link = h.doctype && h.name ? `<a href="${frappe.utils.get_form_link(h.doctype, h.name)}">${OF_ESC(h.name)}</a>` : OF_ESC(h.name);
				return `<tr><td>${OF_ESC(__(h.doctype || ""))}</td><td>${link}</td><td>${OF_ESC(h.fura || "")}</td>
					<td class="text-right">${h.xarajat ? this.money(h.xarajat) : ""}</td><td class="text-right">${h.sotuv ? this.money(h.sotuv) : ""}</td></tr>`;
			})
			.join("");
		return `
			<div class="of-parts">${parts || `<span class="text-muted">${__("Xarajat yo'q")}</span>`}${stock}</div>
			<table class="of-docs">
				<thead><tr><th>${__("Hujjat turi")}</th><th>${__("Hujjat")}</th><th>${__("Fura")}</th><th class="text-right">${__("Xarajat")}</th><th class="text-right">${__("Sotuv")}</th></tr></thead>
				<tbody>${docs}</tbody>
			</table>`;
	}
}

frappe.dom.set_style(`
.order-foydasi { padding: 8px 0 24px; }
.order-foydasi .of-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 8px; }
.order-foydasi .of-kpi { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 10px; padding: 12px 16px; }
.order-foydasi .of-kpi-label { color: var(--text-muted); font-size: 12px; }
.order-foydasi .of-kpi-value { font-size: 20px; font-weight: 600; margin-top: 4px; }
.order-foydasi .of-hint { color: var(--text-muted); font-size: 12px; margin: 8px 2px 12px; }
.order-foydasi .of-table { width: 100%; background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 10px; border-collapse: separate; border-spacing: 0; }
.order-foydasi .of-table > thead th { font-size: 12px; color: var(--text-muted); font-weight: 500; padding: 10px 12px; border-bottom: 1px solid var(--border-color); }
.order-foydasi .of-row td { padding: 10px 12px; border-bottom: 1px solid var(--border-color); vertical-align: top; cursor: pointer; }
.order-foydasi .of-row:hover td { background: var(--fg-hover-color); }
.order-foydasi .of-caret { color: var(--text-muted); font-size: 18px; transition: transform .15s; width: 24px; }
.order-foydasi .of-row.open .of-caret { transform: rotate(90deg); }
.order-foydasi .of-chip { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 12px; margin: 1px 0; white-space: nowrap; }
.order-foydasi .of-chip.cn { background: var(--blue-50); color: var(--blue-700); }
.order-foydasi .of-chip.kz { background: var(--orange-50); color: var(--orange-700); }
.order-foydasi .of-badge { background: var(--gray-100); color: var(--gray-700); padding: 2px 8px; border-radius: 10px; font-size: 12px; }
.order-foydasi .of-detail td { background: var(--subtle-fg); padding: 12px 16px; border-bottom: 1px solid var(--border-color); }
.order-foydasi .of-parts { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.order-foydasi .of-part { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 8px; padding: 6px 10px; display: flex; gap: 10px; font-size: 13px; }
.order-foydasi .of-part.muted { color: var(--text-muted); }
.order-foydasi .of-docs { width: 100%; font-size: 13px; background: var(--card-bg); border-radius: 8px; }
.order-foydasi .of-docs th, .order-foydasi .of-docs td { padding: 6px 10px; border-bottom: 1px solid var(--border-color); }
.order-foydasi .of-docs th { color: var(--text-muted); font-weight: 500; }
@media (max-width: 768px) { .order-foydasi .of-kpis { grid-template-columns: repeat(2, 1fr); } }
`);
