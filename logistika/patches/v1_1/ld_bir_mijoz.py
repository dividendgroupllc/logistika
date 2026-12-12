# Bitta mijoz + bitta KZ fura = bitta LD (2026-12-12, prod 511BYY02/16ATC02: LD-2026-00040 va LD-2026-00041).
# 1) `orderlar` bo'sh eski LD'larda — asosiy Order. 2) Bir furada bir guruhning (mijoz + hujjat belgilari)
# bir nechta LD'si bo'lsa: keyingisi hali boshida va bo'sh bo'lsa — birinchisiga qo'shiladi va o'chiriladi;
# ishi boshlangan LD'ga tegilmaydi (qo'lda hal qilinadi).

import frappe
from frappe.utils import flt

from logistika.erp_for_logistics import ld_order

LD = "Logistic Documentation"
QORALAMA = "Peregruz qilinyapti"
WORK_FIELDS = ("peregruz_hujjat", "peregruz_sent", "pekin_invoice", "ed", "cmr", "co", "ed_cmr_tayyor", "ed_tayyor", "broker", "tranzit_hujjat", "tr_hujjat_turi", "tannarx_je")
ROW_WORK = ("peregruz", "invoice", "ed", "cmr", "co", "peregruz_sent")


def execute():
	frappe.db.sql(f"update `tab{LD}` set orderlar = `order` where ifnull(orderlar, '') = '' and ifnull(`order`, '') != ''")
	groups = {}
	for d in frappe.get_all(LD, filters={"docstatus": ["<", 2], "kz_truck": ["is", "set"]}, fields=["name", "order", "kz_truck"], order_by="creation asc"):
		if d.order:
			groups.setdefault((d.kz_truck, ld_order.group_key(d.order)), []).append(d.name)
	for names in groups.values():
		if len(names) < 2:
			continue
		target, rest = names[0], names[1:]
		for name in rest:
			doc = frappe.get_doc(LD, name)
			reason = _busy(doc)
			if reason:
				print(f"LD {name} {target}ga qo'shilmadi: {reason}")
				continue
			orders = ld_order.orders_of(doc)
			frappe.delete_doc(LD, name, ignore_permissions=True, force=True)
			ld_order.add_orders(target, orders)
			print(f"LD {name} ({', '.join(orders)}) -> {target}")


def _busy(doc):
	"""Ishi boshlangan bo'lsa — sababi, bo'sh bo'lsa None."""
	if doc.status != QORALAMA:
		return f"holati {doc.status}"
	busy = [f for f in WORK_FIELDS if doc.get(f)]
	if busy:
		return ", ".join(busy)
	if any(flt(r.summa) for r in doc.get("xarajatlar") or []):
		return "xarajat yozilgan"
	if doc.get("qaytarishlar"):
		return "qaytarishlar bor"
	if any(r.get(f) for r in doc.get("co_zavodlar") or [] for f in ROW_WORK):
		return "zavod qatorida fayl bor"
	if frappe.db.exists("LD Xabar", {"logistic_documentation": doc.name}):
		return "yozishma bor"
	if frappe.db.exists("File", {"attached_to_doctype": LD, "attached_to_name": doc.name}):
		return "fayl biriktirilgan"
	return None
