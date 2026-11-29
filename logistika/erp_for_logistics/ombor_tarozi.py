# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Ombor tarozisi va rasmlar (2026-11-29, spec docs/superpowers/specs/2026-11-29-omborchi-mobil-design.md):
# Warehouse Intake — Xitoy fura kirish vazni + bosqich rasmlari; KZ Truck Loading — bo'sh va chiqish
# vazni (farqi — tarozi bo'yicha yuk) + rasmlar. Majburiylik Logistika Settings belgisi bilan, submit'da.

import frappe
from frappe import _
from frappe.utils import flt

MISMATCH = 0.10  # tarozi va hisobdagi tonna farqi shundan oshsa — ogohlantirish


def has_photo(doc, bosqich):
	return any(r.bosqich == bosqich and r.rasm for r in doc.get("rasmlar") or [])


def loaded_tonnage(doc):
	"""Hisob bo'yicha ortilgan tonna — qatorlardan (fakt_ortilgan ulushi)."""
	from logistika.erp_for_logistics.ombor_ledger import _prorate_kub_tonna

	return sum(_prorate_kub_tonna(r.fakt_ortilgan, r.quantity, r.volume_cbm, r.net_weight)[1] for r in doc.get("yuklar") or [])


def _required():
	return bool(frappe.db.get_single_value("Logistika Settings", "ombor_tarozi_majburiy"))


def _missing(doc, checks):
	return [label for ok, label in checks if not ok]


def _throw(missing):
	frappe.throw(_("Tasdiqlash uchun kerak: {0}").format(", ".join(missing)), title=_("Tarozi va rasmlar"))


def validate_intake(doc):
	if doc.docstatus == 1 and _required():
		missing = _missing(doc, [(flt(doc.kirish_vazni) > 0, _("Kirish vazni")), (has_photo(doc, "Kirish"), _("Kirish rasmi"))])
		if missing:
			_throw(missing)


def validate_loading(doc):
	doc.tarozi_yuk_vazni = flt(doc.chiqish_vazn) - flt(doc.bosh_vazn) if flt(doc.chiqish_vazn) and flt(doc.bosh_vazn) else 0
	if flt(doc.chiqish_vazn) and flt(doc.bosh_vazn) and flt(doc.chiqish_vazn) <= flt(doc.bosh_vazn):
		frappe.throw(_("Chiqish vazni bo'sh fura vaznidan katta bo'lishi kerak"))
	expected = loaded_tonnage(doc)
	if doc.tarozi_yuk_vazni and expected > 0:
		diff = abs(doc.tarozi_yuk_vazni - expected) / expected
		if diff > MISMATCH:
			frappe.msgprint(
				_("Tarozi bo'yicha yuk {0} t, hisobda {1} t — farq {2}%").format(
					flt(doc.tarozi_yuk_vazni, 3), flt(expected, 3), round(diff * 100)
				),
				indicator="orange",
				alert=True,
			)
	if doc.docstatus == 1 and _required():
		missing = _missing(
			doc,
			[
				(flt(doc.bosh_vazn) > 0, _("Bo'sh fura vazni")),
				(has_photo(doc, "Bo'sh tarozi"), _("Bo'sh tarozi rasmi")),
				(flt(doc.chiqish_vazn) > 0, _("Chiqish vazni")),
				(has_photo(doc, "Chiqish tarozi"), _("Chiqish tarozi rasmi")),
			],
		)
		if missing:
			_throw(missing)
