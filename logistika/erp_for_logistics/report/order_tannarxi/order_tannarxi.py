# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Har bir Order Detail bo'yicha tannarx: turlar bo'yicha yig'ilgan xarajat (aktivga va
# to'g'ridan xarajatga), COGS'ga o'tgani, aktivda qolgani, sotuv va foyda (2026-12-04),
# qabul qilingan va yetkazilgan tonna, 1 tonna tannarxi. Manba — "Tannarx Harakati" jurnali
# va daromad hisoblaridagi GL (kompaniya valyutasida).
#
# "Hujjatlar bo'yicha" belgisi — daraxt: Order → Order Detail → har bir manba hujjat
# (xarajat qaysi hujjatdan kelgani, qaysi sotuvda tannarxga o'tgani, qaysi Sales Invoice).

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics import tannarx
from logistika.erp_for_logistics.xarajat_guruhlari import GROUPS

# Kategoriya (Tannarx Harakati) -> ustun: 6 ta xarajat guruhi (2026-11-24).
CATEGORIES = {g.kategoriya: g.key for g in GROUPS}
SUMS = ("jami", "cogs", "aktivda", "sotuv")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	currency = {"fieldtype": "Currency", "width": 110}
	columns = [
		{"fieldname": "hujjat", "label": _("Order / hujjat"), "fieldtype": "Dynamic Link", "options": "hujjat_turi", "width": 200},
		{"fieldname": "hujjat_turi", "label": _("Hujjat turi"), "fieldtype": "Data", "width": 120},
		{"fieldname": "kliyent", "label": _("Kliyent"), "fieldtype": "Link", "options": "Customer", "width": 130},
		{"fieldname": "fura", "label": _("Xitoy fura"), "fieldtype": "Data", "width": 100},
	]
	columns += [{"fieldname": f, "label": _(label), **currency} for label, f in CATEGORIES.items()]
	columns += [
		{"fieldname": "jami", "label": _("Jami tannarx"), **currency},
		{"fieldname": "cogs", "label": _("COGS'ga o'tgan"), **currency},
		{"fieldname": "aktivda", "label": _("Aktivda qolgan"), **currency},
		{"fieldname": "sotuv", "label": _("Sotuv"), **currency},
		{"fieldname": "foyda", "label": _("Foyda"), **currency},
		{"fieldname": "foyda_foiz", "label": _("Foyda, %"), "fieldtype": "Percent", "width": 90},
		{"fieldname": "qabul_tonna", "label": _("Qabul qilingan, t"), "fieldtype": "Float", "precision": 3, "width": 110},
		{"fieldname": "yetkazilgan_tonna", "label": _("Yetkazilgan, t"), "fieldtype": "Float", "precision": 3, "width": 110},
		{"fieldname": "tonna_tannarxi", "label": _("1 t tannarxi"), **currency},
	]
	return columns


def _conditions(filters, od_field):
	conditions, values = [], {}
	if filters.order:
		conditions.append("od.`order` = %(order)s")
		values["order"] = filters.order
	if filters.order_detail:
		conditions.append(f"{od_field} = %(order_detail)s")
		values["order_detail"] = filters.order_detail
	if filters.kliyent:
		conditions.append("od.kliyent = %(kliyent)s")
		values["kliyent"] = filters.kliyent
	return " and ".join(conditions) or "1=1", values


def _costs(filters):
	where, values = _conditions(filters, "th.order_detail")
	return frappe.db.sql(
		f"""select th.order_detail, th.kategoriya, th.turi, th.manba_doctype, th.manba_name, sum(th.summa) as summa
		from `tabTannarx Harakati` th
		inner join `tabOrder Detail` od on od.name = th.order_detail
		where {where}
		group by th.order_detail, th.kategoriya, th.turi, th.manba_doctype, th.manba_name""",
		values,
		as_dict=True,
	)


def _sales(filters):
	"""Daromad (kompaniya valyutasida): Order Detail o'lchovi bilan yozilgan GL (KZ Transit sotuvi)
	+ eksport (broker xizmati) sotuvi — o'lchovsiz, eksport hujjati → ichki deklaratsiya orqali."""
	where, values = _conditions(filters, "od.name")
	tagged = frappe.db.sql(
		f"""select g.order_detail, g.voucher_type, g.voucher_no, sum(g.credit - g.debit) as summa
		from `tabGL Entry` g
		inner join `tabAccount` a on a.name = g.account and a.root_type = 'Income'
		inner join `tabOrder Detail` od on od.name = g.order_detail
		where g.is_cancelled = 0 and {where}
		group by g.order_detail, g.voucher_type, g.voucher_no""",
		values,
		as_dict=True,
	)
	export = frappe.db.sql(
		f"""select d.order_detail, g.voucher_type, g.voucher_no, sum(g.credit - g.debit) as summa
		from `tabXitoy Eksport Hujjati` x
		inner join `tabIchki Deklaratsiya` d on d.name = x.ichki_deklaratsiya
		inner join `tabOrder Detail` od on od.name = d.order_detail
		inner join `tabGL Entry` g on g.voucher_type = 'Sales Invoice' and g.voucher_no = x.sales_invoice
			and g.is_cancelled = 0 and ifnull(g.order_detail, '') = ''
		inner join `tabAccount` a on a.name = g.account and a.root_type = 'Income'
		where {where}
		group by d.order_detail, g.voucher_type, g.voucher_no""",
		values,
		as_dict=True,
	)
	return tagged + export


