# Sarf materiallari (zanjir, kamar, paddon) KZ Truck Loading'dan olib tashlandi (2026-11-30) —
# ishlatilmagan edi. Jadval doctype'i va uning qatorlari o'chiriladi; hisobot uchun yaratilgan
# "Sarf materiallari xarajati" hisobi (ERPNext Account) tegilmaydi.

import frappe


def execute():
	if frappe.db.exists("DocType", "KZ Sarf Material"):
		frappe.delete_doc("DocType", "KZ Sarf Material", ignore_missing=True, force=True)
