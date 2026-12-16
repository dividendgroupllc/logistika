# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# KZ Ortish Rejasi (2026-11-30): ofis (Ichki logistika bo'limi) KZ furaga qaysi yuk qancha
# ortilishini oldindan belgilaydi. Manba — Truck Dispatch'da shu KZ furaga biriktirilgan Xitoy
# furalar (biriktirilmagan bo'lsa — Order'ning boshqa KZ furaga biriktirilmagan furalari): yuk
# omborda bo'lsa ombor qoldig'i, hali kelmagan bo'lsa pekin list. Omborchi KZ Truck Loading'da
# KZ furani tanlasa — faqat reja yuklari chiqadi; ortish submit bo'lganda rejaga fakt va tarozi
# yoziladi (bekor qilinsa — qaytadi).
# 2026-12-01: reja — KZ fura uchun bitta, ichida shu furaga Truck Dispatch'da qo'yilgan hamma
# mijozlar (Order'lar) yuki; fura to'lishi hammasi bo'yicha (kz_fura).
# 2026-12-09: avval reja, keyin mashina. "Yuk qo'shish" — hamma mijozlarning ombordagi va yo'ldagi yuklari
# bitta ro'yxatda (available_cargo); mashina Truck Dispatch'dan rejaga biriktiriladi ("KZ ortish rejasi"
# maydoni): rejadagi har mijoz Order'iga shu KZ fura bilan Truck Dispatch o'zi ochiladi/yangilanadi
# (omborchi ortishi, LD, KZ Transit — avvalgidek Order + KZ fura bo'yicha ishlaydi).

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate

from logistika.erp_for_logistics import furalar, kz_fura

DOCTYPE = "KZ Ortish Rejasi"
QORALAMA, REJA, ORTILDI = "Qoralama", "Reja", "Ortildi"
POMBOR, PPEKIN = "Ombor", "Pekin list"
TD = "Truck Dispatch"
# Rejaga biriktirilgan mashina — rejadagi hamma mijozlarning Truck Dispatch'larida bir xil.
SHARED_TD_FIELDS = (
	"hujjat_sanasi", "truck_type", "kub", "tonna", "haydovchi_ismi", "haydovchi_telefon", "vositachi", "mashina_raqami",
	"omborga_kirish_sanasi", "hujjatlar_fayl", "prava", "teh_passport", "skat_hujjat", "ruxsat_guvohnomasi", "gps_device_id",
)


def dispatch_name(order, kz_truck):
	if not order or not kz_truck:
		return None
	return frappe.db.get_value("Truck Dispatch", {"order": order, "mashina_raqami": kz_truck}, "name", order_by="creation asc")


def fill_td_arrival(doc):
	"""2026-12-16 (guruh, Letra_wang): Truck Dispatch "Omborga kirish sanasi" qo'lda edi va ko'pi bo'sh qolardi —
	KZ fura omborda tortilganda (bo'sh vazn) yoki ortish tasdiqlanganda ortish sanasi yoziladi (bo'sh bo'lsa)."""
	from logistika.erp_for_logistics.ld_order import orders_of

	if not doc.get("kz_truck") or not doc.get("sana") or not (flt(doc.get("bosh_vazn")) or doc.get("docstatus") == 1):
		return
	for order in orders_of(doc):
		td = dispatch_name(order, doc.kz_truck)
		if td and not frappe.db.get_value("Truck Dispatch", td, "omborga_kirish_sanasi"):
			frappe.db.set_value("Truck Dispatch", td, "omborga_kirish_sanasi", doc.sana, update_modified=False)


def _item(od, plate, part_name, manba, qty, tonna, kub, decl=None):
	return {
		"order": od,
		"china_truck": plate,
		"ichki_deklaratsiya": decl or None,
		# 2026-12-12: qaysi zavoddan — pekin list "Zavod" (saqlanganda fetch_from ham yozadi).
		"zavod": frappe.get_cached_value("Ichki Deklaratsiya", decl, "xitoy_postavshik") if decl else None,
		"part_name": part_name,
		"manba": manba,
		"mavjud": flt(qty, 6),
		"reja_miqdor": flt(qty, 6),
		"mavjud_tonna": flt(tonna, 6),
		"mavjud_kub": flt(kub, 6),
		"tonna": flt(tonna, 3),
		"kub": flt(kub, 3),
	}


