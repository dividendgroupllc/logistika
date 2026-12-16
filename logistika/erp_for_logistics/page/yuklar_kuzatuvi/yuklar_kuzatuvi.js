// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Yuklar kuzatuvi (2026-11-26): barcha zakazlar bitta jadvalda — har qator bitta Xitoy fura yuki.
// Bir nechta KZ furaga bo'lingan yuk KZ ustunlarida qator-qator (qolgan ustunlar birlashtirilgan).
// Ma'lumot: logistika.erp_for_logistics.yuklar_kuzatuvi.rows
// "Xarita" ko'rinishi (2026-11-28): yo'ldagi KZ furalar (map_data) va bitta furaning yo'li vaqt
// sirpang'ichi bilan (truck_route) — Traccar'dan. Leaflet (L) — Frappe desk'ning o'zida bor.

frappe.pages["yuklar-kuzatuvi"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Yuklar kuzatuvi"), single_column: true });
	wrapper.yuklar_kuzatuvi = new YuklarKuzatuvi(page);
};

frappe.pages["yuklar-kuzatuvi"].on_page_show = function (wrapper) {
	if (wrapper.yuklar_kuzatuvi) wrapper.yuklar_kuzatuvi.load();
};

// Har Order o'z rangida (yorug'/qorong'i rejimda ishlaydigan Frappe ranglari; qizil — "kechikmoqda"
// uchun band). Rang yuklangan ro'yxatdagi navbat bo'yicha: qo'shni Order'lar har doim boshqa rangda,
// filtrlaganda ham Order rangini o'zgartirmaydi.
const YK_COLORS = 7;

const YK_COLOR_VARS = ["--blue-500", "--green-500", "--orange-500", "--purple-500", "--pink-500", "--cyan-500", "--yellow-500"];
const YK_KNOT = 1.852; // Traccar tezligi — tugunda
// Hujjat turi bo'yicha o'qish huquqi (server "ochish") — huquq yo'q bo'lsa havola emas, oddiy matn.
let YK_READ = {};

const YK_STAGES = {
	zavodda: __("Zavodda"),
	xitoy_yolda: __("Xitoyda yo'lda"),
	omborda: __("Omborda"),
	ortildi: __("Ortildi — chiqish kutmoqda"),
	kz_yolda: __("KZ yo'lda"),
	yetkazildi: __("Yetkazildi"),
};

class YuklarKuzatuvi {
	constructor(page) {
		this.page = page;
		// 2026-12-14: ixcham rejim va saralash — shu kompyuterda eslab qolinadi.
		this.state = {
			q: "", client: "", orders: [], stage: "", delivered: true, view: "table",
			compact: localStorage.getItem("ykz_compact") === "1",
			sort: localStorage.getItem("ykz_sort") === "shoshilinch" ? "shoshilinch" : "yangi",
		};
		this.rows = [];
		// 2026-12-11: Order bir marta, ichma-ich ochiladi — ochiqlari va yuklangan hujjatlari.
		this.open = new Set();
		this.docs = {};
		page.set_primary_action(__("Yangilash"), () => this.load(), "refresh");
		page.add_button(__("Excel'ga yuklab olish"), () => this.export());
		this.$root = $(`<div class="bsh ykz ${this.state.compact ? "ykz-compact" : ""}"></div>`).appendTo(page.main);
		this.$root.html(`
			<div class="bsh-row ykz-bar">
				<input type="search" class="form-control ykz-q" placeholder="${__("Order, mijoz, fura yoki mahsulot bo'yicha qidirish")}" aria-label="${__("Qidirish")}">
				<select class="form-control ykz-client" aria-label="${__("Mijoz")}"></select>
				<div class="ykz-orders"></div>
				<div class="bsh-chips ykz-views" role="group" aria-label="${__("Ko'rinish")}">
					<button type="button" data-view="table" class="on">${__("Jadval")}</button>
					<button type="button" data-view="map">${__("Xarita")}</button>
				</div>
			</div>
			<div class="ykz-tableview">
				<div class="ykz-kpi" aria-label="${__("Bosqichlar bo'yicha qisqa ko'rsatkichlar")}"></div>
				<div class="ykz-stagebar">
					<div class="bsh-chips ykz-stages"></div>
					<div class="ykz-expand">
						<div class="bsh-chips ykz-sort" role="group" aria-label="${__("Saralash")}">
							<button type="button" data-sort="yangi">${__("Yangilari")}</button>
							<button type="button" data-sort="shoshilinch" title="${__("Muammoli va kechikkanlar tepada")}">${__("Shoshilinch")}</button>
						</div>
						<button type="button" class="btn btn-xs btn-default ykz-compact-btn" data-compact="1" title="${__("Har Order bitta qatorda")}">☰ ${__("Ixcham")}</button>
						<button type="button" class="btn btn-xs btn-default" data-expand="1">▼ ${__("Hammasini ochish")}</button>
						<button type="button" class="btn btn-xs btn-default" data-expand="0">▶ ${__("Hammasini yopish")}</button>
					</div>
				</div>
				<div class="bsh-card bsh-table ykz-table"></div>
			</div>
			<div class="bsh-card ykz-mapview" hidden>
				<div class="ykz-map"></div>
				<div class="ykz-maplist"></div>
			</div>
		`);
		// Bir nechta Order tanlash (2026-12-05): jadval, bosqichlar, Excel va xarita shu Order'lar bo'yicha.
		this.order_ctl = frappe.ui.form.make_control({
			parent: this.$root.find(".ykz-orders"),
			df: {
				fieldtype: "MultiSelectList",
				fieldname: "orders",
				placeholder: __("Barcha Order'lar"),
				get_data: (txt) => this.order_options(txt),
				onchange: () => {
					this.state.orders = (this.order_ctl.get_value() || []).slice();
					this.render();
					if (this.state.view === "map") this.load_map();
				},
			},
			render_input: true,
		});
		this.$root.on("click", ".ykz-views button", (e) => {
			this.state.view = $(e.currentTarget).data("view");
			this.$root.find(".ykz-views button").each((_i, b) => $(b).toggleClass("on", $(b).data("view") === this.state.view));
			this.$root.find(".ykz-tableview").prop("hidden", this.state.view !== "table");
			this.$root.find(".ykz-mapview").prop("hidden", this.state.view !== "map");
			if (this.state.view === "map") this.load_map();
		});
		this.$root.on("click", ".ykz-order", (e) => {
			if ($(e.target).closest("a, button").length) return; // havola / tarix — o'z ishi
			this.toggle_order($(e.currentTarget).data("order"));
		});
		this.$root.on("keydown", ".ykz-order", (e) => {
			if (e.key !== "Enter" && e.key !== " ") return;
			e.preventDefault();
			this.toggle_order($(e.currentTarget).data("order"));
		});
		this.$root.on("click", ".ykz-expand [data-expand]", (e) => {
			const open = $(e.currentTarget).data("expand") === 1;
			this.open = new Set(open ? this.groups(this.visible()).map((g) => g.order) : []);
			this.render();
		});
		this.$root.on("click", ".ykz-tarix", (e) => {
			e.preventDefault();
			this.show_history($(e.currentTarget).data("order"));
		});
		this.$root.on("click", ".ykz-route", (e) => {
			e.preventDefault();
			yk_route_dialog($(e.currentTarget).data("transit"), this.color_of($(e.currentTarget).data("order")));
		});
		this.$root.on("click", ".ykz-maplist [data-transit]", (e) => this.focus_truck($(e.currentTarget).data("transit")));
		this.$root.on("click", ".ykz-pop [data-route]", (e) => {
			e.preventDefault();
			yk_route_dialog($(e.currentTarget).data("route"), this.color_of($(e.currentTarget).data("order")));
		});
		this.$root.on("input", ".ykz-q", (e) => {
			this.state.q = e.target.value.trim().toLowerCase();
			this.render();
		});
		this.$root.on("change", ".ykz-client", (e) => {
			this.state.client = e.target.value;
			this.render();
		});
		this.$root.on("change", ".ykz-delivered", (e) => {
			this.state.delivered = e.target.checked;
			this.load();
		});
		this.$root.on("click", ".ykz-sort [data-sort]", (e) => {
			this.state.sort = $(e.currentTarget).data("sort");
			localStorage.setItem("ykz_sort", this.state.sort);
			this.render();
		});
		this.$root.on("click", "[data-compact]", () => {
			this.state.compact = !this.state.compact;
			localStorage.setItem("ykz_compact", this.state.compact ? "1" : "0");
			this.$root.toggleClass("ykz-compact", this.state.compact);
			this.render();
		});
		this.$root.on("click", ".ykz-stages button", (e) => {
			this.state.stage = $(e.currentTarget).data("stage") || "";
			this.render();
		});
	}

