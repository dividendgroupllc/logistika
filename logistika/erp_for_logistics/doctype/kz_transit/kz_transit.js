// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

const KZT_DUPLICATE_LABEL = "Bu order va fura uchun KZ Transit";

frappe.ui.form.on("KZ Transit", {
	refresh(frm) {
		// Fura jo'naganda — holat "Yo'lda", Traccar kuzatuvi shundan boshlanadi (2026-12-06: LD tugamasa ham).
		if (!frm.is_new() && frm.doc.holati === "Jo'nashga tayyor") {
			frm.add_custom_button(__("Yo'lga chiqdi"), () =>
				frappe
					.call({
						method: "logistika.erp_for_logistics.doctype.kz_transit.kz_transit.yolga_chiqdi",
						args: { name: frm.doc.name },
						freeze: true,
					})
					.then((r) => {
						if (r.message && !r.message.ld_yakunlangan) {
							frappe.show_alert({ message: __("Fura yo'lga chiqdi, lekin Logistic Documentation hali yakunlanmagan"), indicator: "orange" }, 10);
						}
						if (r.message && !r.message.gps) {
							frappe.show_alert({ message: __("Fura yo'lga chiqdi, lekin GPS joylashuvi hozircha olinmadi"), indicator: "orange" }, 8);
						}
						frm.reload_doc();
					})
			).addClass("btn-primary");
		}
		// Yuk yetib borgach — sotuv: summa kiritiladi → Sales Invoice, tannarx aktivdan xarajatga (2026-12-04).
		if (!frm.is_new() && frm.doc.fakt_yetib_borgan && !frm.doc.sales_invoice && !frm.is_dirty()) {
			frm.add_custom_button(__("Sotuv"), () => open_sale_dialog(frm), __("Create"));
		}
		set_transit_truck_options(frm);
		apply_gps_row_states(frm);
		setTimeout(() => apply_gps_row_states(frm), 200);
		bind_gps_row_clicks();
		render_customer_chat(frm);
	},
	order(frm) {
		set_transit_truck_options(frm);
		render_customer_chat(frm);
	},
	kz_truck(frm) {
		if (!frm.is_new()) return;
		if (!frm.doc.order || !frm.doc.kz_truck) return;
		logistika.duplicate_warning.check(
			frm,
			{ order: frm.doc.order, kz_truck: frm.doc.kz_truck },
			KZT_DUPLICATE_LABEL
		);
	},
});

// "Mijoz bilan suhbat" — render/yuborish logikasi logistika.order_chat'da
// (public/js/order_chat_widget.js) umumiy qilib chiqarilgan, Internal Logistics ham
// xuddi shu funksiyalarni chaqiradi (internal_logistics.js). Bu yerda `order` bitta
// bo'lgani uchun (Internal Logistics'dan farqli, u yerda har order alohida) bitta
// widget yetarli.
function render_customer_chat(frm) {
	const $wrapper = frm.fields_dict.customer_chat_html?.$wrapper;
	if (!$wrapper) return;

	if (!frm.doc.order) {
		$wrapper.html(`<div class="text-muted">${__("Avval Order tanlang")}</div>`);
		return;
	}

	if ($wrapper.data("chat-order") !== frm.doc.order) {
		$wrapper.data("chat-order", frm.doc.order);
		$wrapper.html(`
			<div class="kzt-chat-log" style="max-height: 260px; overflow-y: auto; border: 1px solid #e5e7eb; border-radius: 6px; padding: 8px; margin-bottom: 6px; background: #fafafa;"></div>
			<div style="display: flex; gap: 6px;">
				<input type="text" class="form-control kzt-chat-input" placeholder="${__("Javob yozing...")}" style="flex: 1;" />
				<button type="button" class="btn btn-xs btn-primary kzt-chat-send">${__("Yuborish")}</button>
			</div>
		`);
		$wrapper.find(".kzt-chat-send").on("click", function () {
			logistika.order_chat.send_reply(frm.doc.order, $wrapper.find(".kzt-chat-input"), $wrapper.find(".kzt-chat-log"), $(this));
		});
	}

	logistika.order_chat.load_and_render($wrapper.find(".kzt-chat-log"), frm.doc.order);
}

