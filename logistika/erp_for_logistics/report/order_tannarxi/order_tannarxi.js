// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

frappe.query_reports["Order Tannarxi"] = {
	filters: [
		{ fieldname: "order", label: __("Order"), fieldtype: "Link", options: "Order" },
		{ fieldname: "order_detail", label: __("Order Detail"), fieldtype: "Link", options: "Order Detail" },
		{ fieldname: "kliyent", label: __("Kliyent"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "faqat_aktivda", label: __("Faqat aktivda qoldig'i borlar"), fieldtype: "Check" },
		// Daraxt: Order → Order Detail → xarajat/sotuv qaysi hujjatdan kelgani.
		{ fieldname: "batafsil", label: __("Hujjatlar bo'yicha"), fieldtype: "Check", default: 1 },
	],
	initial_depth: 1,
	onload(report) {
		// Sodda ko'rinish (2026-12-08): har Order — bitta qator, CN va KZ furalar bilan.
		report.page.add_inner_button(__("Order foydasi (sodda ko'rinish)"), () => frappe.set_route("order-foydasi"));
	},
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (column.fieldname === "foyda" && data.foyda) {
			value = `<span style="color:${data.foyda < 0 ? "var(--red-600)" : "var(--green-600)"};font-weight:600">${value}</span>`;
		}
		if (data.indent === 0) value = `<b>${value}</b>`;
		return value;
	},
};
