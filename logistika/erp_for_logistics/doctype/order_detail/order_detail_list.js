frappe.listview_settings["Order Detail"] = {
	// Saqlangan o'zbekcha sarlavha/xulosa — foydalanuvchi tilida (2026-12-06).
	formatters: {
		title: (value) => logistika.order_detail.title_text(value),
		holat_xulosa: (value) => frappe.utils.escape_html(logistika.order_detail.holat_text(value)),
	},
	onload(list_view) {
		list_view.page.add_inner_button(__("📍 Bugungi joylashuv"), () => logistika.tracking.open_china(list_view));
	},
};
// Yuk bosqichlari — boshidan oxirigacha rang (2026-12-03).
logistika.rangli.list("Order Detail", {
	field: "status",
	colors: {
		"Внутринний фура": "yellow",
		"Подготовка фура КЗ": "orange",
		"Таможния склад": "cyan",
		"Товар погружен КЗ": "blue",
		"Перегруз данный": "purple",
		"Ожидания документа Клиент": "pink",
		"Документация ED CO для клиента": "purple",
		"Транзитний оформеления": "light-blue",
		"Документы проверены": "cyan",
		"В пути к доставке": "blue",
		"Таможенный процесс": "orange",
		"Клиент получил": "green",
	},
});
