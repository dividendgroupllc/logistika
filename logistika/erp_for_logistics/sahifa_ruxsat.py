# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Yuklar kuzatuvi — kim ko'radi (2026-12-11): rollar Logistika Settings'dan (System Manager) qo'shiladi va olib
# tashlanadi. Manba — Frappe'ning Custom Role'i (standart "Role Permission for Page and Report" oynasi bilan bir
# xil); sahifaning o'zida (Page) faqat System Manager — olib tashlangan rol haqiqatan chiqadi. Server ham shu
# ruxsatni tekshiradi (Page.is_permitted).

import frappe
from frappe import _

PAGE = "yuklar-kuzatuvi"
DOIM = "System Manager"
YASHIRIN = ("Administrator", "Guest", "All", "Desk User")


def custom_roles(page=PAGE):
	name = frappe.db.get_value("Custom Role", {"page": page}, "name")
	return [d.role for d in frappe.get_doc("Custom Role", name).roles] if name else []


def set_roles(roles, page=PAGE):
	roles = [r for r in dict.fromkeys(roles or []) if r and r not in YASHIRIN]
	missing = [r for r in roles if not frappe.db.exists("Role", r)]
	if missing:
		frappe.throw(_("Bunday rol yo'q: {0}").format(", ".join(missing)))
	if DOIM not in roles:
		roles.insert(0, DOIM)
	name = frappe.db.get_value("Custom Role", {"page": page}, "name")
	doc = frappe.get_doc("Custom Role", name) if name else frappe.get_doc({"doctype": "Custom Role", "page": page})
	doc.set("roles", [{"role": r} for r in roles])
	doc.flags.ignore_permissions = True
	doc.save()
	frappe.clear_cache()  # sahifa ruxsati foydalanuvchi keshida (has_role:Page, bootinfo)
	return roles


def _faqat_admin():
	# frappe.only_for testda tekshirmaydi — o'zimiz.
	if DOIM not in frappe.get_roles():
		raise frappe.PermissionError(_("Sahifa ruxsatlarini faqat System Manager o'zgartiradi"))


def ruxsat_bor(page=PAGE):
	return bool(frappe.get_doc("Page", page).is_permitted())


@frappe.whitelist()
def rollar():
	"""{tanlangan: sahifani ko'radigan rollar, hammasi: tanlash uchun rollar}."""
	_faqat_admin()
	page_roles = frappe.get_all("Has Role", filters={"parent": PAGE, "parenttype": "Page"}, pluck="role")
	return {
		"tanlangan": list(dict.fromkeys([*page_roles, *custom_roles()])),
		"hammasi": frappe.get_all(
			"Role", filters={"disabled": 0, "desk_access": 1, "name": ["not in", YASHIRIN]}, pluck="name", order_by="name asc"
		),
	}


@frappe.whitelist(methods=["POST"])
def saqlash(rollar):
	_faqat_admin()
	try:
		rollar = frappe.parse_json(rollar) if isinstance(rollar, str) else rollar
	except ValueError:
		rollar = None
	if not isinstance(rollar, list) or not all(isinstance(r, str) for r in rollar):
		frappe.throw(_("Rollar ro'yxati noto'g'ri"))
	return {"rollar": set_roles(rollar)}
