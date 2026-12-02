# Warehouse Intake (2026-12-02): tushirilgan yukning jami tonna va kubi — eski hujjatlarga ham
# (qatorlardagi pekin list vazni/hajmi × fakt soni, ombor_tarozi bilan bir xil).

import frappe
from frappe.utils import flt

from logistika.erp_for_logistics.ombor_tarozi import intake_kub, intake_tonnage


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "warehouse_intake")
	for name in frappe.get_all("Warehouse Intake", filters={"docstatus": ["<", 2]}, pluck="name"):
		doc = frappe.get_doc("Warehouse Intake", name)
		frappe.db.set_value(
			"Warehouse Intake",
			name,
			{"jami_tonna": flt(intake_tonnage(doc), 3), "jami_kub": flt(intake_kub(doc), 3)},
			update_modified=False,
		)
