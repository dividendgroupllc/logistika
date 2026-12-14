// 2026-12-10: qoralama — sariq, tasdiqlangan — yashil, ortish xarajati yozilmagan — to'q sariq, bekor — qizil.
logistika.rangli.ombor_list("KZ Truck Loading");

// 2026-12-12: tepada Order va KZ fura raqami bo'yicha filtr. Order — "Order'lar (mijozlar)" standart filtri
// (bir nechta mijozli furada ham); KZ fura maydoni tanlov (Select) — filtr raqamning bir qismi bilan qidiradi.
(function () {
	const s = frappe.listview_settings["KZ Truck Loading"];
	const prev = s.onload;
	s.onload = function (listview) {
		prev && prev(listview);
		const wrapper = listview.filter_area && listview.filter_area.standard_filters_wrapper;
		if (!wrapper || listview.page.fields_dict.kz_truck) return;
		const kz = listview.page.add_field(
			{ fieldtype: "Data", fieldname: "kz_truck", label: __("KZ fura raqami"), condition: "like", onchange: () => listview.refresh() },
			wrapper
		);
		logistika.omborchi.phone_list(listview, kz); // 2026-12-14: telefonda filtr ko'rinadi, yo'lga chiqqanlar yo'q
	};
})();
