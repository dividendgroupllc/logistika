# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Bir nechta zavod (2026-12-01): Order'da zavodlar jadvali (bitta truckda bir nechta zavod yuki,
# masalan 40 ta); Order Detail'da shu yuk qaysi zavodlardan; pekin list (Ichki Deklaratsiya)
# Xitoy fura + zavod bo'yicha alohida; Xitoy eksport hujjati har pekin list uchun bittadan.
# "xitoy_postavshik" maydonlari — asosiy (birinchi) zavod, eski hisobotlar uchun.

import frappe
from frappe import _


def order_zavodlar(order):
	"""Order'ning zavodlari (jadval tartibida); jadval bo'sh bo'lsa — "Xitoy postavshik"."""
	if not order:
		return []
	rows = frappe.get_all("Order Zavod", filters={"parent": order, "parenttype": "Order"}, pluck="zavod", order_by="idx asc")
	if rows:
		return list(dict.fromkeys(rows))
	main = frappe.db.get_value("Order", order, "xitoy_postavshik")
	return [main] if main else []


def detail_zavodlar(order_detail):
	"""Order Detail'dagi yuk zavodlari; tanlanmagan bo'lsa — Order'niki."""
	if not order_detail:
		return []
	rows = frappe.get_all("Order Detail Zavod", filters={"parent": order_detail, "parenttype": "Order Detail"}, pluck="zavod", order_by="idx asc")
	return list(dict.fromkeys(rows)) or order_zavodlar(frappe.db.get_value("Order Detail", order_detail, "order"))


def sync_order(doc, submitted=False):
	"""Order: jadval bo'sh bo'lsa — "Xitoy postavshik"dan; takror yo'q; guruh tekshiruvi;
	asosiy zavod — birinchisi."""
	if not doc.zavodlar and doc.xitoy_postavshik:
		doc.append("zavodlar", {"zavod": doc.xitoy_postavshik, "zavod_raqami": doc.xitoy_zavod_raqami})
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	seen = set()
	for row in doc.zavodlar:
		if row.zavod in seen:
			frappe.throw(_('Zavodlar: "{0}" ikki marta').format(row.zavod))
		seen.add(row.zavod)
		if group and frappe.db.get_value("Customer", row.zavod, "customer_group") != group:
			frappe.throw(_('Zavod "{0}" "{1}" guruhidan bo\'lishi kerak').format(row.zavod, group))
	if doc.zavodlar and not submitted:
		doc.xitoy_postavshik = doc.zavodlar[0].zavod


def sync_detail(doc):
	"""Order Detail: zavodlar Order'dagilardan; Order'da bitta zavod bo'lsa — o'zi."""
	allowed = order_zavodlar(doc.order)
	if not doc.get("zavodlar") and len(allowed) == 1:
		doc.append("zavodlar", {"zavod": allowed[0]})
	for row in doc.get("zavodlar") or []:
		if allowed and row.zavod not in allowed:
			frappe.throw(_('"{0}" zavodi "{1}" Order\'ida yo\'q').format(row.zavod, doc.order))
	chosen = [r.zavod for r in doc.get("zavodlar") or []]
	doc.xitoy_postavshik = chosen[0] if chosen else (allowed[0] if allowed else None)


def sync_declaration(doc):
	"""Pekin list: zavod — Order Detail zavodlaridan (bitta bo'lsa o'zi, bir nechta bo'lsa majburiy)."""
	allowed = detail_zavodlar(doc.order_detail)
	if not doc.xitoy_postavshik and len(allowed) == 1:
		doc.xitoy_postavshik = allowed[0]
	if len(allowed) > 1 and not doc.xitoy_postavshik:
		frappe.throw(_("Pekin list qaysi zavodniki — \"Zavod\"ni tanlang ({0})").format(", ".join(allowed)))
	if doc.xitoy_postavshik and allowed and doc.xitoy_postavshik not in allowed:
		frappe.throw(_('"{0}" zavodi bu Order Detail zavodlarida yo\'q: {1}').format(doc.xitoy_postavshik, ", ".join(allowed)))


@frappe.whitelist()
def zavod_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link tanlovi: Order (yoki Order Detail) zavodlari."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else filters or {}
	names = detail_zavodlar(filters.get("order_detail")) if filters.get("order_detail") else order_zavodlar(filters.get("order"))
	txt = (txt or "").lower()
	return [(n,) for n in names if txt in n.lower()][int(start) : int(start) + int(page_len)]
