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


def pekin_zavodlar(order_detail, exclude=None):
	"""Order Detail'ga yuklangan pekin listlar zavodlari (yuklangan tartibda)."""
	if not order_detail:
		return []
	rows = frappe.get_all(
		"Ichki Deklaratsiya",
		filters={"order_detail": order_detail, "name": ["!=", exclude or ""], "xitoy_postavshik": ["is", "set"]},
		pluck="xitoy_postavshik",
		order_by="creation asc",
	)
	return list(dict.fromkeys(rows))


def sync_detail(doc):
	"""Order Detail: zavodlar — yuklangan pekin listlardan (2026-12-02); pekin list hali bo'lmasa —
	Order'dagilardan (Order'da bitta zavod bo'lsa o'zi)."""
	allowed = order_zavodlar(doc.order)
	from_lists = pekin_zavodlar(doc.name) if not doc.is_new() else []
	if from_lists:
		doc.set("zavodlar", [{"zavod": z} for z in from_lists])
	elif not doc.get("zavodlar") and len(allowed) == 1:
		doc.append("zavodlar", {"zavod": allowed[0]})
	for row in doc.get("zavodlar") or []:
		if allowed and row.zavod not in allowed:
			frappe.throw(_('"{0}" zavodi "{1}" Order\'ida yo\'q').format(row.zavod, doc.order))
	chosen = [r.zavod for r in doc.get("zavodlar") or []]
	doc.xitoy_postavshik = chosen[0] if chosen else (allowed[0] if allowed else None)


def refresh_detail(order_detail, exclude=None):
	"""Pekin list saqlandi/o'chirildi — Order Detail'dagi "Zavodlar" shu pekin listlardan qayta
	yoziladi (Order Detail'ni to'liq saqlamasdan)."""
	zavods = pekin_zavodlar(order_detail, exclude=exclude)
	if not zavods:
		return
	frappe.db.delete("Order Detail Zavod", {"parent": order_detail, "parenttype": "Order Detail"})
	for idx, zavod in enumerate(zavods, 1):
		frappe.get_doc(
			{"doctype": "Order Detail Zavod", "parent": order_detail, "parenttype": "Order Detail", "parentfield": "zavodlar", "idx": idx, "zavod": zavod}
		).db_insert()
	frappe.db.set_value("Order Detail", order_detail, "xitoy_postavshik", zavods[0], update_modified=False)


def add_to_order(order, zavod):
	"""Pekin list yuklashda tanlangan zavod Order'da bo'lmasa — Order'ga qo'shiladi (guruh
	tekshiruvi Order'ning o'zida)."""
	if not (order and zavod) or zavod in order_zavodlar(order):
		return
	doc = frappe.get_doc("Order", order)
	if not doc.zavodlar and doc.xitoy_postavshik:
		doc.append("zavodlar", {"zavod": doc.xitoy_postavshik, "zavod_raqami": doc.xitoy_zavod_raqami})
	doc.append("zavodlar", {"zavod": zavod})
	doc.flags.ignore_permissions = True
	doc.save()


def sync_declaration(doc):
	"""Pekin list: zavod — Order zavodlaridan (bitta bo'lsa o'zi, bir nechta bo'lsa majburiy)."""
	allowed = order_zavodlar(frappe.db.get_value("Order Detail", doc.order_detail, "order"))
	if not doc.xitoy_postavshik and len(allowed) == 1:
		doc.xitoy_postavshik = allowed[0]
	if len(allowed) > 1 and not doc.xitoy_postavshik:
		frappe.throw(_("Pekin list qaysi zavodniki — \"Zavod\"ni tanlang ({0})").format(", ".join(allowed)))
	if doc.xitoy_postavshik and allowed and doc.xitoy_postavshik not in allowed:
		frappe.throw(_('"{0}" zavodi "{1}" Order\'ida yo\'q: {2}').format(doc.xitoy_postavshik, doc.order or "", ", ".join(allowed)))


def used_on_truck(order_detail, fura, exclude=None):
	"""Shu Order Detail + furada pekin listi yuklangan zavodlar (`exclude` — ochiq hujjat)."""
	if not (order_detail and fura):
		return set()
	return set(
		frappe.get_all(
			"Ichki Deklaratsiya",
			filters={"order_detail": order_detail, "xitoy_mashina_nomeri": fura, "name": ["!=", exclude or ""], "xitoy_postavshik": ["is", "set"]},
			pluck="xitoy_postavshik",
		)
	)


@frappe.whitelist()
def zavod_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link tanlovi: Order zavodlari (Order Detail berilsa — uning Order'i). `fura` berilsa — shu
	furada pekin listi yuklangan zavodlar chiqmaydi (`current` — ochiq hujjatniki qoladi)."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else filters or {}
	order = filters.get("order") or frappe.db.get_value("Order Detail", filters.get("order_detail"), "order")
	used = used_on_truck(filters.get("order_detail"), filters.get("fura"), exclude=filters.get("current"))
	names = [n for n in order_zavodlar(order) if n not in used]
	txt = (txt or "").lower()
	return [(n,) for n in names if txt in n.lower()][int(start) : int(start) + int(page_len)]
