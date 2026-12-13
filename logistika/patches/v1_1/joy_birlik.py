# Joy (qadoq) — ombor, reja va ortishning asosiy birligi (2026-12-05). Eski ma'lumotda ombor/ortish
# miqdorlari dona edi (pekin `quantity`), endi joy (pekin `total_boxes`). Bir martalik o'tkazish:
#   1. pekin qatorlari: joysiz (faqat dona) qator — qadoqsiz ("Dona", joy = dona), qolgani "Karobka";
#   2. nisbat r(pekin list, mahsulot) = sum(joy) / sum(dona) — 1-qadamdan keyin;
#   3. Warehouse Intake qatorlari — mos pekin qatorining joyi va o'z nisbati bilan;
#   4. KZ ortish, Peregruz va KZ Ortish Rejasi qatorlari — × r, `dona` (hujjat uchun) to'ldiriladi;
#   5. tasdiqlangan qabul / ortishlar ombor ledgeri qayta quriladi;
#   6. 0-donali (endi kirim yozilgan) qabullar: Order Detail statusi, fura Purchase Invoice'lari va
#      tushirish xarajatlari (asl sana, yopiq davrda — bugun), keyin Order Detail tannarxi.
# Natija `print` qilinadi (prod'da migrate log'ida ko'rib chiqiladi).

import frappe
from frappe.utils import flt, getdate, today

from logistika.erp_for_logistics import furalar, joy, ombor_ledger, ombor_tarozi, tannarx

FLAG = "logistika_joy_birlik"
ITEM = "Internal Logistics Item"
DECL = "Ichki Deklaratsiya"
WI, WI_ITEM = "Warehouse Intake", "Warehouse Intake Item"
KZL, KZL_ITEM = "KZ Truck Loading", "KZ Load Item"
PG, PG_ITEM = "Peregruz", "Peregruz Item"
PLAN, PLAN_ITEM = "KZ Ortish Rejasi", "KZ Ortish Rejasi Item"
CLOSED_TYPES = ("Purchase Invoice", "Journal Entry")


def execute():
	report = run()
	if report.get("already"):
		print("joy_birlik: allaqachon o'tkazilgan")
		return
	for key, value in report.items():
		print(f"joy_birlik {key}: {value}")


def run():
	if frappe.db.get_default(FLAG):
		return {"already": True}
	report = {
		"pekin_dona": 0,
		"intakes": 0,
		"loadings": 0,
		"peregruz": 0,
		"plans": 0,
		"purchase_invoices": [],
		"skipped_rows": [],
		"plans_with_zero_dona_orders": [],
		"ghost_balances": [],
		"errors": [],
	}
	zero_dona_orders = _zero_dona_orders()
	_convert_pekin(report)
	ratios = Ratios()
	received = _convert_intakes(ratios, report)
	report["loadings"] = _convert_rows(
		ratios, report, KZL, KZL_ITEM, ("quantity", "ombor_fakt", "reja", "fakt_ortilgan"), "fakt_ortilgan", use_intake=True
	)
	report["peregruz"] = _convert_rows(ratios, report, PG, PG_ITEM, ("quantity", "mavjud", "fakt_transload"), "fakt_transload")
	report["plans"] = _convert_rows(ratios, report, PLAN, PLAN_ITEM, ("mavjud", "reja_miqdor"), None)
	before = _balances()
	_rebuild_ledger()
	report["ghost_balances"] = _ghosts(before, _balances())
	_book_received(received, report)
	report["plans_with_zero_dona_orders"] = _plans_with(zero_dona_orders)
	frappe.db.set_default(FLAG, "1")
	return report


def _frozen_upto(company):
	"""Hisoblar muzlatilgan sana: ERPNext v16 — Company `accounts_frozen_till_date`, v15 — Accounts Settings."""
	if frappe.get_meta("Company").has_field("accounts_frozen_till_date"):
		return frappe.db.get_value("Company", company, "accounts_frozen_till_date")
	return frappe.db.get_single_value("Accounts Settings", "acc_frozen_upto")


