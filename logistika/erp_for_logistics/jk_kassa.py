# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# JK Kassa (2026-12-14): Logistika Settings'dagi "JK Kassa roli"dagi xodim Kassa'da faqat Приход va Расход
# qiladi. Kontragent — Supplier, faqat "JK Kassa Supplier group"dan; Расход'da xarajat — "JK Kassa xarajatlar
# guruhi" (masalan "JK Logistik - HL") ichidagi hisoblar; to'lov usuli — Settings'da tanlanganlar.
# System Manager cheklanmaydi. Forma — frappe.boot.jk_kassa (kassa.js), server — Kassa.validate.

import frappe
from frappe import _

SETTINGS = "Logistika Settings"
TURLAR = ("Приход", "Расход")
SUPPLIER, RASXOD = "Supplier", "Расходы"


def cheklov(user=None):
	"""Shu foydalanuvchiga JK cheklovi: {supplier_group, xarajat_guruhi, tolov_usullari} yoki None."""
	user = user or frappe.session.user
	role = frappe.db.get_single_value(SETTINGS, "jk_kassa_roli")
	if not role:
		return None
	roles = set(frappe.get_roles(user))
	if role not in roles or "System Manager" in roles:
		return None
	return {
		"supplier_group": frappe.db.get_single_value(SETTINGS, "jk_kassa_supplier_group"),
		"xarajat_guruhi": frappe.db.get_single_value(SETTINGS, "jk_kassa_xarajat_guruhi"),
		"tolov_usullari": frappe.get_all(
			"JK Kassa Tolov Usuli", filters={"parent": SETTINGS, "parenttype": SETTINGS}, pluck="mode_of_payment", order_by="idx asc"
		),
	}


def _xarajat_hisoblari_sql(group):
	lft, rgt = frappe.db.get_value("Account", group, ["lft", "rgt"]) or (0, 0)
	return "is_group = 0 and lft > %(lft)s and rgt < %(rgt)s", {"lft": lft, "rgt": rgt}


def validate_kassa(doc):
	rule = cheklov()
	if not rule:
		return
	if doc.transaction_type not in TURLAR:
		frappe.throw(_("JK Kassa'da faqat Приход va Расход qilinadi"))
	if doc.party_type == SUPPLIER:
		if rule["supplier_group"] and frappe.db.get_value("Supplier", doc.party, "supplier_group") != rule["supplier_group"]:
			frappe.throw(_("Kontragent faqat {0} guruhidan bo'lishi kerak").format(rule["supplier_group"]))
	elif doc.party_type == RASXOD and doc.transaction_type == "Расход":
		if doc.get("order"):
			frappe.throw(_("JK Kassa xarajati Order'ga yozilmaydi"))
		if rule["xarajat_guruhi"]:
			cond, values = _xarajat_hisoblari_sql(rule["xarajat_guruhi"])
			ok = frappe.db.sql(f"select 1 from `tabAccount` where name = %(acc)s and {cond}", {**values, "acc": doc.expense_account})
			if not ok:
				frappe.throw(_("Xarajat faqat {0} guruhidagi hisoblardan bo'lishi kerak").format(rule["xarajat_guruhi"]))
	else:
		frappe.throw(_("JK Kassa'da kontragent turi: Supplier yoki (Расход'da) Расходы"))
	if rule["tolov_usullari"] and doc.mode_of_payment not in rule["tolov_usullari"]:
		frappe.throw(_("To'lov usuli faqat: {0}").format(", ".join(rule["tolov_usullari"])))


def _rule():
	rule = cheklov()
	if not rule:
		frappe.throw(_("Bu qidiruv faqat JK Kassa xodimi uchun"), frappe.PermissionError)
	return rule


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def supplier_query(doctype, txt, searchfield, start, page_len, filters):
	rule = _rule()
	return frappe.db.sql(
		"""select name, supplier_name from `tabSupplier`
		where disabled = 0 and supplier_group = %(group)s and (name like %(txt)s or supplier_name like %(txt)s)
		order by supplier_name limit %(start)s, %(page_len)s""",
		{"group": rule["supplier_group"] or "", "txt": f"%{txt or ''}%", "start": int(start or 0), "page_len": int(page_len or 20)},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def expense_query(doctype, txt, searchfield, start, page_len, filters):
	rule = _rule()
	if not rule["xarajat_guruhi"]:
		return []
	cond, values = _xarajat_hisoblari_sql(rule["xarajat_guruhi"])
	return frappe.db.sql(
		f"""select name, account_name from `tabAccount`
		where {cond} and (name like %(txt)s or account_name like %(txt)s)
		order by lft limit %(start)s, %(page_len)s""",
		{**values, "txt": f"%{txt or ''}%", "start": int(start or 0), "page_len": int(page_len or 50)},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def mop_query(doctype, txt, searchfield, start, page_len, filters):
	rule = _rule()
	txt = (txt or "").lower()
	return [[m] for m in rule["tolov_usullari"] if txt in m.lower()][int(start or 0) : int(start or 0) + int(page_len or 20)]
