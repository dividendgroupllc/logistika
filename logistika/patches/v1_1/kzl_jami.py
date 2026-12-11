# KZ Truck Loading (2026-12-11): sarlavhadagi "Jami tonna" / "Jami kub" hech qachon yozilmagan (0 qolgan) —
# qatorlardagi ortilgan tonna/kub yig'indisidan to'ldiriladi (tasdiqlanganlari ham).

import frappe


def execute():
	frappe.db.sql(
		"""update `tabKZ Truck Loading` p set
			p.jami_tonna = (select round(ifnull(sum(i.tonna), 0), 3) from `tabKZ Load Item` i
				where i.parent = p.name and i.parenttype = 'KZ Truck Loading' and i.parentfield = 'yuklar'),
			p.jami_kub = (select round(ifnull(sum(i.kub), 0), 3) from `tabKZ Load Item` i
				where i.parent = p.name and i.parenttype = 'KZ Truck Loading' and i.parentfield = 'yuklar')
		where p.docstatus < 2"""
	)
