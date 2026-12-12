# Pekin list (2026-12-12): yangi "Jami dona (shtuk)" maydoni — eski hujjatlarda qatorlardagi dona yig'indisidan to'ldiriladi.

import frappe


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "ichki_deklaratsiya")
	frappe.db.sql(
		"""update `tabIchki Deklaratsiya` p set
			p.jami_dona = (select ifnull(sum(i.quantity), 0) from `tabInternal Logistics Item` i
				where i.parent = p.name and i.parenttype = 'Ichki Deklaratsiya' and i.parentfield = 'pekin_list')"""
	)
