# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# /privacy — maxfiylik siyosati (2026-11-29). Meta (WhatsApp Business ilovasi) Live rejimi uchun
# ochiq havola talab qiladi; "#delete" — ma'lumotni o'chirish yo'riqnomasi (shu URL'ning o'zi).
# Kompaniya nomi va aloqa ma'lumotlari tizimdan (Company, Logistika Settings).

import frappe

no_cache = 1
UPDATED = "2026-11-29"


def _company():
	name = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value("Company", {}, "name")
	return frappe.db.get_value("Company", name, ["company_name", "email", "phone_no", "website"], as_dict=True) or frappe._dict()


def _phone():
	return frappe.db.get_single_value("Logistika Settings", "mijoz_aloqa_telefoni")


def get_context(context):
	company = _company()
	context.no_cache = 1
	context.company = company.company_name or "Litella"
	context.email = company.email
	context.phone = _phone() or company.phone_no
	context.site = frappe.utils.get_url()
	context.updated = UPDATED
	return context
