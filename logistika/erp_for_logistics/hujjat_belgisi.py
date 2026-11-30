# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Order'dagi "hujjatni biz qilamiz" belgilari (2026-11-30): xitoy_eksport_bizda — Xitoy eksport
# deklaratsiyasi (Xitoy Eksport Hujjati), ed_cmr_bizda — ED va CMR (Logistic Documentation).
# Belgi olib tashlansa — o'sha hujjatni mijoz o'zi qiladi.

import frappe
from frappe.utils import cint

XITOY_EKSPORT, ED_CMR = "xitoy_eksport_bizda", "ed_cmr_bizda"


def bizda(order, field):
	"""Hujjatni biz qilamizmi (standart — ha; ustun hali yo'q bo'lsa ham — ha)."""
	if not order:
		return True
	value = frappe.db.get_value("Order", order, field)
	return value is None or bool(cint(value))
