"""Omborchi telefon sahifasi `omborchi` → `omborchi-telefon` (2026-12-14): Frappe v16'da
"Omborchi" workspace'i /desk/omborchi manzilini egallaydi, eski Page yozuvi o'chiriladi.
Standart Page'ni delete_doc developer mode'siz o'chirmaydi — yozuvlar bevosita o'chiriladi."""

import frappe


def execute():
	if not frappe.db.exists("Page", "omborchi"):
		return
	frappe.db.delete("Has Role", {"parenttype": "Page", "parent": "omborchi"})
	frappe.db.delete("Page", {"name": "omborchi"})
	frappe.clear_cache()
