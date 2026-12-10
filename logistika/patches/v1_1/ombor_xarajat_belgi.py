# Ombor hujjatlari ro'yxati (2026-12-10): eski tushirish/ortish hujjatlariga "xarajat_yozilgan"
# belgisi — ro'yxatda "Xarajati yozilmagan" rangi to'g'ri chiqishi uchun.

import frappe

DOCS = (
	("Warehouse Intake", "warehouse_intake", "tushirish_xarajatlari"),
	("KZ Truck Loading", "kz_truck_loading", "yuklash_xarajatlari"),
)


def execute():
	for doctype, folder, table in DOCS:
		frappe.reload_doc("erp_for_logistics", "doctype", folder)
		frappe.db.sql(
			f"""update `tab{doctype}` p set p.xarajat_yozilgan = exists (
				select 1 from `tabOmbor Xarajati Item` i
				where i.parent = p.name and i.parenttype = %(dt)s and i.parentfield = %(field)s and i.summa > 0)""",
			{"dt": doctype, "field": table},
		)
