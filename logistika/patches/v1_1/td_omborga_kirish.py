"""2026-12-16: Truck Dispatch "Omborga kirish sanasi" bo'sh qolganlari — tasdiqlangan KZ ortishning sanasidan."""

import frappe

from logistika.erp_for_logistics import kz_reja


def execute():
	for doc in frappe.get_all(
		"KZ Truck Loading",
		filters={"docstatus": 1, "kz_truck": ["is", "set"]},
		fields=["name", "order", "orderlar", "kz_truck", "sana", "docstatus", "bosh_vazn"],
		order_by="sana asc, creation asc",
	):
		kz_reja.fill_td_arrival(frappe._dict(doc))
