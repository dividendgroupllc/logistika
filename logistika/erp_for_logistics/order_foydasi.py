# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# "Order foydasi" sahifasi (2026-12-08): Order Tannarxi hisobotining tushunarli ko'rinishi —
# har Order bitta qator: CN furalar, KZ furalar, xarajat (turlar bo'yicha), sotuv, foyda;
# ochilganda — xarajat va sotuv qaysi hujjatlardan kelgani. Hisob-kitob hisobotdagi bilan bir xil
# (report/order_tannarxi): foyda = sotuv − sotilgan yuk tannarxi (COGS), kompaniya valyutasida.

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics.report.order_tannarxi import order_tannarxi as report
from logistika.erp_for_logistics.xarajat_guruhlari import GROUPS

ROLES = {"System Manager", "Accounts Manager", "Buxgalter yordamchisi"}
MONEY = ("jami", "cogs", "aktivda", "sotuv")


@frappe.whitelist()
def get_data(order=None, kliyent=None, holat=None):
	if not set(frappe.get_roles()) & ROLES:
		raise frappe.PermissionError(_("Order foydasini ko'rish huquqingiz yo'q"))
	tree = report.get_data(frappe._dict(order=order, kliyent=kliyent, batafsil=1))
	orders, docs, ods = [], {}, {}
	for row in tree:
		if row.indent == 0:
			orders.append(_order_row(row))
			docs[row.hujjat], ods[row.hujjat] = {}, []
		elif row.indent == 1:
			ods[orders[-1]["order"]].append(row.order_detail)
		elif row.indent == 2:
			_add_doc(docs[orders[-1]["order"]], row)
	cn, kz, created = _cn_trucks(ods), _kz_trucks(list(ods)), _created(list(ods))
	result = []
	for row in orders:
		name = row["order"]
		row.update(cn_furalar=cn.get(name, []), kz_furalar=kz.get(name, []), sana=created.get(name))
		row["hujjatlar"] = sorted(docs[name].values(), key=lambda d: (d["doctype"], d["name"]))
		if holat == "sotilgan" and not row["sotilgan"] or holat == "sotilmagan" and row["sotilgan"]:
			continue
		result.append(row)
	result.sort(key=lambda r: str(r["sana"] or ""), reverse=True)
	return {
		"orders": result,
		"guruhlar": [{"key": g.key, "label": _(g.kategoriya)} for g in GROUPS],
		"valyuta": _currency(),
		"jami": {
			"orderlar": len(result),
			"jami": flt(sum(r["jami"] for r in result), 2),
			"sotuv": flt(sum(r["sotuv"] for r in result), 2),
			"foyda": flt(sum(r["foyda"] or 0 for r in result), 2),
		},
	}


def _order_row(row):
	sotilgan = flt(row.sotuv) > 0.005
	return {
		"order": row.hujjat,
		"kliyent": row.kliyent,
		"xarajat": {g.key: flt(row.get(g.key), 2) for g in GROUPS if abs(flt(row.get(g.key))) > 0.005},
		**{f: flt(row.get(f), 2) for f in MONEY},
		"sotilgan": sotilgan,
		"foyda": flt(row.foyda, 2) if sotilgan else None,
		"foyda_foiz": row.foyda_foiz if sotilgan else None,
	}


def _add_doc(bucket, row):
	key = (row.hujjat_turi or "", row.hujjat or "", row.fura or "")
	doc = bucket.setdefault(key, {"doctype": row.hujjat_turi, "name": row.hujjat, "fura": row.fura, "xarajat": 0, "sotuv": 0})
	doc["xarajat"] = flt(doc["xarajat"] + flt(row.jami), 2)
	doc["sotuv"] = flt(doc["sotuv"] + flt(row.sotuv), 2)


def _cn_trucks(ods):
	"""{Order: [Xitoy fura raqamlari]} — Order Detail fura qatorlaridan."""
	names = [od for items in ods.values() for od in items]
	if not names:
		return {}
	order_of = {od: order for order, items in ods.items() for od in items}
	result = {}
	for r in frappe.get_all(
		"Order Detail Fura", filters={"parenttype": "Order Detail", "parent": ["in", names]}, fields=["parent", "xitoy_mashina_nomeri"], order_by="idx asc"
	):
		plates = result.setdefault(order_of[r.parent], [])
		if r.xitoy_mashina_nomeri and r.xitoy_mashina_nomeri not in plates:
			plates.append(r.xitoy_mashina_nomeri)
	return result


def _kz_trucks(orders):
	"""{Order: [KZ fura raqamlari]} — Truck Dispatch (biriktirilgan) va KZ Transit'dan."""
	if not orders:
		return {}
	result = {}
	rows = frappe.get_all("Truck Dispatch", filters={"order": ["in", orders], "docstatus": ["<", 2]}, fields=["order", "mashina_raqami as plate"], order_by="creation asc")
	rows += frappe.get_all("KZ Transit", filters={"order": ["in", orders]}, fields=["order", "kz_truck as plate"], order_by="creation asc")
	for r in rows:
		plates = result.setdefault(r.order, [])
		if r.plate and r.plate not in plates:
			plates.append(r.plate)
	return result


def _created(orders):
	if not orders:
		return {}
	return dict(frappe.get_all("Order", filters={"name": ["in", orders]}, fields=["name", "creation"], as_list=True))


def _currency():
	from logistika.erp_for_logistics.tannarx import company_currency

	return company_currency()