@frappe.whitelist()
def plan_rows(order=None, kz_truck=None, orders=None):
	"""Reja uchun yuklar: omborda — qoldiq; hali kelmagan Xitoy fura — pekin list.
	KZ fura bilan — shu furaga qo'yilgan (hali ortilmagan) hamma mijozlarniki; KZ furasiz
	(2026-12-09: avval reja, keyin Truck Dispatch) — tanlangan Order'larning hamma Xitoy furalari."""
	frappe.has_permission(DOCTYPE, "read", throw=True)
	if not kz_truck:
		chosen = frappe.parse_json(orders) if isinstance(orders, str) else list(orders or ([order] if order else []))
		return [row for one in chosen for row in _rows_for_pairs(_order_pairs(one))]
	out = []
	for one in [order] if order else kz_fura.active_orders(kz_truck):
		out += _order_rows(one, kz_truck)
	return out


@frappe.whitelist()
def departure_points():
	"""Yuk chiqish joylari — Settings'dan (tamojnya / ombor, xitoycha nomi bilan)."""
	return [
		{"nomi": r.nomi, "nomi_xitoycha": r.nomi_xitoycha, "turi": r.turi}
		for r in frappe.get_cached_doc("Logistika Settings").get("yuk_chiqish_joylari") or []
	]


@frappe.whitelist()
def available_cargo(current=None):
	""""Yuk qo'shish" oynasi: hamma mijozlarning ortilishi mumkin bo'lgan yuki — (Order Detail, Xitoy
	fura) bo'yicha guruh: omborda (qoldiq) yoki yo'lda (pekin list); rejaga qo'shiladigan qatorlari va
	shu yuk bor boshqa (ortilmagan) rejalar."""
	frappe.has_permission(DOCTYPE, "read", throw=True)
	trucks = frappe.db.sql(
		"""select f.parent as od, f.xitoy_mashina_nomeri as plate, f.kelish_sanasi, f.fakt_kelish_sanasi, od.`order`, o.kliyent,
			od.ombor, o.yetkazish_manzili, o.yetkazish_sanasi
		from `tabOrder Detail Fura` f
		inner join `tabOrder Detail` od on od.name = f.parent and od.ortishga_ruxsat = 1
		inner join `tabOrder` o on o.name = od.`order` and o.docstatus = 1
		where f.parenttype = 'Order Detail' and ifnull(f.xitoy_mashina_nomeri, '') != '' and ifnull(f.fura_holati, '') != 'Bekor'
		order by o.kliyent, od.name, f.idx""",
		as_dict=True,
	)
	info = {}
	for t in trucks:
		info.setdefault((t.od, t.plate), t)
	plans = defaultdict(list)
	for od, plate, name in frappe.db.sql(
		f"""select distinct i.`order`, i.china_truck, p.name from `tab{DOCTYPE} Item` i inner join `tab{DOCTYPE}` p on p.name = i.parent
		where p.docstatus < 2 and ifnull(p.holat, '') != %s and p.name != %s""",
		(ORTILDI, current or ""),
	):
		plans[(od, plate)].append(name)
	groups = {}
	for row in _rows_for_pairs(list(info)):
		key = (row["order"], row["china_truck"])
		t = info[key]
		g = groups.setdefault(
			key,
			{
				"od": t.od, "plate": t.plate, "order": t.order, "kliyent": t.kliyent, "manba": row["manba"],
				"kelish": t.fakt_kelish_sanasi or t.kelish_sanasi,
				# qaysi omborga tushadi va mijozga qayerda tushiriladi (Order — yetkazish manzili), 2026-12-09
				"ombor": t.ombor, "manzil": t.yetkazish_manzili or None, "sana": t.yetkazish_sanasi, "joy": 0, "tonna": 0, "kub": 0, "rows": [], "rejalar": plans.get(key, []),
			},
		)
		g["joy"] = flt(g["joy"] + row["mavjud"], 3)
		g["tonna"] = flt(g["tonna"] + row["mavjud_tonna"], 3)
		g["kub"] = flt(g["kub"] + row["mavjud_kub"], 3)
		g["rows"].append(row)
	return list(groups.values())


