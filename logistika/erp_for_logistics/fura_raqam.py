# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy fura raqamini tuzatish (2026-12-03): raqam ko'p hujjatga nusxa bo'lib yoziladi (kalit).
# Haydovchi kartasida (Supplier) raqam o'zgarsa — xato tuzatish deb, shu haydovchining fura
# qatorlari (eski raqam bilan) va ularning Order Detail'lariga bog'langan hamma hujjatlarda eski
# raqam yangisiga almashtiriladi (dashboard, mini app, kuzatuv shu nusxalardan o'qiydi).

import frappe
from frappe import _

FURA = "Order Detail Fura"


def sync_plate_with_name(doc, method=None):
	"""Haydovchi nomi — mashina raqami: nom o'zgarsa va raqam eski nomga teng bo'lsa — raqam ham."""
	before = doc.get_doc_before_save()
	if not before or before.supplier_name == doc.supplier_name:
		return
	if (doc.xitoy_mashina_nomeri or "") == (before.supplier_name or "") and doc.supplier_name:
		doc.xitoy_mashina_nomeri = doc.supplier_name


def on_supplier_update(doc, method=None):
	before = doc.get_doc_before_save()
	old = ((before.get("xitoy_mashina_nomeri") if before else "") or "").strip()
	new = (doc.get("xitoy_mashina_nomeri") or "").strip()
	if old and new and old != new:
		rename_plate(doc.name, old, new)


def rename_plate(driver, old, new):
	ods = frappe.get_all(FURA, filters={"parenttype": "Order Detail", "xitoy_haydovchi": driver, "xitoy_mashina_nomeri": old}, pluck="parent")
	ods = list(dict.fromkeys(ods))
	if not ods:
		return 0
	clash = frappe.get_all(FURA, filters={"parenttype": "Order Detail", "parent": ["in", ods], "xitoy_mashina_nomeri": new}, pluck="parent")
	if clash:
		frappe.throw(_('"{0}" raqami {1} da allaqachon bor — boshqa raqam tanlang').format(new, ", ".join(sorted(set(clash)))))
	p = {"old": old, "new": new, "ods": tuple(ods)}
	sql = frappe.db.sql
	sql("update `tabOrder Detail Fura` set xitoy_mashina_nomeri = %(new)s where parenttype = 'Order Detail' and parent in %(ods)s and xitoy_mashina_nomeri = %(old)s", p)
	sql("update `tabInternal Logistics Tracking` set fura = %(new)s where parenttype = 'Order Detail' and parent in %(ods)s and fura = %(old)s", p)
	sql("update `tabIchki Deklaratsiya` set xitoy_mashina_nomeri = %(new)s where order_detail in %(ods)s and xitoy_mashina_nomeri = %(old)s", p)
	sql("update `tabOrder Item Status Log` set fura = %(new)s where `order` in %(ods)s and fura = %(old)s", p)
	sql("update `tabOmbor Harakati` set fura = %(new)s where `order` in %(ods)s and fura = %(old)s", p)
	for item, parent, field in (
		("KZ Load Item", "KZ Truck Loading", "manba_china_truck"),
		("Peregruz Item", "Peregruz", "manba_china_truck"),
		("KZ Ortish Rejasi Item", None, None),
	):
		parents = frappe.db.sql_list(f"select distinct parent from `tab{item}` where `order` in %(ods)s and china_truck = %(old)s", p)
		sql(f"update `tab{item}` set china_truck = %(new)s where `order` in %(ods)s and china_truck = %(old)s", p)
		if parent and parents:
			sql(f"update `tab{parent}` set {field} = %(new)s where name in %(names)s and {field} = %(old)s", {**p, "names": tuple(parents)})
	wis = frappe.db.sql_list("select distinct parent from `tabWarehouse Intake Item` where `order` in %(ods)s", p)
	if wis:
		sql("update `tabWarehouse Intake` set fura = %(new)s where name in %(names)s and fura = %(old)s", {**p, "names": tuple(wis)})
	tds = frappe.db.sql_list("select distinct parent from `tabTruck Dispatch Fura` where order_detail in %(ods)s and china_truck = %(old)s", p)
	if tds:
		sql("update `tabTruck Dispatch Fura` set china_truck = %(new)s where parent in %(names)s and china_truck = %(old)s", {**p, "names": tuple(tds)})
		for td in tds:  # sarlavhadagi ro'yxat ("A, B")
			plates = frappe.get_all("Truck Dispatch Fura", filters={"parent": td}, pluck="china_truck", order_by="idx asc")
			frappe.db.set_value("Truck Dispatch", td, "china_truck", ", ".join(p for p in plates if p), update_modified=False)
	frappe.msgprint(_("Mashina raqami {0} → {1}: {2} ta Order Detail hujjatlarida almashtirildi").format(old, new, len(ods)), alert=True, indicator="green")
	return len(ods)
