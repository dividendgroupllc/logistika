# 2026-12-08: o'chirilgan Order'lardan qolgan Xitoy Eksport Paketi va KZ Ortish Rejasi (Order o'chirish
# vositasi ularni bilmas edi), hamda mavjud bo'lmagan XEH'ga ishora qilgan paket qatorlari.
# Qatorsiz qolgan paket ham o'chadi.

import frappe

from logistika.erp_for_logistics.order_ochirish import _delete_raw

PAKET, QATOR, XEH = "Xitoy Eksport Paketi", "Xitoy Eksport Paketi Qator", "Xitoy Eksport Hujjati"


def _without_order(doctype):
	return frappe.db.sql_list(f"select d.name from `tab{doctype}` d left join `tabOrder` o on o.name = d.order where o.name is null")


def execute():
	for doctype in (PAKET, "KZ Ortish Rejasi"):
		names = _without_order(doctype)
		if names:
			_delete_raw(doctype, names)
	frappe.db.sql(
		f"""delete q from `tab{QATOR}` q left join `tab{XEH}` x on x.name = q.xitoy_eksport_hujjati
		where q.parenttype = %s and x.name is null""",
		PAKET,
	)
	empty = frappe.db.sql_list(f"select p.name from `tab{PAKET}` p where not exists (select 1 from `tab{QATOR}` q where q.parent = p.name and q.parenttype = %s)", PAKET)
	if empty:
		_delete_raw(PAKET, empty)
