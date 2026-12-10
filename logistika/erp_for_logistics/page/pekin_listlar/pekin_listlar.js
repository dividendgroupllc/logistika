// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Pekin listlar (2026-12-10) — Ichki logistika bo'limi uchun: har Order Detail bitta qator
// (Akfalight-4 · Akfalight · 1 fura — nechta pekin list, nechta fura pekin listsiz, tonna, kub);
// bosilsa — har fura va unga yuklangan pekin listlar. "+ Pekin list" — Order Detail'dagi yuklash oynasi
// shu furaga ochiladi (pekin listi bor furaga ham yana qo'shiladi). Ma'lumot: pekin_listlar.get_data

frappe.pages["pekin-listlar"].on_page_load = function (wrapper) {
	new PekinListlar(wrapper);
};

const PL_ESC = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const PL_HOLAT = { Reja: "gray", "Yo'lda": "orange", Omborda: "green", "KZ'ga ortildi": "blue", Bekor: "red" };
const PL_ON_WAY = ["Reja", "Yo'lda"];

class PekinListlar {
	constructor(wrapper) {
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Pekin listlar"), single_column: true });
		this.open = new Set();
		this.qidiruv = this.page.add_field({
			fieldname: "qidiruv",
			label: __("Qidirish: mijoz, fura, zavod, raqam"),
			fieldtype: "Data",
			change: () => this.load(),
		});
		this.holat = this.page.add_field({
			fieldname: "holat",
			label: __("Ko'rinish"),
			fieldtype: "Select",
			options: [
				{ value: "faol", label: __("Faol (yo'ldagi / pekin listsiz)") },
				{ value: "hammasi", label: __("Hammasi") },
			],
			default: "faol",
			change: () => this.load(),
		});
		this.page.set_primary_action(__("Yangilash"), () => this.load(), "refresh");
		this.page.add_inner_button(__("Jadval ko'rinishi"), () => frappe.set_route("List", "Ichki Deklaratsiya"));
		this.$body = $(`<div class="pekin-listlar"></div>`).appendTo(this.page.main);
		this.$body.on("click", ".pl-head", (e) => {
			if ($(e.target).closest("a, button").length) return;
			const name = $(e.currentTarget).attr("data-od");
			if (this.open.has(name)) this.open.delete(name);
			else this.open.add(name);
			$(e.currentTarget).closest(".pl-group").toggleClass("open");
		});
		this.$body.on("click", ".pl-add", (e) => {
			const $b = $(e.currentTarget);
			logistika.pekin_open = { od: $b.attr("data-od"), fura: $b.attr("data-fura") };
			frappe.set_route("Form", "Order Detail", $b.attr("data-od"));
		});
		this.load();
	}

	load() {
		this.$body.html(`<div class="text-muted pl-empty">${__("Yuklanmoqda...")}</div>`);
		frappe
			.call({
				method: "logistika.erp_for_logistics.pekin_listlar.get_data",
				args: { qidiruv: this.qidiruv.get_value() || null, holat: this.holat.get_value() || "faol" },
			})
			.then((r) => {
				this.data = r.message || { groups: [] };
				this.render();
			});
	}

	render() {
		const groups = this.data.groups || [];
		if (!groups.length) {
			this.$body.html(`<div class="text-muted pl-empty">${__("Hech narsa topilmadi")}</div>`);
			return;
		}
		const lists = groups.reduce((s, g) => s + g.pekin_soni, 0);
		const bosh = groups.reduce((s, g) => s + g.bosh_furalar, 0);
		const summary = `<div class="pl-summary">
			<span>${__("{0} ta Order Detail", [this.data.jami])}</span>
			<span>${__("{0} ta pekin list", [lists])}</span>
			${bosh ? `<span class="pl-red">${__("{0} ta fura pekin listsiz", [bosh])}</span>` : ""}
		</div>`;
		this.$body.html(summary + groups.map((g) => this.group_html(g)).join(""));
	}

	group_html(g) {
		const chips = [
			`<span class="pl-chip blue">${__("{0} ta pekin list", [g.pekin_soni])}</span>`,
			g.bosh_furalar ? `<span class="pl-chip red">${__("{0} ta fura pekin listsiz", [g.bosh_furalar])}</span>` : "",
			g.tonna ? `<span class="pl-chip gray">${format_number(g.tonna, null, 3)} t</span>` : "",
			g.kub ? `<span class="pl-chip gray">${format_number(g.kub, null, 3)} m³</span>` : "",
		].join("");
		return `<div class="pl-group ${this.open.has(g.order_detail) ? "open" : ""}">
			<div class="pl-head" data-od="${PL_ESC(g.order_detail)}">
				<span class="pl-caret">▸</span>
				<div class="pl-title">
					<b>${PL_ESC(g.title)}</b>
					<div class="small text-muted">${PL_ESC(g.kliyent || "")} · ${__("{0} ta fura", [g.furalar.length])} ·
						<a href="/app/order-detail/${encodeURIComponent(g.order_detail)}">${PL_ESC(g.order_detail)}</a></div>
				</div>
				<div class="pl-chips">${chips}</div>
			</div>
			<div class="pl-body">${g.furalar.map((f) => this.truck_html(g, f)).join("")}</div>
		</div>`;
	}