function apply_gps_row_states(frm) {
	const grid_field = frm.fields_dict["slijeniya"];
	if (!grid_field || !grid_field.grid) {
		return;
	}

	(grid_field.grid.grid_rows || []).forEach((grid_row) => {
		const row_doc = grid_row.doc;
		if (!row_doc) {
			return;
		}
		const $row = $(grid_row.row);
		if (!$row || !$row.length) {
			return;
		}

		toggle_cell($row, "obnovit_row", !row_doc.tasdiqlangan, "✅ Saqlangan");

		const $send_cell = $row.find('[data-fieldname="send_row"]');
		if (row_doc.yuborilgan) {
			toggle_cell($row, "send_row", false, "📤 Yuborildi");
		} else {
			toggle_cell($row, "send_row", true, "");
			const $btn = $send_cell.find("button");
			// Manzil GPS orqali tasdiqlangan bo'lsa HAM, yoki xodim qatorga qo'lda
			// yozgan bo'lsa HAM — ikkalasida ham yuborish mumkin, faqat manzilning
			// o'zi bo'lishi kerak.
			if (row_doc.tasdiqlangan || row_doc.joylashuv) {
				$btn.prop("disabled", false).css({ opacity: 1, cursor: "pointer" });
			} else {
				$btn.prop("disabled", true).css({ opacity: 0.35, cursor: "not-allowed" });
			}
		}
	});
}

function toggle_cell($row, fieldname, show_button, label_text) {
	const $cell = $row.find(`[data-fieldname="${fieldname}"]`);
	if (!$cell.length) {
		return;
	}
	if (show_button) {
		$cell.find(".gps-row-label").remove();
		$cell.find("button").show();
	} else {
		$cell.find("button").hide();
		let $label = $cell.find(".gps-row-label");
		if (!$label.length) {
			$label = $('<span class="gps-row-label"></span>');
			$cell.append($label);
		}
		$label.text(label_text);
	}
}

// Internal Logistics'da topilgan bug: Frappe'ning child-table Button maydoni uchun
// ichki hodisa tizimi (frappe.ui.form.on bilan fieldname bo'yicha) grid'da ishlamaydi
// — shuning uchun click hodisasini to'g'ridan-to'g'ri, delegatsiya orqali (document
// darajasida) o'zimiz ushlaymiz.
//
// MUHIM: "Internal Logistics" (internal_logistics.js) xuddi shu "send_row"
// fieldnomini o'zining "Internal Logistics Tracking" jadvalida ham ishlatadi
// (obnovit_row esa endi faqat shu — KZ Route Point — jadvalida bor, Internal
// Logistics'dan GPS avtomatikasi bilan birga olib tashlandi). Shuning uchun bu
// yerda yopilish paytida ushlab qolingan `frm` emas, click paytidagi joriy
// `cur_frm`dan foydalanamiz va faqat "KZ Transit" uchun ishlaymiz — aks holda SPA
// orqali (to'liq sahifa yangilanishisiz) boshqa doctype'ga o'tilganda ikkala
// handler ham bitta bosishga javob berib, noto'g'ri hujjatga chaqiruv ketishi
// mumkin edi.
function bind_gps_row_clicks() {
	$(document)
		.off("click.kzt_obnovit")
		.on("click.kzt_obnovit", '[data-fieldname="obnovit_row"] button', function (e) {
			if (!cur_frm || cur_frm.doctype !== "KZ Transit") {
				return;
			}
			e.preventDefault();
			e.stopPropagation();
			const row_name = resolve_row_name(cur_frm, $(this));
			if (row_name) {
				do_obnovit(cur_frm, row_name);
			}
		});

	$(document)
		.off("click.kzt_send")
		.on("click.kzt_send", '[data-fieldname="send_row"] button', function (e) {
			if (!cur_frm || cur_frm.doctype !== "KZ Transit") {
				return;
			}
			e.preventDefault();
			e.stopPropagation();
			if ($(this).prop("disabled")) {
				return;
			}
			const row_name = resolve_row_name(cur_frm, $(this));
			if (row_name) {
				do_send(cur_frm, row_name);
			}
		});
}

