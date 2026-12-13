# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Order Detail'ning "Furalar" jadvali ("Order Detail Fura") — har bir qator bitta Xitoy
# furasi. Bitta mijoz yuki bir nechta furaga bo'linishi mumkin, bitta furada esa bir nechta
# mijozning yuki bo'lishi mumkin. Fura raqami bo'yicha barcha qidiruvlar shu modulda.
#
# Qator "yo'lda" — "Fakt kelgan sana" bo'sh. U Warehouse Intake (fura = raqam) yoki
# Peregruz (manba Xitoy fura) submit bo'lganda to'ldiriladi.

import re

import frappe
from frappe.utils import flt

CHILD = "Order Detail Fura"
ON_ROAD = "f.fakt_kelish_sanasi is null"

_LENGTH = re.compile(r"^(\d+(?:\.\d+)?)[mM]?$")


def normalize_plate(s):
	"""Mashina raqami bir xil yozilsin (2026-12-06): `(raqam, uzunlik)`. Bo'shliq, tire, nuqta
	tushadi, lotin harf katta; boshidagi "装" tushadi; oxiridagi "/13M", "/17.5" — uzunlik (metr).
	Viloyat belgisi (冀, 宁 ...) raqamning qismi bo'lib qoladi."""
	plate = (s or "").strip()
	if plate.startswith("装"):
		plate = plate[1:]
	length = None
	head, sep, tail = plate.rpartition("/")
	if sep and _LENGTH.match(tail.strip()):
		plate, length = head, _LENGTH.match(tail.strip()).group(1)
	return re.sub(r"[\s.\-]", "", plate).upper(), length


def truck_type_for_length(length):
	"""Uzunlik (metr) — aynan shu ichki uzunlikdagi Xitoy Truck Type (bo'lmasa None)."""
	if not length:
		return None
	return frappe.db.get_value("Truck Type", {"davlat": "China", "ichki_uzunlik": flt(length) * 100, "disabled": 0}, "name")


def row_load(row):
	"""(tonna, kub) — pekin list (fakt) bo'lsa fakt, bo'lmasa taxminiy."""
	return (
		flt(row.fakt_tonna) if flt(row.fakt_tonna) > 0 else flt(row.taxminiy_tonna),
		flt(row.fakt_kub) if flt(row.fakt_kub) > 0 else flt(row.taxminiy_kub),
	)


def rows_on_plate(plate, on_road=False, order=None, exclude_parent=None, fields="f.*"):
	conditions = ["f.parenttype = 'Order Detail'", "f.xitoy_mashina_nomeri = %(plate)s"]
	if on_road:
		conditions.append(ON_ROAD)
	if order:
		conditions.append("od.`order` = %(order)s")
	if exclude_parent:
		conditions.append("f.parent != %(exclude)s")
	return frappe.db.sql(
		f"""select {fields}, od.name as order_detail from `tab{CHILD}` f
		inner join `tabOrder Detail` od on od.name = f.parent
		where {" and ".join(conditions)}
		order by f.parent asc, f.idx asc""",
		{"plate": plate, "order": order, "exclude": exclude_parent},
		as_dict=True,
	)


def order_details_on_plate(plate, on_road=False, order=None):
	return list(dict.fromkeys(r.order_detail for r in rows_on_plate(plate, on_road, order, fields="f.name")))


def plates(on_road=False, txt=None, order=None, for_warehouse=False):
	"""`for_warehouse` — faqat "Omborchiga ko'rinsin" belgisi qo'yilgan qatorlar (WI uchun)."""
	conditions = ["f.parenttype = 'Order Detail'", "ifnull(f.xitoy_mashina_nomeri, '') != ''"]
	if for_warehouse:
		conditions.append("f.omborga_korinsin = 1")
	if on_road:
		conditions.append(ON_ROAD)
	if txt:
		conditions.append("f.xitoy_mashina_nomeri like %(txt)s")
	if order:
		conditions.append("od.`order` = %(order)s")
	return [
		r[0]
		for r in frappe.db.sql(
			f"""select f.xitoy_mashina_nomeri from `tab{CHILD}` f
			inner join `tabOrder Detail` od on od.name = f.parent
			where {" and ".join(conditions)}
			group by f.xitoy_mashina_nomeri
			order by min(od.name), min(f.idx)""",
			{"txt": f"%{txt}%", "order": order},
		)
	]