@frappe.whitelist()
def create_plan(pairs):
	"""Mening ishim (2026-12-12): belgilangan (Order Detail, Xitoy fura) yuklaridan yangi (qoralama) reja —
	"Yuk qo'shish" oynasidagi qatorlar bilan bir xil."""
	frappe.has_permission(DOCTYPE, "create", throw=True)
	pairs = [(p[0], p[1]) for p in frappe.parse_json(pairs) or [] if p and len(p) == 2]
	rows = _rows_for_pairs(pairs)
	if not rows:
		frappe.throw(_("Tanlangan yuklarda ortiladigan mahsulot topilmadi"))
	doc = frappe.get_doc({"doctype": DOCTYPE, "sana": frappe.utils.today(), "yuklar": rows})
	doc.insert()
	return doc.name


def _order_pairs(order):
	"""Order'ning hamma (Order Detail, Xitoy fura) juftlari."""
	ods = frappe.get_all("Order Detail", filters={"order": order}, pluck="name")
	return [
		(r.parent, r.xitoy_mashina_nomeri)
		for r in frappe.get_all(
			furalar.CHILD, filters={"parent": ["in", ods or [""]], "parenttype": "Order Detail"}, fields=["parent", "xitoy_mashina_nomeri"], order_by="parent, idx"
		)
		if r.xitoy_mashina_nomeri
	]


def _order_rows(order, kz_truck):
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import plates_for

	if not dispatch_name(order, kz_truck):
		return []
	return _rows_for_pairs(plates_for(order, kz_truck))


def _rows_for_pairs(pairs):
	from logistika.erp_for_logistics.doctype.ichki_deklaratsiya.ichki_deklaratsiya import get_pekin_rows
	from logistika.erp_for_logistics.doctype.order_detail.order_detail import vazn_kg
	from logistika.erp_for_logistics.ombor_ledger import stock_rows

	stock = defaultdict(list)
	for r in stock_rows(list({od for od, _p in pairs})):
		stock[(r.order, r.fura)].append(r)
	arrived = {
		(r.parent, r.xitoy_mashina_nomeri)
		for r in frappe.get_all(
			furalar.CHILD,
			filters={"parent": ["in", [od for od, _p in pairs] or [""]], "parenttype": "Order Detail", "fakt_kelish_sanasi": ["is", "set"]},
			fields=["parent", "xitoy_mashina_nomeri"],
		)
	}
	out = []
	for od, plate in pairs:
		if stock.get((od, plate)):
			out += [_item(od, plate, r.part_name, POMBOR, r.qoldiq, r.tonna, r.kub, r.ichki_deklaratsiya) for r in stock[(od, plate)]]
		elif (od, plate) not in arrived:  # kelgan, lekin qoldig'i yo'q — allaqachon ortilgan
			out += [_item(od, plate, p.part_name, PPEKIN, p.total_boxes, vazn_kg(p) / 1000, p.volume_cbm, p.ichki_deklaratsiya) for p in get_pekin_rows(od, plate)]
	return out


def active_plan(order, kz_truck):
	"""Shu Order yuki bor (submit qilingan) reja — sarlavha yoki qatorlar orqali."""
	plans = kz_fura.names(DOCTYPE, order, kz_truck)
	return plans[0] if plans else None


def active_plan_for(kz_truck, orders):
	for order in orders:
		plan = active_plan(order, kz_truck)
		if plan:
			return plan
	return None


def apply_plan(order, kz_truck, rows):
	"""KZ Truck Loading tortishi: reja bo'lsa — faqat reja yuklari ("reja" miqdori bilan);
	bo'lmasa, KZ fura aniq Xitoy furalarga biriktirilgan bo'lsa — faqat o'shalar."""
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import assignments

	plan = active_plan(order, kz_truck)
	if plan:
		# Kalit — pekin list bilan (2026-12-02: mix zakazda bir xil nomli detal ikki zavodda); pekin
		# listsiz eski reja qatori — (Order Detail, Xitoy fura, mahsulot) bo'yicha.
		reja, legacy = defaultdict(float), defaultdict(float)
		for r in frappe.get_all(f"{DOCTYPE} Item", filters={"parent": plan, "parenttype": DOCTYPE}, fields=["order", "china_truck", "part_name", "reja_miqdor", "ichki_deklaratsiya"]):
			key = (r.order, r.china_truck or "", r.part_name)
			if r.ichki_deklaratsiya:
				reja[(*key, r.ichki_deklaratsiya)] += flt(r.reja_miqdor)
			else:
				legacy[key] += flt(r.reja_miqdor)
		out = []
		for row in rows:
			key = (row["order"], row.get("china_truck") or "", row["part_name"])
			decl_key = (*key, row.get("ichki_deklaratsiya") or "")
			if decl_key in reja:
				out.append({**row, "reja": flt(reja[decl_key], 6)})
			elif key in legacy:
				out.append({**row, "reja": flt(legacy.pop(key), 6)})
		return out
	plates = assignments(order).get(kz_truck) if kz_truck else None
	if plates:
		return [row for row in rows if row.get("china_truck") in plates]
	return rows


