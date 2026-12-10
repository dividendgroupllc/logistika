# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Ombor hujjatidagi yuklarning pekin listlari (2026-12-10 KZ ortish, 2026-12-11 tushirish) — formada
# ko'rinib turishi uchun. Faqat ombor xarajatini ko'radiganlarga (permlevel 1; prod'da wanhuy),
# omborchiga emas. Ular Ichki Deklaratsiya'ni o'qiy olmaydi — qatorlar shu yerdan beriladi.

import frappe
from frappe import _
from frappe.utils import flt

DOCTYPES = {"Warehouse Intake": "items", "KZ Truck Loading": "yuklar"}
FIELDS = ("part_name", "quantity", "total_boxes", "qadoq_turi", "net_weight", "gross_weight", "volume_cbm")


def _plate(doc, row):
	return row.get("china_truck") or doc.get("fura")


@frappe.whitelist()
def pekin_listlar(doctype, name):
	if doctype not in DOCTYPES:
		raise frappe.PermissionError(_("Pekin listlarni ko'rish huquqingiz yo'q"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	if 1 not in doc.get_permlevel_access("read"):
		raise frappe.PermissionError(_("Pekin listlarni ko'rish huquqingiz yo'q"))
	names, pairs = [], []
	for row in doc.get(DOCTYPES[doctype]):
		if row.get("ichki_deklaratsiya"):
			names.append(row.ichki_deklaratsiya)
		elif row.order and _plate(doc, row):
			pairs.append((row.order, _plate(doc, row)))
	for od, plate in dict.fromkeys(pairs):
		names += frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": od, "xitoy_mashina_nomeri": plate}, pluck="name")
	ochish = bool(frappe.has_permission("Ichki Deklaratsiya", "read"))
	result = []
	for decl in dict.fromkeys(names):
		d = frappe.db.get_value(
			"Ichki Deklaratsiya",
			decl,
			["name", "order_detail", "xitoy_mashina_nomeri", "xitoy_postavshik", "pekin_raqami", "jami_tonna", "jami_kub", "creation"],
			as_dict=True,
		)
		if not d:
			continue
		result.append(
			{
				"name": d.name,
				"order_detail": d.order_detail,
				"fura": d.xitoy_mashina_nomeri,
				"zavod": d.xitoy_postavshik,
				"raqam": d.pekin_raqami or "",
				"tonna": flt(d.jami_tonna, 3),
				"kub": flt(d.jami_kub, 3),
				"vaqt": d.creation,
				"ochish": ochish,
				"qatorlar": frappe.get_all(
					"Internal Logistics Item",
					filters={"parenttype": "Ichki Deklaratsiya", "parent": d.name},
					fields=list(FIELDS),
					order_by="idx asc",
				),
			}
		)
	return result
