frappe.listview_settings["KZ Ortish Rejasi"] = {
	add_fields: ["holat"],
	get_indicator(doc) {
		const colors = { Qoralama: "gray", Reja: "blue", Ortildi: "green" };
		return [__(doc.holat), colors[doc.holat] || "gray", `holat,=,${doc.holat}`];
	},
};
