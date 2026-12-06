frappe.listview_settings["KZ Reys Xarajati"] = {
	add_fields: ["haydovchi_summasi", "fakt_yetib_borgan"],
	get_indicator(doc) {
		if (doc.fakt_yetib_borgan) return [__("Yetib bordi"), "green", "fakt_yetib_borgan,is,set"];
		if (!flt(doc.haydovchi_summasi)) return [__("Haydovchi summasi kiritilmagan"), "orange", "haydovchi_summasi,=,0"];
		return [__("Kiritilgan"), "blue", "haydovchi_summasi,>,0"];
	},
};
