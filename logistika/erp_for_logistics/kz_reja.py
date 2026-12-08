# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# KZ Ortish Rejasi (2026-11-30): ofis (Ichki logistika bo'limi) KZ furaga qaysi yuk qancha
# ortilishini oldindan belgilaydi. Manba — Truck Dispatch'da shu KZ furaga biriktirilgan Xitoy
# furalar (biriktirilmagan bo'lsa — Order'ning boshqa KZ furaga biriktirilmagan furalari): yuk
# omborda bo'lsa ombor qoldig'i, hali kelmagan bo'lsa pekin list. Omborchi KZ Truck Loading'da
# KZ furani tanlasa — faqat reja yuklari chiqadi; ortish submit bo'lganda rejaga fakt va tarozi
# yoziladi (bekor qilinsa — qaytadi).
# 2026-12-01: reja — KZ fura uchun bitta, ichida shu furaga Truck Dispatch'da qo'yilgan hamma
# mijozlar (Order'lar) yuki; fura to'lishi hammasi bo'yicha (kz_fura).

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics import furalar, kz_fura

DOCTYPE = "KZ Ortish Rejasi"
QORALAMA, REJA, ORTILDI = "Qoralama", "Reja", "Ortildi"
POMBOR, PPEKIN = "Ombor", "Pekin list"


def dispatch_name(order, kz_truck):
	if not order or not kz_truck:
		return None
	return frappe.db.get_value("Truck Dispatch", {"order": order, "mashina_raqami": kz_truck}, "name", order_by="creation asc")


def _item(od, plate, part_name, manba, qty, tonna, kub, decl=None):
	return {
		"order": od,
		"china_truck": plate,
		"ichki_deklaratsiya": decl or None,
		"part_name": part_name,
		"manba": manba,
		"mavjud": flt(qty, 6),
		"reja_miqdor": flt(qty, 6),
		"mavjud_tonna": flt(tonna, 6),
		"mavjud_kub": flt(kub, 6),
		"tonna": flt(tonna, 3),
		"kub": flt(kub, 3),
	}


@frappe.whitelist()
def plan_rows(order=None, kz_truck=None, orders=None):
	"""Reja uchun yuklar: omborda — qoldiq; hali kelmagan Xitoy fura — pekin list.
	KZ fura bilan — shu furaga qo'yilgan (hali ortilmagan) hamma mijozlarniki; KZ furasiz
	(2026-12-09: avval reja, keyin Truck Dispatch) — tanlangan Order'larning hamma Xitoy furalari."""
	frappe.has_permission(DOCTYPE, "read", throw=True)
	if not kz_truck:
		chosen = frappe.parse_json(orders) if isinstance(orders, str) else list(orders or ([order] if order else []))
		return [row for one in chosen for row in _rows_for_pairs(_order_pairs(one))]
	out = []
	for one in [order] if order else kz_fura.active_orders(kz_truck):
		out += _order_rows(one, kz_truck)
	return out


@frappe.whitelist()
def departure_points():
	"""Yuk chiqish joylari — Settings'dan (tamojnya / ombor, xitoycha nomi bilan)."""
	return [
		{"nomi": r.nomi, "nomi_xitoycha": r.nomi_xitoycha, "turi": r.turi}
		for r in frappe.get_cached_doc("Logistika Settings").get("yuk_chiqish_joylari") or []
	]


def _order_pairs(order):
	"""Order'ning hamma (Order Detail, Xitoy fura) juftlari."""
	ods = frappe.get_all("Order Detail", filters={"order": order}, pluck="name")
	return [
		(r.parent, r.xitoy_mashina_nomeri)
		for r in frappe.get_all(
			furalar.CHILD, filters={"parent": ["in", ods or [""]], "parenttype": "Order Detail"}, fields=["parent", "xitoy_mashina_nomeri"], order_by="parent, idx"
		)
		if r.xitoy_mashina_nomeri
	]


def _order_rows(order, kz_truck):
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import plates_for

	if not dispatch_name(order, kz_truck):
		return []
	return _rows_for_pairs(plates_for(order, kz_truck))