def set_destination(doc, orders=None):
	"""Yuk qayerga va qachon boradi (2026-12-11) — Order'dagi shahar va yetkazish sanasi: har qatorda o'z
	mijoziniki, sarlavhada hammasi (sana — eng yaqini), bir nechta mijozda — Order bo'yicha ro'yxat."""
	orders = orders if orders is not None else kz_fura.orders_of_rows(doc)
	ods = list({r.order for r in doc.get("yuklar") or [] if r.order})
	od_order = dict(frappe.get_all("Order Detail", filters={"name": ["in", ods or [""]]}, fields=["name", "order"], as_list=True))
	info = {o.name: o for o in frappe.get_all("Order", filters={"name": ["in", orders or [""]]}, fields=["name", "yetkazish_manzili", "yetkazish_sanasi"])}
	for r in doc.get("yuklar") or []:
		o = info.get(od_order.get(r.order)) or {}
		r.yetkazish_manzili, r.yetkazish_sanasi = o.get("yetkazish_manzili"), o.get("yetkazish_sanasi")
	present = [info[o] for o in orders if o in info]
	doc.yetkazish_manzili = ", ".join(dict.fromkeys(o.yetkazish_manzili for o in present if o.yetkazish_manzili)) or None
	dates = [getdate(o.yetkazish_sanasi) for o in present if o.yetkazish_sanasi]
	doc.yetkazish_sanasi = min(dates) if dates else None
	doc.yetkazish = (
		"\n".join(f"{o.name} → {o.yetkazish_manzili or '—'} · {formatdate(o.yetkazish_sanasi) if o.yetkazish_sanasi else '—'}" for o in present)
		if len(present) > 1
		else None
	)


def missing_destination(doc):
	"""Shahri yoki yetkazish sanasi yozilmagan Order'lar (eski Order'lar, 2026-12-11) — forma ogohlantiradi."""
	orders = kz_fura.orders_of_rows(doc)
	rows = frappe.get_all("Order", filters={"name": ["in", orders or [""]]}, fields=["name", "yetkazish_manzili", "yetkazish_sanasi"])
	out = []
	for o in sorted(rows, key=lambda o: orders.index(o.name)):
		yoq = [k for k, v in (("shahar", o.yetkazish_manzili), ("sana", o.yetkazish_sanasi)) if not v]
		if yoq:
			out.append({"order": o.name, "yoq": yoq})
	return out


def refresh_destination(plan_name):
	"""Saqlangan (tasdiqlangan ham) rejada shahar/sana — Order o'zgarganda yoki patch."""
	doc = frappe.get_doc(DOCTYPE, plan_name)
	set_destination(doc)
	doc.db_set({"yetkazish_manzili": doc.yetkazish_manzili, "yetkazish_sanasi": doc.yetkazish_sanasi, "yetkazish": doc.yetkazish}, update_modified=False)
	for r in doc.yuklar:
		r.db_set({"yetkazish_manzili": r.yetkazish_manzili, "yetkazish_sanasi": r.yetkazish_sanasi}, update_modified=False)


def on_order_destination_change(order):
	"""Order'da shahar yoki yetkazish sanasi o'zgardi — shu mijoz yuki bor (bekor qilinmagan) rejalar ham."""
	plans = frappe.db.sql_list(
		f"""select distinct p.name from `tab{DOCTYPE}` p
		inner join `tab{DOCTYPE} Item` i on i.parent = p.name and i.parenttype = %(dt)s
		inner join `tabOrder Detail` od on od.name = i.`order`
		where p.docstatus < 2 and od.`order` = %(order)s""",
		{"dt": DOCTYPE, "order": order},
	)
	for name in plans:
		refresh_destination(name)


