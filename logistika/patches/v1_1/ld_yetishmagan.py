# 2026-12-01 dan oldin ortilgan KZ furalar uchun Logistic Documentation ochilmagan (avtomatik ochish
# keyin qo'shilgan) — KZ Transit'da "Yo'lga chiqdi" LD yakunlanmaguncha bosilmaydi. Hali yo'lga
# chiqmagan (KZ Transit "Yo'lda"/"Yakunlangan" emas) furalarga yetishmayotgan LD (qatorli) ochiladi.

import frappe

from logistika.erp_for_logistics import kz_fura

LD = "Logistic Documentation"
GONE = ("Yo'lda", "Yakunlangan")


def execute():
	if not frappe.db.has_column(LD, "qatorli"):
		return
	for name in frappe.get_all("KZ Truck Loading", filters={"docstatus": 1, "kz_truck": ["is", "set"]}, pluck="name", order_by="creation asc"):
		doc = frappe.get_doc("KZ Truck Loading", name)
		for order in kz_fura.orders_of_rows(doc):
			if frappe.db.exists(LD, {"order": order, "kz_truck": doc.kz_truck}):
				continue
			if frappe.db.exists("KZ Transit", {"order": order, "kz_truck": doc.kz_truck, "holati": ["in", GONE]}):
				continue
			frappe.db.savepoint("ld_yetishmagan")
			try:
				ld = frappe.get_doc({"doctype": LD, "sana": doc.sana, "order": order, "kz_truck": doc.kz_truck, "qatorli": 1})
				ld.flags.ignore_permissions = True
				ld.insert()
			except Exception:
				frappe.db.rollback(save_point="ld_yetishmagan")
				frappe.log_error(title=f"LD ochilmadi: {order} / {doc.kz_truck}", message=frappe.get_traceback())
