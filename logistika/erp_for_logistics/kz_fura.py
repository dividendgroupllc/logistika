# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Bitta KZ furada bir nechta mijoz (2026-12-01): har mijoz Order'iga Truck Dispatch'da shu
# KZ fura qo'yiladi (bitta reysda); ortish rejasi (KZ Ortish Rejasi) va ortish (KZ Truck
# Loading) — KZ fura uchun BITTA hujjat, qatorlarida har xil mijozning yuki (qator `order` —
# Order Detail). Sarlavhadagi "Order" faqat bitta mijoz bo'lsa to'ldiriladi. LD (ED/CMR) va
# KZ Transit har mijoz Order'i uchun alohida. Bu modul — "shu Order + KZ fura" bo'yicha
# hujjatlarni (sarlavha yoki qatorlar orqali) topadi.

import frappe

KZL, PEREGRUZ, PLAN = "KZ Truck Loading", "Peregruz", "KZ Ortish Rejasi"
_ITEMS = {KZL: "KZ Load Item", PEREGRUZ: "Peregruz Item", PLAN: "KZ Ortish Rejasi Item"}


def orders_of_rows(doc):
	"""Hujjat qatorlaridagi Order Detail'larning Order'lari (tartib saqlanadi)."""
	ods = list(dict.fromkeys(r.order for r in doc.get("yuklar") or [] if r.order))
	if not ods:
		return [doc.order] if doc.get("order") else []
	by_od = dict(frappe.get_all("Order Detail", filters={"name": ["in", ods]}, fields=["name", "order"], as_list=True))
	return list(dict.fromkeys(by_od[od] for od in ods if by_od.get(od)))


def set_header_order(doc):
	"""Sarlavhadagi Order — qatorlarda bitta mijoz bo'lsa o'sha, bir nechta bo'lsa bo'sh."""
	orders = orders_of_rows(doc)
	if orders:
		doc.order = orders[0] if len(orders) == 1 else None
	doc.orderlar = ", ".join(orders)
	return orders


def names(doctype, order, kz_truck, docstatus=1, exclude=None):
	"""Shu Order yuki (sarlavha yoki qatorlar orqali) shu KZ furaga yozilgan hujjatlar."""
	if not order or not kz_truck:
		return []
	statuses = (docstatus,) if isinstance(docstatus, int) else tuple(docstatus)
	return frappe.db.sql_list(
		f"""select distinct p.name from `tab{doctype}` p
		left join `tab{_ITEMS[doctype]}` i on i.parent = p.name and i.parenttype = %(dt)s
		left join `tabOrder Detail` od on od.name = i.`order`
		where p.kz_truck = %(kz)s and p.docstatus in %(ds)s and p.name != %(ex)s
			and (p.`order` = %(order)s or od.`order` = %(order)s)
		order by p.creation""",
		{"dt": doctype, "kz": kz_truck, "order": order, "ds": statuses, "ex": exclude or ""},
	)


def loaded(order, kz_truck, exclude=None):
	"""Shu Order yuki shu KZ furaga ortilganmi (submit qilingan ortish yoki Peregruz)."""
	return bool(names(KZL, order, kz_truck, exclude=exclude) or names(PEREGRUZ, order, kz_truck))


def active_orders(kz_truck, exclude_loading=None):
	"""Shu KZ furaga Truck Dispatch'da qo'yilgan va hali ortilmagan Order'lar (joriy reys)."""
	if not kz_truck:
		return []
	orders = frappe.get_all("Truck Dispatch", filters={"mashina_raqami": kz_truck, "order": ["is", "set"]}, pluck="order", order_by="creation asc")
	return [o for o in dict.fromkeys(orders) if not loaded(o, kz_truck, exclude=exclude_loading)]


def open_trucks():
	"""Ortilishi kutilayotgan KZ furalar: {fura: [Order, ...]}."""
	plates = frappe.get_all("Truck Dispatch", filters={"mashina_raqami": ["is", "set"]}, pluck="mashina_raqami", distinct=True)
	result = {}
	for plate in plates:
		orders = active_orders(plate)
		if orders:
			result[plate] = orders
	return result


def assert_no_overlap(doc, label):
	"""Bitta Order + KZ fura uchun bitta (bekor qilinmagan) hujjat."""
	for order in orders_of_rows(doc):
		other = names(doc.doctype, order, doc.kz_truck, docstatus=(0, 1), exclude=doc.name)
		if other:
			frappe.throw(
				frappe._('{0} allaqachon bor: {1} ("{2}" Order, "{3}" KZ fura)').format(label, other[0], order, doc.kz_truck),
				frappe.DuplicateEntryError,
			)


