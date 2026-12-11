# KZ ortish rejasi (2026-12-11): yuk qayerga va qachon borishi — mavjud (bekor qilinmagan) rejalarga Order'dan.

import frappe


def execute():
	from logistika.erp_for_logistics import kz_reja

	for dt in ("kz_ortish_rejasi", "kz_ortish_rejasi_item"):
		frappe.reload_doc("erp_for_logistics", "doctype", dt)
	for name in frappe.get_all(kz_reja.DOCTYPE, filters={"docstatus": ["<", 2]}, pluck="name"):
		kz_reja.refresh_destination(name)