def posting_date(sana):
	"""Asl sana; u muzlatilgan (Company / Accounts Settings muzlatish sanasi), Period Closing Voucher bilan
	yopilgan yoki Purchase Invoice / Journal Entry uchun yopiq Accounting Period ichida bo'lsa — bugun."""
	sana = getdate(sana)
	company = tannarx.get_company()
	frozen = _frozen_upto(company)
	if frozen and sana <= getdate(frozen):
		return getdate(today())
	pcv = frappe.db.sql(
		"select max(period_end_date) from `tabPeriod Closing Voucher` where docstatus = 1 and company = %s", company
	)[0][0]
	if pcv and sana <= getdate(pcv):
		return getdate(today())
	closed = frappe.db.sql(
		"""select 1 from `tabAccounting Period` ap join `tabClosed Document` cd on cd.parent = ap.name
		where ap.company = %s and %s between ap.start_date and ap.end_date
		and cd.closed = 1 and cd.document_type in %s limit 1""",
		(company, sana, CLOSED_TYPES),
	)
	return getdate(today()) if closed else sana


# ---------------------------------------------------------------- pekin ---------------


def _zero_dona_orders():
	"""Pekin listida dona kiritilmagan (faqat joy) qatori bor Order Detail'lar — 1-qadamdan oldin."""
	return set(
		frappe.db.sql_list(
			f"""select distinct d.order_detail from `tab{ITEM}` i join `tab{DECL}` d on d.name = i.parent
			where i.parenttype = %s and ifnull(i.quantity, 0) = 0 and i.total_boxes > 0 and d.order_detail is not null""",
			DECL,
		)
	)


def _convert_pekin(report):
	for row in frappe.db.sql(
		f"""select name, parent, part_name from `tab{ITEM}`
		where parenttype = %s and ifnull(total_boxes, 0) = 0 and ifnull(quantity, 0) = 0""",
		DECL,
		as_dict=True,
	):
		_skip(report, ITEM, row.parent, row.name, row.part_name, "pekin qatorida joy ham, dona ham yo'q")
	where = "parenttype = %s and ifnull(total_boxes, 0) = 0 and quantity > 0"
	report["pekin_dona"] = frappe.db.sql(f"select count(*) from `tab{ITEM}` where {where}", DECL)[0][0]
	frappe.db.sql(f"update `tab{ITEM}` set total_boxes = quantity, qadoq_turi = 'Dona' where {where}", DECL)
	frappe.db.sql(
		f"""update `tab{ITEM}` set qadoq_turi = 'Karobka' where parenttype = %s and ifnull(qadoq_turi, '') = ''""", DECL
	)


class Ratios:
	"""Pekin qatorlari (1-qadamdan keyin) va r(pekin list, mahsulot) = sum(joy) / sum(dona)."""

	def __init__(self):
		self.rows = {}
		self.decls = {}
		# (Order Detail, pekin list, mahsulot) -> [eski fakt (dona), yangi fakt (joy)] — tasdiqlangan
		# qabullardan; ortish shu nisbatda o'tkaziladi (kirim va chiqim bir xil nisbatda — qoldiq to'g'ri).
		self.received = {}

	def intake(self, key):
		old, new = self.received.get(key, (0, 0))
		return new / old if old > 0 else None

	def decl(self, decl, order_detail, plate):
		return decl or joy.first_decl(order_detail, plate, self.decls)

	def pekin(self, decl, part_name):
		key = (decl, part_name)
		if key not in self.rows:
			self.rows[key] = (
				frappe.get_all(
					ITEM,
					filters={"parenttype": DECL, "parent": decl, "part_name": part_name},
					fields=["quantity", "total_boxes"],
					order_by="idx asc",
				)
				if decl
				else []
			)
		return self.rows[key]

	def average(self, decl, part_name):
		rows = self.pekin(decl, part_name)
		dona = sum(flt(r.quantity) for r in rows)
		return sum(flt(r.total_boxes) for r in rows) / dona if dona else None


def _skip(report, doctype, parent, row, part_name, sabab):
	report["skipped_rows"].append({"doctype": doctype, "parent": parent, "row": row, "part_name": part_name, "sabab": sabab})


# ---------------------------------------------------------------- qabul ---------------


