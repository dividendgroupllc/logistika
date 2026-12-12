# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Bitta mijoz + bitta KZ fura = bitta LD (2026-12-12, spec
# docs/superpowers/specs/2026-12-12-ld-bir-mijoz-bir-fura-design.md). LD'da `order` — asosiy (birinchi)
# Order, `orderlar` — LD'dagi hamma Order'lar (", " bilan, tizim yozadi). Bir LD'dagi Order'lar bitta
# mijozniki va hujjat belgilari (ED/CMR, tranzit) bir xil — mijozga bog'liq hamma narsa `order`dan.

import frappe
from frappe import _
from frappe.utils import cint, cstr

LD = "Logistic Documentation"
SEP = ", "


def as_list(orders):
	"""Order yoki Order'lar ro'yxati -> takrorsiz ro'yxat."""
	if not orders:
		return []
	if isinstance(orders, str):
		orders = [orders]
	return list(dict.fromkeys(o for o in orders if o))


def split(text):
	return [x.strip() for x in cstr(text).split(",") if x.strip()]


def orders_of(doc):
	"""Hujjatning mijoz Order'lari: asosiy `order` + `orderlar` (LD). `orderlar` maydoni yo'q hujjatda
	(Xitoy eksport paketi, KZ Transit) — faqat `order`."""
	return as_list([doc.get("order"), *split(doc.get("orderlar"))])


def label(doc):
	return SEP.join(orders_of(doc))


def names(order, kz_truck=None, filters=None):
	"""Shu Order bor LD'lar (asosiy yoki `orderlar`da) — yaratilgan tartibda."""
	if not order:
		return []
	base = dict(filters or {})
	if kz_truck:
		base["kz_truck"] = kz_truck
	found = frappe.get_all(LD, filters={**base, "order": order}, fields=["name", "creation"])
	found += [
		d
		for d in frappe.get_all(LD, filters={**base, "orderlar": ["like", f"%{order}%"]}, fields=["name", "creation", "order", "orderlar"])
		if order in orders_of(d)
	]
	return list(dict.fromkeys(d.name for d in sorted(found, key=lambda d: d.creation)))


def find(order, kz_truck, fieldname="name", filters=None):
	"""Shu Order + KZ furaning LD'si (birinchisi) — `fieldname` qiymati(lari) yoki None."""
	found = names(order, kz_truck, filters)
	if not found:
		return None
	return frappe.db.get_value(LD, found[0], fieldname, as_dict=isinstance(fieldname, (list, tuple)))


def expand(rows):
	"""LD qatorlari (name, order, orderlar...) -> [(order, qator)] — har Order uchun."""
	return [(o, r) for r in rows for o in orders_of(r)]


def group_key(order):
	"""Bitta LD'ga tushadigan Order'lar: bitta mijoz va hujjatni kim qilishi bir xil (CMR har qabul
	qiluvchiga alohida; ED/tranzit qadamlari LD bo'yicha). Mijozi yo'q Order — o'zi alohida."""
	from logistika.erp_for_logistics import hujjat_belgisi

	kliyent = frappe.db.get_value("Order", order, "kliyent")
	if not kliyent:
		return ("order", order)
	return (kliyent, *(cint(hujjat_belgisi.bizda(order, f)) for f in (hujjat_belgisi.ED, hujjat_belgisi.TRANZIT)))


def normalize(doc, before=None):
	"""validate: `orderlar` — asosiy Order birinchi. Ko'p Orderli LD'da asosiy Order va KZ fura o'zgartirilmaydi;
	bitta Orderli LD'da Order almashsa — ro'yxat ham almashadi."""
	if before and any(cstr(before.get(f)) != cstr(doc.get(f)) for f in ("order", "kz_truck")) and len(orders_of(before)) > 1:
		frappe.throw(_("Bu LD'da bir nechta Order bor ({0}) — asosiy Order va KZ fura o'zgartirilmaydi").format(label(before)))
	if before and cstr(before.get("order")) != cstr(doc.get("order")):
		doc.orderlar = None
	doc.orderlar = label(doc) or None


def assert_unique(doc):
	"""Bitta Order shu KZ furada faqat bitta LD'da."""
	if not doc.kz_truck:
		return
	for order in orders_of(doc):
		other = [n for n in names(order, doc.kz_truck, {"docstatus": ["!=", 2]}) if n != doc.name]
		if other:
			frappe.throw(
				_("{0} + {1} uchun Logistic Documentation allaqachon mavjud: {2}. Yangisini yaratish o'rniga o'sha hujjatni oching.").format(
					order, doc.kz_truck, other[0]
				)
			)


def add_orders(name, orders):
	"""Mavjud LD'ga Order'lar qo'shiladi (tizim) — qo'shilgan bo'lsa True."""
	doc = frappe.get_doc(LD, name, for_update=True)
	current = orders_of(doc)
	new = [o for o in as_list(orders) if o not in current]
	if not new:
		return False
	doc.orderlar = SEP.join(current + new)
	doc.flags.status_transition = True  # tizim o'zgarishi
	doc.flags.ignore_permissions = True
	doc.save()
	from logistika.erp_for_logistics import tannarx

	tannarx.sync_ld_costs(doc)  # xarajat endi hamma Order'ga bo'linadi
	return True
