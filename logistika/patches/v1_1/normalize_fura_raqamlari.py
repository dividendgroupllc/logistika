# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy mashina raqamlarini tozalash (2026-12-06, spec 2026-12-06-order-detail-forma-design.md 2.2):
# "B7R332/13M", "装宁D6267", "As1011" → "B7R332", "宁D6267", "AS1011". Avval haydovchi kartasi
# (Supplier) va uning hamma hujjatlari (`fura_raqam.rename_plate`), keyin haydovchisiz qolgan fura
# qatorlari. Ikki karta bir raqamga tushsa — o'zgartirilmaydi, hisobotda. Qayta ishga tushsa — hech narsa.

import re

import frappe

from logistika.erp_for_logistics import fura_raqam
from logistika.erp_for_logistics.furalar import normalize_plate


def execute():
	report = run()
	frappe.logger("logistika").info({"normalize_fura_raqamlari": report})
	print("normalize_fura_raqamlari:", report)


def run():
	report = {"suppliers": [], "rows": [], "clashes": [], "similar": [], "duplicates": []}
	group = frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group")
	skip_drivers = set()
	if group:
		drivers = frappe.get_all(
			"Supplier", filters={"supplier_group": group, "xitoy_mashina_nomeri": ["is", "set"]}, fields=["name", "supplier_name", "xitoy_mashina_nomeri"]
		)
		taken = {d.xitoy_mashina_nomeri for d in drivers}
		for d in drivers:
			old = d.xitoy_mashina_nomeri
			new = normalize_plate(old)[0]
			if new == old:
				continue
			if new in taken:
				report["clashes"].append((d.name, old, new, "karta"))
				skip_drivers.add(d.name)
				continue
			_try(report, skip_drivers, d.name, old, new, lambda d=d, old=old, new=new: _rename_driver(d, old, new))
			if d.name not in skip_drivers:
				taken.discard(old)
				taken.add(new)
				report["suppliers"].append((d.name, old, new))
		report["duplicates"] = _duplicates(group)
		report["similar"] = _similar(frappe.get_all("Supplier", filters={"supplier_group": group}, pluck="xitoy_mashina_nomeri"))
	rows = frappe.db.sql(
		"""select distinct parent, xitoy_mashina_nomeri as plate, ifnull(xitoy_haydovchi, '') as driver
		from `tabOrder Detail Fura` where parenttype = 'Order Detail' and ifnull(xitoy_mashina_nomeri, '') != ''""",
		as_dict=True,
	)
	for r in rows:
		new = normalize_plate(r.plate)[0]
		if new == r.plate or r.driver in skip_drivers:
			continue
		if _try(report, skip_drivers, r.parent, r.plate, new, lambda r=r, new=new: fura_raqam.rename_in_order_details([r.parent], r.plate, new)):
			report["rows"].append((r.parent, r.plate, new))
	return report


def _rename_driver(d, old, new):
	values = {"xitoy_mashina_nomeri": new}
	if (d.supplier_name or "").strip() == old.strip():
		values["supplier_name"] = new
	frappe.db.set_value("Supplier", d.name, values, update_modified=False)
	fura_raqam.rename_plate(d.name, old, new)


def _try(report, skip, name, old, new, fn):
	frappe.db.savepoint("normalize_plate")
	try:
		fn()
		return True
	except frappe.ValidationError as e:
		frappe.db.rollback(save_point="normalize_plate")
		frappe.clear_messages()
		report["clashes"].append((name, old, new, str(e)))
		skip.add(name)
		return False


def _similar(plates):
	"""Viloyat belgisisiz bir xil raqamlar ("宁D92627" va "D92627") — ehtimol bitta fura, qo'lda ko'riladi."""
	by_core = {}
	for plate in filter(None, plates):
		by_core.setdefault(re.sub(r"^[一-鿿]+", "", plate), set()).add(plate)
	return sorted(tuple(sorted(v)) for v in by_core.values() if len(v) > 1)


def _duplicates(group):
	"""Bir raqam bir necha haydovchi kartasida (masalan prod: J5418 — AS2159 va Ma Zhengyun) — qo'lda birlashtiriladi."""
	by_plate = {}
	for d in frappe.get_all("Supplier", filters={"supplier_group": group, "xitoy_mashina_nomeri": ["is", "set"]}, fields=["name", "xitoy_mashina_nomeri"]):
		by_plate.setdefault(d.xitoy_mashina_nomeri.upper(), []).append(d.name)
	return sorted((plate, tuple(sorted(names))) for plate, names in by_plate.items() if len(names) > 1)