	load() {
		frappe
			.call("logistika.erp_for_logistics.yuklar_kuzatuvi.rows", { include_delivered: this.state.delivered ? 1 : 0 })
			.then((r) => {
				this.rows = (r.message && r.message.rows) || [];
				YK_READ = (r.message && r.message.ochish) || {};
				this.docs = {}; // hujjatlar ham yangilanadi (ochiqlari qayta yuklanadi)
				this.colors = {};
				this.rows.forEach((row) => {
					if (!(row.order in this.colors)) this.colors[row.order] = Object.keys(this.colors).length % YK_COLORS;
				});
				this.fill_clients();
				this.render();
				// Xarita ranglari jadvaldagi Order ranglari bilan bir xil bo'lishi uchun — jadvaldan keyin.
				if (this.state.view === "map") this.load_map();
			});
	}

	color_of(order) {
		if (!this.colors) this.colors = {};
		if (!(order in this.colors)) this.colors[order] = Object.keys(this.colors).length % YK_COLORS;
		return yk_css(YK_COLOR_VARS[this.colors[order]]);
	}

	// ---------- xarita ko'rinishi ----------
	load_map() {
		frappe.call("logistika.erp_for_logistics.yuklar_kuzatuvi.map_data").then((r) => {
			const data = r.message || { trucks: [] };
			data.trucks = (data.trucks || []).filter((t) => this.order_selected(t.order));
			const el = this.$root.find(".ykz-map")[0];
			if (!this.map) {
				this.map = L.map(el, { zoomControl: true });
				L.tileLayer(data.map.tiles, { maxZoom: 18, attribution: data.map.attribution || "" }).addTo(this.map);
				this.layer = L.layerGroup().addTo(this.map);
			}
			this.layer.clearLayers();
			this.markers = {};
			const bounds = [];
			data.trucks.forEach((t) => {
				const color = this.color_of(t.order);
				if (t.path.length > 1) L.polyline(t.path, { color, weight: 4, opacity: 0.85 }).addTo(this.layer);
				t.path.forEach((p) => bounds.push(p));
				if (t.destination) {
					L.circleMarker([t.destination.lat, t.destination.lng], { radius: 6, color: yk_css("--gray-600"), weight: 2, fillOpacity: 0.2 })
						.bindTooltip(esc(t.destination.text || __("Manzil")))
						.addTo(this.layer);
					bounds.push([t.destination.lat, t.destination.lng]);
				}
				if (t.live) {
					const m = L.circleMarker([t.live.lat, t.live.lng], { radius: 9, color: "#fff", weight: 3, fillColor: color, fillOpacity: 1 })
						.bindTooltip(esc(t.kz_truck), { permanent: true, direction: "top", offset: [0, -8], className: "ykz-tip" })
						.bindPopup(yk_popup(t))
						.addTo(this.layer);
					this.markers[t.transit] = m;
				}
			});
			this.$root.find(".ykz-maplist").html(
				`<div class="ykz-maphead">${__("Yo'lda: {0} ta KZ fura", [data.trucks.length])}</div>` +
					(data.trucks.length
						? data.trucks.map((t) => yk_card(t, this.color_of(t.order))).join("")
						: `<div class="bsh-empty">${__("Hozir yo'lda KZ fura yo'q")}</div>`)
			);
			setTimeout(() => {
				this.map.invalidateSize();
				if (bounds.length) this.map.fitBounds(bounds, { padding: [40, 40], maxZoom: 9 });
				else this.map.setView((frappe.boot.logistika_map || {}).center || [43, 70], 5);
			}, 50);
		});
	}

	focus_truck(transit) {
		const m = this.markers && this.markers[transit];
		if (!m) return yk_route_dialog(transit);
		this.map.flyTo(m.getLatLng(), Math.max(this.map.getZoom(), 8));
		m.openPopup();
	}

	fill_clients() {
		const clients = [...new Set(this.rows.map((r) => r.client).filter(Boolean))].sort();
		if (this.state.client && !clients.includes(this.state.client)) this.state.client = "";
		this.$root.find(".ykz-client").html(
			[`<option value="">${__("Barcha mijozlar")}</option>`]
				.concat(clients.map((c) => `<option value="${esc(c)}" ${c === this.state.client ? "selected" : ""}>${esc(c)}</option>`))
				.join("")
		);
	}

	order_options(txt) {
		const q = (txt || "").toLowerCase();
		const seen = {};
		this.rows.forEach((r) => {
			if (!seen[r.order] && (!this.state.client || r.client === this.state.client)) seen[r.order] = r.client || "";
		});
		return Object.keys(seen)
			.filter((o) => !q || o.toLowerCase().includes(q) || seen[o].toLowerCase().includes(q))
			.map((o) => ({ value: o, label: o, description: seen[o] }));
	}

	order_selected(order) {
		return !this.state.orders.length || this.state.orders.includes(order);
	}

	matches(r) {
		const s = this.state;
		if (s.client && r.client !== s.client) return false;
		if (!this.order_selected(r.order)) return false;
		if (!s.q) return true;
		const hay = [r.order, r.client, r.plate, r.order_detail, r.manzil, r.yuklash_joyi, ...(r.zavodlar || []), ...r.yuk.map((y) => y.nomi), ...r.kz.map((k) => k.truck)]
			.join(" ")
			.toLowerCase();
		return hay.includes(s.q);
	}

	visible() {
		// "Muammolar" (2026-12-12) — tashlab ketilgan qadami bor yuklar, bosqichidan qat'i nazar.
		const stage_ok = (r) => !this.state.stage || (this.state.stage === "muammo" ? (r.muammolar || []).length : r.bosqich === this.state.stage);
		return this.rows.filter((r) => this.matches(r) && stage_ok(r));
	}

