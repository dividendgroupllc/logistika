// 2026-12-10: qoralama — sariq, tasdiqlangan — yashil, xarajati yozilmagan — to'q sariq, Nedostatka — qizil.
logistika.rangli.ombor_list("Warehouse Intake", { field: "holati", colors: { Yangi: "blue", Nedostatka: "red" } });

// 2026-12-12: tepada Order, Ombor va Xitoy fura filtrlari. Order sarlavhada bo'sh — qatorlar (Warehouse Intake Item)
// bo'yicha qidiriladi. Ombor — standart filtr. Fura — raqamning bir qismi yoki haydovchi kartasining nomi
// (raqam karta nomiga yozilgan bo'lishi mumkin): server topgan raqamlar bilan "in" filtri qo'yiladi.
(function () {
	const s = frappe.listview_settings["Warehouse Intake"];
	const prev = s.onload;
	s.onload = function (listview) {
		prev && prev(listview);
		const wrapper = listview.filter_area && listview.filter_area.standard_filters_wrapper;
		if (!wrapper || listview.page.fields_dict.fura) return;
		listview.page.add_field(
			{
				fieldtype: "Data", fieldname: "order", doctype: "Warehouse Intake Item", label: __("Order"),
				condition: "like", onchange: () => listview.refresh(),
			},
			wrapper
		);
		let found = { q: null, plates: [] };
		const fura = listview.page.add_field(
			{
				fieldtype: "Data", fieldname: "fura", label: __("Xitoy fura (raqam yoki haydovchi nomi)"), condition: "like",
				onchange: () => {
					const q = (fura.get_value() || "").trim();
					if (!q) {
						found = { q: null, plates: [] };
						return listview.refresh();
					}
					frappe
						.xcall("logistika.erp_for_logistics.doctype.warehouse_intake.warehouse_intake.fura_qidiruv", { q })
						.then((plates) => {
							found = { q, plates };
							listview.refresh();
						});
				},
			},
			wrapper
		);
		const base = listview.get_filters_for_args.bind(listview);
		listview.get_filters_for_args = function () {
			return base().map((f) =>
				f[1] === "fura" && f[2] === "like" && found.q && f[3] === `%${found.q}%`
					? [f[0], "fura", "in", found.plates.length ? found.plates : [found.q]]
					: f
			);
		};
		logistika.omborchi.phone_list(listview, fura); // 2026-12-14: telefonda filtr ko'rinadi, to'liq ortilganlar yo'q
	};
})();
