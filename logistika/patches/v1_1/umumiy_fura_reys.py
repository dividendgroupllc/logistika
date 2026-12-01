# Umumiy fura (2026-12-01): har bir Order Detail fura qatoriga "reys". Yo'ldagi qatorlar —
# fura raqami bo'yicha bitta reys; kelganlari — raqam + kelgan sana bo'yicha. Order Detail'dagi
# "Mahsulot nomi" bo'sh bo'lsa — Order'dan.

from collections import defaultdict

import frappe


def execute():
	groups = defaultdict(list)
	for row in frappe.get_all(
		"Order Detail Fura",
		filters={"parenttype": "Order Detail", "reys": ["is", "not set"], "xitoy_mashina_nomeri": ["is", "set"]},
		fields=["name", "xitoy_mashina_nomeri", "fakt_kelish_sanasi"],
	):
		groups[(row.xitoy_mashina_nomeri, row.fakt_kelish_sanasi)].append(row.name)
	for names in groups.values():
		reys = frappe.generate_hash(length=12)
		for name in names:
			frappe.db.set_value("Order Detail Fura", name, "reys", reys, update_modified=False)

	frappe.db.sql(
		"""update `tabOrder Detail` od inner join `tabOrder` o on o.name = od.`order`
		set od.mahsulot_nomi = o.mahsulot_nomi
		where ifnull(od.mahsulot_nomi, '') = '' and ifnull(o.mahsulot_nomi, '') != ''"""
	)