	truck_html(g, f) {
		const can_add = this.data.pekin_yuklash && f.holat !== "Bekor" && (!f.pekin.length || PL_ON_WAY.includes(f.holat));
		const add = can_add
			? `<button class="btn btn-xs ${f.pekin.length ? "btn-default" : "btn-primary"} pl-add" data-od="${PL_ESC(g.order_detail)}" data-fura="${PL_ESC(f.fura)}">+ ${__("Pekin list")}</button>`
			: "";
		const rows = f.pekin
			.map(
				(p) => `<tr>
					<td>${PL_ESC(p.zavod || "—")}</td>
					<td><a href="/app/ichki-deklaratsiya/${encodeURIComponent(p.name)}">${PL_ESC(p.raqam || p.name)}</a></td>
					<td class="text-right">${p.qatorlar}</td>
					<td class="text-right">${format_number(p.joy, null, 0)}</td>
					<td class="text-right">${format_number(p.tonna, null, 3)}</td>
					<td class="text-right">${format_number(p.kub, null, 3)}</td>
					<td class="text-muted">${frappe.datetime.comment_when(p.vaqt)}</td>
				</tr>`
			)
			.join("");
		const table = f.pekin.length
			? `<table class="table table-bordered table-sm small pl-table">
				<thead><tr><th>${__("Zavod")}</th><th>${__("Pekin list / invoice raqami")}</th><th class="text-right">${__("Qatorlar")}</th>
					<th class="text-right">${__("Joy")}</th><th class="text-right">${__("Tonna")}</th><th class="text-right">${__("Kub")}</th><th>${__("Yuklangan")}</th></tr></thead>
				<tbody>${rows}</tbody>
				${f.pekin.length > 1 ? `<tfoot><tr><th colspan="4">${__("Jami")}</th><th class="text-right">${format_number(f.tonna, null, 3)}</th><th class="text-right">${format_number(f.kub, null, 3)}</th><th></th></tr></tfoot>` : ""}
			</table>`
			: `<div class="pl-red small">${__("Pekin list yuklanmagan")}</div>`;
		return `<div class="pl-truck">
			<div class="pl-truck-head">
				<span class="pl-plate">${PL_ESC(f.fura)}</span>
				<span class="indicator-pill ${PL_HOLAT[f.holat] || "gray"}">${PL_ESC(__(f.holat))}</span>
				<span class="flex-grow-1"></span>${add}
			</div>
			${table}
		</div>`;
	}
}

frappe.dom.set_style(`
.pekin-listlar { padding: 12px 0 40px; }
.pekin-listlar .pl-empty { padding: 40px; text-align: center; }
.pekin-listlar .pl-summary { display: flex; gap: 18px; margin: 0 4px 12px; color: var(--text-muted); font-size: 13px; }
.pekin-listlar .pl-red { color: var(--red-600); }
.pekin-listlar .pl-group { border: 1px solid var(--border-color); border-radius: 10px; margin-bottom: 8px; background: var(--card-bg); }
.pekin-listlar .pl-head { display: flex; align-items: center; gap: 12px; padding: 10px 14px; cursor: pointer; }
.pekin-listlar .pl-head:hover { background: var(--subtle-fg); border-radius: 10px; }
.pekin-listlar .pl-caret { transition: transform .15s; color: var(--text-muted); }
.pekin-listlar .pl-group.open .pl-caret { transform: rotate(90deg); }
.pekin-listlar .pl-title { flex: 1; min-width: 0; }
.pekin-listlar .pl-chips { display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; }
.pekin-listlar .pl-chip { font-size: 12px; padding: 2px 8px; border-radius: 10px; background: var(--bg-gray); white-space: nowrap; }
.pekin-listlar .pl-chip.blue { background: var(--bg-blue); color: var(--text-on-blue); }
.pekin-listlar .pl-chip.red { background: var(--bg-red); color: var(--text-on-red); }
.pekin-listlar .pl-body { display: none; padding: 4px 14px 12px 38px; }
.pekin-listlar .pl-group.open .pl-body { display: block; }
.pekin-listlar .pl-truck { margin-top: 10px; overflow-x: auto; }
.pekin-listlar .pl-truck-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.pekin-listlar .pl-plate { font-weight: 600; }
.pekin-listlar .pl-table { margin: 0; min-width: 640px; }
`);
