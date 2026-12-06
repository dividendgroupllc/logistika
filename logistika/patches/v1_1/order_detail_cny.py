# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# 2026-12-06: Xitoy fura summalari har doim CNY. Ba'zi Order Detail'lar USD bilan yaratilib qolgan
# (formada "$ 25,000") — valyuta CNY'ga o'tkaziladi va tannarx (yozilgan bo'lsa) qayta yoziladi.
# Fura Purchase Invoice'i allaqachon chiqqan Order Detail'ga tegilmaydi — Error Log'ga yoziladi.

import frappe

from logistika.erp_for_logistics import tannarx


def execute():
	names = frappe.get_all("Order Detail", filters={"valyuta": ["!=", "CNY"]}, pluck="name")
	fixed = []
	for name in names:
		if frappe.db.exists("Order Detail Fura", {"parent": name, "fura_pi": ["is", "set"]}):
			frappe.log_error(title=f"Order Detail CNY: {name}", message="Fura Purchase Invoice bor — valyutani qo'lda tekshiring")
			continue
		frappe.db.set_value("Order Detail", name, "valyuta", "CNY", update_modified=False)
		fixed.append(name)
	if fixed:
		tannarx.resync_order_details(fixed)
		print("Order Detail → CNY:", ", ".join(fixed))
