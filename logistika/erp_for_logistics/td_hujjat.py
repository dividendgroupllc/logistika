# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Truck Dispatch hujjatlari (2026-12-12): prava, tex passport, skat va ruxsat bitta faylda keladi — bitta joyga
# ("hujjatlar_fayl") yuklanadi. LD va Xitoy Eksport Paketi formasida shu order + KZ furaning Truck Dispatch
# hujjatlari havola bo'lib chiqadi. Truck Dispatch'ni o'qiy olmaydigan xodimga (masalan, tashqi broker — faqat
# o'ziga yuborilgan LD orqali) yopiq fayl `fayl` orqali shu LD / paket huquqi bilan beriladi.

from urllib.parse import urlencode

import frappe
from frappe import _

from logistika.erp_for_logistics import kz_reja

SOURCES = ("Logistic Documentation", "Xitoy Eksport Paketi")
TD = "Truck Dispatch"
FIELDS = (
	("hujjatlar_fayl", "Haydovchi va mashina hujjatlari"),
	("prava", "Prava / guvohnoma"),
	("teh_passport", "Tex passport"),
	("skat_hujjat", "Skat hujjati"),
	("ruxsat_guvohnomasi", "Ruxsat guvohnomasi"),
)


def _source(doctype, name):
	if doctype not in SOURCES:
		raise frappe.PermissionError(_("Bu hujjat uchun Truck Dispatch hujjatlari yo'q"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return doc


def _files(doc):
	"""Shu Order(lar) + KZ furaning Truck Dispatch fayllari. LD'da bir nechta Order bo'lsa (2026-12-12) —
	har Order'ning TD'si; birinchi TD — havola uchun, fayllar takrorsiz."""
	from logistika.erp_for_logistics.ld_order import orders_of

	tds = [td for td in dict.fromkeys(kz_reja.dispatch_name(o, doc.kz_truck) for o in orders_of(doc)) if td]
	if not tds:
		return None, []
	files = []
	for td in tds:
		values = frappe.db.get_value(TD, td, [f for f, _label in FIELDS], as_dict=True) or {}
		files += [(label, values.get(f)) for f, label in FIELDS if values.get(f) and values.get(f) not in {u for _l, u in files}]
	# 2026-12-14: fayl ostidagi rasmlar (10 tagacha) — "Rasm 1", "Rasm 2", ...
	seen = {u for _l, u in files}
	photos = frappe.get_all(
		"Truck Dispatch Rasm", filters={"parenttype": TD, "parent": ["in", tds], "rasm": ["is", "set"]}, fields=["parent", "rasm"], order_by="idx asc"
	)
	photos.sort(key=lambda r: tds.index(r.parent))  # TD tartibi, ichida idx
	n = 0
	for r in photos:
		if r.rasm not in seen:
			seen.add(r.rasm)
			n += 1
			files.append((_("Rasm {0}").format(n), r.rasm))
	return tds[0], files


@frappe.whitelist()
def hujjatlar(doctype, name):
	doc = _source(doctype, name)
	td, files = _files(doc)
	direct = bool(td) and frappe.has_permission(TD, "read", doc=td)
	out = []
	for label, url in files:
		if not direct and url.startswith("/private/"):
			url = "/api/method/logistika.erp_for_logistics.td_hujjat.fayl?" + urlencode({"doctype": doctype, "name": name, "fayl": url})
		out.append({"label": _(label), "url": url})
	return {"truck_dispatch": td, "ochish": direct, "fayllar": out}


@frappe.whitelist(methods=["GET"])
def fayl(doctype, name, fayl):
	"""Yopiq Truck Dispatch hujjati — LD / paketni o'qiy oladiganga (fayl shu order + KZ furaning TD'siga tegishli bo'lsa)."""
	doc = _source(doctype, name)
	if fayl not in {url for _label, url in _files(doc)[1]}:
		raise frappe.PermissionError(_("Bu fayl shu hujjatga tegishli emas"))
	file_name = frappe.db.get_value("File", {"file_url": fayl}, "name")
	if not file_name:
		raise frappe.DoesNotExistError(_("Fayl topilmadi"))
	f = frappe.get_doc("File", file_name)
	frappe.local.response.filename = f.file_name
	frappe.local.response.filecontent = f.get_content()
	frappe.local.response.type = "download"
