# LD (2026-12-11): "ED va CMR tayyor" endi "CMR tayyor" — ED alohida, eng oxirida ("ED tayyor"). Eski tartibda
# "tayyor" ED'ni ham o'z ichiga olgan — shunday LD'lar ED tayyor deb belgilanadi ("Mening ishim"ga qaytib chiqmasin).

import frappe


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "logistic_documentation")
	frappe.db.sql("update `tabLogistic Documentation` set ed_tayyor = 1 where ed_cmr_tayyor = 1 and ifnull(ed_tayyor, 0) = 0")
