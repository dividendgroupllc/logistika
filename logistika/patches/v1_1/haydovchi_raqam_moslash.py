# Haydovchi kartasi boshqa kartaga birlashtirilganda (Rename + Merge) fura qatorlari yangi kartaga o'tgan, lekin
# raqam nusxalari eskicha qolgan (2026-12-12, prod: Akfalight-3-1 — 鲁H155E5, karta 鲁H166E5). Xitoy haydovchi
# kartalariga bog'langan, raqami kartadagidan farq qiladigan hujjatlarda raqam kartadagiga almashtiriladi.

import frappe

from logistika.erp_for_logistics.fura_raqam import FURA, align_plates


def execute():
	group = frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group")
	if not group:
		return
	drivers = frappe.db.sql_list(
		f"""select distinct f.xitoy_haydovchi from `tab{FURA}` f inner join `tabSupplier` s on s.name = f.xitoy_haydovchi
		where f.parenttype = 'Order Detail' and s.supplier_group = %s and ifnull(s.xitoy_mashina_nomeri, '') != ''
		and binary f.xitoy_mashina_nomeri != binary s.xitoy_mashina_nomeri""",
		group,
	)
	for driver in drivers:
		try:
			align_plates(driver)
		except frappe.ValidationError:
			frappe.clear_last_message()
			print(f"haydovchi_raqam_moslash: {driver} — raqam boshqa fura bilan to'qnashdi, qo'lda tuzating")
