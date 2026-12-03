frappe.listview_settings["Order"] = {
	add_fields: ["javob_kutilmoqda", "kliyent"],
	has_indicator_for_draft: false,
	get_indicator(doc) {
		if (doc.javob_kutilmoqda) return [__("Javob kutilmoqda"), "red", "javob_kutilmoqda,=,1"];
		if (doc.docstatus === 2) return [__("Bekor qilingan"), "red", "docstatus,=,2"];
		if (doc.docstatus === 1) return [__("Tasdiqlangan"), "green", "docstatus,=,1"];
		return [__("Qoralama"), "yellow", "docstatus,=,0"];
	},
	button: {
		show: (doc) => doc.docstatus === 1,
		get_label: () => "💬",
		get_description: (doc) => __("{0} bilan suhbat", [doc.kliyent || doc.name]),
		action: (doc) => logistika.order_chat.open_dialog(doc.name),
	},
};
logistika.rangli.list("Order", { keep_indicator: true }); // qator foni — indikator rangida