	// Order bo'yicha guruhlar — sahifadagi tartibda (yangi Order'lar tepada).
	groups(rows) {
		const out = [];
		const by = {};
		rows.forEach((r) => {
			if (!by[r.order]) out.push((by[r.order] = { order: r.order, rows: [] }));
			by[r.order].rows.push(r);
		});
		// "Shoshilinch" (2026-12-14): muammoli, keyin kechikkan, keyin eng uzoq turgan Order'lar tepada.
		if (this.state.sort === "shoshilinch") {
			const score = (g) => {
				const active = g.rows.filter((r) => r.bosqich !== "yetkazildi");
				return [
					active.length ? 0 : 1,
					active.some((r) => (r.muammolar || []).length) ? 0 : 1,
					active.some((r) => (r.kun && r.kun.kech) || r.eta.kech) ? 0 : 1,
					-Math.max(0, ...active.map((r) => (r.kun ? r.kun.soni : 0))),
				];
			};
			const cmp = (a, b) => {
				const x = score(a), y = score(b);
				for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i];
				return 0;
			};
			return out.map((g, i) => [g, i]).sort((a, b) => cmp(a[0], b[0]) || a[1] - b[1]).map((p) => p[0]);
		}
		return out;
	}

	toggle_order(order) {
		if (this.open.has(order)) this.open.delete(order);
		else this.open.add(order);
		this.render();
	}

	render() {
		const base = this.rows.filter((r) => this.matches(r));
		// Bosqich tugmalari — Order soni (Order'ning biror yuki shu bosqichda).
		const orders_in = (stage) => new Set(base.filter((r) => !stage || r.bosqich === stage).map((r) => r.order)).size;
		// Muammoli yuklar soni — qizil: Xitoyda yo'lda — pekin list yo'q, KZ yo'lda — GPS offline/ulanmagan.
		const ALARMS = {
			xitoy_yolda: [["pekin_yoq"], __("pekin list yo'q")],
			omborda: [["tarozi_muammo"], __("tarozi farqi 10% dan ko'p")],
			kz_yolda: [["gps_offline", "tarozi_muammo"], __("GPS offline/ulanmagan yoki tarozi farqi")],
		};
		const alarm = (stage) => {
			const [fields, label] = ALARMS[stage] || [];
			const n = fields ? base.filter((r) => r.bosqich === stage && fields.some((f) => r[f])).length : 0;
			return n ? ` <span class="ykz-alarm" title="${esc(label)}: ${n}">${n}</span>` : "";
		};
		const stages = Object.keys(YK_STAGES).filter((s) => s !== "yetkazildi" || this.state.delivered);
		this.$root.find(".ykz-sort [data-sort]").each((_i, b) => $(b).toggleClass("on", $(b).data("sort") === this.state.sort));
		this.$root.find(".ykz-compact-btn").toggleClass("btn-primary", this.state.compact).toggleClass("btn-default", !this.state.compact);
		// Qisqa ko'rsatkichlar (2026-12-14): har bosqichda nechta fura, necha tonna, o'rtacha necha kun.
		this.$root.find(".ykz-kpi").html(
			stages
				.filter((s) => s !== "yetkazildi")
				.map((s) => {
					const list = base.filter((r) => r.bosqich === s);
					const days = list.filter((r) => r.kun).map((r) => r.kun.soni);
					const avg = days.length ? Math.round(days.reduce((a, b) => a + b, 0) / days.length) : null;
					const late = list.filter((r) => r.kun && r.kun.kech).length;
					return `<div class="ykz-kpi-card">
						<div class="ykz-kpi-title">${YK_STAGES[s]}</div>
						<div class="ykz-kpi-num">${__("{0} fura", [list.length])} · ${fmt_num(list.reduce((a, r) => a + flt(r.tonna), 0))} t</div>
						<small>${avg == null ? "—" : __("o'rtacha {0} kun", [avg])}${late ? ` · <span class="bsh-red">${__("{0} ta kech", [late])}</span>` : ""}</small>
					</div>`;
				})
				.join("")
		);
		this.$root.find(".ykz-stages").html(
			[`<button type="button" data-stage="" class="${this.state.stage ? "" : "on"}">${__("Hammasi")} · ${orders_in("")}</button>`]
				.concat(
					(() => {
						const n = new Set(base.filter((r) => (r.muammolar || []).length).map((r) => r.order)).size;
						return n || this.state.stage === "muammo"
							? [`<button type="button" data-stage="muammo" class="ykz-muammo-btn ${this.state.stage === "muammo" ? "on" : ""}" title="${__("Jarayonda tashlab ketilgan qadami bor Order'lar")}">⛔ ${__("Muammolar")} · ${n}</button>`]
							: [];
					})()
				)
				.concat(
					stages.map(
						(s) =>
							`<button type="button" data-stage="${s}" class="${this.state.stage === s ? "on" : ""}">${YK_STAGES[s]} · ${orders_in(s)}${alarm(s)}</button>`
					)
				)
				.join("")
		);
		const groups = this.groups(this.visible());
		if (!groups.length) {
			this.$root.find(".ykz-table").html(`<div class="bsh-empty">${__("Yuk topilmadi")}</div>`);
			return;
		}
		// Qidiruv / bitta Order tanlansa — topilganlari o'zi ochiladi.
		const auto = (this.state.q || this.state.orders.length) && groups.length <= 5;
		this.$root.find(".ykz-table").html(`
			<table class="ykz-orders-table">
				<thead><tr>
					<th>${__("Order")}</th>
					<th>${__("Keyingi qadam · mas'ul")}</th>
					<th>${__("Necha kun")}</th>
					<th>${__("Hali yo'lga chiqmadi")}</th>
					<th>${__("Yo'lda")}</th>
					<th>${__("Omborda qabul")}</th>
					<th>${__("Ortish plani")}</th>
					<th>${__("Mashina kirish")}</th>
					<th>${__("Ortildi")}</th>
					<th>${__("LD")}</th>
					<th>${__("Yo'lga chiqdi")}</th>
					<th>${__("Oxirgi joyi")}</th>
					<th>${__("Qayerga")}</th>
					<th>${__("Qachon")}</th>
				</tr></thead>
				<tbody>${groups.map((g) => this.order_html(g, auto || this.open.has(g.order))).join("")}</tbody>
			</table>`);
		groups.filter((g) => auto || this.open.has(g.order)).forEach((g) => this.load_docs(g.order));
	}

	// Order qatori (yopiq holatda ham to'liq xulosa) + ochilsa — Xitoy furalar va hujjatlar.
	order_html(g, open) {
		const rows = g.rows;
		const first = rows[0];
		const color = `ykz-c${this.colors[g.order] || 0}`;
		const alarms = [
			rows.some((r) => r.pekin_yoq) ? `<span class="ykz-nopekin-tag">⚠ ${__("pekin list yo'q")}</span>` : "",
			rows.some((r) => r.gps_offline) ? `<span class="ykz-gps-off">📡 ${__("GPS offline")}</span>` : "",
			rows.some((r) => r.tarozi_muammo) ? `<span class="ykz-scale">⚖️ ${__("Tarozi farqi")}</span>` : "",
			muammo_tag(rows),
		].filter(Boolean);
		const tonna = rows.reduce((a, r) => a + flt(r.tonna), 0);
		const kub = rows.reduce((a, r) => a + flt(r.kub), 0);
		const all_fakt = rows.every((r) => r.fakt);
		const delivered = rows.every((r) => r.eta.fakt);
		const eta = delivered
			? { sana: rows.map((r) => r.eta.sana).sort().pop(), fakt: true, kech_kun: Math.max(...rows.map((r) => r.eta.kech_kun || 0)) }
			: (rows.find((r) => !r.eta.fakt) || first).eta;
		const eta_html = eta_cell(eta);
		const zavodlar = [...new Set(rows.flatMap((r) => r.zavodlar || []))];
		const info = [
			first.yuklash_joyi ? `<small title="${__("Yuk qayerdan yuklanadi")}">📍 ${esc(first.yuklash_joyi)}</small>` : "",
			zavodlar.length ? `<small title="${__("Zavod")}">🏭 ${esc(zavodlar.join(", "))}</small>` : "",
		].join("");
		const head = `
			<tr class="ykz-order ${color} ${alarms.length ? "ykz-order-alarm" : ""} ${delivered ? "ykz-done" : ""}" data-order="${esc(g.order)}" tabindex="0" aria-expanded="${open ? "true" : "false"}">
				<td class="ykz-first"><span class="ykz-caret">${open ? "▼" : "▶"}</span>
					<a href="/app/order/${encodeURIComponent(g.order)}">${esc(g.order)}</a>
					<a href="#" class="ykz-tarix" data-order="${esc(g.order)}" title="${__("Order tarixi: har bir hujjat va bosqich, sana-vaqt")}">🕒</a>
					<small>${esc(first.client || "")}</small>${first.telegram ? "" : `<small class="ykz-notg">✈️ ${__("Telegram ulanmagan")}</small>`}
					${flags_html(first.belgilar)}${info}
					<small>${fmt_num(tonna)} t · ${fmt_num(kub)} m³ · ${all_fakt ? __("fakt (pekin list)") : __("taxminiy")}</small>
					${alarms.length ? `<div class="ykz-alarms">${alarms.join(" ")}</div>` : ""}</td>
				<td class="ykz-next">${next_cell(rows)}</td>
				<td class="ykz-days">${days_cell(rows)}</td>
				${head_cells(rows)}
				<td>${first.manzil ? esc(first.manzil) : `<span class="ykz-muted">—</span>`}</td>
				<td>${eta_html}</td>
			</tr>`;
		if (!open) return head;
		return `${head}
			<tr class="ykz-inner ${color}"><td colspan="14">
				<div class="ykz-inner-wrap">
					<div class="ykz-inner-title">🚚 ${__("Xitoy furalar")} · ${rows.length}</div>
					<table class="ykz-trucks">
						<thead><tr>
							<th>${__("Xitoy fura")}</th>
							<th>${__("Qayerda")}</th>
							<th>${__("Boradigan ombor")}</th>
							<th>${__("Yuk")}</th>
							<th>${__("Miqdori")}</th>
							<th>${__("KZ fura · omborga kirishi")}</th>
							<th>${__("Ichki deklaratsiya")}</th>
							<th>${__("ED (Xitoy eksport)")}</th>
							<th>${__("Tashqi hujjat")}</th>
							<th>${__("KZ yo'lga chiqdi")}</th>
							<th>${__("KZ oxirgi joyi")}</th>
						</tr></thead>
						<tbody>${rows.map((r) => this.row_html(r)).join("")}</tbody>
					</table>
					<div class="ykz-docs" data-order="${esc(g.order)}">${this.docs[g.order] ? docs_html(this.docs[g.order]) : `<div class="ykz-muted">${__("Hujjatlar yuklanmoqda...")}</div>`}</div>
				</div>
			</td></tr>`;
	}

	load_docs(order) {
		if (this.docs[order]) return;
		frappe.call("logistika.erp_for_logistics.yuklar_kuzatuvi.hujjatlar", { order }).then((r) => {
			this.docs[order] = r.message || [];
			this.$root.find(`.ykz-docs[data-order="${CSS.escape(order)}"]`).html(docs_html(this.docs[order]));
		});
	}

	// Order tarixi (2026-12-01): har bir hujjat va bosqich o'zgarishi — sana-vaqt, kim.
	show_history(order) {
		frappe.call("logistika.erp_for_logistics.order_tarixi.timeline", { order }).then((r) => {
			const events = r.message || [];
			const body = events.length
				? `<table class="table table-bordered table-sm"><thead><tr><th>${__("Sana va vaqt")}</th><th>${__("Hujjat")}</th><th>${__("Hodisa")}</th><th>${__("Kim")}</th></tr></thead><tbody>${events
						.map(
							(e) => `<tr><td style="white-space:nowrap">${esc(frappe.datetime.str_to_user(e.vaqt))}</td>
							<td><a href="/app/${frappe.router.slug(e.doctype)}/${encodeURIComponent(e.name)}">${esc(e.doctype_label)} · ${esc(e.name)}</a></td>
							<td>${esc(e.hodisa)}</td><td>${esc(e.kim || "")}</td></tr>`
						)
						.join("")}</tbody></table>`
				: `<div class="text-muted">${__("Tarix yo'q")}</div>`;
			const d = new frappe.ui.Dialog({ title: __("{0} — tarix", [order]), size: "extra-large", fields: [{ fieldtype: "HTML", fieldname: "body" }] });
			d.fields_dict.body.$wrapper.html(body);
			d.show();
		});
	}

	// Ochilgan Order ichida — bitta Xitoy fura yuki; bir nechta KZ furaga bo'lingan bo'lsa KZ ustunlari qator-qator.
	row_html(r) {
		const lines = r.kz.length ? r.kz : [null];
		const span = lines.length > 1 ? ` rowspan="${lines.length}"` : "";
		return lines
			.map((k, i) => {
				const head =
					i === 0
						? `
					<td${span}>${doc_link("Order Detail", r.order_detail, esc(r.plate || "—"))}<small>${esc(r.order_detail)}</small><small>${YK_STAGES[r.bosqich]}</small>${r.keyingi ? `<small class="ykz-next-small">➡ ${esc(r.keyingi.qadam)} · ${esc(r.keyingi.masul)}</small>` : ""}${r.kun ? `<small class="${r.kun.kech ? "bsh-red" : ""}">⏱ ${__("{0} kun", [r.kun.soni])}</small>` : ""}${muammo_list(r)}</td>
					<td${span}>${where(r.qayerda)}</td>
					<td${span}>${r.ombor ? `<span class="bsh-pill">${esc(r.ombor)}</span>` : `<span class="ykz-muted">—</span>`}</td>
					<td${span}>${r.pekin_yoq ? `<span class="ykz-nopekin-tag">⚠ ${__("pekin list yo'q")}</span>` : cargo(r.yuk)}${(r.zavodlar || []).length ? `<small>🏭 ${esc(r.zavodlar.join(", "))}</small>` : ""}</td>
					<td${span} class="ykz-num">${fmt_num(r.tonna)} t · ${fmt_num(r.kub)} m³<small>${r.fakt ? __("fakt (pekin list)") : __("taxminiy")}</small></td>`
						: "";
				const h = (k && k.hujjat) || {};
				const kz_cells = k
					? `
					<td>${scale_badge(k.tarozi_farq)}${k.transit ? `<a href="#" class="ykz-route" data-transit="${esc(k.transit)}" data-order="${esc(r.order)}" title="${__("Yo'lni xaritada ko'rish")}">${esc(k.truck)} 🗺</a>` : esc(k.truck)}${k.reja ? ` <span class="bsh-pill">${__("reja")}</span>` : ""}${k.toldirish != null ? ` <span class="bsh-pill ${k.toldirish > 100 ? "red" : "blue"}" title="${__("KZ fura to'lishi (biriktirilgan Xitoy furalar)")}">${fmt_num(k.toldirish)}%</span>` : ""}<small>${k.kirish ? __("Omborga: {0}", [date(k.kirish)]) : __("kirish sanasi yo'q")}</small>${k.ortdi ? `<small>${__("Ortdi: {0}", [esc(k.ortdi)])}</small>` : ""}${kz_links(h)}</td>`
					: `<td class="ykz-muted">—</td>`;
				const ichki = i === 0 ? `<td${span}>${r.ichki ? doc_link("Ichki Deklaratsiya", r.ichki, `<span class="bsh-green">✓ ${esc(r.ichki)}</span>`) : `<span class="ykz-muted">—</span>`}</td>` : "";
				const docs = k
					? `
					<td>${k.xeh_mijozda ? `<span class="ykz-muted">${__("Mijozda")}</span>` : k.xeh ? xep_link(h, pill(k.xeh)) : `<span class="ykz-muted">—</span>`}</td>
					<td>${k.ld ? `${doc_link("Logistic Documentation", h.ld, pill(k.ld))}<small>CMR ${k.ed ? "✓" : "—"}${k.ed_mijozda ? ` · ${__("ED mijozda")}` : ` · ED ${k.ed_tayyor ? "✓" : "—"}`}</small>` : k.ed_mijozda ? `<small class="ykz-muted">${__("ED/CMR mijozda")}</small>` : `<span class="ykz-muted">—</span>`}</td>
					<td>${k.chiqdi ? doc_link("KZ Transit", h.transit, date(k.chiqdi)) : h.transit ? doc_link("KZ Transit", h.transit, esc(h.transit)) : `<span class="ykz-muted">—</span>`}</td>
					<td>${k.joy ? `${esc(k.joy)}<small>${date(k.joy_sana)}</small>` : `<span class="ykz-muted">—</span>`}${gps_badge(k)}</td>`
					: `<td class="ykz-muted">—</td><td class="ykz-muted">—</td><td class="ykz-muted">—</td><td class="ykz-muted">—</td>`;
				const cls = [(r.muammolar || []).length ? "ykz-muammo" : "", r.pekin_yoq ? "ykz-nopekin" : "", r.gps_offline ? "ykz-offline" : "", i > 0 ? "ykz-cont" : "", r.bosqich === "yetkazildi" ? "ykz-done" : ""].join(" ");
				return `<tr class="${cls}">${head}${kz_cells}${ichki}${docs}</tr>`;
			})
			.join("");
	}

	export() {
		const rows = this.visible();
		const data = [
			[__("Order"), __("Mijoz"), __("Xitoy fura"), __("Bosqich"), __("Qayerda"), __("Boradigan ombor"), __("Yuk"), __("Tonna"), __("Kub"),
				__("KZ fura"), __("Omborga kirishi"), __("Ichki deklaratsiya"), __("ED (Xitoy eksport)"), __("Tashqi hujjat"),
				__("KZ yo'lga chiqdi"), __("KZ oxirgi joyi"), __("Yetib borish"), __("Necha kun kech"), __("Yetkazish manzili"),
				__("Zavod"), __("Yuk qayerdan yuklanadi"), __("Belgilar"),
				__("Muammolar"), __("Keyingi qadam"), __("Mas'ul"), __("Necha kun")],
		];
		rows.forEach((r) => {
			(r.kz.length ? r.kz : [{}]).forEach((k) => {
				data.push([
					r.order, r.client || "", r.plate, YK_STAGES[r.bosqich], where_text(r.qayerda), r.ombor || "",
					r.yuk.map((y) => `${y.nomi} (${y.soni})`).join("; "), r.tonna, r.kub,
					k.truck || "", k.kirish || "", r.ichki || "", k.xeh || "", k.ld || "",
					k.chiqdi || "", k.joy || "", r.eta.sana ? `${r.eta.sana}${r.eta.fakt ? "" : " (" + __("reja") + ")"}` : "",
					r.eta.kech_kun || "", r.manzil || "",
					(r.zavodlar || []).join(", "), r.yuklash_joyi || "", (r.belgilar || []).map((b) => YK_FLAGS[b][1]).join(", "),
					(r.muammolar || []).map((m) => m.matn).join("; "), r.keyingi ? r.keyingi.qadam : "", r.keyingi ? r.keyingi.masul : "",
					r.kun ? r.kun.soni : "",
				]);
			});
		});
		frappe.tools.downloadify(data, null, "yuklar_kuzatuvi");
	}
}

