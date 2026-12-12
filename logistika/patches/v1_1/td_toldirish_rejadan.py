# Truck Dispatch to'lishi (2026-12-12, prod TD-2026-00051: 213%, rejada 47%): rejaga bog'langan mashinalarda to'lish
# butun Xitoy fura yukidan hisoblangan — rejadagi yukdan qayta hisoblanadi (hujjat qayta saqlanmaydi).

import frappe


def execute():
	for name in frappe.get_all("Truck Dispatch", filters={"docstatus": ["<", 2], "ortish_rejasi": ["is", "set"]}, pluck="name"):
		recompute(name)


def recompute(name):
	doc = frappe.get_doc("Truck Dispatch", name)
	try:
		doc.set_assigned_trucks()
	except frappe.ValidationError:
		frappe.clear_last_message()
		print(f"td_toldirish_rejadan: {name} — qayta hisoblanmadi, qo'lda saqlang")
		return
	frappe.db.set_value(
		"Truck Dispatch", name,
		{f: doc.get(f) for f in ("boshqa_mijozlar_tonna", "boshqa_mijozlar_kub", "toldirish_foiz", "toldirish_kub_foiz")},
		update_modified=False,
	)
	for row in doc.get("xitoy_furalar") or []:
		frappe.db.set_value(row.doctype, row.name, {"tonna": row.tonna, "kub": row.kub}, update_modified=False)
