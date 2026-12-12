# Truck Dispatch bekor qilingan ortish rejasiga bog'lanib qolgan (2026-12-12, prod TD-2026-00048 → KOR-2026-00013,
# amend: KOR-2026-00013-1): amend zanjiridagi amaldagi rejaga o'tkaziladi, amend bo'lmasa — havola tozalanadi.

import frappe

KOR = "KZ Ortish Rejasi"


def _live(plan):
	seen = set()
	while plan and plan not in seen:
		seen.add(plan)
		if frappe.db.get_value(KOR, plan, "docstatus") != 2:
			return plan
		plan = frappe.db.get_value(KOR, {"amended_from": plan}, "name", order_by="creation desc")
	return None


def execute():
	for td, plan in frappe.db.sql(
		"""select t.name, t.ortish_rejasi from `tabTruck Dispatch` t inner join `tabKZ Ortish Rejasi` p on p.name = t.ortish_rejasi
		where p.docstatus = 2"""
	):
		live = _live(plan)
		frappe.db.set_value("Truck Dispatch", td, "ortish_rejasi", live, update_modified=False)
		if live:
			from logistika.patches.v1_1.td_toldirish_rejadan import recompute

			recompute(td)  # to'lish — amaldagi rejadan