def arriving_for_warehouse():
	"""Omborchi telefon bosh sahifasi (2026-12-14): yo'ldagi, omborchiga ko'rinadigan furalar —
	bitta fura bitta qator (bir nechta mijoz vergul bilan), eng yaqin kelish sanasi birinchi."""
	rows = frappe.db.sql(
		f"""select f.xitoy_mashina_nomeri as fura,
			group_concat(distinct o.kliyent order by o.kliyent separator ', ') as kliyent,
			min(f.kelish_sanasi) as sana,
			group_concat(distinct od.ombor order by od.ombor separator '\n') as omborlar
		from `tab{CHILD}` f
		inner join `tabOrder Detail` od on od.name = f.parent
		left join `tabOrder` o on o.name = od.`order`
		where f.parenttype = 'Order Detail' and ifnull(f.xitoy_mashina_nomeri, '') != ''
			and f.omborga_korinsin = 1 and {ON_ROAD}
		group by f.xitoy_mashina_nomeri
		order by min(f.kelish_sanasi) is null, min(f.kelish_sanasi), min(od.name)""",
		as_dict=True,
	)
	return [
		{"fura": r.fura, "kliyent": r.kliyent or "", "sana": r.sana, "omborlar": (r.omborlar or "").split("\n") if r.omborlar else []}
		for r in rows
	]


def find_row(order_detail, plate):
	name = frappe.db.get_value(CHILD, {"parent": order_detail, "parenttype": "Order Detail", "xitoy_mashina_nomeri": plate})
	return frappe.get_doc(CHILD, name) if name else None


def plates_of(order_detail):
	return frappe.get_all(
		CHILD,
		filters={"parent": order_detail, "parenttype": "Order Detail"},
		pluck="xitoy_mashina_nomeri",
		order_by="idx asc",
	)


def mark_arrived(order_details, plate, date):
	"""Fura omborga (yoki Peregruz orqali KZ furaga) keldi — "Fakt kelgan sana" bo'sh bo'lsa."""
	if not order_details or not plate:
		return
	frappe.db.sql(
		f"""update `tab{CHILD}` set fakt_kelish_sanasi = %(date)s
		where parenttype = 'Order Detail' and parent in %(ods)s and xitoy_mashina_nomeri = %(plate)s
			and fakt_kelish_sanasi is null""",
		{"date": date, "ods": tuple(order_details), "plate": plate},
	)
	_resync_costs(order_details)
	refresh_holat(order_details)


def _resync_costs(order_details):
	"""Fura keldi/kelmadi — sug'urta va konteyner qarzi shunga qarab yoziladi (2026-12-04)."""
	from logistika.erp_for_logistics import tannarx

	tannarx.resync_order_details(list(order_details))


def _other_arrival(order_detail, plate, source):
	"""Shu fura qatorini "keldi" qilgan boshqa (submit qilingan) hujjat bormi."""
	values = {"od": order_detail, "plate": plate, "name": source.name}
	wi = frappe.db.sql(
		"""select 1 from `tabWarehouse Intake Item` i inner join `tabWarehouse Intake` w on w.name = i.parent
		where i.`order` = %(od)s and w.fura = %(plate)s and w.docstatus = 1 and w.name != %(name)s limit 1""",
		values,
	)
	prg = frappe.db.sql(
		"""select 1 from `tabPeregruz Item` i inner join `tabPeregruz` p on p.name = i.parent
		where i.`order` = %(od)s and coalesce(nullif(i.china_truck, ''), p.manba_china_truck) = %(plate)s
			and p.docstatus = 1 and p.name != %(name)s limit 1""",
		values,
	)
	return bool(wi or prg)


def unmark_arrived(order_details, plate, date, source):
	"""Kelish hujjati (`source`) bekor qilindi — shu hujjat qo'ygan sana tozalanadi (shu
	furani boshqa hujjat ham "keldi" qilgan bo'lsa — qoladi)."""
	order_details = [od for od in order_details or [] if not _other_arrival(od, plate, source)]
	if not order_details or not plate:
		return
	frappe.db.sql(
		f"""update `tab{CHILD}` set fakt_kelish_sanasi = null
		where parenttype = 'Order Detail' and parent in %(ods)s and xitoy_mashina_nomeri = %(plate)s
			and fakt_kelish_sanasi = %(date)s""",
		{"date": date, "ods": tuple(order_details), "plate": plate},
	)
	_resync_costs(order_details)
	refresh_holat(order_details)


