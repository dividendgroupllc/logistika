# Xitoy Eksport Paketi (2026-12-03): mavjud pekin listli eksport hujjatlari — har KZ furasi bo'yicha
# Order + KZ fura paketiga qator bo'lib qo'shiladi.

import frappe

from logistika.erp_for_logistics import xeh_paket


def execute():
	if not frappe.db.table_exists("Xitoy Eksport Paketi"):
		return
	rows = frappe.db.sql(
		"""select p.name, p.`order`, f.fura from `tabXitoy Eksport Hujjati` p
		inner join `tabXitoy Eksport Fura` f on f.parent = p.name and f.parenttype = 'Xitoy Eksport Hujjati'
		where ifnull(p.ichki_deklaratsiya, '') != '' and ifnull(f.fura, '') != ''
		order by p.creation asc, f.idx asc""",
		as_dict=True,
	)
	for r in rows:
		xeh_paket.ensure(r.order, r.fura, r.name)