// Order belgilari (2026-12-11): xavfli yuk, zavod o'zi yetkazadi, sborniy zakaz.
const YK_FLAGS = {
	xavfli_yuk: ["☢", __("Xavfli yuk (opasniy gruz)"), "red"],
	zavod_yetkazadi: ["🏭", __("Zavod o'zi yetkazadi"), "blue"],
	sborniy_zakaz: ["📦", __("Sborniy zakaz"), "orange"],
};

function flags_html(belgilar) {
	return (belgilar || []).length
		? `<div class="ykz-flags">${belgilar.map((b) => `<span class="bsh-pill ${YK_FLAGS[b][2]}">${YK_FLAGS[b][0]} ${YK_FLAGS[b][1]}</span>`).join(" ")}</div>`
		: "";
}

// Yetib borish: sana + reja / fakt; kechiksa — necha kun (2026-12-11).
function eta_cell(eta) {
	if (!eta.sana) return `<span class="ykz-muted">—</span>`;
	const kech = eta.kech_kun > 0 ? `<small class="bsh-red">${__("{0} kun kech", [eta.kech_kun])}</small>` : "";
	return eta.fakt
		? `<span class="bsh-green">✓ ${date(eta.sana)}</span><small>${__("fakt")}</small>${kech}`
		: `<span class="${kech ? "bsh-red" : ""}">${date(eta.sana)}</span>${kech || `<small>${__("reja")}</small>`}`;
}

