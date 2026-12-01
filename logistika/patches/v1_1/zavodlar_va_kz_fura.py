# 2026-12-01: (1) Order'da zavodlar jadvali — "Xitoy postavshik"dan; Order Detail zavodi —
# Order Detail'dagi postavshikdan. (2) KZ ortish / ortish rejasi "Order'lar" ro'yxati — sarlavhadagi
# Order'dan (bitta KZ furada bir nechta mijoz).

import frappe


def execute():
	for order in frappe.get_all("Order", filters={"xitoy_postavshik": ["is", "set"]}, fields=["name", "xitoy_postavshik", "xitoy_zavod_raqami"]):
		if frappe.db.exists("Order Zavod", {"parent": order.name, "parenttype": "Order"}):
			continue
		row = frappe.get_doc(
			{
				"doctype": "Order Zavod",
				"parent": order.name,
				"parenttype": "Order",
				"parentfield": "zavodlar",
				"idx": 1,
				"zavod": order.xitoy_postavshik,
				"zavod_raqami": order.xitoy_zavod_raqami,
			}
		)
		row.db_insert()
	for od in frappe.get_all("Order Detail", fields=["name", "order", "xitoy_postavshik"]):
		if frappe.db.exists("Order Detail Zavod", {"parent": od.name, "parenttype": "Order Detail"}):
			continue
		zavod = od.xitoy_postavshik or frappe.db.get_value("Order", od.order, "xitoy_postavshik")
		if not zavod:
			continue
		frappe.get_doc(
			{"doctype": "Order Detail Zavod", "parent": od.name, "parenttype": "Order Detail", "parentfield": "zavodlar", "idx": 1, "zavod": zavod}
		).db_insert()
	for doctype in ("KZ Truck Loading", "KZ Ortish Rejasi"):
		frappe.db.sql(f"update `tab{doctype}` set orderlar = `order` where ifnull(orderlar, '') = '' and ifnull(`order`, '') != ''")