def _rows_for_pairs(pairs):
	from logistika.erp_for_logistics.doctype.ichki_deklaratsiya.ichki_deklaratsiya import get_pekin_rows
	from logistika.erp_for_logistics.doctype.order_detail.order_detail import vazn_kg
	from logistika.erp_for_logistics.ombor_ledger import stock_rows

	stock = defaultdict(list)
	for r in stock_rows(list({od for od, _p in pairs})):
		stock[(r.order, r.fura)].append(r)
	arrived = {
		(r.parent, r.xitoy_mashina_nomeri)
		for r in frappe.get_all(
			furalar.CHILD,
			filters={"parent": ["in", [od for od, _p in pairs] or [""]], "parenttype": "Order Detail", "fakt_kelish_sanasi": ["is", "set"]},
			fields=["parent", "xitoy_mashina_nomeri"],
		)
	}
	out = []
	for od, plate in pairs:
		if stock.get((od, plate)):
			out += [_item(od, plate, r.part_name, POMBOR, r.qoldiq, r.tonna, r.kub, r.ichki_deklaratsiya) for r in stock[(od, plate)]]
		elif (od, plate) not in arrived:  # kelgan, lekin qoldig'i yo'q — allaqachon ortilgan
			out += [_item(od, plate, p.part_name, PPEKIN, p.total_boxes, vazn_kg(p) / 1000, p.volume_cbm, p.ichki_deklaratsiya) for p in get_pekin_rows(od, plate)]
	return out


def active_plan(order, kz_truck):
	"""Shu Order yuki bor (submit qilingan) reja — sarlavha yoki qatorlar orqali."""
	plans = kz_fura.names(DOCTYPE, order, kz_truck)
	return plans[0] if plans else None


def active_plan_for(kz_truck, orders):
	for order in orders:
		plan = active_plan(order, kz_truck)
		if plan:
			return plan
	return None


def apply_plan(order, kz_truck, rows):
	"""KZ Truck Loading tortishi: reja bo'lsa — faqat reja yuklari ("reja" miqdori bilan);
	bo'lmasa, KZ fura aniq Xitoy furalarga biriktirilgan bo'lsa — faqat o'shalar."""
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import assignments

	plan = active_plan(order, kz_truck)
	if plan:
		# Kalit — pekin list bilan (2026-12-02: mix zakazda bir xil nomli detal ikki zavodda); pekin
		# listsiz eski reja qatori — (Order Detail, Xitoy fura, mahsulot) bo'yicha.
		reja, legacy = defaultdict(float), defaultdict(float)
		for r in frappe.get_all(f"{DOCTYPE} Item", filters={"parent": plan, "parenttype": DOCTYPE}, fields=["order", "china_truck", "part_name", "reja_miqdor", "ichki_deklaratsiya"]):
			key = (r.order, r.china_truck or "", r.part_name)
			if r.ichki_deklaratsiya:
				reja[(*key, r.ichki_deklaratsiya)] += flt(r.reja_miqdor)
			else:
				legacy[key] += flt(r.reja_miqdor)
		out = []
		for row in rows:
			key = (row["order"], row.get("china_truck") or "", row["part_name"])
			decl_key = (*key, row.get("ichki_deklaratsiya") or "")
			if decl_key in reja:
				out.append({**row, "reja": flt(reja[decl_key], 6)})
			elif key in legacy:
				out.append({**row, "reja": flt(legacy.pop(key), 6)})
		return out
	plates = assignments(order).get(kz_truck) if kz_truck else None
	if plates:
		return [row for row in rows if row.get("china_truck") in plates]
	return rows


def validate_plan(doc):
	orders = kz_fura.set_header_order(doc)
	if doc.is_new() and not doc.xodim:
		doc.xodim = frappe.session.user
	_set_departure(doc)
	# 2026-12-09: avval reja (KZ furasiz), keyin Truck Dispatch biriktiriladi — KZ fura shundan.
	if doc.truck_dispatch:
		doc.kz_truck = frappe.db.get_value("Truck Dispatch", doc.truck_dispatch, "mashina_raqami") or doc.kz_truck
	if not doc.kz_truck:
		doc.truck_dispatch, doc.kz_tonna, doc.kz_kub = None, 0, 0
		_validate_rows(doc)
		return
	kz_fura.assert_no_overlap(doc, _("Bu Order + KZ fura uchun ortish rejasi"))
	dispatches = []
	for order in orders:
		td = dispatch_name(order, doc.kz_truck)
		if not td:
			frappe.throw(_('"{0}" KZ furasi "{1}" Order\'iga Truck Dispatch\'da qo\'yilmagan').format(doc.kz_truck, order))
		dispatches.append(td)
	td = dispatches[0] if dispatches else frappe.db.get_value("Truck Dispatch", {"mashina_raqami": doc.kz_truck}, "name", order_by="creation desc")
	if not td:
		frappe.throw(_('"{0}" KZ furasi Truck Dispatch\'da yo\'q').format(doc.kz_truck))
	doc.truck_dispatch = td
	doc.kz_tonna, doc.kz_kub = frappe.db.get_value("Truck Dispatch", td, ["tonna", "kub"])
	_validate_rows(doc)