// Order qatori bosqichlari (2026-12-12): Xitoy furalar — zavodda / yo'lda / omborda; ortish rejasi; KZ fura —
// omborga kirish, ortildi (kim), LD, yo'lga chiqdi, oxirgi slijeniya. Har birida hujjat havolasi.
function head_cells(rows) {
	const none = `<span class="ykz-muted">—</span>`;
	const td = (items) => `<td class="ykz-stage">${items.length ? items.join("") : none}</td>`;
	const plate = (r) => doc_link("Order Detail", r.order_detail, esc(r.plate || "—"));
	const china = (turi) => rows.filter((r) => r.qayerda.turi === turi);
	const zavodda = china("zavodda").map(
		(r) => `<div>${plate(r)}${r.qayerda.reja ? `<small>${__("chiqish rejasi: {0}", [date(r.qayerda.reja)])}</small>` : ""}</div>`
	);
	const yolda = china("yolda").map(
		(r) =>
			`<div>${plate(r)}${
				r.qayerda.joy
					? `<small>📍 ${esc(r.qayerda.joy)} · ${date(r.qayerda.joy_sana)}</small>`
					: r.qayerda.reja
					? `<small>${__("kelish rejasi: {0}", [date(r.qayerda.reja)])}</small>`
					: ""
			}</div>`
	);
	const ombor = china("ombor").map(
		(r) => `<div>${doc_link("Warehouse Intake", r.qayerda.wi, esc(r.plate || "—"))}<small>${esc(r.qayerda.ombor || "")} · ${date(r.qayerda.sana)}</small></div>`
	);
	const plans = {};
	rows.forEach((r) => (r.rejalar || []).forEach((p) => (plans[p.name] = p)));
	const reja = Object.values(plans).map((p) => `<div>${doc_link("KZ Ortish Rejasi", p.name, esc(p.name))}<small>${esc(__(p.holat || ""))}</small></div>`);
	// KZ fura bir nechta Xitoy fura yukini oladi — bitta marta; ortilgan qator rejadagidan ustun.
	const kz = {};
	rows.forEach((r) =>
		r.kz.forEach((k) => {
			const cur = kz[k.truck];
			const ortish = [...((cur && cur.ortish) || []), ...((k.hujjat && k.hujjat.ortish) || [])];
			kz[k.truck] = { ...(cur && !(cur.reja && !k.reja) ? cur : k), ortish: ortish.filter((o, i) => ortish.findIndex((x) => x.name === o.name) === i) };
		})
	);
	const trucks = Object.values(kz);
	const order = rows[0].order;
	const h = (k) => k.hujjat || {};
	const kirish = trucks.map(
		(k) => `<div>${doc_link("Truck Dispatch", h(k).td, `🚛 ${esc(k.truck)}`)}<small>${k.kirish ? __("Omborga: {0}", [date(k.kirish)]) : __("kirish sanasi yo'q")}</small></div>`
	);
	const ortildi = trucks
		.filter((k) => !k.reja)
		.map(
			(k) =>
				`<div>${k.ortish.length ? k.ortish.map((o) => doc_link(o.doctype, o.name, esc(o.name))).join("<br>") : esc(k.truck)}<small>${esc(k.truck)}${
					k.ortdi ? " · " + __("Ortdi: {0}", [esc(k.ortdi)]) : ""
				}</small></div>`
		);
	const ld = trucks
		.filter((k) => k.ld || k.ed_mijozda)
		.map((k) => `<div>${k.ld ? doc_link("Logistic Documentation", h(k).ld, pill(k.ld)) : `<span class="ykz-muted">${__("ED/CMR mijozda")}</span>`}<small>${esc(k.truck)}</small></div>`);
	const chiqdi = trucks.filter((k) => k.chiqdi).map((k) => `<div>${doc_link("KZ Transit", h(k).transit, date(k.chiqdi))}<small>${esc(k.truck)}</small></div>`);
	const joy = trucks
		.filter((k) => k.joy || k.gps)
		.map(
			(k) =>
				`<div>${k.joy ? esc(k.joy) : ""}${
					k.transit ? ` <a href="#" class="ykz-route" data-transit="${esc(k.transit)}" data-order="${esc(order)}" title="${__("Yo'lni xaritada ko'rish")}">🗺</a>` : ""
				}<small>${k.joy_sana ? date(k.joy_sana) + " · " : ""}${esc(k.truck)}</small>${gps_badge(k)}</div>`
		);
	return [zavodda, yolda, ombor, reja, kirish, ortildi, ld, chiqdi, joy].map(td).join("");
}