def validate_plan(doc):
	orders = kz_fura.set_header_order(doc)
	set_destination(doc, orders)
	if doc.is_new() and not doc.xodim:
		doc.xodim = frappe.session.user
	_set_departure(doc)
	# 2026-12-09: avval reja (KZ furasiz), keyin Truck Dispatch biriktiriladi — KZ fura shundan.
	if doc.truck_dispatch:
		td = frappe.db.get_value(TD, doc.truck_dispatch, ["mashina_raqami", "tonna", "kub"], as_dict=True) or {}
		doc.kz_truck = td.get("mashina_raqami") or doc.kz_truck
		if doc.kz_truck:
			kz_fura.assert_no_overlap(doc, _("Bu Order + KZ fura uchun ortish rejasi"))
			doc.kz_tonna, doc.kz_kub = td.get("tonna"), td.get("kub")
			_validate_rows(doc)  # qolgan mijozlarning Truck Dispatch'i — on_update'da (sync_dispatches)
			return
	if not doc.kz_truck:
		doc.truck_dispatch, doc.kz_tonna, doc.kz_kub = None, 0, 0
		_validate_rows(doc)
		return
	kz_fura.assert_no_overlap(doc, _("Bu Order + KZ fura uchun ortish rejasi"))
	dispatches = []
	for order in orders:
		td = dispatch_name(order, doc.kz_truck)
		if not td:
			frappe.throw(_('"{0}" KZ furasi "{1}" Order\'iga Truck Dispatch\'da qo\'yilmagan').format(doc.kz_truck, order))
		dispatches.append(td)
	td = dispatches[0] if dispatches else frappe.db.get_value("Truck Dispatch", {"mashina_raqami": doc.kz_truck}, "name", order_by="creation desc")
	if not td:
		frappe.throw(_('"{0}" KZ furasi Truck Dispatch\'da yo\'q').format(doc.kz_truck))
	doc.truck_dispatch = td
	doc.kz_tonna, doc.kz_kub = frappe.db.get_value("Truck Dispatch", td, ["tonna", "kub"])
	_validate_rows(doc)


def on_plan_update(doc):
	"""Mashinali rejaga yangi mijoz yuki qo'shilsa — unga ham shu mashina bilan Truck Dispatch."""
	if doc.truck_dispatch and doc.kz_truck and not doc.flags.from_dispatch and frappe.db.exists(TD, doc.truck_dispatch):
		_sync_dispatches(frappe.get_doc(TD, doc.truck_dispatch), doc)


def _plan_plates(plan, order):
	ods = set(frappe.get_all("Order Detail", filters={"order": order}, pluck="name"))
	return list(dict.fromkeys(r.china_truck for r in plan.yuklar if r.order in ods and r.china_truck))


def plan_load(plan_name, order):
	"""Rejadagi yuk (2026-12-12): ({shu Order'ning Xitoy furasi: (tonna, kub)}, rejadagi jami tonna, jami kub) —
	Truck Dispatch to'lishi butun Xitoy fura yukidan emas, rejaga olingan qismidan."""
	ods = set(frappe.get_all("Order Detail", filters={"order": order}, pluck="name")) if order else set()
	own, total_t, total_k = {}, 0, 0
	for r in frappe.get_all(f"{DOCTYPE} Item", filters={"parent": plan_name, "parenttype": DOCTYPE}, fields=["order", "china_truck", "tonna", "kub"]):
		total_t, total_k = total_t + flt(r.tonna), total_k + flt(r.kub)
		if r.order in ods:
			t, k = own.get(r.china_truck, (0, 0))
			own[r.china_truck] = (t + flt(r.tonna), k + flt(r.kub))
	return own, flt(total_t, 3), flt(total_k, 3)


