# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Pekin list bitta oynada (2026-12-02): Order Detail'dagi "📦 Pekin list yuklash" — fura va zavod
# tanlanadi, fayl Kimi orqali o'qiladi (pekin_list_import), shu yerda saqlanadi: shu fura + zavod
# uchun Ichki Deklaratsiya o'zi yaratiladi (bor bo'lsa — so'rab, qatorlari almashtiriladi). Zavod
# Order'da bo'lmasa Order'ga qo'shiladi; Order Detail'dagi "Zavodlar" pekin listlardan to'ladi.

import frappe
from frappe import _
from frappe.utils import cint, flt

from logistika.erp_for_logistics import furalar, zavodlar
from logistika.erp_for_logistics.pekin_list_import import FIELDS, NUMERIC_FIELDS

ID = "Ichki Deklaratsiya"
ITEM = "Internal Logistics Item"


def _clean(rows):
	rows = frappe.parse_json(rows) if isinstance(rows, str) else rows
	result = []
	for raw in rows or []:
		if not isinstance(raw, dict) or not str(raw.get("part_name") or "").strip():
			continue
		row = {"part_name": str(raw["part_name"]).strip()}
		for field in NUMERIC_FIELDS:
			if raw.get(field) not in (None, ""):
				row[field] = flt(raw[field])
		result.append(row)
	return result


def _check_zavod(zavod):
	if not zavod or not frappe.db.exists("Customer", zavod):
		frappe.throw(_("Zavodni tanlang"))
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	if group and frappe.db.get_value("Customer", zavod, "customer_group") != group:
		frappe.throw(_('Zavod "{0}" "{1}" guruhidan bo\'lishi kerak').format(zavod, group))


def _row_count(name):
	return frappe.db.count(ITEM, {"parent": name, "parenttype": ID})


@frappe.whitelist()
def save(order_detail, fura, zavod, rows, replace=0, raqam=None):
	"""Pekin list qatorlarini (Kimi o'qigan) fura + zavod + pekin list raqami bo'yicha saqlash
	(bitta zavodning bir nechta pekin listi bo'lishi mumkin). Shu raqamli pekin list bor va
	`replace` berilmagan bo'lsa — hech narsa o'zgarmaydi, {"exists": nom, "qatorlar": soni}
	qaytadi (brauzer "almashtirilsinmi?" deb so'raydi)."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	raqam = (raqam or "").strip()
	if not raqam:
		frappe.throw(_("Pekin list / invoice raqamini kiriting"))
	clean = _clean(rows)
	if not clean:
		frappe.throw(_("Pekin list bo'sh — faylda mahsulot qatori topilmadi"))
	_check_zavod(zavod)
	if not fura or fura not in furalar.plates_of(order_detail):
		frappe.throw(_('"{0}" Order Detail\'ning Furalar jadvalida "{1}" furasi yo\'q').format(order_detail, fura or "-"))

	existing = frappe.db.get_value(ID, {"order_detail": order_detail, "xitoy_mashina_nomeri": fura, "xitoy_postavshik": zavod, "pekin_raqami": raqam})
	if existing and not cint(replace):
		return {"exists": existing, "qatorlar": _row_count(existing)}
	if existing:
		doc = frappe.get_doc(ID, existing)
		doc.check_permission("write")
		doc.set("pekin_list", [])
	else:
		frappe.has_permission(ID, "create", throw=True)
		doc = frappe.get_doc({"doctype": ID, "order_detail": order_detail, "xitoy_mashina_nomeri": fura, "xitoy_postavshik": zavod, "pekin_raqami": raqam})
	zavodlar.add_to_order(frappe.db.get_value("Order Detail", order_detail, "order"), zavod)
	for row in clean:
		doc.append("pekin_list", row)
	doc.save()
	return {"name": doc.name, "qatorlar": len(doc.pekin_list), "jami_tonna": flt(doc.jami_tonna, 3), "jami_kub": flt(doc.jami_kub, 3)}


@frappe.whitelist()
def uploaded(order_detail):
	"""Order Detail'ga yuklangan pekin listlar: fura, zavod, raqam, qatorlar, tonna, kub."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	docs = frappe.get_all(
		ID,
		filters={"order_detail": order_detail},
		fields=["name", "xitoy_mashina_nomeri as fura", "xitoy_postavshik as zavod", "pekin_raqami", "jami_tonna", "jami_kub"],
		order_by="creation asc",
	)
	for d in docs:
		d["qatorlar"] = _row_count(d.name)
		d["jami_tonna"], d["jami_kub"] = flt(d.jami_tonna, 3), flt(d.jami_kub, 3)
	return docs


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def zavod_search(doctype, txt, searchfield, start, page_len, filters):
	"""Zavod tanlovi: Xitoy zavodlari guruhidagi istalgan mijoz kartasi, Order'dagilari birinchi
	(bitta zavodning bir nechta pekin listi bo'lishi mumkin — yuklangan zavod ham chiqadi)."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else filters or {}
	txt = (txt or "").strip()
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	conditions = {"disabled": 0}
	if group:
		conditions["customer_group"] = group
	or_filters = {"name": ["like", f"%{txt}%"], "customer_name": ["like", f"%{txt}%"]} if txt else None
	found = frappe.get_all("Customer", filters=conditions, or_filters=or_filters, fields=["name", "customer_name"], order_by="name asc", limit=500)
	first = zavodlar.order_zavodlar(filters.get("order"))
	found.sort(key=lambda c: (first.index(c.name) if c.name in first else len(first), c.name))
	start, page_len = int(start or 0), int(page_len or 20)
	return [(c.name, c.customer_name) for c in found[start : start + page_len]]