def _convert_intakes(ratios, report):
	"""{Warehouse Intake: [yangi kirim olgan Order Detail'lar]} — 0-donali qabullar."""
	received = {}
	for wi in frappe.get_all(WI, fields=["name", "fura", "docstatus"], order_by="creation asc"):
		rows = frappe.get_all(
			WI_ITEM,
			filters={"parenttype": WI, "parent": wi.name},
			fields=["name", "order", "ichki_deklaratsiya", "part_name", "quantity", "fakt_qty"],
			order_by="idx asc",
		)
		used = {}
		changed = False
		for row in rows:
			decl = ratios.decl(row.ichki_deklaratsiya, row.order, wi.fura)
			key = (decl, row.part_name)
			match = _match(ratios.pekin(*key), used.setdefault(key, set()), flt(row.quantity))
			values = _intake_values(row, match, ratios.average(*key))
			if values is None:
				if flt(row.quantity) or flt(row.fakt_qty):
					_skip(report, WI_ITEM, wi.name, row.name, row.part_name, "mos pekin qatori / nisbat topilmadi")
				continue
			frappe.db.set_value(WI_ITEM, row.name, values, update_modified=False)
			changed = True
			if wi.docstatus != 1:
				continue
			totals = ratios.received.setdefault((row.order, decl, row.part_name), [0, 0])
			totals[0] += flt(row.fakt_qty)
			totals[1] += values["fakt_qty"]
			# Pekin listda dona yo'q edi — submitda kirim tonnasi 0 yoki umuman yo'q edi.
			if not flt(row.quantity) and values["fakt_qty"] > 0 and row.order:
				orders = received.setdefault(wi.name, [])
				if row.order not in orders:
					orders.append(row.order)
		if changed:
			report["intakes"] += 1
			_refresh_intake_header(wi.name)
	return received


def _match(pekin, used, old_reja):
	"""Qabul qatoriga mos pekin qatori: ishlatilmaganlardan avval donasi teng, bo'lmasa tartib bo'yicha
	birinchisi."""
	free = [i for i in range(len(pekin)) if i not in used]
	if not free:
		return None
	index = next((i for i in free if old_reja and flt(pekin[i].quantity) == old_reja), free[0])
	used.add(index)
	return pekin[index]


def _refresh_intake_header(name):
	"""holati, jami tonna/kub va tarozi farqi — o'tkazilgan qatorlardan (ombor_tarozi bilan bir xil)."""
	doc = frappe.get_doc(WI, name)
	doc.holati = "Nedostatka" if any(flt(r.farq) < 0 for r in doc.items) else "To'liq"
	tonnage = ombor_tarozi.intake_tonnage(doc)
	doc.jami_tonna, doc.jami_kub = flt(tonnage, 3), flt(ombor_tarozi.intake_kub(doc), 3)
	ombor_tarozi._difference(doc, flt(doc.tarozi_yuk_vazni), tonnage)
	fields = ["holati", "jami_tonna", "jami_kub", "tarozi_farq"]
	if doc.meta.has_field("tarozi_farq_tonna"):
		fields.append("tarozi_farq_tonna")
	frappe.db.set_value(WI, name, {f: doc.get(f) for f in fields}, update_modified=False)


def _intake_values(row, match, average):
	"""Qabul qatorining joydagi reja/fakti yoki None (o'tkazib bo'lmaydi)."""
	old_reja, old_fakt = flt(row.quantity), flt(row.fakt_qty)
	if match and flt(match.total_boxes) > 0:
		reja = flt(match.total_boxes)
		if not old_reja:
			# 0-donali pekin list: fakt kiritilmagan bo'lsa — joy; omborchi sanagani — joy deb olinadi.
			fakt = old_fakt or reja
		else:
			# Qabul qilingan ulush (fakt / reja, eski donada) × pekin qatorining joyi — pekin donasi
			# keyin tahrirlangan bo'lsa ham to'g'ri; yaxlitlanmaydi (qoldiq aniq nolga tushishi uchun).
			fakt = old_fakt / old_reja * reja
		return {"quantity": reja, "total_boxes": reja, "fakt_qty": fakt, "farq": fakt - reja}
	if average is None:
		return None
	reja, fakt = old_reja * average, old_fakt * average
	return {"quantity": reja, "fakt_qty": fakt, "farq": fakt - reja}


# ---------------------------------------------------------------- ortish / reja ---------------


