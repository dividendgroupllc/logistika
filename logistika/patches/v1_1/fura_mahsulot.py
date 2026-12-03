# Mahsulot nomi har fura qatorida (2026-12-03): mavjud qatorlarga Order Detail sarlavhasidagi nom
# (u bo'sh bo'lsa — Order'niki) yoziladi.

import frappe


def execute():
	if not frappe.db.has_column("Order Detail Fura", "mahsulot_nomi"):
		return
	frappe.db.sql(
		"""update `tabOrder Detail Fura` f
		inner join `tabOrder Detail` od on od.name = f.parent and f.parenttype = 'Order Detail'
		left join `tabOrder` o on o.name = od.`order`
		set f.mahsulot_nomi = coalesce(nullif(od.mahsulot_nomi, ''), o.mahsulot_nomi)
		where ifnull(f.mahsulot_nomi, '') = ''"""
	)
