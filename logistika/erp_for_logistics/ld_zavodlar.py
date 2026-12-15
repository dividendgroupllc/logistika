# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Logistic Documentation — bitta mijoz, bitta KZ fura, bir nechta zavod (2026-12-02): LD'da pekin
# list zavod bo'yicha (faqat shu KZ furaga ortilgan Xitoy furalarniki), har zavodning Xitoy eksport
# hujjati holati va har zavodga alohida CO ("LD CO Zavod" qatorlari — zavodlarni tizim yozadi).

import frappe
from frappe import _
from frappe.utils import flt

ID = "Ichki Deklaratsiya"
ITEM = "Internal Logistics Item"
XEH = "Xitoy Eksport Hujjati"
PEKIN_FIELDS = ["part_name", "quantity", "total_boxes", "net_weight", "gross_weight", "volume_cbm"]


def _loaded(orders, kz_truck):
	"""Shu Order(lar) yukidan shu KZ furaga ortilgani (ortish, Peregruz): (pekin listlar, (Order Detail,
	Xitoy fura) juftlari). 2026-12-02: qatorda pekin list izi bo'lsa — aynan o'sha pekin list (qolib
	ketgan zavod LD'ga kirmaydi); izsiz eski qator — juftlik bo'yicha."""
	decls, pairs = set(), set()
	for parent, item, qty in (("KZ Truck Loading", "KZ Load Item", "fakt_ortilgan"), ("Peregruz", "Peregruz Item", "fakt_transload")):
		china = "ifnull(i.china_truck, p.manba_china_truck)" if parent == "Peregruz" else "i.china_truck"
		for od, plate, decl in frappe.db.sql(
			f"""select distinct i.`order`, {china}, ifnull(i.ichki_deklaratsiya, '') from `tab{item}` i
			inner join `tab{parent}` p on p.name = i.parent and i.parenttype = %(dt)s
			inner join `tabOrder Detail` od on od.name = i.`order`
			where p.docstatus = 1 and p.kz_truck = %(kz)s and od.`order` in %(orders)s and i.{qty} > 0""",
			{"dt": parent, "kz": kz_truck, "orders": tuple(orders)},
		):
			if decl:
				decls.add(decl)
			else:
				pairs.add((od, plate))
	return decls, pairs


def _planned(orders, kz_truck):
	"""Hali ortilmagan bo'lsa — shu KZ furaning tasdiqlangan ortish rejasidagi yuk (LD-2026-00049: reja va
	ortishdan oldin ochilgan LD'da Order'ning hamma 19 pekin listi qator bo'lib qolgan, rejada 2 ta)."""
	decls, pairs = set(), set()
	for od, plate, decl in frappe.db.sql(
		"""select distinct i.`order`, i.china_truck, ifnull(i.ichki_deklaratsiya, '') from `tabKZ Ortish Rejasi Item` i
		inner join `tabKZ Ortish Rejasi` p on p.name = i.parent and i.parenttype = 'KZ Ortish Rejasi'
		inner join `tabOrder Detail` od on od.name = i.`order`
		where p.docstatus = 1 and p.kz_truck = %(kz)s and od.`order` in %(orders)s and i.reja_miqdor > 0""",
		{"kz": kz_truck, "orders": tuple(orders)},
	):
		if decl:
			decls.add(decl)
		else:
			pairs.add((od, plate))
	return decls, pairs


def truck_declarations(orders, kz_truck):
	"""Shu KZ furaga ortilgan yukning pekin listlari (yuklanish tartibida). Hali ortilmagan bo'lsa — tasdiqlangan
	ortish rejasidagilar (2026-12-15); reja ham bo'lmasa — Order'ning hamma pekin listlari (eski xatti-harakat). `orders` — Order yoki ro'yxat (bir mijozning
	shu furadagi Order'lari bitta LD'da, 2026-12-12)."""
	from logistika.erp_for_logistics.ld_order import as_list

	orders = as_list(orders)
	if not orders:
		return []
	details = frappe.get_all("Order Detail", filters={"order": ["in", orders]}, pluck="name")
	if not details:
		return []
	docs = frappe.get_all(
		ID,
		filters={"order_detail": ["in", details]},
		fields=["name", "order_detail", "xitoy_mashina_nomeri", "xitoy_postavshik", "pekin_raqami", "jami_tonna", "jami_kub"],
		order_by="creation asc",
	)
	decls, pairs = _loaded(orders, kz_truck) if kz_truck else (set(), set())
	if kz_truck and not (decls or pairs):
		decls, pairs = _planned(orders, kz_truck)  # 2026-12-15: ortishdan oldin — tasdiqlangan reja
	if decls or pairs:
		docs = [d for d in docs if d.name in decls or (d.order_detail, d.xitoy_mashina_nomeri) in pairs]
	return docs