def prepare_dispatch(td):
	"""Truck Dispatch'da reja tanlandi (validate): Order — rejadagi birinchi mijoz (bo'sh bo'lsa),
	Xitoy furalar — rejadagi shu mijoz furalari; rejaga boshqa mashina biriktirilmagan bo'lishi kerak."""
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import order_plates

	plan = frappe.get_doc(DOCTYPE, td.ortish_rejasi)
	if plan.docstatus == 2:
		frappe.throw(_("Ortish rejasi bekor qilingan: {0}").format(plan.name))
	if not td.mashina_raqami:
		frappe.throw(_("Rejaga biriktirish uchun KZ fura raqami (haydovchi) kerak"))
	linked = not td.is_new() and frappe.db.get_value(TD, td.name, "ortish_rejasi") == plan.name
	if plan.truck_dispatch and not (linked or td.flags.from_plan or plan.truck_dispatch == td.name):
		frappe.throw(_("Bu rejaga {0} KZ furasi allaqachon biriktirilgan ({1})").format(plan.kz_truck, plan.truck_dispatch))
	if plan.docstatus == 1 and plan.kz_truck and plan.kz_truck != td.mashina_raqami:
		frappe.throw(_("Reja tasdiqlangan — mashinani almashtirish uchun avval rejani bekor qiling"))
	if plan.docstatus == 1 and not plan.kz_truck:  # 2026-12-11: tasdiqlangan rejaga keyin mashina
		plan.kz_truck = td.mashina_raqami
		kz_fura.assert_no_overlap(plan, _("Bu Order + KZ fura uchun ortish rejasi"))
	orders = kz_fura.orders_of_rows(plan)
	if not orders:
		frappe.throw(_("Rejada yuk yo'q — avval rejaga yuk qo'shing"))
	td.order = td.order or orders[0]
	if td.order not in orders:
		frappe.throw(_('"{0}" Order\'i yuki bu rejada yo\'q').format(td.order))
	own = order_plates(td.order)
	td.set("xitoy_furalar", [{"china_truck": p} for p in _plan_plates(plan, td.order) if p in own])


def attach_dispatch(td):
	"""Truck Dispatch saqlandi (on_update): rejadagi boshqa mijozlarga shu mashina, rejaga KZ fura va sig'im."""
	plan = frappe.get_doc(DOCTYPE, td.ortish_rejasi)
	_sync_dispatches(td, plan)
	if plan.docstatus == 0:
		plan.truck_dispatch = plan.truck_dispatch or td.name
		plan.flags.from_dispatch = True
		plan.flags.ignore_permissions = True
		plan.save()
	else:
		# 2026-12-11: reja mashinasiz tasdiqlanadi — Truck Dispatch keyin biriktiriladi (KZ fura rejaga shundan).
		tonna, kub = flt(td.tonna), flt(td.kub)
		frappe.db.set_value(
			DOCTYPE,
			plan.name,
			{
				"truck_dispatch": plan.truck_dispatch or td.name,
				"kz_truck": plan.kz_truck or td.mashina_raqami,
				"kz_tonna": tonna,
				"kz_kub": kub,
				"toldirish_foiz": flt(flt(plan.jami_tonna) / tonna * 100, 1) if tonna else 0,
				"toldirish_kub_foiz": flt(flt(plan.jami_kub) / kub * 100, 1) if kub else 0,
			},
		)


def release_dispatches(plan):
	"""Reja bekor qilindi (2026-12-12, prod TD-2026-00048): Truck Dispatch'lar bekor qilingan rejaga bog'lanib qolmasin —
	havola tozalanadi (aks holda Truck Dispatch saqlanmaydi); amend qilingan yangi reja ularni o'ziga oladi."""
	for name in frappe.get_all(TD, filters={"ortish_rejasi": plan.name}, pluck="name"):
		frappe.db.set_value(TD, name, "ortish_rejasi", None)


