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


def intake_tonnage(doc):
	"""Pekin list bo'yicha kelgan tonna — qatorlardan (fakt_qty ulushi)."""
	from logistika.erp_for_logistics.ombor_ledger import _prorate_kub_tonna

	return sum(_prorate_kub_tonna(r.fakt_qty, r.quantity, r.volume_cbm, r.net_weight)[1] for r in doc.get("items") or [])


def intake_kub(doc):
	from logistika.erp_for_logistics.ombor_ledger import _prorate_kub_tonna

	return sum(_prorate_kub_tonna(r.fakt_qty, r.quantity, r.volume_cbm, r.net_weight)[0] for r in doc.get("items") or [])


def _difference(doc, weighed, expected):
	"""tarozi_farq = (tarozi − hisob) / hisob × 100; 10% dan oshsa — ogohlantirish."""
	doc.tarozi_farq = flt((weighed - expected) / expected * 100, 2) if weighed and expected > 0 else 0
	if doc.meta.has_field("tarozi_farq_tonna"):  # 2026-12-01: farq tonnada ham
		doc.tarozi_farq_tonna = flt(weighed - expected, 3) if weighed else 0
	if abs(doc.tarozi_farq) > MISMATCH * 100:
		frappe.msgprint(
			_("Tarozi bo'yicha yuk {0} t, hisobda {1} t — farq {2}%").format(flt(weighed, 3), flt(expected, 3), round(doc.tarozi_farq)),
			indicator="orange",
			alert=True,
		)


def validate_intake(doc):
	"""Xitoy fura: kirishda (yuk bilan) va chiqishda (bo'sh) tortiladi — farqi tushirilgan yuk."""
	if flt(doc.kirish_vazni) and flt(doc.chiqish_vazni) and flt(doc.chiqish_vazni) >= flt(doc.kirish_vazni):
		frappe.throw(_("Chiqish vazni kirish vaznidan kichik bo'lishi kerak"))
	doc.tarozi_yuk_vazni = flt(doc.kirish_vazni) - flt(doc.chiqish_vazni) if flt(doc.kirish_vazni) and flt(doc.chiqish_vazni) else 0
	# Tushirilgan yuk jadval bo'yicha (2026-12-02) — fakt soniga mutanosib tonna/kub.
	doc.jami_tonna, doc.jami_kub = flt(intake_tonnage(doc), 3), flt(intake_kub(doc), 3)
	doc.jami_joy = flt(sum(flt(r.fakt_qty) for r in doc.get("items") or []), 3)  # 2026-12-12: tushirilgan jami joy (shtuk)
	_difference(doc, doc.tarozi_yuk_vazni, intake_tonnage(doc))
	# Egasiz yuk'dan (sborniy zakaz, 2026-12-11): yuk omborchi yozganda allaqachon tushirilgan — tarozi yo'q.
	if doc.docstatus == 1 and _required() and not doc.flags.egasiz_yuk:
		missing = _missing(
			doc,
			[
				(flt(doc.kirish_vazni) > 0, _("Kirish vazni")),
				(has_photo(doc, "Kirish"), _("Kirish rasmi")),
				(flt(doc.chiqish_vazni) > 0, _("Chiqish vazni")),
				(has_photo(doc, "Chiqish tarozi"), _("Chiqish tarozi rasmi")),
			],
		)
		if missing:
			_throw(missing)


def validate_loading(doc):
	from logistika.erp_for_logistics.ombor_ledger import _prorate_kub_tonna

	for row in doc.get("yuklar") or []:  # har qatorda ortilgan tonna/kub (2026-12-01)
		row.kub, row.tonna = (flt(v, 3) for v in _prorate_kub_tonna(row.fakt_ortilgan, row.quantity, row.volume_cbm, row.net_weight))
	# Sarlavhadagi "Jami" — qatorlar yig'indisi (2026-12-11, prod KZL-2026-00039: 0 qolardi).
	doc.jami_tonna = flt(sum(flt(r.tonna) for r in doc.get("yuklar") or []), 3)
	doc.jami_kub = flt(sum(flt(r.kub) for r in doc.get("yuklar") or []), 3)
	doc.jami_joy = flt(sum(flt(r.fakt_ortilgan) for r in doc.get("yuklar") or []), 3)  # ortilgan joy (shtuk) (2026-12-12)
	doc.tarozi_yuk_vazni = flt(doc.chiqish_vazn) - flt(doc.bosh_vazn) if flt(doc.chiqish_vazn) and flt(doc.bosh_vazn) else 0
	if flt(doc.chiqish_vazn) and flt(doc.bosh_vazn) and flt(doc.chiqish_vazn) <= flt(doc.bosh_vazn):
		frappe.throw(_("Chiqish vazni bo'sh fura vaznidan katta bo'lishi kerak"))
	_difference(doc, doc.tarozi_yuk_vazni, loaded_tonnage(doc))
	if doc.docstatus == 1 and _required():
		missing = _missing(
			doc,
			[
				(flt(doc.bosh_vazn) > 0, _("Bo'sh fura vazni")),
				# 2026-12-12: kirishda old (车头) va orqa (车尾) rasm.
				(has_photo(doc, "Fura oldi"), _("Fura oldi rasmi")),
				(has_photo(doc, "Fura orqasi"), _("Fura orqasi rasmi")),
				(flt(doc.chiqish_vazn) > 0, _("Chiqish vazni")),
				(has_photo(doc, "Chiqish tarozi"), _("Chiqish tarozi rasmi")),
			],
		)
		if missing:
			_throw(missing)
