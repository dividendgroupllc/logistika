# KZ ortish rejasi qatori (2026-12-12): yangi "Zavod" ustuni — eski rejalarda pekin listdan to'ldiriladi.

import frappe


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "kz_ortish_rejasi_item")
	frappe.db.sql(
		"""update `tabKZ Ortish Rejasi Item` i inner join `tabIchki Deklaratsiya` d on d.name = i.ichki_deklaratsiya
		set i.zavod = d.xitoy_postavshik where ifnull(i.zavod, '') = ''"""
	)