// Keyingi qadam · mas'ul va necha kun (2026-12-14): Order qatorida — yetkazilmagan yuklarning takrorsiz qadamlari va
// eng uzoq turgani (me'yordan oshsa qizil).
function next_cell(rows) {
	const seen = new Set();
	const steps = rows
		.filter((r) => r.keyingi)
		.map((r) => r.keyingi)
		.filter((k) => {
			const key = `${k.qadam}|${k.masul}`;
			if (seen.has(key)) return false;
			seen.add(key);
			return true;
		});
	return steps.length
		? steps.map((k) => `<div class="ykz-step">➡ ${esc(k.qadam)}<small>👤 ${esc(k.masul)}</small></div>`).join("")
		: `<span class="ykz-muted">—</span>`;
}

function days_cell(rows) {
	const list = rows.filter((r) => r.kun);
	if (!list.length) return `<span class="ykz-muted">—</span>`;
	const top = list.reduce((a, r) => (r.kun.kech && !a.kun.kech) || (r.kun.kech === a.kun.kech && r.kun.soni > a.kun.soni) ? r : a);
	return `<span class="ykz-daybadge ${top.kun.kech ? "late" : ""}">${__("{0} kun", [top.kun.soni])}</span><small>${YK_STAGES[top.bosqich]}</small>`;
}

// Muammolar (2026-12-12): jarayonda tashlab ketilgan qadam — Order qatorida soni, Xitoy fura qatorida ro'yxati (qizil).
function muammo_tag(rows) {
	const all = [...new Set(rows.flatMap((r) => (r.muammolar || []).map((m) => m.matn)))];
	return all.length ? `<span class="ykz-muammo-tag" title="${esc(all.join("\n"))}">⛔ ${__("{0} ta muammo", [all.length])}</span>` : "";
}

function muammo_list(r) {
	const list = r.muammolar || [];
	return list.length ? `<div class="ykz-muammo-list">${list.map((m) => `<div>⛔ ${esc(m.matn)}</div>`).join("")}</div>` : "";
}

// Hujjatga havola (2026-12-11): sahifadan har hujjatni yangi oynada ochib, o'sha yerda boshqarish.
// Xitoy eksport (2026-12-12): ish paketda yuradi — paket bo'lsa paketga, bo'lmasa (eski yozuv) zavod hujjatiga (XEH).
function xep_link(h, label) {
	return h.xep ? doc_link("Xitoy Eksport Paketi", h.xep, label) : doc_link("Xitoy Eksport Hujjati", h.xeh, label);
}

function doc_link(doctype, name, label) {
	if (!name) return label || "";
	const title = esc(`${__(doctype)} · ${name}`);
	if (!YK_READ[doctype]) return `<span title="${title}">${label || esc(name)}</span>`;
	return `<a class="ykz-doc" href="/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}" target="_blank" title="${title}">${label || esc(name)}</a>`;
}

// KZ fura hujjatlari: Truck Dispatch, KZ ortish rejasi, ortish (KZ Truck Loading / Peregruz).
function kz_links(h) {
	const chip = (doctype, name, icon) => doc_link(doctype, name, `<span class="ykz-chip">${icon} ${esc(name)}</span>`);
	const links = [
		chip("Truck Dispatch", h.td, "🚛"),
		chip("KZ Ortish Rejasi", h.reja, "📋"),
		...(h.ortish || []).map((o) => chip(o.doctype, o.name, "📦")),
		h.xep ? chip("Xitoy Eksport Paketi", h.xep, "🇨🇳") : chip("Xitoy Eksport Hujjati", h.xeh, "🇨🇳"), // 2026-12-12: paket, yo'q bo'lsa XEH
		chip("Logistic Documentation", h.ld, "📑"),
	].filter(Boolean);
	return links.length ? `<div class="ykz-links">${links.join("")}</div>` : "";
}