def before_submit(doc):
	if not doc.kz_truck:
		frappe.throw(_("Rejani tasdiqlashdan oldin Truck Dispatch (KZ fura) biriktiring"))


def _set_departure(doc):
	if not doc.get("chiqish_joyi"):
		doc.chiqish_joyi_xitoycha = None
		return
	point = next((p for p in departure_points() if p["nomi"] == doc.chiqish_joyi), None)
	if not point:
		frappe.throw(_("Yuk chiqish joyi Settings'dagi ro'yxatda yo'q: {0}").format(doc.chiqish_joyi))
	doc.chiqish_joyi_xitoycha = point["nomi_xitoycha"]


def _validate_rows(doc):
	for row in doc.yuklar:
		if flt(row.reja_miqdor) <= 0:
			frappe.throw(_("{0}-qator: ortiladigan miqdorni kiriting").format(row.idx))
		if flt(row.reja_miqdor) > flt(row.mavjud) + 1e-6:
			frappe.throw(_("{0}-qator ({1}): rejada {2}, mavjud {3}").format(row.idx, row.part_name, flt(row.reja_miqdor, 3), flt(row.mavjud, 3)))
		share = flt(row.reja_miqdor) / flt(row.mavjud) if flt(row.mavjud) else 0
		row.tonna = flt(flt(row.mavjud_tonna) * share, 3)
		row.kub = flt(flt(row.mavjud_kub) * share, 3)
	doc.jami_tonna = flt(sum(flt(r.tonna) for r in doc.yuklar), 3)
	doc.jami_kub = flt(sum(flt(r.kub) for r in doc.yuklar), 3)
	doc.toldirish_foiz = flt(doc.jami_tonna / flt(doc.kz_tonna) * 100, 1) if flt(doc.kz_tonna) else 0
	doc.toldirish_kub_foiz = flt(doc.jami_kub / flt(doc.kz_kub) * 100, 1) if flt(doc.kz_kub) else 0
	if doc.docstatus == 0:
		doc.holat = QORALAMA


def on_loading_submit(loading):
	"""Ortish tugadi — rejaga fakt (hisob bo'yicha tonna, rejadan farq) va tarozi."""
	from logistika.erp_for_logistics.ombor_tarozi import loaded_tonnage

	if not loading.get("ortish_rejasi"):
		return
	plan = frappe.db.get_value(DOCTYPE, loading.ortish_rejasi, ["name", "jami_tonna"], as_dict=True)
	fakt = flt(loaded_tonnage(loading), 3)
	frappe.db.set_value(
		DOCTYPE,
		plan.name,
		{
			"holat": ORTILDI,
			"kz_truck_loading": loading.name,
			"fakt_tonna": fakt,
			"reja_farq": flt((fakt - flt(plan.jami_tonna)) / flt(plan.jami_tonna) * 100, 1) if flt(plan.jami_tonna) else 0,
			"tarozi_yuk_vazni": loading.get("tarozi_yuk_vazni"),
			"tarozi_farq": loading.get("tarozi_farq"),
		},
	)


def on_loading_cancel(loading):
	for name in frappe.get_all(DOCTYPE, filters={"kz_truck_loading": loading.name}, pluck="name"):
		frappe.db.set_value(
			DOCTYPE,
			name,
			{"holat": REJA, "kz_truck_loading": None, "fakt_tonna": 0, "reja_farq": 0, "tarozi_yuk_vazni": 0, "tarozi_farq": 0, "tarozi_farq_tonna": 0},
		)
