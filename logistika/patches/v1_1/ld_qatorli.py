# LD qatorli rejim (2026-12-03): hali boshlanmagan (Qoralama, peregruz va invoice yo'q) LD'lar
# qatorli bo'ladi — har pekin list alohida qator; eski zavod qatoridagi CO fayli shu zavodning
# birinchi qatoriga o'tadi. Boshlangan LD'lar eski (sarlavha) oqimda qoladi.

import frappe

from logistika.erp_for_logistics import ld_qatorlar

LD = "Logistic Documentation"


def execute():
	if not frappe.db.has_column(LD, "qatorli") or not frappe.db.has_column("LD CO Zavod", "ichki_deklaratsiya"):
		return
	for name in frappe.get_all(
		LD,
		filters={"status": ["in", ["", "Qoralama", "Peregruz qilinyapti"]], "qatorli": 0, "peregruz_hujjat": ["is", "not set"], "pekin_invoice": ["is", "not set"]},
		pluck="name",
	):
		frappe.db.savepoint("ld_qatorli")
		try:
			_convert(name)
		except Exception:
			frappe.db.rollback(save_point="ld_qatorli")
			frappe.log_error(title=f"LD qatorli patch: {name}", message=frappe.get_traceback())


def _convert(name):
	doc = frappe.get_doc(LD, name)
	old_co = {}
	for r in doc.get("co_zavodlar") or []:
		if r.co and not r.ichki_deklaratsiya:
			old_co.setdefault(r.zavod, r.co)
	doc.qatorli = 1
	doc.set("co_zavodlar", [])
	ld_qatorlar.sync_rows(doc)
	for row in doc.co_zavodlar:
		if row.zavod in old_co:
			row.co = old_co.pop(row.zavod)
	doc.flags.status_transition = True  # tizim o'zgarishi (qo'lda tekshiruvlarsiz)
	doc.flags.ignore_permissions = True
	doc.flags.ignore_validate = True
	doc.save()
