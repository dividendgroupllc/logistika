# KZ ortish rejasi va Warehouse Intake (2026-12-12): yangi "Jami joy" maydoni — eski hujjatlarda qatorlardan to'ldiriladi
# (reja — ortiladigan joy, WI — tushirilgan fakt joy).

import frappe


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "kz_ortish_rejasi")
	frappe.reload_doc("erp_for_logistics", "doctype", "warehouse_intake")
	frappe.db.sql(
		"""update `tabKZ Ortish Rejasi` p set p.jami_joy = (select ifnull(sum(i.reja_miqdor), 0) from `tabKZ Ortish Rejasi Item` i
			where i.parent = p.name and i.parenttype = 'KZ Ortish Rejasi')"""
	)
	frappe.db.sql(
		"""update `tabWarehouse Intake` p set p.jami_joy = (select ifnull(sum(i.fakt_qty), 0) from `tabWarehouse Intake Item` i
			where i.parent = p.name and i.parenttype = 'Warehouse Intake')"""
	)
