# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Order tarixi (2026-12-01) — Yuklar kuzatuvida har Order uchun to'liq nazorat: Order'ga
# tegishli hamma hujjat (yaratilgan, tasdiqlangan, bekor qilingan), har bir holat/bosqich
# o'zgarishi (forma tarixi — Version), Xitoy furalarining chiqqan/kelgan sanalari va KZ fura
# dosmotri — sana-vaqt va kim qilgani bilan, vaqt tartibida.

import json

import frappe
from frappe import _
from frappe.utils import get_datetime, get_fullname

from logistika.erp_for_logistics import ld_order

# Holat sifatida ko'rsatiladigan maydonlar (Version'dagi o'zgarishlardan).
STATE_FIELDS = ("status", "holat", "holati", "kim_tolaydi", "ed_cmr_tayyor", "ed_tayyor", "co_tayyor", "fakt_yetib_borgan", "ortishga_ruxsat")
DOCSTATUS = {1: "tasdiqlandi", 2: "bekor qilindi"}


def _via_items(doctype, item_doctype, ods, order=None):
	if not ods and not order:
		return []
	header = "or p.`order` = %(order)s" if order and frappe.get_meta(doctype).has_field("order") else ""
	return frappe.db.sql_list(
		f"""select distinct p.name from `tab{doctype}` p
		left join `tab{item_doctype}` i on i.parent = p.name and i.parenttype = %(dt)s
		where i.`order` in %(ods)s {header}""",
		{"dt": doctype, "ods": tuple(ods) or ("",), "order": order},
	)


def related_documents(order):
	"""{doctype: [nomlar]} — Order'ga tegishli hujjatlar."""
	ods = frappe.get_all("Order Detail", filters={"order": order}, pluck="name", order_by="creation asc")
	by_order = lambda dt: frappe.get_all(dt, filters={"order": order}, pluck="name", order_by="creation asc")  # noqa: E731
	return {
		"Order": [order],
		"Order Detail": ods,
		"Ichki Deklaratsiya": frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": ["in", ods or [""]]}, pluck="name"),
		"Truck Dispatch": by_order("Truck Dispatch"),
		"KZ Ortish Rejasi": _via_items("KZ Ortish Rejasi", "KZ Ortish Rejasi Item", ods, order),
		"Warehouse Intake": _via_items("Warehouse Intake", "Warehouse Intake Item", ods),
		"KZ Truck Loading": _via_items("KZ Truck Loading", "KZ Load Item", ods, order),
		"Peregruz": _via_items("Peregruz", "Peregruz Item", ods, order),
		"Xitoy Eksport Hujjati": by_order("Xitoy Eksport Hujjati"),
		"Xitoy Eksport Paketi": by_order("Xitoy Eksport Paketi"),  # 2026-12-11
		"Logistic Documentation": ld_order.names(order),  # `orderlar`ida bo'lsa ham (2026-12-12)
		"KZ Transit": by_order("KZ Transit"),
	}


def _label(meta, field):
	df = meta.get_field(field)
	return _(df.label) if df and df.label else field


def _value(value):
	if value in (None, ""):
		return "—"
	if value in (0, 1) and isinstance(value, int):
		return _("ha") if value else _("yo'q")
	return _(str(value))


@frappe.whitelist()
def timeline(order):
	"""[{vaqt, doctype, name, hodisa, kim}] — vaqt tartibida."""
	frappe.has_permission("Order", "read", doc=order, throw=True)
	docs = related_documents(order)
	events = []

	def add(when, doctype, name, text, user=None):
		if when:
			events.append({"vaqt": str(get_datetime(when)), "doctype": doctype, "name": name, "hodisa": text, "kim": get_fullname(user) if user else ""})

	for doctype, names in docs.items():
		if not names:
			continue
		meta = frappe.get_meta(doctype)
		for d in frappe.get_all(doctype, filters={"name": ["in", names]}, fields=["name", "creation", "owner"]):
			add(d.creation, doctype, d.name, _("yaratildi"), d.owner)
		for v in frappe.get_all(
			"Version", filters={"ref_doctype": doctype, "docname": ["in", names]}, fields=["docname", "data", "creation", "owner"], order_by="creation asc"
		):
			try:
				changed = (json.loads(v.data or "{}") or {}).get("changed") or []
			except ValueError:
				continue
			for field, old, new in changed:
				if field == "docstatus" and new in DOCSTATUS:
					add(v.creation, doctype, v.docname, _(DOCSTATUS[new]), v.owner)
				elif field in STATE_FIELDS and meta.has_field(field):
					add(v.creation, doctype, v.docname, f"{_label(meta, field)}: {_value(old)} → {_value(new)}", v.owner)

	# Xitoy furalari: zavoddan chiqqan / omborga kelgan (sana).
	for r in frappe.get_all(
		"Order Detail Fura",
		filters={"parent": ["in", docs["Order Detail"] or [""]], "parenttype": "Order Detail"},
		fields=["parent", "xitoy_mashina_nomeri", "fakt_chiqish_sanasi", "fakt_kelish_sanasi"],
	):
		add(r.fakt_chiqish_sanasi, "Order Detail", r.parent, _("{0} furasi zavoddan chiqdi").format(r.xitoy_mashina_nomeri))
		add(r.fakt_kelish_sanasi, "Order Detail", r.parent, _("{0} furasi omborga keldi").format(r.xitoy_mashina_nomeri))
	# KZ fura dosmotri (omborchi belgilaydi).
	for r in frappe.get_all(
		"KZ Truck Loading",
		filters={"name": ["in", docs["KZ Truck Loading"] or [""]], "dosmotr_vaqti": ["is", "set"]},
		fields=["name", "kz_truck", "dosmotr_vaqti", "dosmotr_belgiladi"],
	):
		add(r.dosmotr_vaqti, "KZ Truck Loading", r.name, _("{0} KZ furasi dosmotrga tushdi").format(r.kz_truck), r.dosmotr_belgiladi)

	events.sort(key=lambda e: e["vaqt"])
	for e in events:
		label = e["doctype"]
		e["doctype_label"] = _(label)
	return events
