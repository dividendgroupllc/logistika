# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Omborchi telefon sahifasi (/app/omborchi) API'si (2026-11-29, spec
# docs/superpowers/specs/2026-11-29-omborchi-mobil-design.md). Har qadam darhol qoralama
# hujjatga yoziladi (Warehouse Intake / KZ Truck Loading); tasdiqlash — mavjud submit.

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from logistika.erp_for_logistics import ombor_tarozi

ROLES = ("Omborchi", "System Manager")
WI, KZL = "Warehouse Intake", "KZ Truck Loading"
# hujjat → (o'zgartiriladigan maydonlar, qatorlar jadvali, qator fakt maydoni)
EDIT = {
	WI: (("kirish_vazni", "chiqish_vazni"), "items", "fakt_qty"),
	KZL: (("bosh_vazn", "chiqish_vazn"), "yuklar", "fakt_ortilgan"),
}
BOSQICHLAR = {
	WI: ("Kirish", "Yuk kelgan", "Tushirilgan", "Chiqish tarozi"),
	KZL: ("Bo'sh tarozi", "Ortish", "Chiqish tarozi"),
}


def _require_role():
	if not set(ROLES) & set(frappe.get_roles()):
		raise frappe.PermissionError(_("Bu sahifa omborchilar uchun"))


def _load(doctype, name, ptype="write"):
	_require_role()
	if doctype not in EDIT:
		frappe.throw(_("Noto'g'ri hujjat turi"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(ptype)
	return doc


def _draft(doc):
	if doc.docstatus != 0:
		frappe.throw(_("Hujjat allaqachon tasdiqlangan"))


@frappe.whitelist()
def home():
	_require_role()
	from logistika.erp_for_logistics.api import china_plates_on_road

	drafts = [
		{"doctype": WI, "name": d.name, "title": d.fura, "sana": d.sana}
		for d in frappe.get_list(WI, filters={"docstatus": 0}, fields=["name", "fura", "sana"], order_by="modified desc", limit=20)
	] + [
		{"doctype": KZL, "name": d.name, "title": f"{d.kz_truck} · {d.order}", "sana": d.sana}
		for d in frappe.get_list(KZL, filters={"docstatus": 0}, fields=["name", "kz_truck", "order", "sana"], order_by="modified desc", limit=20)
	]
	return {"drafts": drafts, "trucks": china_plates_on_road()}


@frappe.whitelist(methods=["POST"])
def start_intake(fura):
	"""Xitoy fura tanlandi — shu fura uchun qoralama (bo'lsa o'sha), yuklar pekin list'dan."""
	_require_role()
	from logistika.erp_for_logistics.ombor_ledger import pull_for_warehouse_intake

	existing = frappe.db.get_value(WI, {"fura": fura, "docstatus": 0}, "name")
	if existing:
		return existing
	doc = frappe.get_doc({"doctype": WI, "fura": fura, "sana": frappe.utils.today(), "items": pull_for_warehouse_intake(fura)})
	doc.insert()
	return doc.name


@frappe.whitelist()
def kz_options():
	"""Ortishga tayyor (Order, KZ fura): Truck Dispatch'da qo'yilgan, hali ortilmagan, Order'ning
	omborda yuki bor."""
	_require_role()
	from logistika.erp_for_logistics.api import kz_trucks_for_loading, orders_with_stock

	result = []
	for order, client in orders_with_stock("Order", "", "name", 0, 200, {}):
		for truck in kz_trucks_for_loading(order):
			result.append({"order": order, "client": client, "kz_truck": truck})
	return result


@frappe.whitelist(methods=["POST"])
def start_loading(order, kz_truck):
	_require_role()
	from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading

	existing = frappe.db.get_value(KZL, {"order": order, "kz_truck": kz_truck, "docstatus": 0}, "name")
	if existing:
		return existing
	doc = frappe.get_doc(
		{"doctype": KZL, "order": order, "kz_truck": kz_truck, "sana": frappe.utils.today(), "yuklar": pull_for_kz_loading(order, kz_truck)}
	)
	doc.insert()
	return doc.name


@frappe.whitelist()
def get_doc(doctype, name):
	doc = _load(doctype, name, "read")
	fields, table, qty = EDIT[doctype]
	return {
		"doctype": doctype,
		"name": doc.name,
		"docstatus": doc.docstatus,
		"fura": doc.get("fura"),
		"order": doc.get("order"),
		"kz_truck": doc.get("kz_truck"),
		"ombor": doc.ombor,
		**{f: doc.get(f) for f in fields},
		"tarozi_yuk_vazni": doc.get("tarozi_yuk_vazni"),
		"tarozi_farq": doc.get("tarozi_farq"),
		"hisob_tonna": flt(ombor_tarozi.loaded_tonnage(doc) if doctype == KZL else ombor_tarozi.intake_tonnage(doc), 3),
		"rows": [
			{
				"name": r.name,
				"order": r.order,
				"china_truck": r.get("china_truck"),
				"part_name": r.part_name,
				"quantity": flt(r.get("ombor_fakt") if doctype == KZL else r.quantity),
				"fakt": flt(r.get(qty)),
				"reja": flt(r.get("reja")) if doctype == KZL else 0,  # KZ Ortish Rejasi (2026-11-30)
			}
			for r in doc.get(table)
		],
		"rasmlar": [{"bosqich": r.bosqich, "rasm": r.rasm, "vaqt": str(r.vaqt or "")} for r in doc.get("rasmlar") or []],
		"bosqichlar": BOSQICHLAR[doctype],
		"majburiy": cint(frappe.db.get_single_value("Logistika Settings", "ombor_tarozi_majburiy")),
	}


@frappe.whitelist(methods=["POST"])
def save_values(doctype, name, values):
	"""values: {"fields": {vazn maydonlari}, "rows": {qator: fakt}} — faqat ruxsat etilganlari."""
	doc = _load(doctype, name)
	_draft(doc)
	values = frappe.parse_json(values) if isinstance(values, str) else values or {}
	fields, table, qty = EDIT[doctype]
	for field, value in (values.get("fields") or {}).items():
		if field in fields:
			doc.set(field, flt(value))
	rows = values.get("rows") or {}
	for row in doc.get(table):
		if row.name in rows:
			row.set(qty, flt(rows[row.name]))
	doc.save()
	return get_doc(doctype, name)


@frappe.whitelist(methods=["POST"])
def add_photo(doctype, name, bosqich, file_url, lat=None, lng=None):
	doc = _load(doctype, name)
	_draft(doc)
	if bosqich not in BOSQICHLAR[doctype]:
		frappe.throw(_("Noma'lum bosqich: {0}").format(bosqich))
	if not frappe.db.exists("File", {"file_url": file_url, "attached_to_doctype": doctype, "attached_to_name": name}):
		frappe.throw(_("Rasm shu hujjatga yuklanmagan"))
	doc.append("rasmlar", {"bosqich": bosqich, "rasm": file_url, "vaqt": now_datetime(), "lat": flt(lat) or None, "lng": flt(lng) or None})
	doc.save()
	return get_doc(doctype, name)


@frappe.whitelist(methods=["POST"])
def submit(doctype, name):
	doc = _load(doctype, name, "submit")
	_draft(doc)
	doc.submit()
	return {"name": doc.name, "docstatus": doc.docstatus}
