// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Ro'yxatdagi 💬 belgisi (2026-12-09): Frappe izohlari emas — paket ichidagi zavod qatorlari yozishmasi
// (broker ↔ ichki logistika); qarshi tomondan yangi xabar bo'lsa qizil belgi.

frappe.listview_settings["Xitoy Eksport Paketi"] = {
	add_fields: ["holat"],
	// Holat (2026-12-12): zavodlar holatidan eng shoshilinchi.
	get_indicator(doc) {
		const rang = { "Qo'shimcha hujjat kerak": "red", Qoralama: "orange", "To'lovchi tanlanmoqda": "orange", Brokerda: "blue", Yakunlandi: "green" };
		return doc.holat ? [__(doc.holat), rang[doc.holat] || "gray", `holat,=,${doc.holat}`] : null;
	},
	refresh(listview) {
		const can = ["Broker", "Ichki logistika bo'limi", "System Manager"].some((r) => frappe.user.has_role(r));
		const names = (listview.data || []).map((d) => d.name);
		if (!can || !names.length) return;
		frappe.xcall("logistika.erp_for_logistics.xeh_xabar.paket_counts", { pakets: JSON.stringify(names) }).then((counts) => {
			listview.$result.find(".list-row-checkbox[data-name]").each((_, el) => {
				const name = decodeURIComponent($(el).attr("data-name"));
				const c = (counts || {})[name];
				const $count = $(el).closest(".list-row").find(".comment-count");
				if (!c || !$count.length) return;
				const fresh = c.yangi ? ` <span class="badge badge-danger ml-1">${__("{0} yangi", [c.yangi])}</span>` : "";
				$count.html(`${frappe.utils.icon("es-line-chat-alt")} ${c.jami > 99 ? "99+" : c.jami}${fresh}`);
				$count.attr("title", __("Zavod qatorlaridagi yozishma"));
			});
		});
	},
};