function esc(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

function date(v) {
	return v ? esc(frappe.datetime.str_to_user(String(v).slice(0, 10))) : "";
}

function fmt_num(v) {
	return esc(format_number(v || 0, null, 2));
}

function pill(status) {
	const done = ["Yakunlandi"].includes(status);
	const bad = ["Qo'shimcha hujjat kerak", "Hujjat yetishmaydi"].includes(status);
	return `<span class="bsh-pill ${done ? "green" : bad ? "red" : ""}">${esc(__(status))}</span>`;
}

// Order hujjatlari (2026-12-11): tur bo'yicha guruh — raqam, holati, kim qachon yaratdi, kim oxirgi o'zgartirdi.
// Pul ko'rsatilmaydi (server faqat shu maydonlarni beradi).
function docs_html(docs) {
	if (!docs.length) return `<div class="ykz-muted">${__("Hujjat yo'q")}</div>`;
	const when = (v) => (v ? esc(frappe.datetime.str_to_user(String(v).slice(0, 16))) : "");
	const groups = [];
	docs.forEach((d) => {
		const last = groups[groups.length - 1];
		if (last && last.doctype === d.doctype) last.items.push(d);
		else groups.push({ doctype: d.doctype, label: d.doctype_label, items: [d] });
	});
	const state = (d) => {
		const done = ["Yakunlandi", "Yakunlangan", "Клиент получил"].includes(d.holat_asl);
		const main = d.holat ? `<span class="bsh-pill ${done ? "green" : ""}">${esc(d.holat)}</span>` : "";
		const doc = d.tasdiq ? `<small class="${d.tasdiq === __("Bekor qilingan") ? "bsh-red" : ""}">${esc(d.tasdiq)}</small>` : "";
		return main || doc ? main + doc : `<span class="ykz-muted">—</span>`;
	};
	const body = groups
		.map(
			(g) => `<tr class="ykz-docs-group"><td colspan="5">${esc(g.label)} · ${g.items.length}</td></tr>` +
				g.items
					.map(
						(d) => `<tr>
							<td>${d.ochish ? `<a href="/app/${frappe.router.slug(d.doctype)}/${encodeURIComponent(d.name)}" target="_blank">${esc(d.name)}</a>` : esc(d.name)}</td>
							<td>${state(d)}</td>
							<td>${d.malumot ? esc(d.malumot) : `<span class="ykz-muted">—</span>`}</td>
							<td>${esc(d.yaratdi)}<small>${when(d.yaratilgan)}</small></td>
							<td>${esc(d.ozgartirdi)}<small>${when(d.ozgargan)}</small></td>
						</tr>`
					)
					.join("")
		)
		.join("");
	return `<div class="ykz-inner-title">📄 ${__("Hujjatlar")} · ${docs.length}</div>
		<table class="ykz-docs-table">
			<thead><tr><th>${__("Hujjat")}</th><th>${__("Holati")}</th><th>${__("Ma'lumot")}</th><th>${__("Kim yaratdi")}</th><th>${__("Oxirgi o'zgarish")}</th></tr></thead>
			<tbody>${body}</tbody>
		</table>`;
}

// Oxirgi ichki logistika joyi (kunlik kuzatuv) va qaysi omborga tushadi.
function where(q) {
	const last = q.joy ? `<div class="ykz-lastloc">📍 ${esc(q.joy)}</div><small>${date(q.joy_sana)}</small>` : "";
	if (q.turi === "ombor")
		return `${last}${doc_link("Warehouse Intake", q.wi, `<span class="bsh-pill green">${esc(q.ombor || __("Omborda"))}</span>`)}<small>${__("Tushdi: {0}", [date(q.sana)])}</small>${
			q.tushirdi ? `<small>${__("Tushirdi: {0}", [esc(q.tushirdi)])}</small>` : ""
		}${scale_badge(q.tarozi_farq)}${intake_info(q)}`;
	if (q.turi === "yolda")
		return `${last || `<span class="ykz-muted">${__("joy kiritilmagan")}</span>`}<small>${q.reja ? __("kelish rejasi: {0}", [date(q.reja)]) : ""}</small>`;
	return `<span class="bsh-pill">${__("Zavodda")}</span><small>${q.reja ? __("chiqish rejasi: {0}", [date(q.reja)]) : ""}</small>`;
}

function where_text(q) {
	if (q.turi === "ombor") return `${q.ombor || ""} (${q.sana || ""})`;
	if (q.turi === "yolda") return `${q.joy || ""} (${q.joy_sana || q.sana || ""})`;
	return __("Zavodda");
}

// Yo'ldagi KZ fura GPS signali yo'q — qator qizil miltillaydi, katakda sabab.
function gps_badge(k) {
	if (k.gps === "offline")
		return `<div class="ykz-gps-off">📡 ${__("GPS offline")}</div><small>${
			k.gps_vaqt ? __("Oxirgi signal") + ": " + esc(yk_time(k.gps_vaqt)) : __("signal hali kelmagan")
		}</small>`;
	if (k.gps === "yoq") return `<div class="ykz-gps-off">📡 ${__("GPS ulanmagan")}</div><small>${__("Truck Dispatch'da GPS qurilma ID yo'q")}</small>`;
	return "";
}

// Tarozi va hisob (pekin list / ortilgan) farqi 10% dan oshsa — qizil.
// Omborga qabul tarozisi va tushirish rasmlari (2026-12-16: 卸货重量及照片).
function intake_info(q) {
	const t = (v) => `${fmt_num(v)} t`;
	const w = [];
	if (q.kirish_vazni) w.push(`${__("Kirish")}: ${t(q.kirish_vazni)}`);
	if (q.chiqish_vazni) w.push(`${__("Chiqish")}: ${t(q.chiqish_vazni)}`);
	if (q.tarozi_yuk_vazni) w.push(`<b>${__("Yuk")}: ${t(q.tarozi_yuk_vazni)}</b>`);
	const weights = w.length ? `<small class="ykz-weigh">⚖️ ${w.join(" · ")}</small>` : "";
	// Rasm fayllari Warehouse Intake'ni o'qiy oladiganlarga ochiladi.
	const photos = YK_READ["Warehouse Intake"] && (q.rasmlar || []).length
		? `<div class="ykz-photos">${q.rasmlar
				.map((p) => `<a href="${esc(p.rasm)}" target="_blank" title="${esc(__(p.bosqich || ""))}"><img src="${esc(p.rasm)}" loading="lazy" alt="${esc(__(p.bosqich || ""))}"></a>`)
				.join("")}</div>`
		: "";
	return weights + photos;
}

function scale_badge(farq) {
	if (farq == null || Math.abs(farq) <= 10) return "";
	return `<div class="ykz-scale" title="${esc(__("Tarozi bo'yicha yuk hisobdagidan farq qiladi"))}">⚖️ ${__("Tarozi farqi")} ${farq > 0 ? "+" : ""}${Math.round(farq)}%</div>`;
}

function cargo(items) {
	if (!items.length) return `<span class="ykz-muted">${__("pekin list yo'q")}</span>`;
	const shown = items.slice(0, 2).map((y) => `<div class="bsh-clip">${esc(y.nomi)} — ${fmt_num(y.soni)}</div>`);
	const all = items.map((y) => `${y.nomi} — ${y.soni}`).join("\n");
	const more = items.length > 2 ? `<small title="${esc(all)}">${__("yana {0} ta mahsulot", [items.length - 2])}</small>` : "";
	return shown.join("") + more;
}

// ---------- xarita yordamchilari ----------
function yk_css(variable) {
	return getComputedStyle(document.documentElement).getPropertyValue(variable).trim() || "#2490ef";
}

function yk_time(t) {
	// Traccar vaqti — mintaqa belgisi bilan (UTC), brauzer vaqtida ko'rsatiladi.
	return t ? moment(t).format("DD.MM.YYYY HH:mm") : "";
}

function yk_server_time(v) {
	// ERP vaqti (server mintaqasida, belgisiz) — ERP'ning o'z formatida.
	return v ? frappe.datetime.str_to_user(String(v).slice(0, 19)) : "";
}

function yk_signal(live) {
	if (!live) return `<span class="ykz-muted">${__("GPS ma'lumoti yo'q")}</span>`;
	return `<span class="${live.fresh ? "" : "bsh-red"}" title="${esc(yk_time(live.time))}">${__("Oxirgi signal")}: ${esc(moment(live.time).fromNow())}</span>`;
}

function yk_km(t) {
	const parts = [];
	if (t.km_done != null) parts.push(__("{0} km yurdi", [t.km_done]));
	if (t.km_left != null) parts.push(__("~{0} km qoldi", [t.km_left]));
	if (t.percent != null) parts.push(`${t.percent}%`);
	return parts.join(" · ");
}

function yk_popup(t) {
	return `<div class="ykz-pop">
		<b>${esc(t.kz_truck)}</b> · <a href="/app/order/${encodeURIComponent(t.order)}">${esc(t.order)}</a><br>
		${esc(t.client || "")}<br>
		${t.departed ? __("Yo'lga chiqdi: {0}", [yk_server_time(t.departed)]) + "<br>" : ""}
		${yk_km(t)}${yk_km(t) ? "<br>" : ""}
		${t.live ? __("Tezlik: {0} km/soat", [Math.round((t.live.speed || 0) * YK_KNOT)]) + "<br>" : ""}
		${yk_signal(t.live)}<br>
		<a href="#" data-route="${esc(t.transit)}" data-order="${esc(t.order)}">${__("Yo'lni batafsil ko'rish")} →</a>
	</div>`;
}

function yk_card(t, color) {
	return `<button type="button" class="ykz-truck" data-transit="${esc(t.transit)}" style="--ykz-color: ${color}">
		<b>${esc(t.kz_truck)}</b><span>${esc(t.order)} · ${esc(t.client || "")}</span>
		<small>${yk_km(t) || "&nbsp;"}</small>
		<small>${yk_signal(t.live)}</small>
	</button>`;
}

function yk_route_dialog(transit, color) {
	frappe.call("logistika.erp_for_logistics.yuklar_kuzatuvi.truck_route", { transit }).then((r) => {
		const t = r.message;
		color = color || yk_css("--blue-500");
		const d = new frappe.ui.Dialog({ title: `${t.kz_truck} — ${t.order}`, size: "extra-large", fields: [{ fieldtype: "HTML", fieldname: "body" }] });
		const has = t.points.length > 0;
		d.fields_dict.body.$wrapper.html(`
			<div class="ykz-routehead">
				<div><small>${__("Mijoz")}</small><b>${esc(t.client || "—")}</b></div>
				<div><small>${__("Yo'lga chiqdi")}</small><b>${t.departed ? esc(yk_server_time(t.departed)) : "—"}</b></div>
				<div><small>${t.delivered ? __("Yetib bordi") : __("Masofa")}</small><b>${t.delivered ? esc(frappe.datetime.str_to_user(t.delivered)) : esc(yk_km(t) || "—")}</b></div>
				<div><small>${__("GPS")}</small><b>${yk_signal(t.live)}</b></div>
			</div>
			${has ? "" : `<div class="bsh-empty">${__("Bu fura uchun GPS yo'li topilmadi (Truck Dispatch'da GPS qurilma ID yo'q yoki Traccar'da ma'lumot yo'q)")}</div>`}
			<div class="ykz-routemap" ${has ? "" : "hidden"}></div>
			<div class="ykz-replay" ${has ? "" : "hidden"}>
				<input type="range" min="0" max="${Math.max(t.points.length - 1, 0)}" value="${Math.max(t.points.length - 1, 0)}" aria-label="${__("Vaqt bo'yicha ko'rish")}">
				<span class="ykz-replay-info"></span>
			</div>`);
		d.show();
		if (!has) return;
		setTimeout(() => {
			const map = L.map(d.$wrapper.find(".ykz-routemap")[0]);
			L.tileLayer(t.map.tiles, { maxZoom: 18, attribution: t.map.attribution || "" }).addTo(map);
			// Yurilgan yo'l — ko'k; sirpang'ich orqaga surilganda qolgan qismi kulrang.
			const line = t.points.map((p) => [p[0], p[1]]);
			const blue = yk_css("--blue-500");
			L.polyline(line, { color: yk_css("--gray-400"), weight: 4, opacity: 0.7, dashArray: "6 6" }).addTo(map);
			const done = L.polyline(line, { color: blue, weight: 5, opacity: 0.9 }).addTo(map);
			L.circleMarker(line[0], { radius: 7, color: "#fff", weight: 2, fillColor: yk_css("--green-500"), fillOpacity: 1 })
				.bindTooltip(__("Boshlanish: {0}", [yk_time(t.points[0][2])]))
				.addTo(map);
			const bounds = line.slice();
			if (t.destination) {
				L.circleMarker([t.destination.lat, t.destination.lng], { radius: 7, color: yk_css("--gray-600"), weight: 2, fillOpacity: 0.2 })
					.bindTooltip(esc(t.destination.text || __("Manzil")))
					.addTo(map);
				bounds.push([t.destination.lat, t.destination.lng]);
			}
			const truck = L.circleMarker(line[line.length - 1], { radius: 10, color: "#fff", weight: 3, fillColor: blue, fillOpacity: 1 })
				.bindTooltip(esc(t.kz_truck), { permanent: true, direction: "top", offset: [0, -10], className: "ykz-tip" })
				.addTo(map);
			map.fitBounds(bounds, { padding: [30, 30] });
			const $info = d.$wrapper.find(".ykz-replay-info");
			const show = (i) => {
				const p = t.points[i];
				truck.setLatLng([p[0], p[1]]);
				done.setLatLngs(line.slice(0, i + 1));
				$info.text(`${yk_time(p[2])} · ${__("{0} km/soat", [Math.round((p[3] || 0) * YK_KNOT)])}`);
			};
			d.$wrapper.find(".ykz-replay input").on("input", (e) => show(+e.target.value));
			show(t.points.length - 1);
		}, 250);
	});
}
