# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Joy (qadoq: karobka / pallet / qop) — ombor, reja, ortish va 3D'ning asosiy birligi (2026-12-05).
# Pekin list qatorida joy — `total_boxes`, dona — `quantity` (faqat hujjat uchun, bo'lmasligi ham
# mumkin). Ombor/ortish qatorlari pekin list qatoriga emas, (pekin list, mahsulot) juftiga
# bog'langan — shuning uchun dona shu juft bo'yicha jami nisbat bilan hisoblanadi.

import frappe
from frappe.utils import flt

ITEM = "Internal Logistics Item"
DECL = "Ichki Deklaratsiya"


def first_decl(order_detail, china_truck, cache=None):
	"""(Order Detail, Xitoy fura)ning eng eski pekin listi — pekin list izi yo'q eski qatorlar uchun."""
	key = (order_detail, china_truck)
	if cache is not None and key in cache:
		return cache[key]
	found = None
	if order_detail:
		filters = {"order_detail": order_detail}
		if china_truck:
			filters["xitoy_mashina_nomeri"] = china_truck
		names = frappe.get_all(DECL, filters=filters, pluck="name", order_by="creation asc", limit=1)
		found = names[0] if names else None
	if cache is not None:
		cache[key] = found
	return found


def dona_per_joy(ichki_deklaratsiya, part_name, order_detail=None, china_truck=None):
	"""Bitta joydagi dona: shu pekin list + mahsulot qatorlari bo'yicha sum(dona) / sum(joy).
	Hamma qatori qadoqsiz ("Dona") bo'lsa — 1; dona noma'lum bo'lsa — None."""
	decl = ichki_deklaratsiya or first_decl(order_detail, china_truck)
	if not decl or not part_name:
		return None
	rows = frappe.get_all(
		ITEM,
		filters={"parenttype": DECL, "parent": decl, "part_name": part_name},
		fields=["quantity", "total_boxes", "qadoq_turi"],
	)
	joy = sum(flt(r.total_boxes) for r in rows)
	if not joy:
		return None
	if all(r.qadoq_turi == "Dona" for r in rows):
		return 1.0
	dona = sum(flt(r.quantity) for r in rows)
	return flt(dona / joy, 9) if dona else None


def dona(joy_qty, ichki_deklaratsiya, part_name, order_detail=None, china_truck=None):
	"""Joydan dona (hujjat uchun) yoki None (pekin listda dona yo'q)."""
	ratio = dona_per_joy(ichki_deklaratsiya, part_name, order_detail, china_truck)
	return None if ratio is None else flt(flt(joy_qty) * ratio, 3)


def fill_dona(rows, qty_field):
	"""Ortish / Peregruz qatorlariga `dona` (hujjat uchun): joy × dona/joy; noma'lum bo'lsa 0."""
	cache = {}
	for row in rows:
		key = (row.get("ichki_deklaratsiya"), row.get("part_name"), row.get("order"), row.get("china_truck"))
		if key not in cache:
			cache[key] = dona_per_joy(*key)
		ratio = cache[key]
		row.dona = flt(flt(row.get(qty_field)) * ratio, 3) if ratio is not None else 0
