# Xitoy Eksport Paketi "Holat" (2026-12-12) — eski paketlarga zavodlar holatidan.
import frappe


def execute():
	from logistika.erp_for_logistics import xeh_paket

	frappe.reload_doc("erp_for_logistics", "doctype", "xitoy_eksport_paketi")
	for name in frappe.get_all(xeh_paket.PAKET, pluck="name"):
		xeh_paket.refresh_holat(name)