@frappe.request_cache
def _openable(doctype, docname):
	"""Jadval qatori (masalan Order Detail Fura — sug'urta, konteyner) alohida ochilmaydi —
	o'z hujjati (Order Detail) va fura raqami bilan ko'rsatiladi."""
	meta = frappe.get_meta(doctype) if doctype else None
	if not docname or not meta or not meta.istable:
		return doctype, docname, None
	fields = ["parenttype", "parent"] + (["xitoy_mashina_nomeri"] if meta.has_field("xitoy_mashina_nomeri") else [])
	row = frappe.db.get_value(doctype, docname, fields, as_dict=True)
	if not row:
		return doctype, docname, None
	return row.parenttype, row.parent, row.get("xitoy_mashina_nomeri")


def _blank(**values):
	return frappe._dict({"jami": 0, "cogs": 0, "aktivda": 0, "sotuv": 0, **values})


def _add_cost(row, r):
	field = CATEGORIES.get(r.kategoriya)
	if r.turi in ("Kirim", "Xarajat"):
		row[field] = flt(row.get(field)) + flt(r.summa)
		row.jami += flt(r.summa)
	if r.turi == "Kirim":
		row.aktivda += flt(r.summa)
	if r.turi == "Chiqim":
		row.cogs += flt(r.summa)
		row.aktivda -= flt(r.summa)
	if r.turi == "Xarajat":
		row.cogs += flt(r.summa)


def _profit(row):
	if row.sotuv or row.cogs:
		row.foyda = flt(row.sotuv - row.cogs, 2)
		row.foyda_foiz = flt(row.foyda * 100 / row.sotuv, 2) if row.sotuv else None


def get_data(filters):
	ods, docs = {}, {}

	def od_row(name):
		if name not in ods:
			ods[name] = _blank(order_detail=name, hujjat=name, hujjat_turi="Order Detail")
			docs[name] = {}
		return ods[name]

	def doc_row(od, doctype, docname):
		doctype, docname, plate = _openable(doctype, docname)
		key = (doctype or "", docname or "", plate or "")
		if key not in docs[od]:
			docs[od][key] = _blank(hujjat=docname, hujjat_turi=doctype, order_detail=od, fura=plate)
		return docs[od][key]

	for r in _costs(filters):
		_add_cost(od_row(r.order_detail), r)
		_add_cost(doc_row(r.order_detail, r.manba_doctype, r.manba_name), r)
	for r in _sales(filters):
		od_row(r.order_detail).sotuv += flt(r.summa)
		doc_row(r.order_detail, r.voucher_type, r.voucher_no).sotuv += flt(r.summa)
	if not ods:
		return []

	info = {
		d.name: d
		for d in frappe.get_all("Order Detail", filters={"name": ["in", list(ods)]}, fields=["name", "order", "kliyent"])
	}
	fura = dict(
		frappe.db.sql(
			"""select parent, group_concat(xitoy_mashina_nomeri order by idx separator ', ')
			from `tabOrder Detail Fura` where parenttype = 'Order Detail' and parent in %s group by parent""",
			(tuple(ods),),
		)
	)
	result = []
	for name, row in ods.items():
		row.update(order=info[name].order, kliyent=info[name].kliyent, fura=fura.get(name))
		row.qabul_tonna = tannarx.received_tonnage(name)
		row.yetkazilgan_tonna = tannarx.delivered_tonnage(name)
		row.tonna_tannarxi = flt(row.jami / row.qabul_tonna, 2) if row.qabul_tonna else None
		_profit(row)
		if filters.faqat_aktivda and abs(row.aktivda) < 0.005:
			continue
		result.append(row)
	result.sort(key=lambda r: (r.order or "", r.order_detail))
	if not filters.batafsil:
		return result
	return _tree(result, docs)


def _tree(od_rows, docs):
	"""Order (0) → Order Detail (1) → manba hujjat (2)."""
	tree, by_order = [], {}
	for row in od_rows:
		by_order.setdefault(row.order, []).append(row)
	for order, rows in by_order.items():
		total = _blank(hujjat=order, hujjat_turi="Order", kliyent=rows[0].kliyent, indent=0)
		for field in [*SUMS, *CATEGORIES.values(), "qabul_tonna", "yetkazilgan_tonna"]:
			total[field] = flt(sum(flt(r.get(field)) for r in rows), 3 if "tonna" in field else 2)
		total.tonna_tannarxi = flt(total.jami / total.qabul_tonna, 2) if total.qabul_tonna else None
		_profit(total)
		tree.append(total)
		for row in rows:
			row.indent = 1
			tree.append(row)
			for doc in sorted(docs[row.order_detail].values(), key=lambda d: (d.hujjat_turi or "", d.hujjat or "")):
				doc.indent = 2  # foyda hujjat darajasida emas — Order Detail va Order'da
				tree.append(doc)
	return tree