# Fura darajasidagi holat (2026-12-06, spec 2026-12-06-order-detail-forma-design.md 3):
# Order Detail "status"i butun hujjat uchun bitta — har fura qatori o'z bosqichida.
REJA, YOLDA, OMBORDA, ORTILDI = "Reja", "Yo'lda", "Omborda", "KZ'ga ortildi"


def _loaded_to_kz(order_detail, plate):
	"""Shu fura yuki omborda qolmagan va KZ furaga (ortish yoki Peregruz orqali) chiqqan."""
	from logistika.erp_for_logistics.ombor_ledger import stock_rows

	if sum(flt(r.qoldiq) for r in stock_rows([order_detail], china_truck=plate)) > 1e-6:
		return False
	values = {"od": order_detail, "plate": plate}
	return bool(
		frappe.db.sql(
			"""select 1 from `tabKZ Load Item` i inner join `tabKZ Truck Loading` l on l.name = i.parent
			where i.`order` = %(od)s and i.china_truck = %(plate)s and l.docstatus = 1 limit 1""",
			values,
		)
		or frappe.db.sql(
			"""select 1 from `tabPeregruz Item` i inner join `tabPeregruz` p on p.name = i.parent
			where i.`order` = %(od)s and coalesce(nullif(i.china_truck, ''), p.manba_china_truck) = %(plate)s
				and p.docstatus = 1 limit 1""",
			values,
		)
	)


def fura_holati(row, order_detail):
	if row.fakt_kelish_sanasi:
		return ORTILDI if order_detail and _loaded_to_kz(order_detail, row.xitoy_mashina_nomeri) else OMBORDA
	return YOLDA if row.fakt_chiqish_sanasi else REJA


def holat_summary(order_detail, rows):
	"""Order Detail xulosasi — saqlanadigan matn tarjima qilinmaydi."""
	count = lambda holat: sum(1 for r in rows if r.fura_holati == holat)  # noqa: E731
	reja, yolda, omborda, ortilgan = count(REJA), count(YOLDA), count(OMBORDA), count(ORTILDI)
	joy = frappe.db.sql(
		"""select sum(i.total_boxes) from `tabInternal Logistics Item` i inner join `tabIchki Deklaratsiya` d on d.name = i.parent
		where d.order_detail = %s""",
		order_detail,
	)[0][0] if order_detail else 0
	return {
		"fura_soni": len(rows),
		"reja_soni": reja,
		"yolda_soni": yolda,
		"omborda_soni": omborda,
		"ortilgan_soni": ortilgan,
		"reja_tonna": sum(flt(r.taxminiy_tonna) for r in rows),
		"fakt_tonna": sum(flt(r.fakt_tonna) for r in rows),
		"reja_kub": sum(flt(r.taxminiy_kub) for r in rows),
		"fakt_kub": sum(flt(r.fakt_kub) for r in rows),
		"jami_joy": flt(joy),
		"holat_xulosa": f"{reja} reja · {yolda} yo'lda · {omborda} omborda · {ortilgan} KZ'ga ortilgan",
	}


def refresh_holat(order_details):
	"""Boshqa hujjatdan (qabul, ortish, zavoddan chiqdi) — Order Detail'ni saqlamasdan yoziladi."""
	for od in dict.fromkeys(filter(None, order_details or [])):
		rows = frappe.get_all(
			CHILD,
			filters={"parent": od, "parenttype": "Order Detail"},
			fields=["name", "xitoy_mashina_nomeri", "fakt_kelish_sanasi", "fakt_chiqish_sanasi", "fura_holati", "tonna", "taxminiy_tonna", "fakt_tonna", "taxminiy_kub", "fakt_kub"],
		)
		for row in rows:
			values = {"fura_holati": fura_holati(row, od), "tonna": row_load(row)[0]}
			changed = {k: v for k, v in values.items() if v != row.get(k)}
			if changed:
				frappe.db.set_value(CHILD, row.name, changed, update_modified=False)
				row.update(changed)
		frappe.db.set_value("Order Detail", od, holat_summary(od, rows), update_modified=False)