def loaded_trucks(order, doctypes=(KZL, PEREGRUZ)):
	"""Order yuki ortilgan (submit) KZ furalar — sarlavha yoki qatorlar orqali."""
	if not order:
		return []
	plates = []
	for doctype in doctypes:
		plates += frappe.db.sql_list(
			f"""select p.kz_truck from `tab{doctype}` p
			left join `tab{_ITEMS[doctype]}` i on i.parent = p.name and i.parenttype = %(dt)s
			left join `tabOrder Detail` od on od.name = i.`order`
			where p.docstatus = 1 and ifnull(p.kz_truck, '') != '' and (p.`order` = %(order)s or od.`order` = %(order)s)
			group by p.name order by min(p.creation)""",
			{"dt": doctype, "order": order},
		)
	return list(dict.fromkeys(plates))


def resync_lds(doc):
	"""Keyin ortilgan pekin list (2026-12-03): shu KZ furadagi mavjud qatorli LD'larga qator qo'shiladi
	(KZ ortish va Peregruz submit'ida)."""
	from logistika.erp_for_logistics import ld_order

	filters = {"qatorli": 1, "status": ["not in", ["Yakunlandi"]]}
	names = [n for order in orders_of_rows(doc) for n in ld_order.names(order, doc.kz_truck, filters)]
	for name in dict.fromkeys(names):
		ld = frappe.get_doc("Logistic Documentation", name, for_update=True)
		before = len(ld.get("co_zavodlar") or [])
		ld_zavodlar_sync(ld)
		if len(ld.get("co_zavodlar") or []) != before:
			ld.flags.status_transition = True  # tizim o'zgarishi
			ld.flags.ignore_permissions = True
			ld.save()


def ld_zavodlar_sync(ld):
	from logistika.erp_for_logistics import ld_qatorlar

	ld_qatorlar.sync_rows(ld)


def ensure_lds(doc):
	"""Ortish tugadi — LD bo'lmasa yaratiladi (2026-12-03: har doim — peregruz, pekin invoice va CMR'ni
	biz qilamiz). 2026-12-12: bitta mijoz + bitta KZ fura = bitta LD — shu furada shu mijozning (hujjat
	belgilari bir xil) LD'si bo'lsa, Order unga qo'shiladi."""
	from logistika.erp_for_logistics import ld_order

	created = []
	resync_lds(doc)
	groups = {}
	for order in orders_of_rows(doc):
		groups.setdefault(ld_order.group_key(order), []).append(order)
	for key, orders in groups.items():
		missing = [o for o in orders if not ld_order.names(o, doc.kz_truck)]
		if not missing:
			continue
		target = next(
			(
				name
				for name, primary in frappe.get_all("Logistic Documentation", filters={"kz_truck": doc.kz_truck, "docstatus": ["<", 2]}, fields=["name", "order"], order_by="creation asc", as_list=True)
				if primary and ld_order.group_key(primary) == key
			),
			None,
		)
		if not target:
			ld = frappe.get_doc({"doctype": "Logistic Documentation", "sana": doc.sana, "order": missing[0], "kz_truck": doc.kz_truck, "qatorli": 1})
			ld.flags.ignore_permissions = True
			ld.insert()
			created.append(ld.name)
			target, missing = ld.name, missing[1:]
		if missing:
			ld_order.add_orders(target, missing)
	if created:
		frappe.msgprint(frappe._("Logistic Documentation yaratildi: {0}").format(", ".join(created)), alert=True, indicator="green")
	return created


def sync_gps(doc):
	"""Omborchi ortishda kiritgan Traccar ID (2026-12-01) — shu KZ furaning Truck Dispatch'lariga
	(KZ Transit joylashuvni o'shadan oladi)."""
	device = (doc.get("gps_device_id") or "").strip()
	if not device or not doc.kz_truck:
		return
	for order in orders_of_rows(doc):
		for td in frappe.get_all("Truck Dispatch", filters={"order": order, "mashina_raqami": doc.kz_truck}, pluck="name"):
			if frappe.db.get_value("Truck Dispatch", td, "gps_device_id") != device:
				frappe.db.set_value("Truck Dispatch", td, "gps_device_id", device)