def _sync_dispatches(td, plan):
	# Amend qilingan reja (2026-12-12): asosiy Truck Dispatch bo'sh yoki bekor qilingan rejada turgan bo'lsa — shu rejaga.
	if td.ortish_rejasi != plan.name and (not td.ortish_rejasi or frappe.db.get_value(DOCTYPE, td.ortish_rejasi, "docstatus") == 2):
		frappe.db.set_value(TD, td.name, "ortish_rejasi", plan.name)
		td.ortish_rejasi = plan.name
	shared = {f: td.get(f) for f in SHARED_TD_FIELDS}
	keep = {td.name}
	for order in kz_fura.orders_of_rows(plan):
		if order == td.order:
			continue
		name = frappe.db.get_value(TD, {"order": order, "ortish_rejasi": plan.name}) or frappe.db.get_value(
			TD, {"order": order, "mashina_raqami": td.mashina_raqami}
		)
		sibling = frappe.get_doc(TD, name) if name else frappe.new_doc(TD)
		sibling.update({**shared, "order": order, "ortish_rejasi": plan.name})
		sibling.flags.from_plan = True
		sibling.flags.ignore_permissions = True
		sibling.save()
		keep.add(sibling.name)
	# Rejadan chiqarilgan mijozning (shu reja ochgan) Truck Dispatch'i olib tashlanadi.
	for name in frappe.get_all(TD, filters={"ortish_rejasi": plan.name, "name": ["not in", list(keep)]}, pluck="name"):
		try:
			frappe.delete_doc(TD, name, ignore_permissions=True)
		except frappe.LinkExistsError:
			frappe.clear_last_message()


def before_submit(doc):
	"""2026-12-11: rejani tuzgan xodim mashinasiz tasdiqlaydi — Truck Dispatch'ni keyin boshqa xodim biriktiradi."""
	if not doc.yuklar:
		frappe.throw(_("Rejada yuk yo'q — avval rejaga yuk qo'shing"))
	# 2026-12-16 (guruh, Letra_Li): Settings'da joylar ro'yxati bo'lsa — yuk qayerdan chiqishi majburiy.
	if not doc.get("chiqish_joyi") and departure_points():
		frappe.throw(_("Yuk qayerdan chiqishini tanlang"))


def _set_departure(doc):
	if not doc.get("chiqish_joyi"):
		doc.chiqish_joyi_xitoycha = None
		return
	point = next((p for p in departure_points() if p["nomi"] == doc.chiqish_joyi), None)
	if not point:
		frappe.throw(_("Yuk chiqish joyi Settings'dagi ro'yxatda yo'q: {0}").format(doc.chiqish_joyi))
	doc.chiqish_joyi_xitoycha = point["nomi_xitoycha"]


def _validate_rows(doc):
	# 2026-12-12: yangi formada Frappe majburiy jadvalga qo'ygan bo'sh qator (yuk qo'shilganda tepada qolardi) tashlanadi.
	empty = [r for r in doc.yuklar if not r.order and not r.part_name and not flt(r.reja_miqdor)]
	if empty and len(empty) < len(doc.yuklar):
		doc.yuklar = [r for r in doc.yuklar if r not in empty]
		for i, r in enumerate(doc.yuklar, 1):
			r.idx = i
	for row in doc.yuklar:
		if flt(row.reja_miqdor) <= 0:
			frappe.throw(_("{0}-qator: ortiladigan miqdorni kiriting").format(row.idx))
		if flt(row.reja_miqdor) > flt(row.mavjud) + 1e-6:
			frappe.throw(_("{0}-qator ({1}): rejada {2}, mavjud {3}").format(row.idx, row.part_name, flt(row.reja_miqdor, 3), flt(row.mavjud, 3)))
		share = flt(row.reja_miqdor) / flt(row.mavjud) if flt(row.mavjud) else 0
		row.tonna = flt(flt(row.mavjud_tonna) * share, 3)
		row.kub = flt(flt(row.mavjud_kub) * share, 3)
	doc.jami_tonna = flt(sum(flt(r.tonna) for r in doc.yuklar), 3)
	doc.jami_kub = flt(sum(flt(r.kub) for r in doc.yuklar), 3)
	doc.jami_joy = flt(sum(flt(r.reja_miqdor) for r in doc.yuklar), 3)  # 2026-12-12: jami joy (shtuk)
	doc.toldirish_foiz = flt(doc.jami_tonna / flt(doc.kz_tonna) * 100, 1) if flt(doc.kz_tonna) else 0
	doc.toldirish_kub_foiz = flt(doc.jami_kub / flt(doc.kz_kub) * 100, 1) if flt(doc.kz_kub) else 0
	if doc.docstatus == 0:
		doc.holat = QORALAMA


