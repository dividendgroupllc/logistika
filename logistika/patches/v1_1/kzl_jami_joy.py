# KZ Truck Loading (2026-12-12): yangi "Jami joy" maydoni — eski hujjatlarda qatorlardagi ortilgan joydan to'ldiriladi.

import frappe


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "kz_truck_loading")
	frappe.db.sql(
		"""update `tabKZ Truck Loading` p set p.jami_joy = (select ifnull(sum(i.fakt_ortilgan), 0) from `tabKZ Load Item` i
			where i.parent = p.name and i.parenttype = 'KZ Truck Loading')"""
	)