function resolve_row_name(frm, $btn) {
	const $with_name = $btn.closest("[data-name]");
	if ($with_name.length && $with_name.attr("data-name")) {
		return $with_name.attr("data-name");
	}
	if (frm.cur_grid && frm.cur_grid.doc && frm.cur_grid.doc.name) {
		return frm.cur_grid.doc.name;
	}
	return null;
}

function get_row(frm, row_name) {
	return (frm.doc.slijeniya || []).find((r) => r.name === row_name);
}

function do_obnovit(frm, row_name) {
	const row = get_row(frm, row_name);
	if (!row) {
		frappe.msgprint(__("Qator topilmadi — sahifani yangilang (Ctrl+Shift+R)."));
		return;
	}
	frappe.call({
		method: "logistika.erp_for_logistics.kz_gps_tracking.refresh_row",
		args: { kz_transit_name: frm.doc.name, row_name: row.name },
		freeze: true,
		freeze_message: __("GPS tekshirilmoqda..."),
		callback: (r) => {
			frm.reload_doc();
			if (r.message) {
				frappe.show_alert({ message: __("Manzil yangilandi"), indicator: "green" });
			} else {
				frappe.msgprint(
					__(
						"Qurilma offline — haydovchiga qo'ng'iroq qilib, GPS'ni yangilashini so'rang, keyin qayta urinib ko'ring."
					)
				);
			}
		},
		error: () => frappe.msgprint(__("Xatolik yuz berdi. Qayta urinib ko'ring.")),
	});
}

function do_send(frm, row_name) {
	const row = get_row(frm, row_name);
	if (!row) {
		frappe.msgprint(__("Qator topilmadi — sahifani yangilang (Ctrl+Shift+R)."));
		return;
	}
	if (!row.tasdiqlangan && !row.joylashuv) {
		frappe.msgprint(
			__("Avval \"Obnovit\" orqali GPS bilan tasdiqlang, yoki manzilni qo'lda yozib kiriting.")
		);
		return;
	}
	frappe.call({
		method: "logistika.erp_for_logistics.kz_gps_tracking.send_row",
		args: { kz_transit_name: frm.doc.name, row_name: row.name },
		// Yuborish fonda — natija bildirishnoma bo'lib keladi va hujjat yangilanadi.
		callback: (r) => logistika.telegram_jobs.queued(r),
		error: () => frappe.msgprint(__("Xatolik yuz berdi. Qayta urinib ko'ring.")),
	});
}

frappe.ui.form.on("KZ Transit", {
	setup(frm) {
		frm.set_query("tolov_hisobi", () => ({
			filters: { account_type: ["in", ["Cash", "Bank"]], is_group: 0 },
		}));
	},
});


// KZ fura — shu Order uchun ortilgan, hali KZ Transit'i ochilmagan furalar.
function set_transit_truck_options(frm) {
	if (!frm.doc.order) return;
	frappe
		.call("logistika.erp_for_logistics.api.kz_trucks_for_transit", { order: frm.doc.order, current: frm.is_new() ? null : frm.doc.name })
		.then((r) => {
			const options = [""].concat(r.message || []);
			if (frm.doc.kz_truck && !options.includes(frm.doc.kz_truck)) options.push(frm.doc.kz_truck);
			frm.set_df_property("kz_truck", "options", options.join("\n"));
		});
}

frappe.ui.form.on("KZ Transit", {
	setup(frm) {
		// Faqat KZ furaga ortilgan, hali yetkazilmagan yuki bor Order'lar.
		frm.set_query("order", () => ({ query: "logistika.erp_for_logistics.api.orders_loaded_not_delivered" }));
	},
});