def truck_zavodlar(orders, kz_truck):
	return list(dict.fromkeys(d.xitoy_postavshik for d in truck_declarations(orders, kz_truck) if d.xitoy_postavshik))


def sync_co_rows(doc):
	"""CO qatorlari — shu KZ furadagi zavodlar (tartib bilan). Yuklangan CO fayli yo'qolmaydi:
	zavod ro'yxatdan chiqsa ham fayli bor qator qoladi."""
	if doc.get("qatorli"):  # 2026-12-03: har pekin list — qator (ld_qatorlar)
		from logistika.erp_for_logistics import ld_qatorlar

		ld_qatorlar.sync_rows(doc)
		return
	from logistika.erp_for_logistics.ld_order import orders_of

	wanted = truck_zavodlar(orders_of(doc), doc.kz_truck)
	existing = {r.zavod: r.co for r in doc.get("co_zavodlar") or []}
	rows = [{"zavod": z, "co": existing.get(z)} for z in wanted]
	rows += [{"zavod": z, "co": co} for z, co in existing.items() if z not in wanted and co]
	if [(r["zavod"], r["co"] or None) for r in rows] != [(r.zavod, r.co or None) for r in doc.get("co_zavodlar") or []]:
		doc.set("co_zavodlar", rows)


def validate_co_changes(doc, before):
	"""Qo'lda: zavodlar ro'yxati o'zgarmaydi; CO 2026-12-09 dan yuritilmaydi — fayli o'zgarmaydi."""
	before_rows = {r.zavod: r.co or None for r in before.get("co_zavodlar") or []}
	rows = {r.zavod: r.co or None for r in doc.get("co_zavodlar") or []}
	if list(rows) != list(before_rows):
		frappe.throw(_("CO zavodlari ro'yxati qo'lda o'zgartirilmaydi — u shu KZ furadagi pekin listlardan olinadi"))
	if rows != before_rows:
		frappe.throw(_("CO endi yuritilmaydi"))


def missing_co(doc):
	"""CO yuklanmagan zavodlar. Eski LD'da bitta "CO" fayli yuklangan bo'lsa — u yetadi (yangi
	LD'larda bu maydon yashirin, CO har zavodga)."""
	if doc.get("co"):
		return []
	from logistika.erp_for_logistics import hujjat_belgisi

	if not hujjat_belgisi.bizda(doc.order, hujjat_belgisi.CO):  # CO'ni mijoz qiladi (2026-12-03)
		return []
	if doc.get("qatorli"):  # 2026-12-03: faqat shu furaga ortilgan qatorlar
		from logistika.erp_for_logistics import ld_qatorlar

		return ld_qatorlar.missing(doc, "co")
	rows = doc.get("co_zavodlar") or []
	return [r.zavod for r in rows if not r.co] if rows else [_("CO")]


def groups(orders, kz_truck, co_rows=None):
	"""LD formasi uchun: zavod bo'yicha pekin list, jami, Xitoy eksport hujjatlari va CO."""
	declarations = truck_declarations(orders, kz_truck)
	names = [d.name for d in declarations]
	xeh = {}
	for x in frappe.get_all(XEH, filters={"ichki_deklaratsiya": ["in", names or [""]]}, fields=["name", "ichki_deklaratsiya", "status", "kim_tolaydi"], order_by="creation asc"):
		xeh.setdefault(x.ichki_deklaratsiya, []).append({"name": x.name, "status": x.status, "kim_tolaydi": x.kim_tolaydi})
	co = {r.zavod: r.co for r in co_rows or []}
	result = {}
	for d in declarations:
		key = d.xitoy_postavshik or ""
		group = result.setdefault(key, {"zavod": d.xitoy_postavshik, "pekin_listlar": [], "rows": [], "jami_tonna": 0, "jami_kub": 0, "xeh": [], "co": co.get(key)})
		rows = frappe.get_all(ITEM, filters={"parent": d.name, "parenttype": ID}, fields=PEKIN_FIELDS, order_by="idx asc")
		# 2026-12-02: bitta zavodning bir nechta pekin listi — har biri o'z raqami, qatorlari va
		# eksport hujjati bilan; CO esa zavodga bitta.
		group["pekin_listlar"].append(
			{
				"name": d.name,
				"order_detail": d.order_detail,
				"plate": d.xitoy_mashina_nomeri,
				"pekin_raqami": d.pekin_raqami,
				"rows": rows,
				"jami_tonna": flt(d.jami_tonna, 3),
				"jami_kub": flt(d.jami_kub, 3),
				"xeh": xeh.get(d.name, []),
			}
		)
		group["rows"] += rows
		group["jami_tonna"] = flt(group["jami_tonna"] + flt(d.jami_tonna), 3)
		group["jami_kub"] = flt(group["jami_kub"] + flt(d.jami_kub), 3)
		group["xeh"] += xeh.get(d.name, [])
	return list(result.values())
