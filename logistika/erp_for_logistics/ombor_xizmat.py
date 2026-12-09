# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Ombor xizmatlari — tushirish (Warehouse Intake) va ortish (KZ Truck Loading) xarajati
# (2026-11-30). Xarajat kontragentga (Supplier) qarz bo'lib yoziladi va Order tannarxiga o'tadi:
# qatordagi kontragentga (har xizmat — o'z kontragenti, 2026-12-07), bo'sh bo'lsa — hujjatniki
# (u ham bo'sh bo'lsa — Logistika Settings'dagi). Xarajat maydonlari permlevel 1 — omborchi ko'rmaydi; ularni Xitoy ichki
# logistikasi (submitdan keyin ham) kiritadi. 2026-12-09: Settings'da narx yo'q — xizmat (harajat turi) va
# kontragent; xarajat oynasida birinchi qatorga o'zi qo'yiladi, summani kirituvchi yozadi.
# Hujjatni yaratgan foydalanuvchi "foydalanuvchi" maydoniga yoziladi (Yuklar kuzatuvida ko'rinadi).

import frappe
from frappe import _
from frappe.utils import flt

KEYS = {
	"Warehouse Intake": ("tushirish", "tushirish_xarajatlari"),
	"KZ Truck Loading": ("ortish", "yuklash_xarajatlari"),
}


def _setting(field):
	return frappe.db.get_single_value("Logistika Settings", field)


def apply_defaults(doc):
	key, table = KEYS[doc.doctype]
	if not doc.get("foydalanuvchi"):
		doc.foydalanuvchi = doc.owner if not doc.is_new() and doc.owner else frappe.session.user
	if not doc.get("kontragent") and not doc.get("tolov_hisobi"):
		doc.kontragent = _setting(f"{key}_kontragenti")
	if not doc.get("valyuta"):
		from logistika.erp_for_logistics.tannarx import company_currency

		doc.valyuta = _setting("ombor_xizmat_valyuta") or company_currency()


def _require_cost_writer(doctype):
	if doctype not in KEYS:
		frappe.throw(_("Noto'g'ri hujjat turi"))
	if 1 not in frappe.get_meta(doctype).get_permlevel_access("write"):
		raise frappe.PermissionError(_("Xarajatlarni kiritish huquqingiz yo'q"))


@frappe.whitelist()
def cost_defaults(doctype):
	"""Xarajat oynasi uchun: Settings'dagi xizmat (harajat turi) va kontragent."""
	_require_cost_writer(doctype)
	key, _table = KEYS[doctype]
	return {"harajat_turi": _setting(f"{key}_harajat_turi"), "kontragent": _setting(f"{key}_kontragenti")}



@frappe.whitelist(methods=["POST"])
def save_costs(doctype, name, xarajatlar, kontragent=None, valyuta=None):
	"""Submit qilingan tushirish/ortish hujjatiga xarajat kiritish (Xitoy ichki logistikasi) —
	faqat xarajat maydonlari o'zgaradi; hujjatni submit qilish huquqi kerak emas."""
	_require_cost_writer(doctype)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	_key, table = KEYS[doctype]
	rows = frappe.parse_json(xarajatlar) if isinstance(xarajatlar, str) else xarajatlar or []
	doc.set(
		table,
		[
			{"harajat_turi": r.get("harajat_turi"), "summa": flt(r.get("summa")), "kontragent": r.get("kontragent") or None, "izoh": r.get("izoh")}
			for r in rows
			if flt(r.get("summa")) > 0
		],
	)
	if kontragent:
		doc.kontragent = kontragent
	if valyuta:
		doc.valyuta = valyuta
	doc.flags.ignore_permissions = True
	doc.save()
	return {"tannarx_je": doc.get("tannarx_je")}