function open_sale_dialog(frm) {
	const method = "logistika.erp_for_logistics.doctype.kz_transit.kz_transit.";
	frappe.call({ method: method + "sotuv_malumoti", args: { name: frm.doc.name }, freeze: true }).then((r) => {
		const info = r.message || {};
		const unit = info.olchov === "Kub" ? "m³" : __("t");
		const rows = (info.rows || [])
			.map((row) => `<tr><td>${frappe.utils.escape_html(row.order_detail)}</td><td class="text-right">${format_number(info.olchov === "Kub" ? row.kub : row.tonna, null, 3)} ${unit}</td></tr>`)
			.join("");
		const d = new frappe.ui.Dialog({
			title: __("Sotuv") + ": " + frappe.utils.escape_html(info.mijoz || frm.doc.order),
			fields: [
				{
					fieldtype: "HTML",
					options: `<table class="table table-bordered table-sm" style="margin-bottom:8px">${rows}</table>${sale_costs_html(info)}`,
				},
				{ fieldname: "sana", fieldtype: "Date", label: __("Sana"), default: frappe.datetime.get_today(), reqd: 1 },
				{
					fieldname: "summa",
					fieldtype: "Currency",
					label: __("Sotuv summasi") + ` (${info.valyuta})`,
					options: "valyuta",
					reqd: 1,
					onchange: () => show_sale_profit(d, info),
				},
				{ fieldname: "valyuta", fieldtype: "Link", options: "Currency", default: info.valyuta, hidden: 1 },
				{ fieldname: "foyda_html", fieldtype: "HTML" },
			],
			primary_action_label: __("Tasdiqlash"),
			primary_action(values) {
				if (!(values.summa > 0)) {
					frappe.msgprint(__("Sotuv summasini kiriting"));
					return;
				}
				d.get_primary_btn().prop("disabled", true);
				frappe
					.call({ method: method + "sotuv_yaratish", args: { name: frm.doc.name, summa: values.summa, sana: values.sana }, freeze: true })
					.then((res) => {
						d.hide();
						frappe.show_alert({ message: __("Sales Invoice yaratildi: {0}", [res.message]), indicator: "green" });
						frm.reload_doc();
					})
					.always(() => d.get_primary_btn().prop("disabled", false));
			},
		});
		d.show();
		show_sale_profit(d, info);
	});
}

// Sotuv oynasi (2026-12-06): tannarx guruhlar bo'yicha, mijoz to'laydigan eksport hujjati va
// kiritilgan summadan qolayotgan foyda.
function sale_costs_html(info) {
	const money = (v) => format_currency(v || 0, info.kompaniya_valyutasi);
	const lines = (info.xarajatlar || [])
		.map((x) => `<tr><td>${frappe.utils.escape_html(x.label)}</td><td class="text-right">${money(x.summa)}</td></tr>`)
		.join("");
	const exports = (info.eksport_hujjati || [])
		.map(
			(x) => `<tr><td>${__("Xitoy eksport hujjati (mijoz to'laydi)")}: ${frappe.utils.escape_html(x.name)}</td>
				<td class="text-right">${format_currency(x.summa, x.valyuta)}</td></tr>`
		)
		.join("");
	return `<div class="text-muted small" style="margin-bottom:4px">${__("Tannarx (aktivdan xarajatga o'tadi)")}</div>
		<table class="table table-sm" style="margin-bottom:8px">
			${lines || `<tr><td colspan="2" class="text-muted">${__("Xarajat yozilmagan")}</td></tr>`}
			<tr style="font-weight:600"><td>${__("Jami tannarx")}</td><td class="text-right">${money(info.tannarx)}</td></tr>
			${exports}
		</table>`;
}

function show_sale_profit(d, info) {
	const field = d.get_field("foyda_html");
	if (!field) return;
	const summa = flt(d.get_value("summa"));
	if (!summa) {
		field.$wrapper.html("");
		return;
	}
	if (!info.kurs) {
		field.$wrapper.html(
			`<div class="text-warning">${__("{0} → {1} kursi topilmadi — foyda hisoblanmadi", [info.kompaniya_valyutasi, info.valyuta])}</div>`
		);
		return;
	}
	const money = (v) => format_currency(v, info.valyuta);
	const profit = summa - flt(info.tannarx) * flt(info.kurs);
	const color = (v) => (v >= 0 ? "var(--green-600)" : "var(--red-600)");
	let html = `<div style="font-size:15px;font-weight:600;color:${color(profit)}">${__("Qolayotgan foyda")}: ${money(profit)}</div>`;
	const extra = (info.eksport_hujjati || []).reduce((sum, x) => sum + flt(x.summa_sotuv), 0);
	if (extra) {
		const total = profit + extra;
		html += `<div style="color:${color(total)}">${__("Eksport hujjati bilan")}: ${money(total)}</div>`;
	}
	field.$wrapper.html(html);
}
