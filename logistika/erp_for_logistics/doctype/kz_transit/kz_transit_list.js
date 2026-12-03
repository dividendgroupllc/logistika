frappe.listview_settings["KZ Transit"] = {
	onload(list_view) {
		list_view.page.add_inner_button(__("📍 Bugungi joylashuv"), () => logistika.tracking.open_kz(list_view));
	},
};
logistika.rangli.list("KZ Transit", { field: "holati", colors: { "Jo'nashga tayyor": "yellow", "Yo'lda": "blue", Yakunlangan: "green" } });
