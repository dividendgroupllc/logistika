# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Ombordan ortish rasmlari (2026-12-10): Xitoy Eksport Paketi va Logistic Documentation formasida shu
# order + KZ furaning KZ Truck Loading rasmlari. LD / paket xodimi ortish hujjatini o'qiy olmasligi
# mumkin — yopiq rasm `rasm` orqali shu hujjat huquqi bilan beriladi (faqat o'sha ortishlarning rasmi).
# Tashqi broker ilova metodlarini chaqira olmaydi (ld_ruxsat.guard_request) — unga chiqmaydi.

from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics.ld_order import orders_of

SOURCES = ("Logistic Documentation", "Xitoy Eksport Paketi")
LOADING = "KZ Truck Loading"


def _source(doctype, name):
	if doctype not in SOURCES:
		raise frappe.PermissionError(_("Bu hujjat uchun ortish rasmlari yo'q"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return doc


def _loadings(orders, kz_truck):
	"""Shu KZ furaga shu Order(lar) yuki ortilgan (submit) hujjatlar — bitta furada bir nechta mijoz bo'lishi
	mumkin; LD'da bir mijozning bir nechta Order'i (2026-12-12)."""
	from logistika.erp_for_logistics.ld_order import as_list

	orders = as_list(orders)
	if not orders or not kz_truck:
		return []
	return frappe.db.sql(
		f"""select distinct l.name, l.sana, l.bosh_vazn, l.chiqish_vazn, l.tarozi_yuk_vazni, l.jami_tonna from `tab{LOADING}` l
		left join `tabKZ Load Item` i on i.parent = l.name and i.parenttype = %(dt)s
		left join `tabOrder Detail` od on od.name = i.`order`
		where l.docstatus = 1 and l.kz_truck = %(kz)s and (l.`order` in %(orders)s or od.`order` in %(orders)s)
		order by l.sana, l.name""",
		{"dt": LOADING, "kz": kz_truck, "orders": tuple(orders)},
		as_dict=True,
	)


def _photos(loading):
	return frappe.get_all(
		"Ombor Rasm",
		filters={"parenttype": LOADING, "parent": loading, "rasm": ["is", "set"]},
		fields=["bosqich", "vaqt", "rasm"],
		order_by="idx asc",
	)


@frappe.whitelist()
def ortish_rasmlari(doctype, name):
	doc = _source(doctype, name)
	result = []
	for loading in _loadings(orders_of(doc), doc.kz_truck):
		direct = frappe.has_permission(LOADING, "read", doc=loading.name)
		rows = []
		for r in _photos(loading.name):
			url = r.rasm
			if not direct and url.startswith("/private/"):
				url = "/api/method/logistika.erp_for_logistics.ombor_rasm.rasm?" + urlencode({"doctype": doctype, "name": name, "fayl": r.rasm})
			rows.append({"bosqich": r.bosqich, "vaqt": r.vaqt, "rasm": url})
		# 2026-12-12: 报关部 (eksport brokeri) ombordagi ortish og'irligini ham ko'radi — rasm bo'lmasa ham.
		weights = {f: flt(loading.get(f), 3) for f in ("bosh_vazn", "chiqish_vazn", "tarozi_yuk_vazni", "jami_tonna")}
		if rows or any(weights.values()):
			result.append({"kz_truck_loading": loading.name, "sana": loading.sana, "ochish": bool(direct), "rasmlar": rows, **weights})
	return result


@frappe.whitelist(methods=["GET"])
def rasm(doctype, name, fayl):
	"""Yopiq ortish rasmi — LD / paketni o'qiy oladiganga (rasm shu hujjatning ortishlariga tegishli bo'lsa)."""
	doc = _source(doctype, name)
	allowed = {r.rasm for loading in _loadings(orders_of(doc), doc.kz_truck) for r in _photos(loading.name)}
	if fayl not in allowed:
		raise frappe.PermissionError(_("Bu rasm shu hujjatga tegishli emas"))
	file_name = frappe.db.get_value("File", {"file_url": fayl}, "name")
	if not file_name:
		raise frappe.DoesNotExistError(_("Rasm topilmadi"))
	f = frappe.get_doc("File", file_name)
	frappe.local.response.filename = f.file_name
	frappe.local.response.filecontent = f.get_content()
	frappe.local.response.type = "download"
	frappe.local.response.display_content_as = "inline"
