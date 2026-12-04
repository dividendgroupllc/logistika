# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Umumiy Xitoy furasi (2026-12-01): bitta furada bir nechta mijozning yuki — har bir
# Order Detail'da shu raqamli qator, hammasi bitta "reys"da. "Fura olib kelish summasi" va
# "Sug'urta" — butun fura uchun, reysdagi hamma qatorda bir xil (biri o'zgarsa qolganlariga
# ham yoziladi). Tannarxga har mijozga ulushi tushadi: pekin list (bo'lmasa taxminiy) tonna
# yoki kub bo'yicha — Order "Xizmat o'lchovi" (tannarx.allocation_weights). Sug'urta pekin
# list kelganda qayta bo'linadi; fura puli (Purchase Invoice) fura kelganda (Warehouse Intake
# / Peregruz) shu paytdagi ulush bo'yicha yoziladi.

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics import furalar

FIELDS = ("xitoy_fura_summasi", "sugurta", "konteyner_summasi")
# Konteyner ma'lumoti (2026-12-02) — butun fura uchun: reysga qo'shilgan qator (o'zida bo'lmasa) oladi.
CONTAINER_INFO = ("container", "container_raqami", "container_zavodi", "konteyner_kontragenti")
_ROW_FIELDS = ["name", "parent", "reys", "xitoy_mashina_nomeri", "fura_pi", "xitoy_fura_summasi", "sugurta", "konteyner_summasi", *CONTAINER_INFO, "fakt_tonna", "taxminiy_tonna", "fakt_kub", "taxminiy_kub"]


def trip_rows(reys, exclude_parent=None):
	if not reys:
		return []
	filters = {"reys": reys, "parenttype": "Order Detail"}
	if exclude_parent:
		filters["parent"] = ["!=", exclude_parent]
	return frappe.get_all(furalar.CHILD, filters=filters, fields=_ROW_FIELDS, order_by="parent asc, idx asc")


def _new_reys():
	return frappe.generate_hash(length=12)


def _peer_reys(plate, exclude_parent):
	"""Shu raqamdagi yo'ldagi (boshqa Order Detail'dagi) qatorlarning reysi."""
	for row in furalar.rows_on_plate(plate, on_road=True, exclude_parent=exclude_parent, fields="f.name, f.reys"):
		if row.reys:
			return row.reys
	return None


def assign(doc):
	"""Order Detail.validate: qatorga reys; reysga qo'shilgan qator summa/sug'urtani
	oladi, o'zgartirilgan qiymat esa qolganlariga yoziladi (on_update'da)."""
	before = doc.get_doc_before_save()
	old = {r.name: r for r in (before.furalar if before else [])}
	changes = []
	for row in doc.furalar:
		prev = old.get(row.name)
		if not row.xitoy_mashina_nomeri:
			row.reys = None
			continue
		if prev and prev.xitoy_mashina_nomeri != row.xitoy_mashina_nomeri:
			row.reys = None
		if not row.reys:
			row.reys = (not row.fakt_kelish_sanasi and _peer_reys(row.xitoy_mashina_nomeri, doc.name)) or _new_reys()
		others = trip_rows(row.reys, exclude_parent=doc.name)
		if others and others[0].xitoy_mashina_nomeri != row.xitoy_mashina_nomeri:
			row.reys, others = _new_reys(), []  # boshqa furaning reysi kelib qolgan
		if not others:
			continue
		joined = prev is None or prev.reys != row.reys
		if joined and not row.get("container") and others[0].get("container"):
			for field in CONTAINER_INFO:
				row.set(field, others[0].get(field))
		changed = {}
		for field in FIELDS:
			host_value = flt(others[0].get(field))
			if joined and not flt(row.get(field)):
				row.set(field, host_value)
			elif flt(row.get(field)) != host_value:
				changed[field] = flt(row.get(field))
		if not joined and row.get("konteyner_kontragenti") and row.konteyner_kontragenti != others[0].get("konteyner_kontragenti"):
			changed["konteyner_kontragenti"] = row.konteyner_kontragenti  # konteyner Supplier'i — reysdagi hammaga
		if changed:
			_check_change(doc, row, others, changed)
			changes.append((row.reys, changed))
	doc.flags.umumiy_fura_changes = changes


def _check_change(doc, row, others, changed):
	valyutalar = set(frappe.get_all("Order Detail", filters={"name": ["in", [o.parent for o in others]]}, pluck="valyuta"))
	if valyutalar - {doc.valyuta or "CNY", None, ""}:
		frappe.throw(
			_('"{0}" furasidagi boshqa yuklar {1} valyutasida — fura summasi va sug\'urta bitta valyutada bo\'lishi kerak').format(
				row.xitoy_mashina_nomeri, ", ".join(sorted(v for v in valyutalar if v))
			)
		)
	if "xitoy_fura_summasi" in changed:
		pi = row.fura_pi or next((o.fura_pi for o in others if o.fura_pi), None)
		if pi:
			frappe.throw(
				_('"{0}" furasining puli Purchase Invoice\'ga yozilgan ({1}) — fura summasini o\'zgartirib bo\'lmaydi').format(
					row.xitoy_mashina_nomeri, pi
				)
			)


def _peer_order_details(reys_list, exclude_parent):
	names = []
	for reys in reys_list:
		for row in trip_rows(reys, exclude_parent=exclude_parent):
			if row.parent not in names:
				names.append(row.parent)
	return names


def on_update(doc):
	"""Order Detail.on_update (o'z tannarxi yozilgandan keyin): o'zgargan summa/sug'urta
	reysdagi boshqa qatorlarga; ulushlar o'zgargani uchun ularning sug'urtasi qayta yoziladi."""
	for reys, changed in doc.flags.get("umumiy_fura_changes") or []:
		for row in trip_rows(reys, exclude_parent=doc.name):
			frappe.db.set_value(furalar.CHILD, row.name, changed, update_modified=False)
	doc.flags.umumiy_fura_changes = None
	before = doc.get_doc_before_save()
	reys_list = {r.reys for r in doc.furalar if r.reys} | {r.get("reys") for r in (before.furalar if before else []) if r.get("reys")}
	resync(_peer_order_details(reys_list, doc.name))


def resync(order_details):
	from logistika.erp_for_logistics import tannarx

	for name in order_details:
		tannarx.sync_order_detail(frappe.get_doc("Order Detail", name))


def resync_trip(reys):
	"""Pekin list o'zgardi — reysdagi hamma mijozning sug'urta ulushi qayta (bitta qatorli
	reysda ulush o'zgarmaydi)."""
	rows = trip_rows(reys)
	if len(rows) > 1:
		resync(list(dict.fromkeys(r.parent for r in rows)))


def trip_parents_for_delete(doc):
	return _peer_order_details({r.reys for r in doc.furalar if r.reys}, doc.name)


def row_amount(row, field):
	"""Qatorning (Order Detail'ning) shu fura xarajatidagi ulushi."""
	from logistika.erp_for_logistics.tannarx import allocate_by_tonnage, allocation_weights

	total = flt(row.get(field))
	rows = trip_rows(row.get("reys"))
	if not total or len(rows) <= 1 or row.name not in {r.name for r in rows}:
		return total
	weights = allocation_weights({r.parent: furalar.row_load(r) for r in rows})
	if not any(flt(w) > 0 for w in weights.values()):
		weights = {r.parent: 1 for r in rows}  # tonna/kub hali yo'q — teng
	return flt(allocate_by_tonnage(total, weights).get(row.parent))