def on_loading_submit(loading):
	"""Ortish tugadi — rejaga fakt (hisob bo'yicha tonna, rejadan farq) va tarozi."""
	from logistika.erp_for_logistics.ombor_tarozi import loaded_tonnage

	if not loading.get("ortish_rejasi"):
		return
	plan = frappe.db.get_value(DOCTYPE, loading.ortish_rejasi, ["name", "jami_tonna"], as_dict=True)
	fakt = flt(loaded_tonnage(loading), 3)
	frappe.db.set_value(
		DOCTYPE,
		plan.name,
		{
			"holat": ORTILDI,
			"kz_truck_loading": loading.name,
			"fakt_tonna": fakt,
			"reja_farq": flt((fakt - flt(plan.jami_tonna)) / flt(plan.jami_tonna) * 100, 1) if flt(plan.jami_tonna) else 0,
			"tarozi_yuk_vazni": loading.get("tarozi_yuk_vazni"),
			"tarozi_farq": loading.get("tarozi_farq"),
		},
	)


def on_loading_cancel(loading):
	for name in frappe.get_all(DOCTYPE, filters={"kz_truck_loading": loading.name}, pluck="name"):
		frappe.db.set_value(
			DOCTYPE,
			name,
			{"holat": REJA, "kz_truck_loading": None, "fakt_tonna": 0, "reja_farq": 0, "tarozi_yuk_vazni": 0, "tarozi_farq": 0, "tarozi_farq_tonna": 0},
		)


@frappe.whitelist()
def reys(td_name):
	"""Bitta KZ fura reysi — hamma yuk (2026-12-12): bir KZ furada bir nechta Order (bir mijozning ikki zakazi ham) bo'lsa,
	Truck Dispatch har Order uchun alohida, lekin har birida shu reysning hamma Order'i, Xitoy furasi va yuki ko'rinadi.
	Reja bo'lsa — rejadagi yuk, bo'lmasa — shu KZ furaning joriy reysidagi Truck Dispatch'lar."""
	td = frappe.get_doc(TD, td_name)
	td.check_permission("read")
	agg, plan = {}, None

	def add(order, od, plate, joy, tonna, kub, td_of):
		x = agg.setdefault((order, plate), {"order": order, "order_detail": od, "china_truck": plate, "joy": 0, "tonna": 0, "kub": 0, "td": td_of})
		x["joy"], x["tonna"], x["kub"] = flt(x["joy"] + flt(joy), 3), flt(x["tonna"] + flt(tonna), 3), flt(x["kub"] + flt(kub), 3)

	if td.ortish_rejasi and frappe.db.get_value(DOCTYPE, td.ortish_rejasi, "docstatus") in (0, 1):  # bekor qilingan reja o'qilmaydi
		plan = frappe.get_doc(DOCTYPE, td.ortish_rejasi)
		od_order = dict(frappe.get_all("Order Detail", filters={"name": ["in", [r.order for r in plan.yuklar] or [""]]}, fields=["name", "order"], as_list=True))
		tds = dict(frappe.get_all(TD, filters={"ortish_rejasi": plan.name}, fields=["order", "name"], as_list=True))
		for r in plan.yuklar:
			order = od_order.get(r.order)
			add(order, r.order, r.china_truck, r.reja_miqdor, r.tonna, r.kub, tds.get(order))
	else:
		orders = kz_fura.active_orders(td.mashina_raqami) if td.mashina_raqami else []
		orders = list(dict.fromkeys([td.order, *orders])) if td.order else orders
		for t in frappe.get_all(TD, filters={"mashina_raqami": td.mashina_raqami or td.name, "order": ["in", orders or [""]]}, fields=["name", "order"]) or [td]:
			for r in frappe.get_all("Truck Dispatch Fura", filters={"parent": t.name, "parenttype": TD}, fields=["order_detail", "china_truck", "tonna", "kub"], order_by="idx asc"):
				add(t.order, r.order_detail, r.china_truck, 0, r.tonna, r.kub, t.name)
	rows = list(agg.values())
	jami_t, jami_k = flt(sum(r["tonna"] for r in rows), 3), flt(sum(r["kub"] for r in rows), 3)
	return {
		"kz_truck": td.mashina_raqami, "reja": plan.name if plan else None, "yuklar": rows, "jami_tonna": jami_t, "jami_kub": jami_k,
		"toldirish": flt(jami_t / flt(td.tonna) * 100, 1) if flt(td.tonna) else None,
		"toldirish_kub": flt(jami_k / flt(td.kub) * 100, 1) if flt(td.kub) else None,
	}