def _convert_rows(ratios, report, parenttype, child, fields, dona_field, use_intake=False):
	"""Ortish / Peregruz / reja qatorlari: miqdorlar × r; `dona` — eski (dona) fakt. Ortishda r —
	shu yukning qabulidagi nisbat (bo'lmasa o'rtacha). O'tkazilgan hujjatlar soni."""
	extra = ["manba_china_truck"] if parenttype == PG else []
	plates = {d.name: d for d in frappe.get_all(parenttype, fields=["name", *extra])}
	rows = frappe.get_all(
		child,
		filters={"parenttype": parenttype},
		fields=["name", "parent", "order", "ichki_deklaratsiya", "china_truck", "part_name", *fields],
		order_by="parent asc, idx asc",
	)
	changed = set()
	for row in rows:
		if not any(flt(row[f]) for f in fields):
			continue
		plate = row.china_truck or (plates.get(row.parent) or {}).get("manba_china_truck")
		decl = ratios.decl(row.ichki_deklaratsiya, row.order, plate)
		ratio = ratios.intake((row.order, decl, row.part_name)) if use_intake else None
		if ratio is None:
			ratio = ratios.average(decl, row.part_name)
		if ratio is None:
			_skip(report, child, row.parent, row.name, row.part_name, "nisbat (pekin dona) aniqlanmadi")
			continue
		values = {f: flt(row[f]) * ratio for f in fields}
		if dona_field:
			values["dona"] = flt(row[dona_field])
		frappe.db.set_value(child, row.name, values, update_modified=False)
		changed.add(row.parent)
	return len(changed)


def _balances():
	"""{(ombor, Order Detail, mahsulot, pekin list, fura): qoldiq} — ledger bo'yicha."""
	rows = frappe.db.sql(
		"""select ombor, `order`, part_name, ifnull(ichki_deklaratsiya, ''), ifnull(fura, ''),
			sum(if(harakat_turi = 'Kirim', miqdor, -miqdor))
		from `tabOmbor Harakati` group by 1, 2, 3, 4, 5"""
	)
	return {tuple(r[:5]): flt(r[5]) for r in rows}


def _ghosts(before, after):
	"""O'tkazishdan keyin manfiy yoki oldin harakati bo'lib qoldig'i nol bo'lgan (to'liq ortilgan) joyda
	noldan farqli qolgan qoldiqlar. Oldin umuman yozuvi yo'q (0-donali qabul) — yangi kirim, arvoh emas."""
	ghosts = []
	for key, balance in after.items():
		was_empty = key in before and abs(before[key]) < 1e-6
		if balance < -1e-6 or (was_empty and abs(balance) > 1e-6):
			ghosts.append({"ombor": key[0], "order": key[1], "part_name": key[2], "ichki_deklaratsiya": key[3], "fura": key[4], "qoldiq": balance})
	return ghosts


def _rebuild_ledger():
	for name in frappe.get_all(WI, filters={"docstatus": 1}, pluck="name", order_by="creation asc"):
		ombor_ledger.sync_warehouse_intake_ledger(frappe.get_doc(WI, name))
	for name in frappe.get_all(KZL, filters={"docstatus": 1}, pluck="name", order_by="creation asc"):
		ombor_ledger.sync_kz_truck_loading_ledger(frappe.get_doc(KZL, name))


# ---------------------------------------------------------------- buxgalteriya ---------------


def _book_received(received, report):
	"""0-donali qabullar submitda yozilmagan narsalar: status, fura PI, tushirish xarajati."""
	touched = []
	for name, orders in received.items():
		doc = frappe.get_doc(WI, name)
		before = {od: _fura_pi(od, doc.fura) for od in orders}
		frappe.db.savepoint("joy_birlik")
		try:
			ombor_ledger.advance_warehouse_intake_status(doc)
			doc.sana = posting_date(doc.sana)
			tannarx.create_fura_purchase_invoices(doc, orders, doc.fura)
			if doc.get("tushirish_xarajatlari"):
				tannarx.sync_ombor_costs(doc)
		except Exception as e:
			frappe.db.rollback(save_point="joy_birlik")
			frappe.log_error(title=f"joy_birlik: buxgalteriya yozilmadi — {name}")
			report["errors"].append({"doctype": WI, "name": name, "xato": str(e)})
			continue
		for od in orders:
			pi = _fura_pi(od, doc.fura)
			if pi and pi != before[od]:
				report["purchase_invoices"].append(pi)
			if od not in touched:
				touched.append(od)
	if touched:
		tannarx.resync_order_details(touched)


def _fura_pi(order_detail, plate):
	row = furalar.find_row(order_detail, plate)
	return row.fura_pi if row else None


def _plans_with(order_details):
	if not order_details:
		return []
	return frappe.db.sql_list(
		f"""select distinct p.name from `tab{PLAN}` p join `tab{PLAN_ITEM}` i on i.parent = p.name and i.parenttype = %s
		where p.docstatus = 1 and i.`order` in %s order by p.name""",
		(PLAN, tuple(order_details)),
	)
