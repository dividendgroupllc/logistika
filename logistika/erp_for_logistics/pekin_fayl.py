# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Pekin list fayli Ichki Deklaratsiyada (2026-12-12): Kimi o'qigan asl fayl hujjatga biriktiriladi
# ("Pekin list fayli" maydoni). Fayl brauzerdan maxfiy (private) yuklanadi; faqat shu foydalanuvchining
# o'zi yuklagan va hali biriktirilmagan fayl (yoki mix zakazda — shu fayl boshqa pekin listga biriktirilgan
# bo'lsa, nusxa yozuvi) — boshqa hujjatning maxfiy faylini URL orqali "olib qo'yib" bo'lmasin.

import frappe
from frappe import _

FIELD = "pekin_fayl"


def attach(doc):
	url = doc.get(FIELD)
	if not url:
		return
	files = frappe.get_all(
		"File", filters={"file_url": url}, fields=["name", "owner", "file_name", "is_private", "attached_to_doctype", "attached_to_name"], order_by="creation asc"
	)
	if any((f.attached_to_doctype, f.attached_to_name) == (doc.doctype, doc.name) for f in files):
		return
	mine = [f for f in files if f.owner == frappe.session.user]
	free = next((f for f in mine if not f.attached_to_name), None)
	if free:
		frappe.db.set_value("File", free.name, {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "attached_to_field": FIELD})
		return
	source = next((f for f in mine if f.attached_to_doctype == doc.doctype), None)
	if not source:
		raise frappe.PermissionError(_("Pekin list faylini shu oynada qayta yuklang"))
	# Mix zakaz: bitta fayl bir nechta pekin listga — har biriga o'z biriktirmasi (fayl diskda bitta).
	frappe.get_doc(
		{
			"doctype": "File", "file_url": url, "file_name": source.file_name, "is_private": source.is_private,
			"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "attached_to_field": FIELD,
		}
	).insert(ignore_permissions=True)
